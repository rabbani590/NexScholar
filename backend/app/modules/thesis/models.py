import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class Chapter(UUIDPk, Timestamps, Base):
    __tablename__ = "thesis_chapters"
    __table_args__ = (
        CheckConstraint("status in ('draft','in_review','revision_requested','approved')", name="status"),
    )
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(300))
    position: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(String(20), default="draft", server_default="draft")
    content: Mapped[str] = mapped_column(Text, default="", server_default="")  # Markdown
    revision: Mapped[int] = mapped_column(default=1, server_default="1")  # rises on every save
    word_count: Mapped[int] = mapped_column(default=0, server_default="0")


class ChapterVersion(UUIDPk, Timestamps, Base):
    __tablename__ = "thesis_chapter_versions"
    __table_args__ = (UniqueConstraint("chapter_id", "number"),)
    chapter_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("thesis_chapters.id", ondelete="CASCADE"), index=True)
    number: Mapped[int]
    content: Mapped[str] = mapped_column(Text)
    word_count: Mapped[int] = mapped_column(default=0)
    author_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    origin: Mapped[str] = mapped_column(String(20), default="researcher")  # researcher | ai_assisted | restore
    autosave: Mapped[bool] = mapped_column(default=False)
    summary: Mapped[str] = mapped_column(String(300), default="")
    suggestion_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("thesis_suggestions.id", ondelete="SET NULL"))


class Suggestion(UUIDPk, Timestamps, Base):
    """AI text kept apart from the chapter until the researcher accepts it."""

    __tablename__ = "thesis_suggestions"
    chapter_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("thesis_chapters.id", ondelete="CASCADE"), index=True)
    action: Mapped[str] = mapped_column(String(40))
    instruction: Mapped[str] = mapped_column(Text, default="")
    selection: Mapped[str] = mapped_column(Text, default="")
    text: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(String(100), default="")
    citation_check: Mapped[dict | None]  # engine check of the text against the project's references
    number_check: Mapped[dict | None]  # figures that the suggestion would change
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending | accepted | rejected
    decided_at: Mapped[datetime | None]


class ChapterComment(UUIDPk, Timestamps, Base):
    __tablename__ = "thesis_comments"
    chapter_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("thesis_chapters.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    author_name: Mapped[str] = mapped_column(String(200), default="")
    kind: Mapped[str] = mapped_column(String(20), default="comment")  # comment | revision_request | approval
    body: Mapped[str] = mapped_column(Text)
    quote: Mapped[str] = mapped_column(Text, default="")
    resolved: Mapped[bool] = mapped_column(default=False, server_default="false")


class ChapterSubmission(UUIDPk, Timestamps, Base):
    """The exact text given to the supervisors, and what became of it."""

    __tablename__ = "chapter_submissions"
    __table_args__ = (
        CheckConstraint("status in ('submitted','changes_requested','approved','withdrawn')", name="status"),
    )
    chapter_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("thesis_chapters.id", ondelete="CASCADE"), index=True)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    content: Mapped[str] = mapped_column(Text, deferred=True)
    revision: Mapped[int]
    word_count: Mapped[int] = mapped_column(default=0)
    note: Mapped[str] = mapped_column(Text, default="", server_default="")
    status: Mapped[str] = mapped_column(String(20), default="submitted", server_default="submitted")
    submitted_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    decided_by_name: Mapped[str] = mapped_column(String(200), default="", server_default="")
    decided_at: Mapped[datetime | None]
    decision_note: Mapped[str] = mapped_column(Text, default="", server_default="")


class ThesisImage(UUIDPk, Timestamps, Base):
    """A picture used in chapters, cleaned and re-encoded at upload. Kept with the project's own rows, so that it
    shares their access rules, backups and deletion."""

    __tablename__ = "thesis_images"
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str] = mapped_column(String(200), default="")
    media_type: Mapped[str] = mapped_column(String(40))
    width: Mapped[int]
    height: Mapped[int]
    size: Mapped[int]
    data: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)


KINDS = {
    "introduction": "Introduction", "literature_review": "Literature Review",
    "methodology": "Research Methodology", "results": "Results", "discussion": "Discussion",
    "conclusion": "Conclusion", "references": "References", "appendices": "Appendices",
}


def default_chapters(project_id: uuid.UUID) -> list[Chapter]:
    return [Chapter(project_id=project_id, kind=kind, title=title, position=n)
            for n, (kind, title) in enumerate(KINDS.items(), 1)]
