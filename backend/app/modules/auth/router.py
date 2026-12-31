import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import delete, select

from app import email
from app.answers import Answer, says
from app.config import settings
from app.deps import AdminUser, CurrentUser, SessionDep, SessionRecordDep
from app.errors import AppError, NotFound
from app.models import User, UserSession
from app.modules.auth import oidc, schemas, service
from app.ratelimit import hit, rate_limit
from app.security import audit, csrf_for, hash_password


class CsrfOut(Answer):
    csrf_token: str


router = APIRouter(tags=["auth"])
public = Depends(rate_limit("auth", 30, 60))
REGISTERED = "If this address can be used, we have sent it a message with the next step."


@router.get("/auth/providers", response_model=schemas.Providers)
async def providers():
    """Which sign-in methods and services this server has been set up with."""
    return {"google": settings.google_configured, "claude": settings.claude_signin_configured,
            "email": settings.smtp_configured}


@router.post("/auth/register", status_code=201, response_model=schemas.EmailResult, dependencies=[public])
async def register(data: schemas.RegisterIn, session: SessionDep, tasks: BackgroundTasks):
    await hit("mail", data.email, 5, 3600)
    await service.register(session, tasks, data)
    return {"message": REGISTERED, "email_delivery": service.delivery_state()}


@router.post("/auth/resend-verification", response_model=schemas.EmailResult, dependencies=[public])
async def resend_verification(data: schemas.EmailIn, session: SessionDep, tasks: BackgroundTasks):
    await hit("mail", data.email, 5, 3600)
    user = await service.by_email(session, data.email)
    if user and user.is_active and not user.email_verified:
        token = await service.issue_token(session, user, "verify_email")
        await session.commit()
        service.mail_verification(tasks, user, token)
    return {"message": REGISTERED, "email_delivery": service.delivery_state()}


@router.post("/auth/verify-email", response_model=schemas.Message, dependencies=[public])
async def verify_email(data: schemas.TokenIn, session: SessionDep):
    user = await service.redeem_token(session, data.token, "verify_email")
    user.email_verified = True
    await audit(session, user.id, "account.email_verified", user.id)
    await session.commit()
    return {"message": "Your email address is confirmed. You can sign in now."}


@router.post("/auth/login", response_model=schemas.LoginOut, dependencies=[public])
async def login(data: schemas.LoginIn, request: Request, response: Response, session: SessionDep):
    await hit("login", data.email, 10, 900)
    user = await service.check_login(session, data.email, data.password)
    token = await service.open_session(session, request, user)
    await audit(session, user.id, "login.password", user.id)
    await session.commit()
    csrf = service.set_cookies(response, token)
    if user.mfa_enabled:
        return {"status": "mfa_required", "csrf_token": csrf}
    return {"status": "ok", "user": user, "csrf_token": csrf}


@router.post("/auth/logout", response_model=schemas.Message)
async def logout(request: Request, response: Response, session: SessionDep):
    token = request.cookies.get(service.SESSION_COOKIE)
    if token:
        await session.execute(delete(UserSession).where(UserSession.token_hash == service.hash_token(token)))
        await session.commit()
    service.clear_cookies(response)
    return {"message": "Signed out."}


@router.post("/auth/forgot-password", response_model=schemas.EmailResult, dependencies=[public])
async def forgot_password(data: schemas.EmailIn, session: SessionDep, tasks: BackgroundTasks):
    await hit("mail", data.email, 5, 3600)
    user = await service.by_email(session, data.email)
    if user and user.is_active:
        token = await service.issue_token(session, user, "reset_password")
        await session.commit()
        service.mail_reset(tasks, user, token)
    return {"message": "If this address has an account, we have sent it a link.",
            "email_delivery": service.delivery_state()}


@router.post("/auth/reset-password", response_model=schemas.Message, dependencies=[public])
async def reset_password(data: schemas.ResetIn, session: SessionDep):
    hashed = await hash_password(data.password)
    user = await service.redeem_token(session, data.token, "reset_password")
    if not user.email_verified:  # opening the link proves who owns the address
        user.email_verified = True
    user.password_hash = hashed
    await service.close_sessions(session, user.id)
    await audit(session, user.id, "account.password_reset", user.id)
    await session.commit()
    return {"message": "Your password is changed. Sign in with the new one."}


@router.post("/auth/change-password", response_model=schemas.Message)
async def change_password(data: schemas.PasswordChangeIn, user: CurrentUser, record: SessionRecordDep,
                          session: SessionDep):
    await hit("reauth", str(user.id), 10, 900)
    await service.confirm_password(user, data.current_password)
    user.password_hash = await hash_password(data.new_password)
    await service.close_sessions(session, user.id, keep=record.id)
    await audit(session, user.id, "account.password_changed", user.id)
    await session.commit()
    return {"message": "Your password is changed. Other devices are signed out."}


@router.post("/auth/change-email", response_model=schemas.EmailResult)
async def change_email(data: schemas.EmailChangeIn, user: CurrentUser, session: SessionDep, tasks: BackgroundTasks):
    """Sends a link to the new address. The account keeps its present address until the link is opened."""
    await hit("reauth", str(user.id), 10, 900)
    await hit("mail", data.new_email, 5, 3600)
    await service.confirm_password(user, data.password)
    await service.request_email_change(session, tasks, user, data.new_email)
    return {"message": "If this address can be used, we have sent it a link to confirm.",
            "email_delivery": service.delivery_state()}


@router.post("/auth/confirm-email-change", response_model=schemas.Message, dependencies=[public])
async def confirm_email_change(data: schemas.TokenIn, session: SessionDep, tasks: BackgroundTasks):
    await service.confirm_email_change(session, tasks, data.token)
    return {"message": "Your email address is changed. Sign in with the new one."}


# --- two-step sign-in ---

@router.post("/auth/mfa/setup", response_model=schemas.MfaSetupOut)
async def mfa_setup(user: CurrentUser, session: SessionDep):
    result = service.begin_mfa(user)
    await session.commit()
    return result


@router.post("/auth/mfa/verify", response_model=schemas.MfaVerifyOut, response_model_exclude_unset=True)
async def mfa_verify(data: schemas.MfaCodeIn, request: Request, response: Response,
                     record: SessionRecordDep, session: SessionDep):
    """Finishes setup when two-step sign-in is off, or the second step of a login when it is on."""
    await hit("mfa", str(record.user_id), 8, 600)
    user = await session.scalar(select(User).where(User.id == record.user_id).with_for_update())
    if user is None or not user.is_active:
        raise AppError(401, "not_authenticated", "Please sign in.")
    setup, by_recovery = not user.mfa_enabled, False
    if setup and not user.mfa_secret_enc:
        raise AppError(409, "mfa_not_started", "Start two-step setup first.")
    if not service.totp_ok(user, data.code):
        by_recovery = not setup and service.recovery_ok(user, data.code)
        if not by_recovery:
            await audit(session, user.id, "mfa.failed", user.id)
            await session.commit()
            raise AppError(400, "invalid_code", "That code is not right. Try the newest one.")
    codes = None
    if setup:
        user.mfa_enabled = True
        codes = service.new_recovery_codes(user)
        await service.close_sessions(session, user.id)
    await audit(session, user.id, "mfa.enabled" if setup else "mfa.passed", user.id,
                {"recovery_code": True} if by_recovery else None)
    token = await service.open_session(session, request, user, mfa_passed=True)
    await session.commit()
    service.set_cookies(response, token)
    return {"status": "ok", "user": user} | ({"recovery_codes": codes} if codes else {})


@router.post("/auth/mfa/disable", response_model=schemas.Message)
async def mfa_disable(data: schemas.MfaDisableIn, user: CurrentUser, session: SessionDep):
    await hit("mfa", str(user.id), 8, 600)
    if not user.mfa_enabled:
        raise AppError(409, "mfa_not_enabled", "Two-step sign-in is off.")
    await service.confirm_password(user, data.password)
    if not (service.totp_ok(user, data.code) or service.recovery_ok(user, data.code)):
        raise AppError(400, "invalid_code", "That code is not right. Try the newest one.")
    user.mfa_enabled, user.mfa_secret_enc, user.mfa_recovery_hashes = False, None, []
    await audit(session, user.id, "mfa.disabled", user.id)
    await session.commit()
    return {"message": "Two-step sign-in is off."}


@router.post("/admin/users/{user_id}/reset-mfa", response_model=schemas.Message, tags=["admin"])
async def admin_reset_mfa(user_id: uuid.UUID, data: schemas.MfaResetIn, admin: AdminUser, session: SessionDep,
                          tasks: BackgroundTasks):
    """Turns two-step sign-in off for a person who lost it. Check who they are first; the reason is logged."""
    if user_id == admin.id:
        raise AppError(422, "own_account", "Turn off your own two-step sign-in in your account settings.")
    user = await session.scalar(select(User).where(User.id == user_id).with_for_update())
    if user is None:
        raise NotFound("User")
    if user.role == "admin" and not admin.is_super_admin:
        raise AppError(403, "super_admin_required", "Only a super administrator can do this for an administrator.")
    await service.reset_mfa(session, admin.id, user, data.reason)
    await session.commit()
    tasks.add_task(email.send, user.email, "Two-step sign-in was turned off for your NexScholar account",
                   f"Hello {user.name},\n\nAn administrator turned off two-step sign-in for your account and signed "
                   "you out everywhere. Your password is unchanged. If you did not ask for this, contact support.")
    return {"message": "Two-step sign-in is off for this account and it is signed out everywhere."}


# --- sign-in with another account ---

def _start(name: str) -> Response:
    url, cookie = oidc.start(oidc.provider(name))
    response = RedirectResponse(url, 302)
    response.set_cookie(oidc.FLOW_COOKIE, cookie, max_age=oidc.FLOW_SECONDS, httponly=True, samesite="lax",
                        secure=settings.cookie_secure, path=f"{settings.api_prefix}/auth")
    return response


async def _callback(name: str, request: Request, session, code: str | None, state: str | None) -> Response:
    front = settings.frontend_url.rstrip("/")
    try:
        p = oidc.provider(name)
        if not code or not state:
            raise oidc.failed()
        claims = await oidc.claims_for(p, request.cookies.get(oidc.FLOW_COOKIE), state, code)
        user = await oidc.account_for(session, p, claims)
        token = await service.open_session(session, request, user)
        await audit(session, user.id, f"login.{name}", user.id)
        await session.commit()
    except AppError as exc:
        await session.rollback()
        response = RedirectResponse(f"{front}/login?error={exc.code}", 302)
    else:
        response = RedirectResponse(f"{front}/login?mfa=1" if user.mfa_enabled else f"{front}/dashboard", 302)
        service.set_cookies(response, token)
    response.delete_cookie(oidc.FLOW_COOKIE, path=f"{settings.api_prefix}/auth")
    return response


@router.get("/auth/google/start", dependencies=[public], status_code=302)
async def google_start():
    return _start("google")


@router.get("/auth/google/callback", dependencies=[public], status_code=302)
async def google_callback(request: Request, session: SessionDep, code: str | None = None,
                          state: str | None = None):
    return await _callback("google", request, session, code, state)


@router.get("/auth/claude/start", dependencies=[public], status_code=302)
async def claude_start():
    return _start("claude")


@router.get("/auth/claude/callback", dependencies=[public], status_code=302)
async def claude_callback(request: Request, session: SessionDep, code: str | None = None,
                          state: str | None = None):
    return await _callback("claude", request, session, code, state)


# --- the signed-in account ---

@router.get("/me", response_model=schemas.MeOut)
async def get_me(user: CurrentUser, session: SessionDep):
    return await service.me(session, user)


@router.patch("/me", response_model=schemas.MeOut)
async def update_me(data: schemas.MeUpdate, user: CurrentUser, session: SessionDep):
    changes = data.model_dump(exclude_unset=True)
    if "preferences" in changes and len(str(changes["preferences"])) > 10_000:
        raise AppError(413, "too_large", "Preferences are too large.")
    for key, value in changes.items():
        if value is None and key != "affiliation":
            continue
        setattr(user, key, value)
    await session.commit()
    return await service.me(session, user)


@router.delete("/me", response_model=schemas.Message)
async def delete_me(data: schemas.DeleteMeIn, response: Response, user: CurrentUser, session: SessionDep):
    """Permanently deletes the account, its projects and its files."""
    await hit("reauth", str(user.id), 10, 900)
    await service.confirm_password(user, data.password)
    await service.delete_account(session, user)
    service.clear_cookies(response)
    return {"message": "Your account and research data are deleted."}


@router.get("/auth/csrf", responses=says(CsrfOut))
async def csrf(request: Request, _: SessionRecordDep):
    return {"csrf_token": csrf_for(request.cookies[service.SESSION_COOKIE])}


@router.get("/auth/sessions", response_model=list[schemas.SessionOut])
async def list_sessions(user: CurrentUser, record: SessionRecordDep, session: SessionDep):
    rows = await session.scalars(select(UserSession).where(UserSession.user_id == user.id)
                                 .order_by(UserSession.last_seen_at.desc()))
    fields = ("id", "created_at", "last_seen_at", "user_agent", "ip")
    return [{**{f: getattr(r, f) for f in fields}, "current": r.id == record.id} for r in rows]


@router.delete("/auth/sessions/{session_id}", status_code=204)
async def end_session(session_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    done = await session.execute(delete(UserSession).where(UserSession.id == session_id,
                                                           UserSession.user_id == user.id))
    if not done.rowcount:
        raise NotFound("Session")
    await session.commit()
