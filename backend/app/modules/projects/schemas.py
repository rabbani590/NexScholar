import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.answers import shown
from app.modules.auth.schemas import Email

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
LongText = Annotated[str, Field(max_length=100_000)]
Items = Annotated[list[Annotated[str, Field(min_length=1, max_length=2000)]], Field(max_length=100)]
Status = Literal["planning", "active", "writing", "completed", "archived"]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class Listed[T](BaseModel):
    items: list[T]
    total: int


class ProjectUpdate(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)] | None = None
    domain: Annotated[str, Field(max_length=200)] | None = None
    abstract: LongText | None = None
    objectives: Items | None = None
    questions: Items | None = None
    hypotheses: Items | None = None
    methodology: LongText | None = None
    status: Status | None = None
    share_progress: bool | None = Field(None, description="Let the administrators of your institution see progress figures.")  # noqa: E501


class ProjectCreate(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    domain: Annotated[str, Field(max_length=200)] = ""
    abstract: LongText = ""
    objectives: Items = []
    questions: Items = []
    hypotheses: Items = []
    methodology: LongText = ""
    status: Status = "planning"


class ProjectOut(Out):
    owner_id: uuid.UUID
    title: str
    domain: str
    abstract: str
    objectives: list[str]
    questions: list[str]
    hypotheses: list[str]
    methodology: str
    status: str
    share_progress: bool


class ProjectDetail(ProjectOut):
    access: Literal["owner", "supervisor", "co_supervisor", "editor", "viewer"]
    counts: dict[str, int]


class NoteUpdate(BaseModel):
    title: Title | None = None
    content: LongText | None = None
    shared_with_supervisors: bool | None = None
    shared_with_team: bool | None = None


class NoteCreate(NoteUpdate):
    title: Title
    content: LongText = ""
    shared_with_supervisors: bool = False
    shared_with_team: bool = False


class NoteOut(Out):
    title: str
    content: str
    shared_with_supervisors: bool
    shared_with_team: bool
    author_id: uuid.UUID | None


class MilestoneUpdate(BaseModel):
    title: Title | None = None
    description: LongText | None = None
    due_date: date | None = None
    status: Literal["todo", "in_progress", "done"] | None = None
    stage_id: uuid.UUID | None = None


class MilestoneCreate(MilestoneUpdate):
    title: Title
    description: LongText = ""
    status: Literal["todo", "in_progress", "done"] = "todo"


class MilestoneOut(Out):
    title: str
    description: str
    due_date: date | None
    status: str
    stage_id: uuid.UUID | None
    completed_at: datetime | None


class FindingUpdate(BaseModel):
    title: Title | None = None
    content: LongText | None = None
    evidence: Annotated[list[Annotated[str, Field(max_length=2000)]], Field(max_length=200)] | None = None


class FindingCreate(FindingUpdate):
    title: Title
    content: LongText = ""
    evidence: Annotated[list[Annotated[str, Field(max_length=2000)]], Field(max_length=200)] = []


class FindingOut(Out):
    title: str
    content: str
    kind: str
    origin: str
    source_type: str | None
    source_id: uuid.UUID | None
    evidence: shown(list, list[str])


class Person(BaseModel):
    family: Annotated[str, Field(min_length=1, max_length=200)]
    given: Annotated[str, Field(max_length=200)] = ""


Short = Annotated[str, Field(max_length=50)]
Mid = Annotated[str, Field(max_length=300)]
RefType = Literal["article", "book", "chapter", "conference", "thesis", "webpage"]


class ReferenceUpdate(BaseModel):
    ref_type: RefType | None = None
    title: Annotated[str, Field(min_length=1, max_length=2000)] | None = None
    authors: Annotated[list[Person], Field(max_length=500)] | None = None
    editors: Annotated[list[Person], Field(max_length=100)] | None = None
    year: Annotated[int, Field(ge=0, le=3000)] | None = None
    venue: Annotated[str, Field(max_length=500)] | None = None
    volume: Short | None = None
    issue: Short | None = None
    pages: Short | None = None
    publisher: Mid | None = None
    place: Annotated[str, Field(max_length=200)] | None = None
    institution: Mid | None = None
    edition: Short | None = None
    isbn: Annotated[str, Field(max_length=30)] | None = None
    doi: Mid | None = None
    url: Annotated[str, Field(max_length=2000)] | None = None
    abstract: LongText | None = None
    notes: LongText | None = None
    source: Annotated[str, Field(max_length=60)] | None = None
    retrieved_at: datetime | None = None

    @field_validator("url")
    @classmethod
    def _web_only(cls, v: str | None) -> str | None:
        if v and not v.lower().startswith(("http://", "https://")):
            raise ValueError("Give a link that starts with http:// or https://")
        return v or None


class ReferenceCreate(ReferenceUpdate):
    title: Annotated[str, Field(min_length=1, max_length=2000)]


class ReferenceOut(Out):
    ref_type: str
    title: str
    authors: shown(list, list[Person])
    editors: shown(list, list[Person])
    year: int | None
    venue: str
    volume: str
    issue: str
    pages: str
    publisher: str
    place: str
    institution: str
    edition: str
    isbn: str
    doi: str | None
    url: str | None
    abstract: str
    notes: str
    source: str
    retrieved_at: datetime | None
    verification_status: str
    verified_at: datetime | None


class SupervisorInvite(BaseModel):
    email: Email
    role: Literal["supervisor", "co_supervisor"] = "supervisor"


class GrantOut(Out):
    project_id: uuid.UUID
    invited_email: str
    role: str
    status: str
    supervisor_name: str | None = None
    accepted_at: datetime | None
    revoked_at: datetime | None


class InviteResult(GrantOut):
    email_delivery: str
