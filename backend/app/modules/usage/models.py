from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import JSON, ForeignKey, Index, Integer, Numeric, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk

COST = Numeric(14, 8)


class UsageRecord(UUIDPk, Timestamps, Base):
    """One request to Claude. Written before the call (reserved) and settled after it."""

    __tablename__ = "usage_records"
    __table_args__ = (
        Index("ix_usage_user_created", "user_id", "created_at"),
        Index("ix_usage_created", "created_at"),
    )

    # Kept without its owner when an account is deleted, so that the accounts still add up.
    user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    project_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("projects.id", ondelete="SET NULL"))
    skill_id: Mapped[str | None] = mapped_column(String(64), index=True)
    purpose: Mapped[str] = mapped_column(String(32), default="chat")
    model: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(16), default="reserved")  # reserved, ok, failed, refused
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cache_read_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cache_write_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[Decimal] = mapped_column(COST, default=Decimal(0))
    reserved_usd: Mapped[Decimal] = mapped_column(COST, default=Decimal(0))
    request_id: Mapped[str | None] = mapped_column(String(80))
    error_code: Mapped[str | None] = mapped_column(String(64))
    detail: Mapped[dict | None] = mapped_column(JSON)


class UsageAlert(UUIDPk, Timestamps, Base):
    """A share of the monthly budget that was reached. One row for each user, month and threshold."""

    __tablename__ = "usage_alerts"
    __table_args__ = (UniqueConstraint("user_id", "month", "threshold"),)

    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    month: Mapped[str] = mapped_column(String(7))
    threshold: Mapped[int] = mapped_column(Integer)
    spent_usd: Mapped[Decimal] = mapped_column(COST)
    budget_usd: Mapped[Decimal] = mapped_column(COST)
    # pending, sending, sent, failed, superseded (a higher one went out instead), off (not wanted), not_configured
    email_status: Mapped[str] = mapped_column(String(16), default="pending", server_default="pending", index=True)
    email_attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
