from __future__ import annotations

import uuid

from sqlalchemy import ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class Report(UUIDPk, Timestamps, Base):
    __tablename__ = "reports"
    __table_args__ = (Index(None, "owner_id", "created_at"),)

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("projects.id", ondelete="SET NULL"), index=True
    )
    title: Mapped[str] = mapped_column(String(300))
    kind: Mapped[str] = mapped_column(
        String(20)
    )  # evidence: claims checked for a source; document: text as given
    origin: Mapped[str] = mapped_column(String(20))  # computation, researcher or ai
    markdown: Mapped[str] = mapped_column(Text)
    sources: Mapped[dict]  # ids of the runs, documents and papers it was built from
    warnings: Mapped[list] = mapped_column(default=list, server_default="[]")
    files: Mapped[dict]  # {docx: storage key, pdf: storage key}
    pdf_problem: Mapped[str | None] = mapped_column(Text)
