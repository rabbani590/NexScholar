import uuid

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class ProjectFeedback(UUIDPk, Timestamps, Base):
    __tablename__ = "project_feedback"
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    author_name: Mapped[str] = mapped_column(String(200), default="")
    area: Mapped[str] = mapped_column(String(20), default="general")  # general | methodology | citations | milestones
    kind: Mapped[str] = mapped_column(String(20), default="feedback")  # feedback | revision_request
    body: Mapped[str] = mapped_column(Text)
    resolved: Mapped[bool] = mapped_column(default=False, server_default="false")
