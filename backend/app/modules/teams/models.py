import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class Discussion(UUIDPk, Timestamps, Base):
    __tablename__ = "project_discussions"
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    # team: owner and team members. all: the supervisors as well.
    audience: Mapped[str] = mapped_column(String(8), default="team", server_default="team")
    closed: Mapped[bool] = mapped_column(default=False, server_default="false")
    author_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    last_post_at: Mapped[datetime]


class DiscussionPost(UUIDPk, Timestamps, Base):
    __tablename__ = "project_discussion_posts"
    discussion_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("project_discussions.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    author_name: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    edited_at: Mapped[datetime | None]


class SharedFile(UUIDPk, Timestamps, Base):
    """An entry of the project's library. Each version is a stored document."""

    __tablename__ = "project_files"
    __table_args__ = (UniqueConstraint("project_id", "name"),)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(String(1000), default="", server_default="")


class SharedFileVersion(UUIDPk, Timestamps, Base):
    __tablename__ = "project_file_versions"
    __table_args__ = (UniqueConstraint("file_id", "number"),)
    file_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("project_files.id", ondelete="CASCADE"), index=True)
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    number: Mapped[int]
    note: Mapped[str] = mapped_column(String(500), default="", server_default="")
    author_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    author_name: Mapped[str] = mapped_column(String(200))
