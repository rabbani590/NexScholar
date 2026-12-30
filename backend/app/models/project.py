import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk

PROJECT_STATUSES = ("planning", "active", "writing", "completed", "archived")


class Project(UUIDPk, Timestamps, Base):
    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint("status in ('planning','active','writing','completed','archived')", name="status"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(500))
    domain: Mapped[str] = mapped_column(String(200), default="", server_default="")
    abstract: Mapped[str] = mapped_column(Text, default="", server_default="")
    objectives: Mapped[list] = mapped_column(default=list, server_default="[]")
    questions: Mapped[list] = mapped_column(default=list, server_default="[]")
    hypotheses: Mapped[list] = mapped_column(default=list, server_default="[]")
    methodology: Mapped[str] = mapped_column(Text, default="", server_default="")
    status: Mapped[str] = mapped_column(String(20), default="planning", server_default="planning")


class ProjectSupervisor(UUIDPk, Timestamps, Base):
    """A student's explicit authorisation. Access exists only while status is 'active'."""

    __tablename__ = "project_supervisors"
    __table_args__ = (
        CheckConstraint("status in ('invited','active','declined','revoked')", name="status"),
        Index("uq_project_supervisors_open", "project_id", "invited_email", unique=True,
              postgresql_where=text("status in ('invited','active')")),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    invited_email: Mapped[str] = mapped_column(String(320), index=True)
    supervisor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="invited", server_default="invited")
    accepted_at: Mapped[datetime | None]
    revoked_at: Mapped[datetime | None]
