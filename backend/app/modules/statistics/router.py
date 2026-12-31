"""Statistics workspace: the catalogue of analyses, runs with tables and figures, sample size, and qualitative coding."""  # noqa: E501

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, select

from app.answers import Listed, says, shown
from app.deps import CurrentUser, PageDep, PremiumUser, SessionDep, get_project_for
from app.modules.documents import service as documents
from app.modules.documents.errors import ResearchError
from app.modules.documents.router import attachment
from app.modules.documents.sandbox import run_engine
from app.modules.documents.storage import storage
from app.ratelimit import rate_limit

from . import answers, service
from .catalogue import FAMILIES, TESTS
from .models import QualitativeProject, StatisticsRun

router = APIRouter(prefix="/statistics", tags=["statistics"])
heavy = Depends(rate_limit("statistics-run", 30, 60))
Cell = str | int | float | bool | None
Name = Annotated[str, Field(min_length=1, max_length=200)]


class RunIn(BaseModel):
    test: str = Field(max_length=40)
    params: dict[str, Any] = {}
    document_id: uuid.UUID | None = None
    data: dict[Name, list[Cell]] | list[dict[Name, Cell]] | None = Field(
        None, description="Columns with values, or a list of rows. Used instead of a document."
    )
    sheet: str | None = Field(None, max_length=100)
    alpha: float = Field(0.05, gt=0, lt=1)
    project_id: uuid.UUID | None = None
    title: str | None = Field(None, max_length=300)
    charts: bool = True

    @model_validator(mode="after")
    def _size(self):
        n = sum(map(len, self.data.values() if isinstance(self.data, dict) else self.data or []))
        if n > 200_000:
            raise ValueError("Typed data can hold at most 200,000 values. Upload a file instead.")
        return self


class RunSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID | None
    document_id: uuid.UUID | None
    dataset_name: str | None
    test: str
    family: str
    title: str
    params: dict[str, Any]
    alpha: float
    created_at: datetime


class RunOut(RunSummary):
    dataset_sha256: str
    result: dict[str, Any]
    output: shown(dict[str, Any], answers.RunOutput)
    figures: list[dict[str, str]]


def _out(r: StatisticsRun) -> RunOut:
    base = {k: getattr(r, k) for k in RunOut.model_fields if k != "figures"}
    figures = [
        {
            "caption": f["caption"],
            "png": f"/api/v1/statistics/runs/{r.id}/figures/{i}?format=png",
            "pdf": f"/api/v1/statistics/runs/{r.id}/figures/{i}?format=pdf",
        }
        for i, f in enumerate(r.figures)
    ]
    return RunOut(**base, figures=figures)


class RunPatch(BaseModel):
    title: str = Field(min_length=1, max_length=300)


class PowerIn(BaseModel):
    design: Literal[
        "t_independent",
        "t_paired",
        "anova",
        "correlation",
        "survey_proportion",
        "regression",
        "chi_square",
        "two_proportions",
        "survival",
        "cluster",
    ]
    options: dict[str, float | int] = Field(
        description="effect, alpha, power, groups, margin, or the options of the design"
    )


@router.get("/tests", responses=says(answers.Tests))
async def tests(user: CurrentUser):
    return {"items": TESTS, "total": len(TESTS), "families": FAMILIES}


@router.post("/run", status_code=201, response_model=RunOut, dependencies=[heavy])
async def run(body: RunIn, user: PremiumUser, session: SessionDep):
    """Run one analysis. Choose it from the question and the design before looking at results."""
    row = await service.run(session, user, **body.model_dump())
    await session.commit()
    await session.refresh(row)
    return _out(row)


@router.get("/runs", responses=says(Listed[RunSummary]))
async def runs(
    user: CurrentUser,
    session: SessionDep,
    page: PageDep,
    project_id: uuid.UUID | None = None,
    document_id: uuid.UUID | None = None,
    test: str | None = None,
):
    if project_id:
        await get_project_for(user, project_id, session)
    where = [StatisticsRun.project_id == project_id] if project_id else [StatisticsRun.owner_id == user.id]
    if document_id:
        where.append(StatisticsRun.document_id == document_id)
    if test:
        where.append(StatisticsRun.test == test)
    rows = await session.scalars(
        select(StatisticsRun)
        .where(*where)
        .order_by(StatisticsRun.created_at.desc(), StatisticsRun.id)
        .limit(page.limit)
        .offset(page.offset)
    )
    return {
        "items": [RunSummary.model_validate(r) for r in rows],
        "total": await session.scalar(select(func.count()).select_from(StatisticsRun).where(*where)),
    }


@router.get("/runs/{run_id}", response_model=RunOut)
async def get_run(run_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    return _out(await service.get_run(session, user, run_id))


@router.patch("/runs/{run_id}", response_model=RunOut)
async def rename_run(run_id: uuid.UUID, body: RunPatch, user: CurrentUser, session: SessionDep):
    row = await service.get_run(session, user, run_id, write=True)
    row.title = body.title
    await session.commit()
    return _out(row)


@router.delete("/runs/{run_id}", status_code=204)
async def delete_run(run_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    await service.delete_run(session, await service.get_run(session, user, run_id, write=True))
    await session.commit()


@router.get("/runs/{run_id}/figures/{number}", response_class=Response)
async def figure(
    run_id: uuid.UUID,
    number: int,
    user: CurrentUser,
    session: SessionDep,
    format: Literal["png", "pdf"] = "png",
):
    row = await service.get_run(session, user, run_id)
    if not 0 <= number < len(row.figures):
        raise ResearchError("not_found", "Figure not found.")
    head = attachment(f"figure-{number + 1}.{format}")
    if format == "png":  # shown inside the page
        head["Content-Disposition"] = head["Content-Disposition"].replace("attachment", "inline", 1)
    return Response(
        await storage().get(row.figures[number][format]),
        media_type="image/png" if format == "png" else "application/pdf",
        headers=head,
    )


@router.post("/power", dependencies=[heavy], responses=says(answers.PowerOut))
async def power(body: PowerIn, user: PremiumUser):
    """Sample size for a planned study."""
    return (await run_engine("power", {"design": body.design, **body.options})).result


# ---------- qualitative coding


class QualitativeIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    approach: str | None = Field(None, max_length=2000)
    project_id: uuid.UUID | None = None


class TranscriptsIn(BaseModel):
    document_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)
    kind: Literal["interview", "focus_group", "text"] | None = None


class CodeIn(BaseModel):
    name: Name
    definition: str | None = Field(None, max_length=5000)
    include: str | None = Field(None, max_length=5000)
    exclude: str | None = Field(None, max_length=5000)
    example: str | None = Field(None, max_length=5000)
    parent: Name | None = None
    reason: str | None = Field(None, max_length=2000, description="Needed when an existing code is changed.")


class CodingIn(BaseModel):
    code: Name
    document: str = Field(max_length=200, description="The transcript's id in this project, such as D1")
    segment: int = Field(ge=1)
    quote: str = Field(min_length=1, max_length=20_000, description="The participant's exact words")
    memo: str | None = Field(None, max_length=5000)


class ReviewIn(BaseModel):
    decision: Literal["accept", "reject"]
    memo: str | None = Field(None, max_length=5000)


class ThemeIn(BaseModel):
    id: str | None = Field(None, max_length=20)
    name: Name
    claim: str = Field(min_length=1, max_length=5000)
    support: list[str] = Field(min_length=1, max_length=2000)
    contrary: list[str] = Field(default=[], max_length=2000)
    contrary_note: str = Field("", max_length=5000)


class ContentIn(BaseModel):
    dictionary: dict[Name, list[Name]] | None = None
    by: Literal["document", "speaker"] = "document"
    leave_out: list[Name] = []


def _head(r: QualitativeProject) -> dict:
    return {k: getattr(r, k) for k in ("id", "project_id", "title", "approach", "created_at", "updated_at")}


async def _qual(session, user, item_id, write=False) -> QualitativeProject:
    return await service.owned(session, user, QualitativeProject, item_id, "Qualitative project", write)


async def _change(session, user, item_id, action, args=None, files=None) -> dict:
    row = await _qual(session, user, item_id, write=True)
    out = await service.qualitative_step(session, row, action, args, files, change=True)
    await session.commit()
    return out


@router.post("/qualitative", status_code=201, dependencies=[heavy], responses=says(answers.QualitativeHead, 201))
async def create_qualitative(body: QualitativeIn, user: PremiumUser, session: SessionDep):
    if body.project_id:
        await get_project_for(user, body.project_id, session, write=True)
    r = (
        await run_engine("qualitative", {"action": "init", "args": {"title": body.title, "approach": body.approach}})
    ).result
    row = QualitativeProject(
        owner_id=user.id,
        project_id=body.project_id,
        title=body.title,
        approach=body.approach,
        state=r["state"],
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return _head(row)


@router.get("/qualitative", responses=says(Listed[answers.QualitativeHead]))
async def list_qualitative(user: CurrentUser, session: SessionDep, page: PageDep, project_id: uuid.UUID | None = None):
    if project_id:
        await get_project_for(user, project_id, session)
    where = QualitativeProject.project_id == project_id if project_id else QualitativeProject.owner_id == user.id
    rows = await session.scalars(
        select(QualitativeProject)
        .where(where)
        .order_by(QualitativeProject.created_at.desc())
        .limit(page.limit)
        .offset(page.offset)
    )
    return {
        "items": [_head(r) for r in rows],
        "total": await session.scalar(select(func.count()).select_from(QualitativeProject).where(where)),
    }


@router.get("/qualitative/{item_id}", responses=says(answers.QualitativeView))
async def get_qualitative(
    item_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
    view: Literal["status", "codebook", "trace", "saturation"] = "status",
):
    """Progress, codebook, themes traced to quotations, or new codes by transcript."""
    row = await _qual(session, user, item_id)
    return {**_head(row), "view": view, "data": await service.qualitative_step(session, row, view)}


@router.delete("/qualitative/{item_id}", status_code=204)
async def delete_qualitative(item_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    await session.delete(await _qual(session, user, item_id, write=True))
    await session.commit()


@router.post("/qualitative/{item_id}/transcripts", status_code=201, dependencies=[heavy],
             responses=says(answers.Transcripts, 201))
async def add_transcripts(item_id: uuid.UUID, body: TranscriptsIn, user: PremiumUser, session: SessionDep):
    """Add uploaded transcripts. Possible names and contact details are counted so that they can be replaced first."""
    await _qual(session, user, item_id, write=True)
    named = documents.named_files(await documents.get_documents(session, user, body.document_ids))
    files = {n: await documents.get_bytes(d) for n, d in named.items()}
    return await _change(session, user, item_id, "import", {"by": user.name, "kind": body.kind}, files)


@router.get("/qualitative/{item_id}/transcripts/{document}", responses=says(answers.TranscriptOut))
async def show_transcript(
    item_id: uuid.UUID,
    document: str,
    user: CurrentUser,
    session: SessionDep,
    first: int = 1,
    last: int | None = None,
):
    return await service.qualitative_step(
        session,
        await _qual(session, user, item_id),
        "show",
        {"document": document, "first": first, "last": last},
    )


@router.post("/qualitative/{item_id}/codes", status_code=201, dependencies=[heavy],
             responses=says(answers.CodeSet, 201))
async def set_code(item_id: uuid.UUID, body: CodeIn, user: PremiumUser, session: SessionDep):
    data = body.model_dump(exclude_none=True, exclude={"reason"})
    return await _change(session, user, item_id, "codebook_set", {"data": data, "by": user.name, "reason": body.reason})


@router.post(
    "/qualitative/{item_id}/codings",
    status_code=201,
    dependencies=[Depends(rate_limit("statistics-coding", 120, 60))], responses=says(answers.CodingSet, 201),
)
async def add_coding(item_id: uuid.UUID, body: CodingIn, user: PremiumUser, session: SessionDep):
    """Attach a code to a passage. The words must be in the transcript exactly."""
    return await _change(session, user, item_id, "code", {**body.model_dump(), "by": user.name})


@router.get("/qualitative/{item_id}/codings", responses=says(Listed[answers.CodingRow]))
async def list_codings(
    item_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
    page: PageDep,
    document: str | None = None,
    code: str | None = None,
):
    """Coded passages in the order they were made. status: active, suggested, accepted or rejected."""
    state = (await _qual(session, user, item_id)).state
    keep = (
        "id",
        "code",
        "document",
        "segment",
        "start",
        "end",
        "quote",
        "speaker",
        "memo",
        "status",
        "origin",
        "coder",
    )
    rows = [
        {k: c.get(k) for k in keep}
        for c in state["codings"]
        if c["scheme"] == "code" and document in (None, c["document"]) and code in (None, c["code"])
    ]
    return {"items": rows[page.offset : page.offset + page.limit], "total": len(rows)}


@router.post("/qualitative/{item_id}/codings/{coding}/review", responses=says(answers.CodingReviewed))
async def review_coding(item_id: uuid.UUID, coding: str, body: ReviewIn, user: PremiumUser, session: SessionDep):
    return await _change(
        session,
        user,
        item_id,
        "review",
        {"coding": coding, "decision": body.decision, "memo": body.memo, "by": user.name},
    )


@router.post("/qualitative/{item_id}/themes", status_code=201, dependencies=[heavy],
             responses=says(answers.ThemeOut, 201))
async def set_theme(item_id: uuid.UUID, body: ThemeIn, user: PremiumUser, session: SessionDep):
    return await _change(session, user, item_id, "theme", {"data": body.model_dump(exclude_none=True), "by": user.name})


@router.post("/qualitative/{item_id}/content-analysis", dependencies=[heavy], responses=says(answers.ContentAnalysis))
async def content_analysis(item_id: uuid.UUID, body: ContentIn, user: PremiumUser, session: SessionDep):
    """Count words from a dictionary, codes, and codes that occur together."""
    return await service.qualitative_step(session, await _qual(session, user, item_id), "content", body.model_dump())
