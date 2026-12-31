import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class ThesisFinding(UUIDPk, Timestamps, Base):
    """One thing to look at in a thesis. It never changes the thesis."""

    __tablename__ = "thesis_findings"
    __table_args__ = (
        CheckConstraint("origin in ('computed','ai')", name="origin"),
        CheckConstraint("status in ('open','resolved','dismissed')", name="status"),
    )
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    check: Mapped[str] = mapped_column("check_name", String(30))
    origin: Mapped[str] = mapped_column(String(10))
    severity: Mapped[str] = mapped_column(String(10))  # high | medium | low
    statement: Mapped[str] = mapped_column(Text)
    why: Mapped[str] = mapped_column(Text, default="", server_default="")
    suggestion: Mapped[str] = mapped_column(Text, default="", server_default="")
    quotes: Mapped[list] = mapped_column(default=list, server_default="[]")  # {chapter_id, chapter, quote}
    absence: Mapped[bool] = mapped_column(default=False, server_default="false")  # it rests on something not being found
    status: Mapped[str] = mapped_column(String(10), default="open", server_default="open")
    note: Mapped[str] = mapped_column(Text, default="", server_default="")
    decided_at: Mapped[datetime | None]


class ThesisAlignment(UUIDPk, Timestamps, Base):
    """Where each objective and question is taken up. Written anew by each alignment check."""

    __tablename__ = "thesis_alignments"
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    position: Mapped[int]
    kind: Mapped[str] = mapped_column(String(12))  # objective | question | hypothesis
    text: Mapped[str] = mapped_column(Text)
    places: Mapped[dict] = mapped_column(default=dict, server_default="{}")  # method, result, conclusion -> {chapter_id, chapter, quote} | null
    comment: Mapped[str] = mapped_column(Text, default="", server_default="")
