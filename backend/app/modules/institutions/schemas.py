import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.answers import Answer, shown

Role = Literal["student", "faculty", "supervisor", "department_admin", "admin"]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class InstitutionIn(BaseModel):
    name: str = Field(min_length=2, max_length=300)
    country: str = Field(default="", max_length=80)
    billing_email: EmailStr
    admin_email: EmailStr = Field(description="Invited as the institution's first administrator")


class InstitutionPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=300)
    country: str | None = Field(default=None, max_length=80)
    billing_email: EmailStr | None = None


class InstitutionOut(Out):
    id: uuid.UUID
    name: str
    country: str
    billing_email: str
    active: bool
    created_at: datetime


class InstitutionRow(InstitutionOut):
    my_role: str | None = None


class InstitutionList(BaseModel):
    items: list[InstitutionRow]
    total: int


class DepartmentIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class DepartmentOut(Out):
    id: uuid.UUID
    name: str


class DepartmentList(BaseModel):
    items: list[DepartmentOut]
    total: int


class InviteIn(BaseModel):
    email: EmailStr
    role: Role = "student"
    department_id: uuid.UUID | None = None
    has_seat: bool = True


class MemberPatch(BaseModel):
    role: Role | None = None
    department_id: uuid.UUID | None = None
    has_seat: bool | None = None


class MemberOut(Out):
    id: uuid.UUID
    email: str
    name: str | None = None
    role: str
    status: str
    has_seat: bool
    department_id: uuid.UUID | None
    joined_at: datetime | None
    created_at: datetime


class InvitedOut(MemberOut):
    email_queued: bool = Field(description="False: email is not set up, tell the person yourself")


class MemberList(BaseModel):
    items: list[MemberOut]
    total: int


class InvitationOut(BaseModel):
    id: uuid.UUID
    institution_id: uuid.UUID
    institution_name: str
    role: str
    has_seat: bool
    created_at: datetime


class InvitationList(BaseModel):
    items: list[InvitationOut]
    total: int


class ContractOut(Out):
    id: uuid.UUID
    provider: str
    status: str
    seats: int
    unit_amount_minor: int
    currency: str
    interval: str
    current_period_start: datetime | None
    current_period_end: datetime | None
    cancel_at_period_end: bool
    contract_reference: str | None


class SeatsOut(BaseModel):
    total: int
    used: int
    free: int
    subscriptions: list[ContractOut]


class MemberCounts(Answer):
    active: int
    invited: int
    by_role: dict[str, int]


class DepartmentCount(Answer):
    id: uuid.UUID
    name: str
    members: int


class MonthlyUse(Answer):
    requests: int
    failed: int
    input_tokens: int
    output_tokens: int
    cached_tokens: int
    cost_usd: float


class ReportOut(BaseModel):
    seats: dict[str, int]
    members: shown(dict[str, Any], MemberCounts)
    departments: shown(list[dict[str, Any]], list[DepartmentCount])
    ai_usage_this_month: shown(dict[str, Any] | None, MonthlyUse | None)
    generated_at: datetime
