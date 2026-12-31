import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class JourneyPlan(UUIDPk, Timestamps, Base):
    """The timeline of one doctorate. Every date was set or accepted by the researcher."""

    __tablename__ = "journey_plans"
    __table_args__ = (UniqueConstraint("project_id"), CheckConstraint("end_date > start_date", name="dates"))
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    start_date: Mapped[date]
    end_date: Mapped[date]
    reminders: Mapped[bool] = mapped_column(default=True, server_default="true")
    remind_days: Mapped[list] = mapped_column(default=list, server_default="[7, 1]")
    reminded_on: Mapped[date | None]


class JourneyStage(UUIDPk, Timestamps, Base):
    __tablename__ = "journey_stages"
    __table_args__ = (
        CheckConstraint("status in ('not_started','in_progress','done','skipped')", name="status"),
        CheckConstraint("end_date is null or start_date is null or end_date >= start_date", name="dates"),
    )
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    key: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(200))
    position: Mapped[int]
    start_date: Mapped[date | None]
    end_date: Mapped[date | None]
    status: Mapped[str] = mapped_column(String(12), default="not_started", server_default="not_started")
    note: Mapped[str] = mapped_column(Text, default="", server_default="")


class ProjectTask(UUIDPk, Timestamps, Base):
    __tablename__ = "project_tasks"
    __table_args__ = (
        CheckConstraint("status in ('todo','in_progress','done')", name="status"),
        CheckConstraint("priority in ('low','normal','high')", name="priority"),
    )
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    stage_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("journey_stages.id", ondelete="SET NULL"))
    meeting_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("supervisor_meetings.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    status: Mapped[str] = mapped_column(String(12), default="todo", server_default="todo")
    priority: Mapped[str] = mapped_column(String(8), default="normal", server_default="normal")
    due_date: Mapped[date | None]
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    completed_at: Mapped[datetime | None]


class Meeting(UUIDPk, Timestamps, Base):
    """A meeting with the supervisors. They see it, because it is about them too."""

    __tablename__ = "supervisor_meetings"
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    held_at: Mapped[datetime]
    minutes: Mapped[int] = mapped_column(default=60, server_default="60")
    place: Mapped[str] = mapped_column(String(500), default="", server_default="")
    agenda: Mapped[str] = mapped_column(Text, default="", server_default="")
    notes: Mapped[str] = mapped_column(Text, default="", server_default="")
    decisions: Mapped[str] = mapped_column(Text, default="", server_default="")
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
