"""Journal Finder: candidates with sourced facts. Nothing here says whether a journal will accept."""

import uuid
from datetime import UTC, date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Response
from pydantic import BaseModel, ConfigDict, Field, HttpUrl
from sqlalchemy import select

from app.answers import Listed, says, shown
from app.crud import paged
from app.deps import CurrentUser, PageDep, SessionDep, get_project_for
from app.errors import AppError, NotFound
from app.models import User
from app.modules.ai import gateway
from app.modules.documents.engine_bridge import load_engine
from app.modules.documents.router import attachment
from app.modules.documents.sandbox import run_engine
from app.modules.documents.validation import MEDIA
from app.modules.features.service import consume, feature
from app.modules.jobs import service as jobs
from app.modules.jobs.answers import JobOut
from app.ratelimit import rate_limit

from . import answers, service, sources
from .models import JournalCandidate, JournalSearch

router = APIRouter(prefix="/journal-searches", tags=["journal finder"])
Allowed = Annotated[User, Depends(feature("journal_finder"))]
CONSENT = "This sends your title, abstract and method to Anthropic's Claude API. Repeat the request with ai_consent set to true if you agree."


class RunIn(BaseModel):
    limit: int = Field(10, ge=3, le=15)
    ai: bool = False
    ai_consent: bool = False
    max_cost_usd: float = Field(1, gt=0, le=20)


class SearchIn(RunIn):
    project_id: uuid.UUID | None = None
    title: str = Field(min_length=3, max_length=500)
    abstract: str = Field(min_length=40, max_length=10_000)
    keywords: list[Annotated[str, Field(min_length=1, max_length=100)]] = Field(default=[], max_length=20)
    domain: str = Field("", max_length=200)
    methodology: str = Field("", max_length=5000)
    contribution: str = Field("", max_length=5000)
    query: str = Field(min_length=3, max_length=300, description="The only words that are sent to OpenAlex. Name nothing confidential.")


class SearchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    project_id: uuid.UUID | None
    title: str
    abstract: str
    keywords: list
    domain: str
    methodology: str
    contribution: str
    query: str
    requests: list
    searched_at: datetime | None
    created_at: datetime


class CandidateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    issn: str | None
    origin: str
    scope: str
    scope_origin: str
    facts: shown(list, list[answers.Fact])
    warnings: shown(list, list[answers.JournalWarning])
    similar: shown(list, list[answers.SimilarPaper])
    cited_here: int
    overlap: float | None
    shared_terms: shown(list, list[str])
    checks: shown(list, list[answers.JournalCheck])
    assessment: shown(dict | None, answers.Assessment | None)
    ai_fit: shown(dict | None, answers.AiFit | None)
    status: str
    note: str


class SearchDetail(answers.JournalSearchStart):
    note: str
    labels: dict[str, str]
    journals: list[CandidateOut]


class AddIn(BaseModel):
    issn: str | None = Field(None, max_length=9)
    name: str = Field("", max_length=500)


class CandidatePatch(BaseModel):
    status: Literal["found", "shortlisted", "rejected", "submitted"] | None = None
    note: str | None = Field(None, max_length=5000)
    scope: str | None = Field(None, max_length=20_000, description="The aims and scope copied from the journal's own page")


class CheckIn(BaseModel):
    answer: Literal["yes", "no", "unknown"]
    source: HttpUrl | None = None
    checked_on: date | None = None
    note: str = Field("", max_length=1000)


async def _search(session, user, search_id, write=False) -> JournalSearch:
    x = await session.get(JournalSearch, search_id)
    if x is None or (x.project_id is None and x.owner_id != user.id):
        raise NotFound("Journal search")
    if x.project_id:
        try:
            await get_project_for(user, x.project_id, session, write=write)
        except NotFound:
            raise NotFound("Journal search") from None
    return x


async def _candidate(session, user, search_id, candidate_id) -> tuple[JournalSearch, JournalCandidate]:
    x = await _search(session, user, search_id, write=True)
    r = await session.get(JournalCandidate, candidate_id, with_for_update=True)
    if r is None or r.search_id != x.id:
        raise NotFound("Journal")
    return x, r


async def _rows(session, search_id) -> list[JournalCandidate]:
    rank = JournalCandidate.overlap.desc().nulls_last()
    return list(await session.scalars(select(JournalCandidate).where(JournalCandidate.search_id == search_id).order_by(rank, JournalCandidate.name)))


async def _start(session, tasks, user, x: JournalSearch, body: RunIn) -> dict:
    if body.ai:
        if not body.ai_consent:
            raise AppError(409, "consent_required", CONSENT)
        await gateway.get_client(session)
    await consume(session, user, "journal_finder")
    return jobs.as_dict(await jobs.start(session, tasks, user, "journals.find", project_id=x.project_id, subject_id=x.id,
                                         params={"search_id": str(x.id), "limit": body.limit, "ai": body.ai}, max_cost_usd=body.max_cost_usd if body.ai else None))


@router.get("/questions", responses=says(Listed[answers.Question]))
async def questions(user: CurrentUser):
    """The questions that show whether a journal can be trusted, and where to look."""
    items = service.questions()
    return {"items": items, "total": len(items)}


@router.get("", responses=says(Listed[answers.JournalSearchRow]))
async def list_searches(user: CurrentUser, session: SessionDep, page: PageDep, project_id: uuid.UUID | None = None):
    q = select(JournalSearch)
    if project_id:
        await get_project_for(user, project_id, session)
        q = q.where(JournalSearch.project_id == project_id)
    else:
        q = q.where(JournalSearch.owner_id == user.id)
    found = await paged(session, q.order_by(JournalSearch.created_at.desc(), JournalSearch.id), page)
    return {"items": [SearchOut.model_validate(x) for x in found["items"]], "total": found["total"]}


@router.post("", status_code=202, dependencies=[Depends(rate_limit("journal-find", 10, 60))], responses=says(answers.JournalSearchStart, 202))
async def create_search(body: SearchIn, user: Allowed, session: SessionDep, tasks: BackgroundTasks):
    if len(f"{body.title} {body.abstract}".split()) < 20:
        raise AppError(422, "validation_error", "The abstract needs at least 20 words. With fewer, the ranking is left to chance.")
    if body.project_id:
        await get_project_for(user, body.project_id, session, write=True)
    x = JournalSearch(owner_id=user.id, **body.model_dump(exclude={"limit", "ai", "ai_consent", "max_cost_usd"}))
    session.add(x)
    await session.flush()
    job = await _start(session, tasks, user, x, body)
    await session.refresh(x)
    return {**SearchOut.model_validate(x).model_dump(), "job": job}


@router.get("/{search_id}", responses=says(SearchDetail))
async def read_search(search_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    x = await _search(session, user, search_id)
    return {**SearchOut.model_validate(x).model_dump(), "job": await jobs.latest(session, x.id, "journals.find"), "note": service.DISCLAIMER,
            "labels": service.LABELS, "journals": [CandidateOut.model_validate(r) for r in await _rows(session, x.id)]}


@router.post("/{search_id}/run", status_code=202, dependencies=[Depends(rate_limit("journal-find", 10, 60))], responses=says(JobOut, 202))
async def run_again(search_id: uuid.UUID, body: RunIn, user: Allowed, session: SessionDep, tasks: BackgroundTasks):
    """Read everything again. Journals that you decided on, checked or added stay."""
    return await _start(session, tasks, user, await _search(session, user, search_id, write=True), body)


@router.delete("/{search_id}", status_code=204)
async def delete_search(search_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    await session.delete(await _search(session, user, search_id, write=True))
    await session.commit()


@router.post("/{search_id}/journals", response_model=CandidateOut, status_code=201, dependencies=[Depends(rate_limit("journal-add", 20, 60))])
async def add_journal(search_id: uuid.UUID, body: AddIn, user: Allowed, session: SessionDep):
    """Add a journal you have in mind, by ISSN or by its exact name."""
    x = await _search(session, user, search_id, write=True)
    load_engine()
    from phdri.journals import valid_issn

    if body.issn and not valid_issn(body.issn):
        raise AppError(422, "bad_issn", "This ISSN fails its check digit. It is mistyped or not real.")
    if not body.issn and len(body.name.strip()) < 2:
        raise AppError(422, "validation_error", "Give an ISSN or the name.")
    raw = await (sources.by_issn(body.issn) if body.issn else sources.by_name(body.name))
    if raw is None:
        raise AppError(404, "not_found", "OpenAlex has no journal with exactly this name. Try its ISSN.")
    log: list[dict] = []
    d = await sources.describe(raw, log)
    d.pop("source_id")
    rows = await _rows(session, x.id)
    if any((r.issn and r.issn == d["issn"]) or r.name == d["name"] for r in rows):
        raise AppError(409, "already_there", "This journal is in the list already.")
    row = JournalCandidate(search_id=x.id, origin="manual", similar=[], cited_here=0, **d)
    session.add(row)
    x.requests = [*x.requests, *log]
    service.rank(x, [*rows, row])
    service.assess(row)
    await session.commit()
    await session.refresh(row)
    return row


@router.patch("/{search_id}/journals/{candidate_id}", response_model=CandidateOut)
async def change_journal(search_id: uuid.UUID, candidate_id: uuid.UUID, body: CandidatePatch, user: Allowed, session: SessionDep):
    x, row = await _candidate(session, user, search_id, candidate_id)
    if body.status is not None:
        row.status = body.status
    if body.note is not None:
        row.note = body.note
    if body.scope is not None:
        if len(body.scope.split()) < 5:
            raise AppError(422, "validation_error", "Copy the whole aims and scope, at least five words.")
        row.scope, row.scope_origin = body.scope, "researcher"
        service.rank(x, await _rows(session, x.id))
    await session.commit()
    await session.refresh(row)
    return row


@router.put("/{search_id}/journals/{candidate_id}/checks/{check_id}", response_model=CandidateOut)
async def answer_check(search_id: uuid.UUID, candidate_id: uuid.UUID, check_id: str, body: CheckIn, user: Allowed, session: SessionDep):
    """Record what you found on the page of the journal or the index. An answer without a source does not count."""
    _, row = await _candidate(session, user, search_id, candidate_id)
    if check_id not in {q["id"] for q in service.questions()}:
        raise NotFound("Question")
    if body.answer != "unknown" and body.source is None:
        raise AppError(422, "source_required", "Give the page where you saw this.")
    day = body.checked_on or datetime.now(UTC).date()
    if day > datetime.now(UTC).date():
        raise AppError(422, "validation_error", "The date is in the future.")
    kept = [c for c in row.checks if c["id"] != check_id]
    if body.answer != "unknown":
        kept.append({"id": check_id, "answer": body.answer, "source": str(body.source), "checked_on": day.isoformat(), "note": body.note, "by": user.name})
    row.checks = kept
    service.assess(row)
    await session.commit()
    await session.refresh(row)
    return row


@router.get("/{search_id}/report", dependencies=[Depends(rate_limit("journal-report", 20, 60))], response_class=Response)
async def report(search_id: uuid.UUID, user: CurrentUser, session: SessionDep, format: Literal["docx", "pdf", "md"] = "docx", shortlist: bool = False):
    x = await _search(session, user, search_id)
    rows = [r for r in await _rows(session, x.id) if r.status in (("shortlisted", "submitted") if shortlist else ("found", "shortlisted", "submitted"))]
    if not rows:
        raise AppError(409, "not_ready", "There is no journal to report on yet.")
    text = service.report(x, rows)
    if format == "md":
        return Response(text, media_type="text/markdown; charset=utf-8", headers=attachment("journals.md"))
    r = await run_engine("document", {"markdown": text, "title": "Journal report", "formats": [format]})
    if f"report.{format}" not in r.files:
        raise AppError(422, "export_failed", r.result.get("pdf_problem") or "The report could not be written in this format.")
    return Response(r.files[f"report.{format}"], media_type=MEDIA["." + format], headers=attachment(f"journals.{format}"))
