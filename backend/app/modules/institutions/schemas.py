import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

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


class ReportOut(BaseModel):
    seats: dict[str, int]
    members: dict[str, Any]
    departments: list[dict[str, Any]]
    ai_usage_this_month: dict[str, Any] | None
    generated_at: datetime
