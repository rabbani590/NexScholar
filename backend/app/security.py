"""Password hashing, tokens, encryption at rest, CSRF and the audit trail."""

import base64
import hashlib
import hmac
import secrets
import uuid
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet, MultiFernet
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.models.audit import AuditLog

SESSION_COOKIE = "nx_session"
CSRF_COOKIE = "nx_csrf"
CSRF_HEADER = "x-csrf-token"

_hasher = PasswordHasher()
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


async def hash_password(password: str) -> str:
    return await run_in_threadpool(_hasher.hash, password)


async def verify_password(password: str, hashed: str | None) -> bool:
    """Takes the same time whether or not the account exists or has a password."""

    def check() -> bool:
        try:
            _hasher.verify(hashed or _DUMMY_HASH, password)
        except (VerificationError, InvalidHashError):
            return False
        return hashed is not None

    return await run_in_threadpool(check)


def needs_rehash(hashed: str) -> bool:
    return _hasher.check_needs_rehash(hashed)


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _subkey(purpose: str, secret: str = "") -> bytes:
    return hmac.new((secret or settings.secret_key).encode(), purpose.encode(), hashlib.sha256).digest()


def csrf_for(session_token: str) -> str:
    """The CSRF token is bound to the session, so one user's token is useless for another's."""
    return hmac.new(_subkey("csrf"), session_token.encode(), hashlib.sha256).hexdigest()


def csrf_ok(session_token: str, given: str | None) -> bool:
    return bool(given) and hmac.compare_digest(csrf_for(session_token).encode(), given.encode())


def _fernet() -> MultiFernet:
    """Encrypts with the master key. Older keys, and SECRET_KEY where no master key was set, still decrypt."""
    secrets_ = [k for k in (settings.master_key, settings.master_key_previous, settings.secret_key) if k]
    return MultiFernet([Fernet(base64.urlsafe_b64encode(_subkey("encryption", k))) for k in secrets_])


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    return _fernet().decrypt(value.encode()).decode()


async def audit(session: AsyncSession, actor_id: uuid.UUID | None, action: str, target: Any = "",
                meta: dict | None = None) -> None:
    """Add an audit entry to the caller's transaction. The caller commits.

    Keep document text, tokens and passwords out of ``meta``.
    """
    session.add(AuditLog(actor_id=actor_id, action=action, target=str(target)[:200], meta=meta or {}))
