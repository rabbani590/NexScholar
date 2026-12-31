import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints

from app.answers import shown

Email = Annotated[EmailStr, AfterValidator(lambda v: v.lower())]
Password = Annotated[str, Field(min_length=10, max_length=128)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=6, max_length=20)]


class RegisterIn(BaseModel):
    email: Email
    password: Password
    name: Name
    role: Literal["researcher", "supervisor"] = "researcher"
    accept_terms: Literal[True] | None = None


class LoginIn(BaseModel):
    email: Email
    password: Annotated[str, Field(max_length=128)]


class EmailIn(BaseModel):
    email: Email


class TokenIn(BaseModel):
    token: Annotated[str, Field(min_length=20, max_length=200)]


class ResetIn(TokenIn):
    password: Password


class MfaCodeIn(BaseModel):
    code: Code


class MfaDisableIn(MfaCodeIn):
    password: str | None = Field(default=None, max_length=128)


class PasswordChangeIn(BaseModel):
    current_password: str | None = Field(default=None, max_length=128)
    new_password: Password


class EmailChangeIn(BaseModel):
    new_email: Email
    password: str | None = Field(default=None, max_length=128)


class MfaResetIn(BaseModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=500)]


class DeleteMeIn(BaseModel):
    password: str | None = Field(default=None, max_length=128)
    confirm: Literal["DELETE"]


class MeUpdate(BaseModel):
    name: Name | None = None
    affiliation: Annotated[str, Field(max_length=300)] | None = None
    preferences: dict[str, Any] | None = None


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    email: str
    name: str
    role: shown(str, Literal["researcher", "supervisor", "institution_admin", "admin"])
    email_verified: bool
    mfa_enabled: bool
    institution_id: uuid.UUID | None
    affiliation: str | None
    preferences: dict
    created_at: datetime


class MeOut(UserOut):
    is_super_admin: bool
    has_password: bool
    premium: bool
    supervised_projects: int
    pending_supervisor_invitations: int


class EmailResult(BaseModel):
    message: str
    email_delivery: Literal["sent", "failed", "not_configured", "queued"]


class LoginOut(BaseModel):
    status: Literal["ok", "mfa_required"]
    user: UserOut | None = None
    csrf_token: str


class MfaSetupOut(BaseModel):
    secret: str
    otpauth_uri: str


class MfaVerifyOut(BaseModel):
    status: Literal["ok"] = "ok"
    user: UserOut
    recovery_codes: list[str] | None = None


class SessionOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    last_seen_at: datetime
    user_agent: str | None
    ip: str | None
    current: bool


class Providers(BaseModel):
    google: bool
    claude: bool
    email: bool


class Message(BaseModel):
    message: str
