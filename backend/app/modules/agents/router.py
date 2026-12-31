"""The AI Research Team."""

import re
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.answers import Listed, says
from app.crud import paged
from app.deps import CurrentUser, PageDep, SessionDep, get_project_for
from app.errors import AppError, NotFound
from app.models import User
from app.modules.ai import gateway
from app.modules.corpus import service as corpus
from app.modules.documents.router import attachment
from app.modules.documents.sandbox import run_engine
from app.modules.documents.service import get_document
from app.modules.documents.validation import MEDIA
from app.modules.features.service import consume, feature
from app.modules.jobs import service as jobs
from app.modules.jobs.answers import JobOut
from app.modules.skills import catalog
from app.ratelimit import rate_limit

from . import answers
from .models import TeamRun, TeamTask
from .team import AGENTS

router = APIRouter(prefix="/team-runs", tags=["AI research team"])
Allowed = Annotated[User, Depends(feature("agent_team"))]
heavy = Depends(rate_limit("team-runs", 10, 60))
CONSENT = "This sends the objective and the material you chose to Anthropic's Claude API. Repeat the request with ai_consent set to true if you agree."


class RunIn(BaseModel):
    objective: str = Field(min_length=15, max_length=4000)
    project_id: uuid.UUID | None = None
    agents: list[str] = Field(default=[], max_length=10, description="Empty: the coordinator picks them.")
    document_ids: list[uuid.UUID] = Field(default=[], max_length=10)
    collection_id: uuid.UUID | None = None
    include_thesis: bool = False
    online: bool = Field(True, description="Agents may search academic indexes and check DOIs.")
    ai_consent: bool = False
    max_cost_usd: float = Field(5, ge=0.5, le=100)


class ContinueIn(BaseModel):
    ai_consent: bool = False
    max_cost_usd: float = Field(5, ge=0.5, le=100)


async def get_run(session, user, run_id: uuid.UUID, write: bool = False) -> TeamRun:
    r = await session.get(TeamRun, run_id)
    if r is None or (r.project_id is None and r.owner_id != user.id):
        raise NotFound("Team run")
    if r.project_id:
        try:
            await get_project_for(user, r.project_id, session, write=write)
        except NotFound:
            raise NotFound("Team run") from None
    return r


def _head(r: TeamRun) -> dict:
    return {k: getattr(r, k) for k in ("id", "project_id", "collection_id", "objective", "agents", "created_at", "finished_at")}


async def _begin(session, tasks, user, r: TeamRun, cost: float) -> dict:
    await consume(session, user, "agent_team")
    return jobs.as_dict(await jobs.start(session, tasks, user, "agents.run", project_id=r.project_id, subject_id=r.id,
                                         params={"run_id": str(r.id)}, max_cost_usd=cost))


@router.get("/agents", responses=says(Listed[answers.AgentOut]))
async def list_agents(user: CurrentUser, session: SessionDep):
    off, skills = await catalog.disabled_skills(session), catalog.all_skills()
    items = [{"id": a.id, "name": a.name, "purpose": a.purpose, "available": not set(a.skills) <= off,
              "skills": [{"id": s, "name": skills[s].name} for s in a.skills if s not in off]} for a in AGENTS.values()]
    return {"items": items, "total": len(items)}


@router.get("", responses=says(Listed[answers.RunRow]))
async def list_runs(user: CurrentUser, session: SessionDep, page: PageDep, project_id: uuid.UUID | None = None):
    q = select(TeamRun).where(TeamRun.owner_id == user.id)
    if project_id:
        await get_project_for(user, project_id, session)
        q = select(TeamRun).where(TeamRun.project_id == project_id)
    found = await paged(session, q.order_by(TeamRun.created_at.desc(), TeamRun.id), page)
    counts: dict = {}
    for run_id, status, n, cost in await session.execute(
            select(TeamTask.run_id, TeamTask.status, func.count(), func.sum(TeamTask.cost_usd))
            .where(TeamTask.run_id.in_([r.id for r in found["items"]])).group_by(TeamTask.run_id, TeamTask.status)):
        c = counts.setdefault(run_id, {"tasks": {}, "cost_usd": 0.0})
        c["tasks"][status] = n
        c["cost_usd"] += float(cost)
    return {"items": [{**_head(r), **counts.get(r.id, {"tasks": {}, "cost_usd": 0.0})} for r in found["items"]], "total": found["total"]}


@router.post("", status_code=202, dependencies=[heavy], responses=says(answers.RunStart, 202))
async def create_run(body: RunIn, user: Allowed, session: SessionDep, tasks: BackgroundTasks):
    if bad := [a for a in body.agents if a not in AGENTS]:
        raise AppError(422, "unknown_agent", f"There is no agent '{bad[0]}'.")
    off = await catalog.disabled_skills(session)
    if bad := [a for a in body.agents if set(AGENTS[a].skills) <= off]:
        raise AppError(409, "skill_unavailable", f"The {AGENTS[bad[0]].name} agent is switched off at the moment.")
    if not body.ai_consent:
        raise AppError(409, "consent_required", CONSENT)
    await gateway.get_client(session)
    if body.project_id:
        await get_project_for(user, body.project_id, session, write=True)
    elif body.include_thesis:
        raise AppError(422, "no_project", "Choose the project whose thesis the team should read.")
    if body.collection_id:
        await corpus.get_collection(session, user, body.collection_id)
    for i in body.document_ids:
        await get_document(session, user, i)
    r = TeamRun(owner_id=user.id, project_id=body.project_id, collection_id=body.collection_id, objective=body.objective.strip(),
                agents=list(dict.fromkeys(body.agents)),
                options={"document_ids": [str(i) for i in dict.fromkeys(body.document_ids)], "include_thesis": body.include_thesis,
                         "online": body.online, "disabled": sorted(off)})
    session.add(r)
    await session.flush()
    job = await _begin(session, tasks, user, r, body.max_cost_usd)
    return {**_head(r), "job": job}


@router.post("/{run_id}/continue", status_code=202, dependencies=[heavy], responses=says(JobOut, 202))
async def continue_run(run_id: uuid.UUID, body: ContinueIn, user: Allowed, session: SessionDep, tasks: BackgroundTasks):
    """Try the tasks again that did not finish, and write the report anew. Finished tasks are not paid for twice."""
    r = await get_run(session, user, run_id, write=True)
    if not body.ai_consent:
        raise AppError(409, "consent_required", CONSENT)
    left = await session.scalar(select(func.count()).select_from(TeamTask).where(TeamTask.run_id == r.id, TeamTask.status != "done"))
    if r.report and not left:
        raise AppError(409, "nothing_to_do", "Every task of this run is finished.")
    return await _begin(session, tasks, user, r, body.max_cost_usd)


async def _tasks(session, r: TeamRun) -> list[TeamTask]:
    return list(await session.scalars(select(TeamTask).where(TeamTask.run_id == r.id).order_by(TeamTask.number)))


@router.get("/{run_id}", responses=says(answers.RunDetail))
async def read_run(run_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    r = await get_run(session, user, run_id)
    fields = ("id", "number", "agent", "task", "needs", "status", "output", "handoff", "citations", "warnings", "tools", "error",
              "model", "tokens", "started_at", "finished_at")
    items = await _tasks(session, r)
    return {**_head(r), **{k: getattr(r, k) for k in ("understanding", "conflicts", "gaps", "report", "report_warnings", "model")},
            "job": await jobs.latest(session, r.id, "agents.run"), "cost_usd": float(sum(t.cost_usd for t in items)),
            "tasks": [{**{k: getattr(t, k) for k in fields}, "agent_name": AGENTS[t.agent].name, "cost_usd": float(t.cost_usd)} for t in items]}


@router.delete("/{run_id}", status_code=204)
async def delete_run(run_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    await session.delete(await get_run(session, user, run_id, write=True))
    await session.commit()


@router.get("/{run_id}/export", dependencies=[heavy], response_class=Response)
async def export_run(run_id: uuid.UUID, user: CurrentUser, session: SessionDep, format: Literal["docx", "pdf", "md"] = "docx"):
    r = await get_run(session, user, run_id)
    if not r.report:
        raise AppError(409, "not_ready", "The report is not written yet.")
    one = lambda t: re.sub(r"\s+", " ", t)  # noqa: E731
    parts = ["# Research team report", f"Objective: {one(r.objective)}",
             "This report was written by AI agents. Check it before you use it. It approves nothing.", r.report]
    if r.report_warnings:
        parts.append("## Checks that need your attention\n\n" + "\n".join(f"- {one(w)}" for w in r.report_warnings))
    if r.conflicts:
        parts.append("## Conflicts between results\n\n" + "\n".join(
            f"- T{c['first_task']} and T{c['second_task']}: {one(c['conflict'])} To settle it: {one(c['to_settle'])}" for c in r.conflicts))
    parts.append("## Who did what\n\n" + "\n".join(f"- T{t.number}, {AGENTS[t.agent].name}, {t.status}: {one(t.task)}" for t in await _tasks(session, r)))
    text = "\n\n".join(parts)
    if format == "md":
        return Response(text, media_type="text/markdown; charset=utf-8", headers=attachment("team-report.md"))
    x = await run_engine("document", {"markdown": text, "title": "Research team report", "formats": [format]})
    if f"report.{format}" not in x.files:
        raise AppError(422, "export_failed", x.result.get("pdf_problem") or "The report could not be written in this format.")
    return Response(x.files[f"report.{format}"], media_type=MEDIA["." + format], headers=attachment(f"team-report.{format}"))
