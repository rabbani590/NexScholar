import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class VivaSession(UUIDPk, Timestamps, Base):
    __tablename__ = "viva_sessions"
    __table_args__ = (CheckConstraint("status in ('preparing','active','finished')", name="status"),)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    mode: Mapped[str] = mapped_column(String(20))
    style: Mapped[str] = mapped_column(String(20), default="neutral")
    discipline: Mapped[str] = mapped_column(String(40))
    count: Mapped[int]  # questions asked for, without follow-ups
    follow_ups: Mapped[bool] = mapped_column(default=True, server_default="true")
    sources: Mapped[list] = mapped_column(default=list)  # [{kind, id, title, characters, read}]
    status: Mapped[str] = mapped_column(String(10), default="preparing", server_default="preparing")
    notes: Mapped[list] = mapped_column(default=list)
    finished_at: Mapped[datetime | None]


class VivaQuestion(UUIDPk, Timestamps, Base):
    __tablename__ = "viva_questions"
    __table_args__ = (UniqueConstraint("session_id", "position", "follows"),)
    session_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("viva_sessions.id", ondelete="CASCADE"), index=True)
    position: Mapped[int]
    follows: Mapped[bool] = mapped_column(default=False)  # the examiner's follow-up to the question in the same position
    area: Mapped[str] = mapped_column(String(20))
    question: Mapped[str] = mapped_column(Text)
    quote: Mapped[str] = mapped_column(Text, default="")  # the words of the thesis that led to it; empty for a general question
    place: Mapped[str] = mapped_column(String(300), default="")
    listens_for: Mapped[list] = mapped_column(default=list)  # shown after the answer
    answer: Mapped[str] = mapped_column(Text, default="")
    spoken: Mapped[bool] = mapped_column(default=False)
    feedback: Mapped[dict | None]
    attempts: Mapped[list] = mapped_column(default=list)  # earlier answers with their feedback
    answered_at: Mapped[datetime | None]
