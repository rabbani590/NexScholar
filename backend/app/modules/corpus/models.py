from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class PaperCollection(UUIDPk, Timestamps, Base):
    """A set of papers that is analysed as one. In a project, it follows the project's access rules."""

    __tablename__ = "paper_collections"

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    question: Mapped[str] = mapped_column(Text, default="", server_default="")


class CollectionItem(UUIDPk, Timestamps, Base):
    """One paper: a file, a literature record, or both for the same work. Metadata stays where it already is."""

    __tablename__ = "paper_collection_items"
    __table_args__ = (
        CheckConstraint("document_id is not null or paper_id is not null", name="source"),
        Index("uq_paper_collection_items_document", "collection_id", "document_id", unique=True),
        Index("uq_paper_collection_items_paper", "collection_id", "paper_id", unique=True),
    )

    collection_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("paper_collections.id", ondelete="CASCADE"))
    # Without its last source an item has nothing to show, so it goes with it.
    document_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    paper_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("literature_papers.id", ondelete="CASCADE"), index=True
    )


class StudyProfile(UUIDPk, Timestamps, Base):
    """What one paper reports, each statement with its words and page. Shared by all V2 analyses."""

    __tablename__ = "study_profiles"
    __table_args__ = (
        CheckConstraint("(document_id is null) <> (paper_id is null)", name="source"),
        CheckConstraint("origin in ('draft','ai')", name="origin"),
    )

    document_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), unique=True)
    paper_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("literature_papers.id", ondelete="CASCADE"), unique=True
    )
    basis: Mapped[str] = mapped_column(String(16))  # full_text | abstract
    origin: Mapped[str] = mapped_column(String(16))  # draft: patterns of the engine | ai: Claude, words checked
    data: Mapped[dict]
    model: Mapped[str | None] = mapped_column(String(64))
    quotes_rejected: Mapped[int] = mapped_column(default=0, server_default="0")
    # The person who compared the record with the paper. Any later machine reading clears it.
    checked_by: Mapped[str | None] = mapped_column(String(200))
    checked_at: Mapped[datetime | None]


class CollectionAnswer(UUIDPk, Timestamps, Base):
    """An answer by Claude about a whole collection, with the papers and pages that it names."""

    __tablename__ = "paper_collection_answers"

    collection_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("paper_collections.id", ondelete="CASCADE"), index=True
    )
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    sources: Mapped[list] = mapped_column(default=list)
    warnings: Mapped[list] = mapped_column(default=list)
    papers_read: Mapped[int]
    model: Mapped[str] = mapped_column(String(64), default="")
