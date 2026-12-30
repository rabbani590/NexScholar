import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk

ROLES = ("researcher", "supervisor", "institution_admin", "admin")


class User(UUIDPk, Timestamps, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role in ('researcher','supervisor','institution_admin','admin')", name="role"),
        CheckConstraint("not is_super_admin or role = 'admin'", name="super_is_admin"),
        CheckConstraint("email = lower(email)", name="email_lower"),
    )

    email: Mapped[str] = mapped_column(String(320), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(32), default="researcher", server_default="researcher")
    is_super_admin: Mapped[bool] = mapped_column(default=False, server_default="false")
    password_hash: Mapped[str | None]
    google_sub: Mapped[str | None] = mapped_column(String(255), unique=True)
    claude_sub: Mapped[str | None] = mapped_column(String(255), unique=True)
    email_verified: Mapped[bool] = mapped_column(default=False, server_default="false")
    is_active: Mapped[bool] = mapped_column(default=True, server_default="true")
    mfa_enabled: Mapped[bool] = mapped_column(default=False, server_default="false")
    mfa_secret_enc: Mapped[str | None]
    mfa_last_step: Mapped[int | None]  # last accepted TOTP step, so that a code works once
    mfa_recovery_hashes: Mapped[list] = mapped_column(default=list, server_default="[]")
    # Belongs to the institutions table of the billing area; no FK so that core stands alone.
    institution_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    affiliation: Mapped[str | None] = mapped_column(String(300))
    preferences: Mapped[dict] = mapped_column(default=dict, server_default="{}")
    last_login_at: Mapped[datetime | None]


class UserSession(UUIDPk, Timestamps, Base):
    __tablename__ = "user_sessions"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    mfa_passed: Mapped[bool] = mapped_column(default=False, server_default="false")
    expires_at: Mapped[datetime]
    last_seen_at: Mapped[datetime]
    user_agent: Mapped[str | None] = mapped_column(String(300))
    ip: Mapped[str | None] = mapped_column(String(64))


class AuthToken(UUIDPk, Timestamps, Base):
    """Single-use links sent by email. Only the hash is stored."""

    __tablename__ = "auth_tokens"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    purpose: Mapped[str] = mapped_column(String(32))  # verify_email | reset_password | change_email
    new_email: Mapped[str | None] = mapped_column(String(320))  # for change_email
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]
