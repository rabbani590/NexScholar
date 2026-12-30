import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class Institution(UUIDPk, Timestamps, Base):
    __tablename__ = "institutions"

    name: Mapped[str] = mapped_column(String(300), unique=True)
    country: Mapped[str] = mapped_column(String(80), default="")
    billing_email: Mapped[str] = mapped_column(String(320))
    active: Mapped[bool] = mapped_column(default=True, server_default="true")


class Department(UUIDPk, Timestamps, Base):
    __tablename__ = "institution_departments"
    __table_args__ = (UniqueConstraint("institution_id", "name"),)

    institution_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("institutions.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(200))


class Membership(UUIDPk, Timestamps, Base):
    """An invitation becomes a membership only when the person with that verified email accepts it."""

    __tablename__ = "institution_members"
    __table_args__ = (
        CheckConstraint("role in ('student','faculty','supervisor','admin')", name="role"),
        CheckConstraint("status in ('invited','active','declined','removed')", name="status"),
        Index(
            "uq_institution_members_open",
            "institution_id",
            "email",
            unique=True,
            postgresql_where=text("status in ('invited','active')"),
        ),
        # A person belongs to one institution at a time.
        Index(
            "uq_institution_members_user", "user_id", unique=True, postgresql_where=text("status = 'active'")
        ),
    )

    institution_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("institutions.id", ondelete="CASCADE"), index=True
    )
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("institution_departments.id", ondelete="SET NULL")
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    email: Mapped[str] = mapped_column(String(320), index=True)
    role: Mapped[str] = mapped_column(String(16), default="student")
    status: Mapped[str] = mapped_column(String(16), default="invited")
    has_seat: Mapped[bool] = mapped_column(default=False, server_default="false")
    joined_at: Mapped[datetime | None]
