import uuid
from datetime import date, datetime

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class ProjectFeedback(UUIDPk, Timestamps, Base):
    __tablename__ = "project_feedback"
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    author_name: Mapped[str] = mapped_column(String(200), default="")
    area: Mapped[str] = mapped_column(String(20), default="general")  # general | methodology | citations | milestones
    kind: Mapped[str] = mapped_column(String(20), default="feedback")  # feedback | revision_request
    body: Mapped[str] = mapped_column(Text)
    resolved: Mapped[bool] = mapped_column(default=False, server_default="false")


class ProgressReport(UUIDPk, Timestamps, Base):
    """What a student reports to the supervisors. The figures are taken from the project when it is sent."""

    __tablename__ = "progress_reports"
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    period_start: Mapped[date]
    period_end: Mapped[date]
    done: Mapped[str] = mapped_column(Text, default="", server_default="")
    problems: Mapped[str] = mapped_column(Text, default="", server_default="")
    next_steps: Mapped[str] = mapped_column(Text, default="", server_default="")
    questions: Mapped[str] = mapped_column(Text, default="", server_default="")
    figures: Mapped[dict | None]
    status: Mapped[str] = mapped_column(String(12), default="draft", server_default="draft")  # draft | submitted
    submitted_at: Mapped[datetime | None]
    response: Mapped[str] = mapped_column(Text, default="", server_default="")
    responded_by_name: Mapped[str] = mapped_column(String(200), default="", server_default="")
    responded_at: Mapped[datetime | None]
