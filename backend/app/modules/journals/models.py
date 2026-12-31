import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class JournalSearch(UUIDPk, Timestamps, Base):
    """A manuscript and the journals looked at for it. The abstract stays here; only the search words are sent out."""

    __tablename__ = "journal_searches"
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(500))
    abstract: Mapped[str] = mapped_column(Text)
    keywords: Mapped[list] = mapped_column(default=list)
    domain: Mapped[str] = mapped_column(String(200), default="")
    methodology: Mapped[str] = mapped_column(Text, default="")
    contribution: Mapped[str] = mapped_column(Text, default="")
    query: Mapped[str] = mapped_column(String(300))
    requests: Mapped[list] = mapped_column(default=list)  # what was asked of which service, and when
    searched_at: Mapped[datetime | None]


class JournalCandidate(UUIDPk, Timestamps, Base):
    __tablename__ = "journal_candidates"
    __table_args__ = (CheckConstraint("status in ('found','shortlisted','rejected','submitted')", name="status"),)
    search_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("journal_searches.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(500))
    issn: Mapped[str | None] = mapped_column(String(9))
    origin: Mapped[str] = mapped_column(String(20), default="search")  # search | references | manual
    scope: Mapped[str] = mapped_column(Text, default="")
    scope_origin: Mapped[str] = mapped_column(String(20), default="topics")  # topics | researcher
    facts: Mapped[list] = mapped_column(default=list)  # [{id, value, source, url, retrieved_at}]
    warnings: Mapped[list] = mapped_column(default=list)
    similar: Mapped[list] = mapped_column(default=list)  # close papers that it published
    cited_here: Mapped[int] = mapped_column(default=0)
    overlap: Mapped[float | None]
    shared_terms: Mapped[list] = mapped_column(default=list)
    checks: Mapped[list] = mapped_column(default=list)  # answers with source and date, by the program or the researcher
    assessment: Mapped[dict | None]
    ai_fit: Mapped[dict | None]
    status: Mapped[str] = mapped_column(String(12), default="found", server_default="found")
    note: Mapped[str] = mapped_column(Text, default="", server_default="")
