import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ProviderName = Literal["cashfree", "razorpay", "stripe"]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PlanOut(Out):
    id: uuid.UUID
    code: str
    name: str
    description: str
    kind: str
    amount_minor: int | None
    currency: str
    interval: str
    features: list[str]
    ai_budget_usd: float


class ProviderOut(BaseModel):
    name: str
    configured: bool


class PlansOut(BaseModel):
    items: list[PlanOut]
    total: int
    providers: list[ProviderOut]


class CheckoutIn(BaseModel):
    plan_code: str = "premium_researcher"
    provider: ProviderName | None = None
    institution_id: uuid.UUID | None = None
    seats: int = Field(default=1, ge=1, le=10000)
    phone: str | None = Field(
        default=None, pattern=r"^\+?[0-9]{8,15}$", description="Cashfree only. Passed on, not stored"
    )


class CheckoutOut(BaseModel):
    subscription_id: uuid.UUID
    provider: str
    # Cashfree: {"cashfree_session_id": ..., "mode": ...}. Stripe: {"redirect_url": ...}.
    # Razorpay: options for Razorpay Checkout.
    checkout: dict[str, Any]


class VerifyIn(BaseModel):
    subscription_id: uuid.UUID = Field(description="The id returned by /billing/checkout")
    razorpay_payment_id: str | None = Field(default=None, max_length=128, pattern=r"^pay_[A-Za-z0-9]+$")
    razorpay_signature: str | None = Field(default=None, max_length=256)
    session_id: str | None = Field(default=None, max_length=255, description="Stripe Checkout session id")


class PendingChange(Out):
    plan_code: str
    seats: int
    unit_amount_minor: int
    effective_at: datetime | None  # empty: waiting for payment
    payment_url: str | None = None


class SubscriptionOut(Out):
    id: uuid.UUID
    plan_id: uuid.UUID
    provider: str
    status: str
    seats: int
    unit_amount_minor: int
    currency: str
    interval: str
    current_period_start: datetime | None
    current_period_end: datetime | None
    cancel_at_period_end: bool
    cancelled_at: datetime | None
    institution_id: uuid.UUID | None
    pending_change: PendingChange | None = None


class SubscriptionState(BaseModel):
    premium: bool
    source: Literal["personal", "institution"] | None
    subscription: SubscriptionOut | None
    plan: PlanOut | None
    ai_budget_usd: float


class PaymentOut(Out):
    id: uuid.UUID
    subscription_id: uuid.UUID | None
    provider: str
    amount_minor: int
    currency: str
    status: str
    paid_at: datetime | None
    created_at: datetime


class PaymentList(BaseModel):
    items: list[PaymentOut]
    total: int


class CancelIn(BaseModel):
    subscription_id: uuid.UUID | None = None


class ChangeIn(BaseModel):
    subscription_id: uuid.UUID | None = None
    plan_code: str = Field(min_length=1, max_length=64)
    seats: int | None = Field(default=None, ge=1, le=10000, description="Institutions only. Empty keeps it")


class ChangePreview(BaseModel):
    plan: PlanOut
    seats: int
    starts: Literal["now", "period_end"]
    effective_at: datetime | None
    currency: str
    interval: str
    current_total_minor: int
    new_total_minor: int
    note: str


class ChangeOut(BaseModel):
    subscription: SubscriptionOut
    payment_url: str | None


class CardConfirmIn(BaseModel):
    subscription_id: uuid.UUID
    session_id: str | None = Field(default=None, max_length=255, description="Stripe only")
