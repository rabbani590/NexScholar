import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class Plan(UUIDPk, Timestamps, Base):
    __tablename__ = "billing_plans"

    code: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    kind: Mapped[str] = mapped_column(String(16), default="individual")  # individual | institution
    # NULL means custom pricing: sold by contract, not self-service checkout.
    amount_minor: Mapped[int | None] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    interval: Mapped[str] = mapped_column(String(8), default="month")  # month | year
    features: Mapped[list] = mapped_column(default=list)
    ai_budget_usd: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("30"))
    active: Mapped[bool] = mapped_column(default=True)
    provider_refs: Mapped[dict] = mapped_column(default=dict)  # {"razorpay": "plan_..", "stripe": "price_.."}


class Subscription(UUIDPk, Timestamps, Base):
    __tablename__ = "billing_subscriptions"
    __table_args__ = (
        UniqueConstraint("provider", "provider_subscription_id"),
        CheckConstraint("seats >= 1", name="seats"),
        Index("ix_billing_subscriptions_user_status", "user_id", "status"),
        Index("ix_billing_subscriptions_institution_status", "institution_id", "status"),
    )

    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    institution_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("institutions.id", ondelete="SET NULL"))
    plan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("billing_plans.id", ondelete="RESTRICT"))
    provider: Mapped[str] = mapped_column(String(16))  # cashfree | razorpay | stripe | contract
    provider_subscription_id: Mapped[str | None] = mapped_column(String(128))
    provider_session_id: Mapped[str | None] = mapped_column(String(255))
    provider_plan_ref: Mapped[str | None] = mapped_column(String(128))
    # pending | active | past_due | unpaid | paused | cancelled | expired
    status: Mapped[str] = mapped_column(String(16), default="pending")
    seats: Mapped[int] = mapped_column(default=1)
    # Price agreed at checkout, per seat and interval, kept even if the plan changes later.
    # For provider "contract" it is the price of the whole term, for all seats.
    unit_amount_minor: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3))
    interval: Mapped[str] = mapped_column(String(8))
    current_period_start: Mapped[datetime | None]
    current_period_end: Mapped[datetime | None]
    past_due_since: Mapped[datetime | None]
    cancel_at_period_end: Mapped[bool] = mapped_column(default=False)
    cancelled_at: Mapped[datetime | None]
    checkout_payload: Mapped[dict | None]
    # A requested plan or seat change that is not in force yet; see changes.py for its fields.
    pending_change: Mapped[dict | None]
    checkout_expires_at: Mapped[datetime | None]
    contract_reference: Mapped[str | None] = mapped_column(String(120))


class Payment(UUIDPk, Timestamps, Base):
    __tablename__ = "billing_payments"
    __table_args__ = (UniqueConstraint("provider", "provider_payment_id"),)

    subscription_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("billing_subscriptions.id", ondelete="SET NULL"), index=True
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    institution_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("institutions.id", ondelete="SET NULL"))
    provider: Mapped[str] = mapped_column(String(16))
    provider_payment_id: Mapped[str] = mapped_column(String(128))  # Cashfree or Razorpay payment id, Stripe invoice id
    refund_ref: Mapped[str | None] = mapped_column(String(128))  # what the provider needs for a refund
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3))
    status: Mapped[str] = mapped_column(String(16))  # paid | failed
    paid_at: Mapped[datetime | None]


class Refund(UUIDPk, Timestamps, Base):
    __tablename__ = "billing_refunds"
    __table_args__ = (
        UniqueConstraint("provider", "provider_refund_id"),
        CheckConstraint("amount_minor > 0", name="amount"),
    )

    payment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("billing_payments.id", ondelete="RESTRICT"), index=True)
    provider: Mapped[str] = mapped_column(String(16))
    provider_refund_id: Mapped[str | None] = mapped_column(String(128))
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3))
    # requested | processing | succeeded | failed | unknown (provider did not answer; do not retry blindly)
    status: Mapped[str] = mapped_column(String(16), default="requested")
    reason: Mapped[str] = mapped_column(Text, default="")
    requested_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    error: Mapped[str | None] = mapped_column(Text)


class WebhookEvent(UUIDPk, Timestamps, Base):
    """One row per provider event. The unique key makes redelivery harmless. No payload is stored."""

    __tablename__ = "billing_webhook_events"
    __table_args__ = (UniqueConstraint("provider", "event_id"),)

    provider: Mapped[str] = mapped_column(String(16))
    event_id: Mapped[str] = mapped_column(String(128))
    type: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(16))  # processed | ignored | unmatched | mismatch
    subscription_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("billing_subscriptions.id", ondelete="SET NULL")
    )


class BudgetOverride(Timestamps, Base):
    __tablename__ = "billing_budget_overrides"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    ai_budget_usd: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    reason: Mapped[str] = mapped_column(Text, default="")
