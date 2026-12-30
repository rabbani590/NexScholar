from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class SavedPaper(UUIDPk, Timestamps, Base):
    """A publication in a literature collection, with the service it came from and when it was retrieved."""

    __tablename__ = "literature_papers"
    __table_args__ = (Index(None, "owner_id", "project_id"),)

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(Text)
    authors: Mapped[list] = mapped_column(default=list)
    year: Mapped[int | None]
    container: Mapped[str | None] = mapped_column(Text)
    doi: Mapped[str | None] = mapped_column(String(300), index=True)
    abstract: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(40))  # openalex, crossref, ..., bibtex or manual
    retrieved_at: Mapped[datetime]
    record: Mapped[dict]  # the full record as the service gave it
    doi_status: Mapped[str | None] = mapped_column(
        String(20)
    )  # verified, mismatch, not_found, retracted, resolved, unverified
    doi_check: Mapped[dict | None]
    doi_checked_at: Mapped[datetime | None]
    notes: Mapped[str] = mapped_column(Text, default="", server_default="")
    tags: Mapped[list] = mapped_column(default=list, server_default="[]")


class LiteratureSearch(UUIDPk, Timestamps, Base):
    """The search log that a literature review has to report."""

    __tablename__ = "literature_searches"

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    query: Mapped[str] = mapped_column(String(500))
    from_year: Mapped[int | None]
    sources: Mapped[list]  # [{source, status, hits_returned}]
    returned: Mapped[int]
