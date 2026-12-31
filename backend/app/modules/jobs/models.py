import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Index, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class Job(UUIDPk, Timestamps, Base):
    """Long work that runs behind the page: reading a collection, building a graph, a run of the agent team."""

    __tablename__ = "research_jobs"
    __table_args__ = (
        CheckConstraint("status in ('queued','running','done','failed','cancelled')", name="status"),
        Index(None, "owner_id", "created_at"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(40))
    subject_id: Mapped[uuid.UUID | None] = mapped_column(index=True)  # the row that this work is for
    status: Mapped[str] = mapped_column(String(16), default="queued", server_default="queued")
    step: Mapped[str] = mapped_column(String(300), default="", server_default="")
    done: Mapped[int] = mapped_column(default=0, server_default="0")
    total: Mapped[int] = mapped_column(default=0, server_default="0")
    params: Mapped[dict] = mapped_column(default=dict, server_default="{}")
    result: Mapped[dict | None]
    error: Mapped[dict | None]
    cancel_requested: Mapped[bool] = mapped_column(default=False, server_default="false")
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(14, 8), default=Decimal(0), server_default="0")
    max_cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
