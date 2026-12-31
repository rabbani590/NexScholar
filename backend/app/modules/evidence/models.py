import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class EvidenceClaim(UUIDPk, Timestamps, Base):
    """One statement of the project. Its standing is never stored: it follows from the evidence and the confirmations by fixed rules."""

    __tablename__ = "evidence_claims"
    __table_args__ = (
        UniqueConstraint("project_id", "label"),
        CheckConstraint("kind in ('evidence','interpretation','hypothesis','assumption')", name="kind"),
        CheckConstraint("origin in ('researcher','model')", name="origin"),
        CheckConstraint("confidence in ('high','moderate','low')", name="confidence"),
    )
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column(String(12))  # C1, C2
    text: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(16))
    origin: Mapped[str] = mapped_column(String(12), default="researcher", server_default="researcher")
    confidence: Mapped[str | None] = mapped_column(String(10))
    why: Mapped[str] = mapped_column(Text, default="", server_default="")
    opposing_search: Mapped[dict | None]  # {where, date, result}: where contrary evidence was looked for
    based_on: Mapped[list] = mapped_column(default=list)  # labels of other claims
    places: Mapped[list] = mapped_column(default=list)  # where it is used: [{kind, id, title}]
    confirmations: Mapped[list] = mapped_column(default=list)
    history: Mapped[list] = mapped_column(default=list)
    author_name: Mapped[str] = mapped_column(String(200))


class EvidenceLink(UUIDPk, Timestamps, Base):
    """A passage for or against a claim. The source stays where it is: a reference or a file of the project, or an address."""

    __tablename__ = "evidence_links"
    __table_args__ = (
        CheckConstraint("relation in ('supports','contradicts','context')", name="relation"),
        CheckConstraint("location in ('no_quote','not_checked','not_found','on_page','other_page','found_no_page')", name="location"),
    )
    claim_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("evidence_claims.id", ondelete="CASCADE"), index=True)
    relation: Mapped[str] = mapped_column(String(12))
    reference_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("project_references.id", ondelete="SET NULL"), index=True)
    document_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"), index=True)
    statistics_run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("statistics_runs.id", ondelete="SET NULL"), index=True)
    citation: Mapped[str] = mapped_column(String(600))  # readable name of the source, kept when the source is deleted
    url: Mapped[str | None] = mapped_column(String(1000))
    page: Mapped[str] = mapped_column(String(30), default="", server_default="")
    quote: Mapped[str] = mapped_column(Text, default="", server_default="")
    location: Mapped[str] = mapped_column(String(16), default="no_quote", server_default="no_quote")
    found_on: Mapped[list] = mapped_column(default=list)
    checked_at: Mapped[datetime | None]
