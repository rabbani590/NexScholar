from __future__ import annotations

import uuid

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class Document(UUIDPk, Timestamps, Base):
    """An uploaded file. Private to its owner, and to supervisors authorised on its project."""

    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint("status in ('processing','ready','failed')", name="status"),
        Index(None, "owner_id", "created_at"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("projects.id", ondelete="SET NULL"), index=True
    )
    filename: Mapped[str] = mapped_column(String(255))
    ext: Mapped[str] = mapped_column(String(10))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    storage_key: Mapped[str] = mapped_column(String(120), unique=True)
    status: Mapped[str] = mapped_column(String(20), default="processing", server_default="processing")
    error: Mapped[dict | None]
    title: Mapped[str | None] = mapped_column(Text)
    page_count: Mapped[int | None]
    char_count: Mapped[int | None]
    table_count: Mapped[int | None]
    used_ocr: Mapped[bool] = mapped_column(default=False, server_default="false")
    file_metadata: Mapped[dict] = mapped_column(default=dict, server_default="{}")
    warnings: Mapped[list] = mapped_column(default=list, server_default="[]")
    injection_flags: Mapped[list] = mapped_column(default=list, server_default="[]")


class DocumentContent(Base):
    """Extracted text and tables, kept apart so that lists of documents stay light."""

    __tablename__ = "document_contents"

    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    text: Mapped[str] = mapped_column(Text)
    pages: Mapped[list] = mapped_column(default=list)
    tables: Mapped[list] = mapped_column(default=list)


class DocumentAnalysis(UUIDPk, Timestamps, Base):
    __tablename__ = "document_analyses"

    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # paper | dataset | summary
    origin: Mapped[str] = mapped_column(String(20), default="computation")  # computation | ai
    result: Mapped[dict]
