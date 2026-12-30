"""Accounts, sessions, emailed links and two-step sign-in."""

import secrets
import time
import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import quote

import pyotp
from fastapi import BackgroundTasks, Request, Response
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app import email, lifecycle
from app.config import settings
from app.errors import AppError
from app.models import AuthToken, Project, ProjectSupervisor, User, UserSession
from app.modules.registry import load
from app.ratelimit import client_ip
from app.security import (
    CSRF_COOKIE,
    SESSION_COOKIE,
    audit,
    csrf_for,
    decrypt,
    encrypt,
    hash_password,
    hash_token,
    needs_rehash,
    new_token,
    verify_password,
)

MFA_PENDING = timedelta(minutes=10)


def now() -> datetime:
    return datetime.now(UTC)


# --- cookies and sessions ---------------------------------------------------

def set_cookies(response: Response, token: str) -> str:
    csrf = csrf_for(token)
    common = dict(max_age=settings.session_days * 86400, secure=settings.cookie_secure, samesite="lax",
                  path="/", domain=settings.cookie_domain or None)
    response.set_cookie(SESSION_COOKIE, token, httponly=True, **common)
    response.set_cookie(CSRF_COOKIE, csrf, httponly=False, **common)
    return csrf


def clear_cookies(response: Response) -> None:
    for name in (SESSION_COOKIE, CSRF_COOKIE):
        response.delete_cookie(name, path="/", domain=settings.cookie_domain or None,
                               secure=settings.cookie_secure, httponly=name == SESSION_COOKIE, samesite="lax")


async def open_session(session: AsyncSession, request: Request, user: User, mfa_passed: bool = False) -> str:
    """Create a fresh session and drop the one the browser held before."""
    old = request.cookies.get(SESSION_COOKIE)
    if old:
        await session.execute(delete(UserSession).where(UserSession.token_hash == hash_token(old)))
    token, t = new_token(), now()
    waiting = user.mfa_enabled and not mfa_passed
    session.add(UserSession(
        user_id=user.id, token_hash=hash_token(token), mfa_passed=mfa_passed, last_seen_at=t,
        expires_at=t + (MFA_PENDING if waiting else timedelta(days=settings.session_days)),
        user_agent=(request.headers.get("user-agent") or "")[:300], ip=client_ip(request)))
    if not waiting:
        user.last_login_at = t
    return token


async def close_sessions(session: AsyncSession, user_id: uuid.UUID, keep: uuid.UUID | None = None) -> None:
    query = delete(UserSession).where(UserSession.user_id == user_id)
    await session.execute(query.where(UserSession.id != keep) if keep else query)


# --- emailed links ----------------------------------------------------------

async def issue_token(session: AsyncSession, user: User, purpose: str, new_email: str | None = None) -> str:
    """A new link replaces any earlier one for the same purpose."""
    await session.execute(delete(AuthToken).where(AuthToken.user_id == user.id, AuthToken.purpose == purpose))
    token = new_token()
    life = (timedelta(minutes=settings.reset_token_minutes) if purpose == "reset_password"
            else timedelta(hours=settings.verify_token_hours))
    session.add(AuthToken(user_id=user.id, purpose=purpose, token_hash=hash_token(token),
                          new_email=new_email, expires_at=now() + life))
    return token


async def redeem_token(session: AsyncSession, token: str, purpose: str) -> User:
    return (await redeem(session, token, purpose))[0]


async def redeem(session: AsyncSession, token: str, purpose: str) -> tuple[User, str | None]:
    # One UPDATE decides, so two requests cannot both use the same link.
    row = (await session.execute(
        update(AuthToken)
        .where(AuthToken.token_hash == hash_token(token), AuthToken.purpose == purpose,
               AuthToken.used_at.is_(None), AuthToken.expires_at > now())
        .values(used_at=now()).returning(AuthToken.user_id, AuthToken.new_email))).first()
    user = await session.get(User, row.user_id) if row else None
    if user is None:
        raise AppError(400, "invalid_token", "This link is not valid or has expired. Ask for a new one.")
    return user, row.new_email


def delivery_state() -> str:
    """What to tell the user, the same whether or not the account exists."""
    return "queued" if settings.smtp_configured else "not_configured"


def _link(path: str, token: str) -> str:
    return f"{settings.frontend_url.rstrip('/')}{path}?token={quote(token)}"


def mail_verification(tasks: BackgroundTasks, user: User, token: str) -> None:
    tasks.add_task(email.send, user.email, "Confirm your email for NexScholar",
                   f"Hello {user.name},\n\nConfirm your email address to start using NexScholar:\n"
                   f"{_link('/verify-email', token)}\n\nThe link works once and expires in "
                   f"{settings.verify_token_hours} hours. If you did not sign up, ignore this message.")


def mail_reset(tasks: BackgroundTasks, user: User, token: str) -> None:
    tasks.add_task(email.send, user.email, "Set a new NexScholar password",
                   f"Hello {user.name},\n\nChoose a new password here:\n{_link('/reset-password', token)}\n\n"
                   f"The link works once and expires in {settings.reset_token_minutes} minutes. "
                   "If you did not ask for this, ignore this message; your password stays the same.")


async def request_email_change(session: AsyncSession, tasks: BackgroundTasks, user: User, address: str) -> None:
    """The new address must confirm before anything changes; the present one is told straight away."""
    if address == user.email:
        raise AppError(422, "same_address", "This is already your email address.")
    taken = await by_email(session, address)
    await audit(session, user.id, "account.email_change_requested", user.id)
    if taken is None:
        token = await issue_token(session, user, "change_email", address)
        tasks.add_task(email.send, address, "Confirm your new email address for NexScholar",
                       f"Hello {user.name},\n\nConfirm that this is your new address:\n"
                       f"{_link('/confirm-email-change', token)}\n\nThe link works once and expires in "
                       f"{settings.verify_token_hours} hours. If you did not ask for this, ignore this message.")
    else:  # the answer on screen stays the same, so that it reveals no other account
        tasks.add_task(email.send, address, "This address already has a NexScholar account",
                       "Hello,\n\nSomeone tried to move another account to this address. Nothing has changed.")
    tasks.add_task(email.send, user.email, "Your NexScholar email address may change",
                   f"Hello {user.name},\n\nA change of your account's email address was asked for. If this was not "
                   f"you, change your password now: {settings.frontend_url.rstrip('/')}/forgot-password")
    await session.commit()


async def confirm_email_change(session: AsyncSession, tasks: BackgroundTasks, token: str) -> None:
    user, address = await redeem(session, token, "change_email")
    if not user.is_active or await by_email(session, address):
        raise AppError(409, "address_unavailable", "This address cannot be used.")
    old, user.email, user.email_verified = user.email, address, True
    # Links sent to the old address stop working, and every device signs in again.
    await session.execute(delete(AuthToken).where(AuthToken.user_id == user.id))
    await close_sessions(session, user.id)
    await audit(session, user.id, "account.email_changed", user.id)
    await session.commit()
    tasks.add_task(email.send, old, "Your NexScholar email address was changed",
                   f"Hello {user.name},\n\nYour account now uses another email address. If this was not you, "
                   "contact support.")


async def reset_mfa(session: AsyncSession, actor_id: uuid.UUID | None, user: User, reason: str) -> None:
    """For someone who lost both the authenticator and the recovery codes. The caller commits."""
    if not user.mfa_enabled:
        raise AppError(409, "mfa_not_enabled", "Two-step sign-in is off for this account.")
    user.mfa_enabled, user.mfa_secret_enc, user.mfa_last_step, user.mfa_recovery_hashes = False, None, None, []
    await close_sessions(session, user.id)
    await audit(session, actor_id, "mfa.reset_by_admin", user.id, {"reason": reason})


# --- registration and login -------------------------------------------------

async def by_email(session: AsyncSession, address: str) -> User | None:
    return await session.scalar(select(User).where(User.email == address))


async def register(session: AsyncSession, tasks: BackgroundTasks, data) -> None:
    """Always looks the same from outside, so nobody can test which emails have accounts."""
    hashed = await hash_password(data.password)
    user = await by_email(session, data.email)
    if user is None:
        user = User(email=data.email, name=data.name, role=data.role, password_hash=hashed)
        session.add(user)
        await session.flush()
        token = await issue_token(session, user, "verify_email")
        await audit(session, user.id, "account.registered", user.id,
                    {"accepted_terms": bool(data.accept_terms)})
        await session.commit()
        mail_verification(tasks, user, token)
    elif user.is_active:
        # The first sign-up may not have been by the owner of the address, so its password is not
        # trusted and the new one is not stored: the emailed link lets the owner choose.
        token = await issue_token(session, user, "reset_password")
        await session.commit()
        tasks.add_task(email.send, user.email, "You already have a NexScholar account",
                       f"Hello,\n\nSomeone signed up with this email address, which already has an account.\n"
                       f"Sign in: {settings.frontend_url.rstrip('/')}/login\n"
                       f"Or set a new password: {_link('/reset-password', token)}\n\n"
                       "If this was not you, ignore this message.")


async def check_login(session: AsyncSession, address: str, password: str) -> User:
    user = await by_email(session, address)
    if not await verify_password(password, user.password_hash if user else None):
        await audit(session, user.id if user else None, "login.failed", user.id if user else "unknown")
        await session.commit()
        raise AppError(401, "invalid_credentials", "The email or password is not right.")
    if not user.is_active:
        raise AppError(403, "account_suspended", "This account is suspended. Contact support.")
    if not user.email_verified:
        raise AppError(403, "email_not_verified", "Confirm your email address first.")
    if needs_rehash(user.password_hash):
        user.password_hash = await hash_password(password)
    return user


async def confirm_password(user: User, password: str | None) -> None:
    if user.password_hash and not await verify_password(password or "", user.password_hash):
        raise AppError(403, "invalid_credentials", "The password is not right.")


# --- two-step sign-in -------------------------------------------------------

def begin_mfa(user: User) -> dict:
    if user.mfa_enabled:
        raise AppError(409, "mfa_already_enabled", "Two-step sign-in is already on.")
    secret = pyotp.random_base32()
    user.mfa_secret_enc = encrypt(secret)
    user.mfa_last_step = None
    uri = pyotp.TOTP(secret).provisioning_uri(user.email, issuer_name=settings.app_name)
    return {"secret": secret, "otpauth_uri": uri}


def totp_ok(user: User, code: str) -> bool:
    """Accept the current code and one step either side, each step only once."""
    if not user.mfa_secret_enc or not (code.isascii() and code.isdigit()):
        return False
    totp, step = pyotp.TOTP(decrypt(user.mfa_secret_enc)), int(time.time()) // 30
    for candidate in (step - 1, step, step + 1):
        if candidate > (user.mfa_last_step or 0) and secrets.compare_digest(totp.at(candidate * 30), code):
            user.mfa_last_step = candidate
            return True
    return False


def recovery_ok(user: User, code: str) -> bool:
    hashed = hash_token(code.replace("-", "").lower())
    if hashed not in user.mfa_recovery_hashes:
        return False
    user.mfa_recovery_hashes = [h for h in user.mfa_recovery_hashes if h != hashed]
    return True


def new_recovery_codes(user: User) -> list[str]:
    codes = [secrets.token_hex(5) for _ in range(10)]
    user.mfa_recovery_hashes = [hash_token(c) for c in codes]
    return [f"{c[:5]}-{c[5:]}" for c in codes]


# --- account ----------------------------------------------------------------

async def me(session: AsyncSession, user: User) -> dict:
    billing = load("billing", "service")
    grants = dict((await session.execute(
        select(ProjectSupervisor.status, func.count())
        .where((ProjectSupervisor.supervisor_id == user.id) | (ProjectSupervisor.invited_email == user.email))
        .group_by(ProjectSupervisor.status))).all())
    return {
        **{c.key: getattr(user, c.key) for c in User.__table__.columns},
        "has_password": user.password_hash is not None,
        "premium": bool(billing and await billing.has_premium(session, user.id)),
        "supervised_projects": grants.get("active", 0),
        "pending_supervisor_invitations": grants.get("invited", 0),
    }


async def delete_account(session: AsyncSession, user: User) -> None:
    """Remove the account and its research data. Payment records are kept, without the user."""
    if user.is_super_admin:
        supers = list(await session.scalars(select(User.id).where(User.is_super_admin, User.is_active)
                                            .order_by(User.id).with_for_update()))
        if supers == [user.id]:
            raise AppError(409, "last_super_admin", "Name another super administrator before you delete this account.")
    billing = load("billing", "service")
    if billing is not None and hasattr(billing, "on_account_deletion"):
        await billing.on_account_deletion(session, user)
    for project_id in await session.scalars(select(Project.id).where(Project.owner_id == user.id)):
        await lifecycle.run_project_delete(session, project_id)
    await lifecycle.run_user_delete(session, user.id)
    await audit(session, user.id, "account.deleted", user.id)
    # A core DELETE leaves the related rows to the database's own cascade rules.
    await session.execute(delete(User).where(User.id == user.id))
    await session.commit()
