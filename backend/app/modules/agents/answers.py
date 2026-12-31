from app.answers import Answer, columns
from app.modules.jobs.answers import JobOut, Problem

from .models import TeamRun, TeamTask


class SkillName(Answer):
    id: str
    name: str


class AgentOut(Answer):
    id: str
    name: str
    purpose: str
    available: bool
    skills: list[SkillName]


class RunHead(columns(TeamRun, "id project_id collection_id objective created_at finished_at")):
    agents: list[str]


class RunRow(RunHead):
    tasks: dict[str, int]
    cost_usd: float


class RunStart(RunHead):
    job: JobOut


class Conflict(Answer):
    conflict: str
    to_settle: str
    first_task: int
    first_quote: str
    second_task: int
    second_quote: str


class HandoffClaim(Answer):
    basis: str
    quote: str
    source: str | None


class Handoff(Answer):
    summary: str
    claims: list[HandoffClaim]
    decisions: list[str]
    open: list[str]
    dropped: int


class CitedWork(Answer):
    doi: str
    status: str
    url: str
    title: str | None = None


class ToolUse(Answer):
    title: str
    status: str
    summary: str


class TaskOut(columns(TeamTask, "id number agent task status output model tokens started_at finished_at")):
    needs: list[int]
    handoff: Handoff | None
    citations: list[CitedWork]
    warnings: list[str]
    tools: list[ToolUse]
    error: Problem | None
    agent_name: str
    cost_usd: float


class RunDetail(RunHead):
    understanding: str
    conflicts: list[Conflict]
    gaps: list[str]
    report: str
    report_warnings: list[str]
    model: str
    job: JobOut | None
    cost_usd: float
    tasks: list[TaskOut]


