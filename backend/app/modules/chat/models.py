from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, LargeBinary, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class Conversation(UUIDPk, Timestamps, Base):
    """Private to its owner. A supervisor of the linked project does not see it."""

    __tablename__ = "conversations"
    __table_args__ = (Index(None, "user_id", "last_message_at"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("projects.id", ondelete="SET NULL"), index=True
    )
    title: Mapped[str] = mapped_column(String(200), default="New conversation")
    skill_ids: Mapped[list] = mapped_column(
        default=list, server_default="[]"
    )  # empty: chosen for each message
    discipline: Mapped[str | None] = mapped_column(String(64))
    external_lookups: Mapped[bool] = mapped_column(default=True, server_default="true")
    documents_consent_at: Mapped[datetime | None]  # when the owner agreed that attached files go to Claude
    last_message_at: Mapped[datetime]


class Message(UUIDPk, Timestamps, Base):
    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint("role in ('user','assistant')", name="role"),
        CheckConstraint("status in ('complete','running','stopping','stopped','failed')", name="status"),
        Index(None, "conversation_id", "position"),
    )

    conversation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"))
    position: Mapped[int]
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="complete")
    attachments: Mapped[list] = mapped_column(default=list, server_default="[]")  # [{document_id, name}]
    route: Mapped[dict | None]
    tools: Mapped[list] = mapped_column(default=list, server_default="[]")
    citations: Mapped[list] = mapped_column(default=list, server_default="[]")
    warnings: Mapped[list] = mapped_column(default=list, server_default="[]")
    usage: Mapped[dict | None]
    model: Mapped[str | None] = mapped_column(String(64))
    error: Mapped[dict | None]
    finding_id: Mapped[uuid.UUID | None]  # where the answer was saved in the project
    sources: Mapped[str] = mapped_column(
        Text, default="", deferred=True
    )  # what was looked up, for later citation checks


class ConversationFile(UUIDPk, Timestamps, Base):
    """A file the engine made. A changed file gets a new row, so each answer keeps its own version."""

    __tablename__ = "conversation_files"

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    message_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"), index=True)
    path: Mapped[str] = mapped_column(String(300))
    size: Mapped[int]
    data: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
