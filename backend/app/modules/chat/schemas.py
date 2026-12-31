# ruff: noqa: E501
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.answers import Answer, shown
from app.modules.agents.answers import CitedWork
from app.modules.jobs.answers import Problem

SkillIds = Annotated[list[Annotated[str, StringConstraints(max_length=64)]], Field(max_length=4)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ConversationCreate(_In):
    title: Title | None = None
    project_id: uuid.UUID | None = None
    skill_ids: SkillIds = []
    discipline: str | None = Field(None, max_length=64)
    external_lookups: bool = True


class ConversationUpdate(_In):
    title: Title | None = None
    project_id: uuid.UUID | None = None
    skill_ids: SkillIds | None = None
    discipline: str | None = Field(None, max_length=64)
    external_lookups: bool | None = None


class MessageCreate(_In):
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100_000)]
    skill_ids: SkillIds | None = Field(
        None,
        description="For this message only. Leave out to use the conversation's choice, or automatic routing.",
    )
    discipline: str | None = Field(None, max_length=64)
    document_ids: Annotated[list[uuid.UUID], Field(max_length=10)] = []
    document_consent: bool = Field(
        False,
        description="The researcher agrees that attached files are sent to Anthropic's Claude API. Needed once for each conversation.",
    )
    external_lookups: bool | None = None
    model: str | None = Field(None, max_length=64)


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ConversationOut(_Out):
    id: uuid.UUID
    title: str
    project_id: uuid.UUID | None
    skill_ids: list[str]
    discipline: str | None
    external_lookups: bool
    documents_consent_at: datetime | None
    last_message_at: datetime
    created_at: datetime
    updated_at: datetime


class ConversationList(BaseModel):
    items: list[ConversationOut]
    total: int


class FileOut(_Out):
    id: uuid.UUID
    path: str
    size: int


class Attachment(Answer):
    document_id: uuid.UUID
    name: str


class Named(Answer):
    id: str
    name: str


class Route(Answer):
    """How the skills were chosen."""

    skills: list[Named]
    reason: str
    mode: str | None = None
    tier: str | None = None
    literature: bool | None = None
    disciplines: list[Named] = []


class Tool(Answer):
    id: str
    title: str
    status: str
    summary: str
    name: str | None = None


class Usage(Answer):
    cost_usd: float
    input_tokens: int
    cached_tokens: int
    output_tokens: int


class MessageOut(_Out):
    id: uuid.UUID
    conversation_id: uuid.UUID
    role: shown(str, Literal["user", "assistant"])
    content: str
    status: shown(str, Literal["complete", "running", "stopping", "stopped", "failed"])
    attachments: shown(list[dict[str, Any]], list[Attachment])
    route: shown(dict[str, Any] | None, Route | None)
    tools: shown(list[dict[str, Any]], list[Tool])
    citations: shown(list[dict[str, Any]], list[CitedWork])
    warnings: list[str]
    usage: shown(dict[str, Any] | None, Usage | None)
    model: str | None
    demo: bool = False  # a stand-in reply, not AI output
    error: shown(dict[str, Any] | None, Problem | None)
    finding_id: uuid.UUID | None
    files: list[FileOut] = []
    created_at: datetime


class MessageList(BaseModel):
    items: list[MessageOut]
    total: int


class Saved(BaseModel):
    finding_id: uuid.UUID
    project_id: uuid.UUID
