import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class Watch(UUIDPk, Timestamps, Base):
    """What a person wants to hear about: a topic, one paper, or the references of a project."""

    __tablename__ = "alert_watches"
    __table_args__ = (
        CheckConstraint("kind in ('topic','paper','references')", name="kind"),
        CheckConstraint("frequency in ('daily','weekly','monthly')", name="frequency"),
        Index("ix_alert_watches_due", "next_check_at", postgresql_where="active"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(12))
    name: Mapped[str] = mapped_column(String(300))
    query: Mapped[str] = mapped_column(String(300), default="", server_default="")
    doi: Mapped[str | None] = mapped_column(String(300))
    wants: Mapped[list]  # paper, dataset, emerging | citation, notice | notice
    frequency: Mapped[str] = mapped_column(String(10), default="weekly", server_default="weekly")
    email: Mapped[bool] = mapped_column(default=True, server_default="true")
    active: Mapped[bool] = mapped_column(default=True, server_default="true")
    next_check_at: Mapped[datetime]
    checked_at: Mapped[datetime | None]  # the last check that every service answered
    failures: Mapped[int] = mapped_column(default=0, server_default="0")
    problem: Mapped[str] = mapped_column(String(500), default="", server_default="")
    state: Mapped[dict] = mapped_column(default=dict, server_default="{}")  # what the last check covered, in numbers


class Alert(UUIDPk, Timestamps, Base):
    """One piece of news, with where it was read and when."""

    __tablename__ = "alerts"
    __table_args__ = (
        UniqueConstraint("watch_id", "key"),
        CheckConstraint("kind in ('paper','citation','dataset','correction','retraction','emerging')", name="kind"),
        Index("ix_alerts_owner_created", "owner_id", "created_at"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    watch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("alert_watches.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(12))
    key: Mapped[str] = mapped_column(String(400))
    title: Mapped[str] = mapped_column(Text)
    detail: Mapped[str] = mapped_column(Text, default="", server_default="")
    source_name: Mapped[str] = mapped_column(String(60))
    source_url: Mapped[str] = mapped_column(Text)
    retrieved_at: Mapped[datetime]
    paper: Mapped[dict | None]  # the record of a paper or dataset, ready to be saved to the library
    read_at: Mapped[datetime | None]
    emailed_at: Mapped[datetime | None]
