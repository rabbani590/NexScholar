from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class GapAnalysis(UUIDPk, Timestamps, Base):
    __tablename__ = "gap_analyses"

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    collection_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("paper_collections.id", ondelete="CASCADE"), index=True)
    question: Mapped[str] = mapped_column(Text)
    expected: Mapped[dict] = mapped_column(default=dict, server_default="{}")  # values that matter, by dimension
    targeted: Mapped[list] = mapped_column(default=list, server_default="[]")  # searches aimed at one gap
    coverage: Mapped[dict] = mapped_column(default=dict, server_default="{}")
    contradictions: Mapped[dict] = mapped_column(default=dict, server_default="{}")
    notes: Mapped[list] = mapped_column(default=list, server_default="[]")
    analysed_at: Mapped[datetime | None]


class ResearchGap(UUIDPk, Timestamps, Base):
    """A gap with its evidence. Computed ones follow rules over coded papers; hypotheses were written by Claude."""

    __tablename__ = "research_gaps"
    __table_args__ = (
        UniqueConstraint("analysis_id", "key"),
        CheckConstraint("standing in ('observation','hypothesis')", name="standing"),
        CheckConstraint("verification in ('unverified','verified','rejected')", name="verification"),
        CheckConstraint("confidence in ('unsupported','weak','moderate','strong')", name="confidence"),
    )

    analysis_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("gap_analyses.id", ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(String(300))
    kind: Mapped[str] = mapped_column(String(30))
    standing: Mapped[str] = mapped_column(String(16))
    statement: Mapped[str] = mapped_column(Text)
    opportunity: Mapped[str] = mapped_column(Text, default="")
    questions: Mapped[list] = mapped_column(default=list)
    supporting: Mapped[list] = mapped_column(default=list)
    contradicting: Mapped[list] = mapped_column(default=list)
    search_query: Mapped[str] = mapped_column(Text, default="")
    confidence: Mapped[str] = mapped_column(String(16))
    confidence_detail: Mapped[dict] = mapped_column(default=dict)
    present: Mapped[bool] = mapped_column(default=True, server_default="true")  # false: the newest analysis no longer finds it
    # The researcher's own judgement; an analysis never changes it.
    verification: Mapped[str] = mapped_column(String(16), default="unverified", server_default="unverified")
    review_note: Mapped[str] = mapped_column(Text, default="", server_default="")
    reviewed_by: Mapped[str | None] = mapped_column(String(200))
    reviewed_at: Mapped[datetime | None]
