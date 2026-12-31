import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk
from app.models.project import PROJECT_STATUSES, Project, ProjectSupervisor

__all__ = ["PROJECT_STATUSES", "Finding", "Milestone", "Note", "Project", "ProjectSupervisor", "Reference"]


class _InProject(UUIDPk, Timestamps):
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)


class Note(_InProject, Base):
    __tablename__ = "project_notes"
    title: Mapped[str] = mapped_column(String(300))
    content: Mapped[str] = mapped_column(Text, default="")
    shared_with_supervisors: Mapped[bool] = mapped_column(default=False, server_default="false")
    shared_with_team: Mapped[bool] = mapped_column(default=False, server_default="false")
    author_id: Mapped[uuid.UUID | None]  # empty: the owner of the project


class Milestone(_InProject, Base):
    __tablename__ = "project_milestones"
    __table_args__ = (CheckConstraint("status in ('todo','in_progress','done')", name="status"),)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    due_date: Mapped[date | None]
    status: Mapped[str] = mapped_column(String(20), default="todo", server_default="todo")
    completed_at: Mapped[datetime | None]
    stage_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("journey_stages.id", ondelete="SET NULL"))


class Finding(_InProject, Base):
    """A result the researcher recorded, or one saved from another module with its origin."""

    __tablename__ = "project_findings"
    title: Mapped[str] = mapped_column(String(300))
    content: Mapped[str] = mapped_column(Text, default="")
    kind: Mapped[str] = mapped_column(String(40), default="finding")  # finding | statistical_output | report
    origin: Mapped[str] = mapped_column(String(20), default="researcher")  # researcher | ai | computation
    source_type: Mapped[str | None] = mapped_column(String(40))  # e.g. conversation, statistics_run
    source_id: Mapped[uuid.UUID | None]
    evidence: Mapped[list] = mapped_column(default=list, server_default="[]")


class Reference(_InProject, Base):
    __tablename__ = "project_references"
    ref_type: Mapped[str] = mapped_column(String(40), default="article")
    title: Mapped[str] = mapped_column(Text)
    authors: Mapped[list] = mapped_column(default=list, server_default="[]")  # [{"family", "given"}]
    editors: Mapped[list] = mapped_column(default=list, server_default="[]")
    year: Mapped[int | None]
    venue: Mapped[str] = mapped_column(String(500), default="")
    volume: Mapped[str] = mapped_column(String(50), default="")
    issue: Mapped[str] = mapped_column(String(50), default="")
    pages: Mapped[str] = mapped_column(String(50), default="")
    publisher: Mapped[str] = mapped_column(String(300), default="")
    place: Mapped[str] = mapped_column(String(200), default="")
    institution: Mapped[str] = mapped_column(String(300), default="")
    edition: Mapped[str] = mapped_column(String(50), default="")
    isbn: Mapped[str] = mapped_column(String(30), default="")
    doi: Mapped[str | None] = mapped_column(String(300), index=True)
    url: Mapped[str | None] = mapped_column(Text)
    abstract: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(60), default="manual")
    retrieved_at: Mapped[datetime | None]
    # Set only by a server-side registry check, never by the client.
    verification_status: Mapped[str] = mapped_column(String(20), default="unverified",
                                                     server_default="unverified")
    verified_at: Mapped[datetime | None]
