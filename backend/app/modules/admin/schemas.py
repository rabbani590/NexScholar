import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    StringConstraints,
    model_validator,
)

from app.modules.billing.schemas import PaymentOut, PlanOut
from app.modules.institutions.schemas import InstitutionOut

AccountRole = Literal["researcher", "supervisor", "institution_admin", "admin"]
Currency = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
ModelId = Annotated[str, StringConstraints(pattern=r"^claude-[a-z0-9.\-]{1,80}$")]
SkillId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9\-]{0,79}$")]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1000)]
Usd = Annotated[Decimal, Field(ge=0, le=100000, decimal_places=2)]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class MetricsOut(BaseModel):
    generated_at: datetime
    period_start: datetime
    users: dict[str, Any]
    subscriptions: dict[str, Any]
    mrr: list[dict[str, Any]]
    payments: dict[str, Any]
    ai: dict[str, Any]
    storage: dict[str, Any]
    institutions: dict[str, Any]


class UserRow(Out):
    id: uuid.UUID
    email: str
    name: str
    role: str
    email_verified: bool
    mfa_enabled: bool
    is_super_admin: bool = False
    is_active: bool
    institution_id: uuid.UUID | None
    created_at: datetime
    last_login_at: datetime | None


class UserList(BaseModel):
    items: list[UserRow]
    total: int


class UserDetail(UserRow):
    premium: bool
    ai_budget_usd: float
    ai_usage_this_month: dict[str, Any] | None
    subscriptions: list["SubscriptionRow"]


class UserPatch(BaseModel):
    role: AccountRole | None = None
    is_active: bool | None = None
    is_super_admin: bool | None = Field(default=None, description="Super admins only")


class SubscriptionRow(Out):
    id: uuid.UUID
    user_id: uuid.UUID | None
    user_email: str | None = None
    institution_id: uuid.UUID | None
    institution_name: str | None = None
    plan_code: str | None = None
    provider: str
    provider_subscription_id: str | None
    status: str
    seats: int
    unit_amount_minor: int
    currency: str
    interval: str
    current_period_start: datetime | None
    current_period_end: datetime | None
    cancel_at_period_end: bool
    cancelled_at: datetime | None
    contract_reference: str | None
    created_at: datetime


class SubscriptionList(BaseModel):
    items: list[SubscriptionRow]
    total: int


class CancelIn(BaseModel):
    at_period_end: bool = True


class GrantIn(BaseModel):
    user_id: uuid.UUID
    plan_code: str = "premium_researcher"
    ends_at: AwareDatetime
    reason: Reason


class PlanAdminOut(PlanOut):
    active: bool
    provider_refs: dict[str, str]


class PlanAdminList(BaseModel):
    items: list[PlanAdminOut]
    total: int


class PlanIn(BaseModel):
    code: Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]{3,64}$")]
    name: str = Field(min_length=2, max_length=120)
    description: str = ""
    kind: Literal["individual", "institution"] = "individual"
    amount_minor: int | None = Field(default=None, gt=0, description="Empty means sold by contract")
    currency: Currency = "USD"
    interval: Literal["month", "year"] = "month"
    features: list[str] = []
    ai_budget_usd: Usd = Decimal("30")


class PlanPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = None
    amount_minor: int | None = Field(default=None, gt=0)
    currency: Currency | None = None
    features: list[str] | None = None
    ai_budget_usd: Usd | None = None
    active: bool | None = None


class PublishIn(BaseModel):
    provider: Literal["razorpay", "stripe"]


class SecretIn(BaseModel):
    secret: SecretStr = Field(min_length=1, max_length=400)


class IntegrationTest(BaseModel):
    ok: bool
    code: str
    message: str
    at: datetime


class IntegrationOut(BaseModel):
    provider: str
    name: str
    configured: bool
    source: Literal["saved", "environment"] | None
    last4: str | None
    readable: bool = Field(description="False: the saved key must be entered again")
    updated_at: datetime | None
    updated_by_email: str | None
    last_test: IntegrationTest | None


class IntegrationList(BaseModel):
    items: list[IntegrationOut]
    total: int


class LimitsOut(BaseModel):
    default_budget_usd: float
    alert_threshold_pct: int
    plans: list[dict[str, Any]]
    overrides: list[dict[str, Any]]


class LimitsPatch(BaseModel):
    default_budget_usd: Usd | None = None
    alert_threshold_pct: int | None = Field(default=None, ge=1, le=100)


class OverrideIn(BaseModel):
    ai_budget_usd: Usd
    reason: Reason


class ModelsConfig(BaseModel):
    default: ModelId | None = None
    allowed: list[ModelId] = []
    by_skill: dict[SkillId, ModelId] = {}

    @model_validator(mode="after")
    def _known(self):
        if self.allowed:
            for model in [self.default, *self.by_skill.values()]:
                if model and model not in self.allowed:
                    raise ValueError(f"{model} is not in the allowed list")
        return self


class SkillPatch(BaseModel):
    enabled: bool


class SkillRow(BaseModel):
    id: str
    name: str | None = None
    enabled: bool


class SkillAdminList(BaseModel):
    items: list[SkillRow]
    total: int


class InstitutionAdminRow(InstitutionOut):
    seats: int
    seats_used: int


class InstitutionAdminList(BaseModel):
    items: list[InstitutionAdminRow]
    total: int


class InstitutionAdminIn(BaseModel):
    email: EmailStr


class InstitutionStatusIn(BaseModel):
    active: bool


class ContractIn(BaseModel):
    seats: int = Field(ge=1, le=100000)
    amount_minor: int = Field(ge=0, description="Price of the whole term, for all seats")
    currency: Currency = "USD"
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    reference: str = Field(min_length=1, max_length=120)
    plan_code: str = "institutional"


class ContractPatch(BaseModel):
    seats: int = Field(ge=1, le=100000)


class ContractPaymentIn(BaseModel):
    amount_minor: int = Field(gt=0)
    currency: Currency = "USD"
    reference: str = Field(min_length=1, max_length=120, description="Bank or invoice reference")
    paid_at: AwareDatetime


class PaymentRow(PaymentOut):
    user_id: uuid.UUID | None
    institution_id: uuid.UUID | None
    refunded_minor: int = 0


class PaymentAdminList(BaseModel):
    items: list[PaymentRow]
    total: int


class RefundIn(BaseModel):
    payment_id: uuid.UUID
    amount_minor: int | None = Field(default=None, gt=0, description="Empty refunds everything left")
    reason: Reason


class RefundOut(Out):
    id: uuid.UUID
    payment_id: uuid.UUID
    provider: str
    provider_refund_id: str | None
    amount_minor: int
    currency: str
    status: str
    reason: str
    error: str | None
    requested_by: uuid.UUID | None
    created_at: datetime


class RefundList(BaseModel):
    items: list[RefundOut]
    total: int


class AuditRow(Out):
    id: uuid.UUID
    actor_id: uuid.UUID | None
    actor_email: str | None = None
    action: str
    target: str
    meta: dict[str, Any]
    created_at: datetime


class AuditList(BaseModel):
    items: list[AuditRow]
    total: int


UserDetail.model_rebuild()
