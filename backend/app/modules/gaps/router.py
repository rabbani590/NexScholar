"""Research Gap Discovery."""

import uuid
from datetime import UTC, date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import case, select

from app.answers import Listed, says, shown
from app.crud import paged
from app.deps import CurrentUser, PageDep, SessionDep, get_project_for
from app.errors import AppError, NotFound
from app.models import User
from app.modules.corpus import service as corpus
from app.modules.corpus.answers import Quoted
from app.modules.corpus.coding import CONSENT
from app.modules.documents.router import attachment
from app.modules.documents.sandbox import run_engine
from app.modules.documents.validation import MEDIA
from app.modules.features.service import consume, feature
from app.modules.jobs import service as jobs
from app.modules.jobs.answers import JobOut
from app.modules.literature import service as literature
from app.modules.literature.models import LiteratureSearch
from app.ratelimit import rate_limit

from . import answers, service
from .models import GapAnalysis, ResearchGap

router = APIRouter(prefix="/gap-analyses", tags=["research gaps"])
Allowed = Annotated[User, Depends(feature("gap_discovery"))]
heavy = Depends(rate_limit("gap-work", 20, 60))
Dimension = Literal["method", "population", "setting", "theory", "data", "application"]
Term = Annotated[str, Field(min_length=1, max_length=120)]


class RunIn(BaseModel):
    ai: bool = Field(False, description="Let Claude read unread papers and propose hypotheses.")
    ai_consent: bool = False
    max_cost_usd: float = Field(5, gt=0, le=100)


class AnalysisIn(RunIn):
    collection_id: uuid.UUID
    question: str = Field(min_length=5, max_length=2000)
    expected: dict[Dimension, list[Term]] = Field(
        default={}, description="Values that matter for the question, such as a country or a method.")


class AnalysisOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    project_id: uuid.UUID | None
    collection_id: uuid.UUID
    question: str
    expected: shown(dict, dict[str, list[str]])
    analysed_at: datetime | None
    created_at: datetime


class GapOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: str
    standing: str
    statement: str
    opportunity: str
    questions: shown(list, list[str])
    supporting: shown(list, list[Quoted])
    contradicting: shown(list, list[Quoted])
    search_query: str
    confidence: str
    confidence_detail: shown(dict, answers.Confidence)
    present: bool
    verification: str
    review_note: str
    reviewed_by: str | None
    reviewed_at: datetime | None


class AnalysisDetail(AnalysisOut):
    coverage: answers.Coverage
    contradictions: answers.Contradictions
    notes: list[str]
    targeted: list[answers.Targeted]
    gaps: list[GapOut]
    job: JobOut | None


class ReviewIn(BaseModel):
    verification: Literal["unverified", "verified", "rejected"]
    note: str = Field("", max_length=4000)


class SearchIn(BaseModel):
    query: str = Field(min_length=3, max_length=500)
    source: Literal["openalex", "crossref", "semantic_scholar", "pubmed"] = "openalex"


class RecordSearchIn(BaseModel):
    database: str = Field(min_length=2, max_length=80)
    query: str = Field(min_length=3, max_length=500)
    hits: int | None = Field(None, ge=0)
    searched_on: date | None = None
    relevant: list[Annotated[str, Field(min_length=3, max_length=500)]] = Field(
        default=[], max_length=50, description="Works found that already address the gap. Empty: none did.")


async def get_analysis(session, user, analysis_id, write=False) -> GapAnalysis:
    a = await session.get(GapAnalysis, analysis_id)
    if a is None or (a.project_id is None and a.owner_id != user.id):
        raise NotFound("Gap analysis")
    if a.project_id:
        try:
            await get_project_for(user, a.project_id, session, write=write)
        except NotFound:
            raise NotFound("Gap analysis") from None
    return a


async def _gap(session, user, analysis_id, gap_id) -> tuple[GapAnalysis, ResearchGap]:
    a = await get_analysis(session, user, analysis_id, write=True)
    g = await session.get(ResearchGap, gap_id)
    if g is None or g.analysis_id != a.id:
        raise NotFound("Gap")
    return a, g


async def _start(session, tasks, user, a: GapAnalysis, body: RunIn) -> dict:
    if body.ai and not body.ai_consent:
        raise AppError(409, "consent_required", CONSENT)
    await consume(session, user, "gap_discovery")
    return jobs.as_dict(await jobs.start(session, tasks, user, "gaps.analyse", project_id=a.project_id, subject_id=a.id,
                                         params={"analysis_id": str(a.id), "ai": body.ai},
                                         max_cost_usd=body.max_cost_usd if body.ai else None))


@router.get("", responses=says(Listed[AnalysisOut]))
async def list_analyses(user: CurrentUser, session: SessionDep, page: PageDep, project_id: uuid.UUID | None = None):
    q = select(GapAnalysis).where(GapAnalysis.owner_id == user.id)
    if project_id:
        await get_project_for(user, project_id, session)
        q = select(GapAnalysis).where(GapAnalysis.project_id == project_id)
    found = await paged(session, q.order_by(GapAnalysis.created_at.desc(), GapAnalysis.id), page)
    return {"items": [AnalysisOut.model_validate(a) for a in found["items"]], "total": found["total"]}


@router.post("", status_code=202, dependencies=[heavy], responses=says(answers.GapAnalysisStart, 202))
async def create_analysis(body: AnalysisIn, user: Allowed, session: SessionDep, tasks: BackgroundTasks):
    col = await corpus.get_collection(session, user, body.collection_id, write=True)
    a = GapAnalysis(owner_id=user.id, project_id=col.project_id, collection_id=col.id, question=body.question.strip(),
                    expected=body.expected)
    session.add(a)
    await session.flush()
    job = await _start(session, tasks, user, a, body)
    return {**AnalysisOut.model_validate(a).model_dump(), "job": job}


@router.post("/{analysis_id}/run", status_code=202, dependencies=[heavy], responses=says(JobOut, 202))
async def run_again(analysis_id: uuid.UUID, body: RunIn, user: Allowed, session: SessionDep, tasks: BackgroundTasks):
    """Analyse again after papers were added or checked. Your verdicts on gaps are kept."""
    return await _start(session, tasks, user, await get_analysis(session, user, analysis_id, write=True), body)


async def _gaps(session, a) -> list[ResearchGap]:
    order = case({"strong": 0, "moderate": 1, "weak": 2, "unsupported": 3}, value=ResearchGap.confidence)
    return list(await session.scalars(select(ResearchGap).where(ResearchGap.analysis_id == a.id)
                                      .order_by(ResearchGap.standing.desc(), order, ResearchGap.key)))


@router.get("/{analysis_id}", responses=says(AnalysisDetail))
async def read_analysis(analysis_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    a = await get_analysis(session, user, analysis_id)
    return {**AnalysisOut.model_validate(a).model_dump(), "coverage": a.coverage, "contradictions": a.contradictions,
            "notes": a.notes, "targeted": a.targeted, "gaps": [GapOut.model_validate(g) for g in await _gaps(session, a)],
            "job": await jobs.latest(session, a.id)}


@router.delete("/{analysis_id}", status_code=204)
async def delete_analysis(analysis_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    await session.delete(await get_analysis(session, user, analysis_id, write=True))
    await session.commit()


@router.patch("/{analysis_id}/gaps/{gap_id}", response_model=GapOut)
async def review_gap(analysis_id: uuid.UUID, gap_id: uuid.UUID, body: ReviewIn, user: Allowed, session: SessionDep):
    """Your verdict. It is recorded with your name and never changed by an analysis."""
    _, g = await _gap(session, user, analysis_id, gap_id)
    g.verification, g.review_note = body.verification, body.note
    g.reviewed_by, g.reviewed_at = (None, None) if body.verification == "unverified" else (user.name, datetime.now(UTC))
    await session.commit()
    await session.refresh(g)
    return g


@router.post("/{analysis_id}/gaps/{gap_id}/search", dependencies=[Depends(rate_limit("literature-lookup", 40, 60))], responses=says(answers.GapSearch))
async def search_gap(analysis_id: uuid.UUID, gap_id: uuid.UUID, body: SearchIn, user: Allowed, session: SessionDep):
    """Look for work that already fills the gap. Read the results, then record the search."""
    a, _ = await _gap(session, user, analysis_id, gap_id)
    r = await literature.search(body.query, body.source, 20, None)
    session.add(LiteratureSearch(owner_id=user.id, project_id=a.project_id, query=body.query, from_year=None,
                                 sources=r["sources"], returned=len(r["papers"])))
    await session.commit()
    return {"items": r["papers"], "total": len(r["papers"]), "sources": r["sources"], "retrieved_at": r["retrieved_at"],
            "database": literature.NAMES[body.source]}


@router.post("/{analysis_id}/gaps/{gap_id}/searches", response_model=GapOut, dependencies=[heavy])
async def record_search(analysis_id: uuid.UUID, gap_id: uuid.UUID, body: RecordSearchIn, user: Allowed, session: SessionDep):
    """Put a search aimed at this gap on record and grade the gaps again."""
    a, g = await _gap(session, user, analysis_id, gap_id)
    a, rows, log = await service.load(session, a.id)
    day = (body.searched_on or datetime.now(UTC).date()).isoformat()
    a.targeted = [*a.targeted, {"gap": g.key, "database": body.database, "query": body.query, "date": day,
                                "hits": body.hits, "relevant": body.relevant}]
    await service.store(session, a, await service.compute(rows, a, log))
    await session.commit()
    await session.refresh(g)
    return g


@router.get("/{analysis_id}/report", dependencies=[heavy], response_class=Response)
async def gap_report(analysis_id: uuid.UUID, user: CurrentUser, session: SessionDep, format: Literal["docx", "pdf", "md"] = "docx"):
    a = await get_analysis(session, user, analysis_id)
    if not a.analysed_at:
        raise AppError(409, "not_ready", "The analysis has not finished yet.")
    text = service.report(a, await _gaps(session, a))
    if format == "md":
        return Response(text, media_type="text/markdown; charset=utf-8", headers=attachment("research-gaps.md"))
    r = await run_engine("document", {"markdown": text, "title": "Research gap report", "formats": [format]})
    name = f"report.{format}"
    if name not in r.files:
        raise AppError(422, "export_failed", r.result.get("pdf_problem") or "The report could not be written in this format.")
    return Response(r.files[name], media_type=MEDIA["." + format], headers=attachment(f"research-gaps.{format}"))
