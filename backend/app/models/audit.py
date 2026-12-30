import uuid

from sqlalchemy import Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class AuditLog(UUIDPk, Timestamps, Base):
    """Append-only. actor_id has no FK so that entries outlive a deleted account."""

    __tablename__ = "audit_logs"
    __table_args__ = (Index(None, "action", "created_at"),)

    actor_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    action: Mapped[str] = mapped_column(String(100))
    target: Mapped[str] = mapped_column(String(200))
    meta: Mapped[dict] = mapped_column(default=dict, server_default="{}")
