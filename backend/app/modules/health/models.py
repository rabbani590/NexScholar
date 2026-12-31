import uuid
from datetime import date

from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class HealthSnapshot(UUIDPk, Timestamps, Base):
    """The eight scores of a project on one day, kept when a person asks for it, so that a change can be seen."""

    __tablename__ = "health_snapshots"
    __table_args__ = (UniqueConstraint("project_id", "taken_on"),)

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    taken_on: Mapped[date]
    scores: Mapped[dict]  # area -> 0..100, or null where there was nothing to judge
