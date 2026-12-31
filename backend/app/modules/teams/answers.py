import uuid
from datetime import datetime

from pydantic import Field

from app.answers import Answer, columns
from app.models import ProjectActivity
from app.modules.planner.answers import PersonName, ProjectName


class InvitationRow(Answer):
    id: uuid.UUID
    project_title: str
    from_: str = Field(alias="from")
    role: str
    created_at: datetime


class TeamProject(Answer):
    id: uuid.UUID
    title: str
    domain: str
    status: str
    owner: str
    mine: bool
    members: int
    access: str


class MemberRow(Answer):
    id: uuid.UUID
    created_at: datetime
    invited_email: str | None  # only the owner sees it
    user_id: uuid.UUID | None
    role: str
    status: str
    joined_at: datetime | None
    name: str | None


class Team(Answer):
    project: ProjectName
    access: str
    owner: PersonName
    items: list[MemberRow]
    total: int


class Invited(MemberRow):
    email_delivery: str


class FileVersion(Answer):
    id: uuid.UUID
    number: int
    note: str
    author: str
    document_id: uuid.UUID
    filename: str
    size_bytes: int
    created_at: datetime


class SharedFileOut(Answer):
    id: uuid.UUID
    name: str
    description: str
    versions: list[FileVersion]


class ActivityRow(columns(ProjectActivity, "id actor_id actor_name kind text ref_id words private created_at")):
    pass


class Contribution(Answer):
    id: uuid.UUID
    name: str
    chapter_versions: int
    tasks_done: int
    files: int
    posts: int
    references: int
    events: int
