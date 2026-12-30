from __future__ import annotations

import uuid

from sqlalchemy import ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class StatisticsRun(UUIDPk, Timestamps, Base):
    """One finished analysis. A failed one is reported to the user and not kept."""

    __tablename__ = "statistics_runs"
    __table_args__ = (Index(None, "owner_id", "created_at"),)

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("projects.id", ondelete="SET NULL"), index=True
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), index=True
    )
    dataset_name: Mapped[str | None] = mapped_column(String(255))
    dataset_sha256: Mapped[str] = mapped_column(String(64))
    test: Mapped[str] = mapped_column(String(40))
    family: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(300))
    params: Mapped[dict]
    alpha: Mapped[float]
    result: Mapped[dict]  # as the engine returned it
    output: Mapped[dict]  # tables, interpretation, assumptions, limitations, reproducibility
    figures: Mapped[list] = mapped_column(
        default=list, server_default="[]"
    )  # [{caption, png, pdf}] with storage keys


class QualitativeProject(UUIDPk, Timestamps, Base):
    """The engine's record of a qualitative analysis: transcripts, codebook, codings and themes, with a log."""  # noqa: E501

    __tablename__ = "qualitative_projects"

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(300))
    approach: Mapped[str | None] = mapped_column(Text)
    state: Mapped[dict]
