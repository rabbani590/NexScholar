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
    # The researcher lets the administrators of their institution see progress figures, never content.
    share_progress: Mapped[bool] = mapped_column(default=False, server_default="false")


class ProjectSupervisor(UUIDPk, Timestamps, Base):
    """A student's explicit authorisation. Access exists only while status is 'active'."""

    __tablename__ = "project_supervisors"
    __table_args__ = (
        CheckConstraint("status in ('invited','active','declined','revoked')", name="status"),
        CheckConstraint("role in ('supervisor','co_supervisor')", name="role"),
        Index("uq_project_supervisors_open", "project_id", "invited_email", unique=True,
              postgresql_where=text("status in ('invited','active')")),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    invited_email: Mapped[str] = mapped_column(String(320), index=True)
    supervisor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # A co-supervisor reads and comments. Approving chapters is for the supervisor.
    role: Mapped[str] = mapped_column(String(20), default="supervisor", server_default="supervisor")
    status: Mapped[str] = mapped_column(String(20), default="invited", server_default="invited")
    accepted_at: Mapped[datetime | None]
    revoked_at: Mapped[datetime | None]


class ProjectMember(UUIDPk, Timestamps, Base):
    """Someone the researcher works with. An editor writes with them, a viewer reads and joins discussions."""

    __tablename__ = "project_members"
    __table_args__ = (
        CheckConstraint("role in ('editor','viewer')", name="role"),
        CheckConstraint("status in ('invited','active','declined','removed')", name="status"),
        Index("uq_project_members_open", "project_id", "invited_email", unique=True,
              postgresql_where=text("status in ('invited','active')")),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    invited_email: Mapped[str] = mapped_column(String(320), index=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(20), default="viewer", server_default="viewer")
    status: Mapped[str] = mapped_column(String(20), default="invited", server_default="invited")
    joined_at: Mapped[datetime | None]


class ProjectActivity(UUIDPk, Timestamps, Base):
    """What happened in a project and who did it. Append-only; it goes when the project goes."""

    __tablename__ = "project_activity"
    __table_args__ = (Index(None, "project_id", "created_at"),)

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    actor_id: Mapped[uuid.UUID | None]
    actor_name: Mapped[str] = mapped_column(String(200), default="")
    kind: Mapped[str] = mapped_column(String(60))
    text: Mapped[str] = mapped_column(String(500), default="")
    ref_id: Mapped[uuid.UUID | None]
    words: Mapped[int] = mapped_column(default=0, server_default="0")
    private: Mapped[bool] = mapped_column(default=False, server_default="false")  # for the owner only, such as who looked  # noqa: E501
