"""Thesis Studio: checks over the whole thesis."""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import case, func, select

from app.answers import Listed, says, shown
from app.crud import paged
from app.deps import CurrentUser, PageDep, SessionDep, get_project_for
from app.errors import AppError, NotFound
from app.models import User
from app.modules.ai import gateway
from app.modules.features.service import consume, feature
from app.modules.jobs import service as jobs
from app.modules.jobs.answers import JobOut
from app.ratelimit import rate_limit

from . import answers
from .models import ThesisAlignment, ThesisFinding
from .work import CHECKS

router = APIRouter(prefix="/projects/{project_id}/thesis", tags=["thesis studio"])
Allowed = Annotated[User, Depends(feature("thesis_copilot"))]
Check = Literal["argument", "alignment", "methodology", "terminology", "consistency", "citations"]


class ReviewIn(BaseModel):
    checks: list[Check] = Field(min_length=1, max_length=6)
    ai_consent: bool = False
    max_cost_usd: float = Field(5, gt=0, le=100)


class FindingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    check: str
    origin: str
    severity: str
    statement: str
    why: str
    suggestion: str
    quotes: shown(list, list[answers.ChapterQuote])
    absence: bool
    status: str
    note: str
    created_at: datetime
    decided_at: datetime | None


class FindingPatch(BaseModel):
    status: Literal["open", "resolved", "dismissed"]
    note: str = Field("", max_length=4000)


@router.post("/review", status_code=202, dependencies=[Depends(rate_limit("thesis-review", 10, 60))], responses=says(JobOut, 202))
async def start_review(project_id: uuid.UUID, body: ReviewIn, user: Allowed, session: SessionDep, tasks: BackgroundTasks):
    """Run the checks in the background. They only report; the thesis is not changed."""
    project = await get_project_for(user, project_id, session, write=True)
    if not body.ai_consent:
        raise AppError(409, "consent_required", "This sends your chapters to Anthropic's Claude API. Repeat the request with "
                                                "ai_consent set to true if you agree.")
    await gateway.get_client(session)
    checks = list(dict.fromkeys(body.checks))
    await consume(session, user, "thesis_copilot", len(checks))
    return jobs.as_dict(await jobs.start(session, tasks, user, "copilot.review", project_id=project.id, subject_id=project.id,
                                         params={"checks": checks}, max_cost_usd=body.max_cost_usd))


@router.get("/review", responses=says(answers.ReviewOut))
async def read_review(project_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    project = await get_project_for(user, project_id, session, write=True)
    counts = await session.execute(select(ThesisFinding.check, func.count()).where(
        ThesisFinding.project_id == project.id, ThesisFinding.status == "open").group_by(ThesisFinding.check))
    aims = await session.scalars(select(ThesisAlignment).where(ThesisAlignment.project_id == project.id).order_by(ThesisAlignment.position))
    return {"checks": [{"id": k, "name": v[0], "about": v[2].split(". Look")[0].split(". Fill")[0] + ("" if v[2].startswith("Look") else ".")} for k, v in CHECKS.items()],
            "open": dict(counts.all()), "job": await jobs.latest(session, project.id, "copilot.review"),
            "alignment": [{k: getattr(a, k) for k in ("id", "kind", "text", "places", "comment", "updated_at")} for a in aims]}


@router.get("/findings", responses=says(Listed[FindingOut]))
async def list_findings(project_id: uuid.UUID, user: CurrentUser, session: SessionDep, page: PageDep, check: str | None = None,
                        status: Literal["open", "resolved", "dismissed"] | None = "open"):
    project = await get_project_for(user, project_id, session, write=True)
    q = select(ThesisFinding).where(ThesisFinding.project_id == project.id)
    if check:
        q = q.where(ThesisFinding.check == check)
    if status:
        q = q.where(ThesisFinding.status == status)
    rank = case({"high": 0, "medium": 1, "low": 2}, value=ThesisFinding.severity)
    found = await paged(session, q.order_by(rank, ThesisFinding.created_at, ThesisFinding.id), page)
    return {"items": [FindingOut.model_validate(f) for f in found["items"]], "total": found["total"]}


@router.patch("/findings/{finding_id}", response_model=FindingOut)
async def decide(project_id: uuid.UUID, finding_id: uuid.UUID, body: FindingPatch, user: Allowed, session: SessionDep):
    project = await get_project_for(user, project_id, session, write=True)
    f = await session.get(ThesisFinding, finding_id)
    if f is None or f.project_id != project.id:
        raise NotFound("Finding")
    f.status, f.note, f.decided_at = body.status, body.note, None if body.status == "open" else datetime.now(UTC)
    await session.commit()
    await session.refresh(f)
    return f
