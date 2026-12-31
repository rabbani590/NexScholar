"""Multi-Paper Analysis: collections, reading them, comparing them and asking about them."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, select

from app.answers import Listed, says
from app.crud import apply_changes, paged
from app.deps import CurrentUser, PageDep, SessionDep, get_project_for, supervises
from app.errors import AppError, NotConfigured, NotFound
from app.models import Project, User
from app.modules.documents.router import attachment
from app.modules.documents.sandbox import run_engine
from app.modules.documents.validation import MEDIA
from app.modules.features.service import consume, feature
from app.modules.jobs import service as jobs
from app.modules.jobs.answers import JobOut
from app.modules.literature.models import SavedPaper
from app.modules.literature.service import new_paper
from app.modules.registry import load
from app.ratelimit import rate_limit

from . import answers, insights, service
from .coding import CONSENT, TYPES
from .models import CollectionAnswer, CollectionItem, PaperCollection

router = APIRouter(prefix="/collections", tags=["multi-paper analysis"])
Allowed = Annotated[User, Depends(feature("multi_paper"))]
heavy = Depends(rate_limit("collections-work", 30, 60))
Text = Annotated[str, Field(min_length=1, max_length=2000)]
Term = Annotated[str, Field(min_length=1, max_length=120)]


class CollectionIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    question: str = Field("", max_length=2000)
    project_id: uuid.UUID | None = None


class CollectionPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    question: str | None = Field(None, max_length=2000)


class CollectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    project_id: uuid.UUID | None
    name: str
    question: str
    created_at: datetime
    updated_at: datetime


class AddIn(BaseModel):
    document_ids: list[uuid.UUID] = Field(default=[], max_length=200)
    paper_ids: list[uuid.UUID] = Field(default=[], max_length=200)
    all_project_papers: bool = Field(False, description="Everything in the project's literature collection.")


class ReadIn(BaseModel):
    ai: bool = Field(False, description="Let Claude code the papers. Without it, the engine makes a pattern-based draft.")
    ai_consent: bool = False
    again: bool = Field(False, description="Read papers again that were read before. Discards a reader's corrections.")
    max_cost_usd: float = Field(5, gt=0, le=100)


class Passage(BaseModel):
    text: Text
    page: int | Annotated[str, Field(max_length=20)] | None = None


class FindingIn(Passage):
    about: Annotated[str, Field(max_length=200)] | None = None
    direction: Literal["positive", "negative", "none", "mixed"] | None = None


class ProfilePatch(BaseModel):
    """A reader's corrections. Saving, even without a change, records that this person compared it with the paper."""

    paper_type: Literal[TYPES] | None = None
    topics: list[Term] | None = Field(None, max_length=20)
    method: list[Term] | None = Field(None, max_length=20)
    population: list[Term] | None = Field(None, max_length=20)
    setting: list[Term] | None = Field(None, max_length=20)
    theory: list[Term] | None = Field(None, max_length=20)
    data: list[Term] | None = Field(None, max_length=20)
    application: list[Term] | None = Field(None, max_length=20)
    sample_size: int | None = Field(None, ge=0, le=10**10)
    objectives: list[Passage] | None = Field(None, max_length=20)
    findings: list[FindingIn] | None = Field(None, max_length=30)
    limitations: list[Passage] | None = Field(None, max_length=20)
    future_work: list[Passage] | None = Field(None, max_length=20)


class AskIn(BaseModel):
    question: str = Field(min_length=5, max_length=2000)
    ai_consent: bool = False


@router.get("", responses=says(Listed[answers.CollectionRow]))
async def list_collections(user: CurrentUser, session: SessionDep, page: PageDep, project_id: uuid.UUID | None = None):
    if project_id:
        await get_project_for(user, project_id, session)
        where = PaperCollection.project_id == project_id
    else:
        where = or_(PaperCollection.owner_id == user.id,
                    PaperCollection.project_id.in_(select(Project.id).where(supervises(user))))
    found = await paged(session, select(PaperCollection).where(where)
                        .order_by(PaperCollection.updated_at.desc(), PaperCollection.id), page)
    sizes = await service.size(session, [c.id for c in found["items"]])
    return {"items": [{**CollectionOut.model_validate(c).model_dump(), "papers": sizes.get(c.id, 0)}
                      for c in found["items"]], "total": found["total"]}


@router.post("", status_code=201, response_model=CollectionOut)
async def create_collection(body: CollectionIn, user: Allowed, session: SessionDep):
    if body.project_id:
        await get_project_for(user, body.project_id, session, write=True)
    row = PaperCollection(owner_id=user.id, **body.model_dump())
    session.add(row)
    await session.commit()
    return row


@router.get("/{collection_id}", responses=says(answers.CollectionDetail))
async def get_collection(collection_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    row = await service.get_collection(session, user, collection_id)
    papers = await service.studies(session, row.id)
    can_edit = True
    try:
        await service.get_collection(session, user, collection_id, write=True)
    except NotFound:
        can_edit = False
    return {**CollectionOut.model_validate(row).model_dump(), "papers": papers, "can_edit": can_edit,
            "job": await jobs.latest(session, row.id, "corpus.read")}


@router.patch("/{collection_id}", response_model=CollectionOut)
async def update_collection(collection_id: uuid.UUID, body: CollectionPatch, user: Allowed, session: SessionDep):
    row = await service.get_collection(session, user, collection_id, write=True)
    apply_changes(row, body)
    await session.commit()
    return row


@router.delete("/{collection_id}", status_code=204)
async def delete_collection(collection_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    """The papers and files themselves stay."""
    await session.delete(await service.get_collection(session, user, collection_id, write=True))
    await session.commit()


@router.post("/{collection_id}/items", responses=says(answers.Added))
async def add_items(collection_id: uuid.UUID, body: AddIn, user: Allowed, session: SessionDep):
    col = await service.get_collection(session, user, collection_id, write=True)
    papers = list(body.paper_ids)
    if body.all_project_papers:
        if not col.project_id:
            raise AppError(422, "no_project", "This collection does not belong to a project.")
        papers += await session.scalars(select(SavedPaper.id).where(SavedPaper.project_id == col.project_id)
                                        .order_by(SavedPaper.created_at).limit(service.MAX_ITEMS))
    r = await service.add(session, user, col, body.document_ids, papers)
    await session.commit()
    return r


@router.post("/{collection_id}/import", dependencies=[heavy], responses=says(answers.Imported))
async def import_references(collection_id: uuid.UUID, user: Allowed, session: SessionDep,
                            file: Annotated[UploadFile, File(description=".ris, .bib or .nbib")]):
    """Add the references of a file. They are also saved in the literature collection."""
    col = await service.get_collection(session, user, collection_id, write=True)
    ext = "." + (file.filename or "").rsplit(".", 1)[-1].lower()
    if ext not in (".ris", ".bib", ".nbib"):
        raise AppError(415, "unsupported_type", "Use a .ris, .bib or .nbib file. Upload papers under Documents.")
    data = await file.read(5_000_001)
    if len(data) > 5_000_000:
        raise AppError(413, "file_too_large", "The limit for a reference file is 5 MB.")
    r = (await run_engine("imported", {"file": "refs" + ext}, {"refs" + ext: data})).result
    records = [x for x in r["records"] if x["title"]][: service.MAX_ITEMS]
    if not records:
        raise AppError(422, "no_references", "No references with a title were found in this file.")
    where = SavedPaper.project_id == col.project_id if col.project_id else SavedPaper.project_id.is_(None)
    known = dict((await session.execute(select(SavedPaper.doi, SavedPaper.id).where(
        SavedPaper.owner_id == user.id, where, SavedPaper.doi.is_not(None)))).all())
    ids = []
    for x in records:
        if x["doi"] in known:
            ids.append(known[x["doi"]])
            continue
        people = [{"family": a.split(",")[0].strip()[:300], "given": a.partition(",")[2].strip()[:300]}
                  for a in x["authors"]]
        p = new_paper(user, col.project_id, {
            **{k: x[k] for k in ("title", "year", "doi", "abstract", "volume", "issue", "pages")}, "authors": people,
            "container": x["journal"], "source": ext[1:], "type": "article",
            "url": x["url"] if str(x["url"]).startswith(("http://", "https://")) else None})
        p.tags = [w[:60] for w in x.get("keywords") or []][:10]
        session.add(p)
        await session.flush()
        if p.doi:
            known[p.doi] = p.id
        ids.append(p.id)
    done = await service.add(session, user, col, [], ids)
    await session.commit()
    return {**done, "found": len(r["records"]), "warnings": r["warnings"][:50]}


@router.delete("/{collection_id}/items/{item_id}", status_code=204)
async def remove_item(collection_id: uuid.UUID, item_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    await session.delete(await _item(session, user, collection_id, item_id))
    await session.commit()


async def _item(session, user, collection_id, item_id) -> CollectionItem:
    await service.get_collection(session, user, collection_id, write=True)
    row = await session.get(CollectionItem, item_id)
    if row is None or row.collection_id != collection_id:
        raise NotFound("Paper")
    return row


@router.post("/{collection_id}/read", status_code=202, dependencies=[heavy], responses=says(JobOut, 202))
async def read_papers(collection_id: uuid.UUID, body: ReadIn, user: Allowed, session: SessionDep,
                      tasks: BackgroundTasks):
    """Code every paper that was not read yet. Runs in the background; poll the returned job."""
    col = await service.get_collection(session, user, collection_id, write=True)
    if body.ai and not body.ai_consent:
        raise AppError(409, "consent_required", CONSENT)
    n = await service.count_unread(session, col.id, body.ai, body.again)
    if not n:
        raise AppError(409, "nothing_to_do", "Every paper in this collection was read already.")
    await consume(session, user, "multi_paper", n)
    job = await jobs.start(session, tasks, user, "corpus.read", project_id=col.project_id, subject_id=col.id,
                           params={"collection_id": str(col.id), "ai": body.ai, "again": body.again},
                           max_cost_usd=body.max_cost_usd if body.ai else None)
    return jobs.as_dict(job)


@router.patch("/{collection_id}/items/{item_id}/profile", responses=says(answers.StudyOut))
async def check_profile(collection_id: uuid.UUID, item_id: uuid.UUID, body: ProfilePatch, user: Allowed,
                        session: SessionDep):
    item = await _item(session, user, collection_id, item_id)
    row = next(r for r in await service.members(session, collection_id) if r[0].id == item.id)
    prof = (await service.profiles(session, [row])).get(item.id)
    if prof is None:
        raise AppError(409, "not_read", "This paper was not read yet.")
    await service.mark_checked(session, user, prof, body.model_dump(exclude_unset=True))
    await session.commit()
    await session.refresh(prof)
    return service.describe(*row, prof)


@router.get("/{collection_id}/overview", dependencies=[heavy], responses=says(answers.CollectionOverview))
async def overview(collection_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    """Shared methods and datasets, repeated limitations and contradictions, counted without AI."""
    col = await service.get_collection(session, user, collection_id)
    return await insights.overview(await service.studies(session, col.id), col.question)


@router.get("/{collection_id}/matrix", dependencies=[heavy], responses=says(Listed[dict[str, str | int | None]]))
async def matrix(collection_id: uuid.UUID, user: CurrentUser, session: SessionDep,
                 format: Literal["json", "xlsx", "csv", "docx"] = "json"):
    col = await service.get_collection(session, user, collection_id)
    rows = insights.matrix_rows(await service.studies(session, col.id))
    if format == "json" or not rows:
        return {"items": rows, "total": len(rows)}
    r = await run_engine("matrix", {"rows": rows, "fmt": format})
    return Response(r.files[f"matrix.{format}"], media_type=MEDIA["." + format],
                    headers=attachment(f"literature-matrix.{format}"))


@router.get("/{collection_id}/answers", responses=says(Listed[answers.AnswerOut]))
async def list_answers(collection_id: uuid.UUID, user: CurrentUser, session: SessionDep, page: PageDep):
    await service.get_collection(session, user, collection_id)
    found = await paged(session, select(CollectionAnswer).where(CollectionAnswer.collection_id == collection_id)
                        .order_by(CollectionAnswer.created_at.desc(), CollectionAnswer.id), page)
    return {"items": [_answer(a) for a in found["items"]], "total": found["total"]}


def _answer(a: CollectionAnswer) -> dict:
    return {k: getattr(a, k) for k in ("id", "question", "answer", "sources", "warnings", "papers_read", "model",
                                       "created_at")}


@router.post("/{collection_id}/ask", status_code=201, dependencies=[Depends(rate_limit("collections-ask", 10, 60))], responses=says(answers.AnswerOut, 201))
async def ask(collection_id: uuid.UUID, body: AskIn, user: Allowed, session: SessionDep):
    """A question about all papers. Claude gets the coding sheets, and every paper and page it names is checked."""
    col = await service.get_collection(session, user, collection_id, write=True)
    if not body.ai_consent:
        raise AppError(409, "consent_required", CONSENT)
    gateway = load("ai", "gateway")
    if gateway is None:
        raise NotConfigured("AI assistance")
    text, labels = insights.sheet(await service.studies(session, col.id))
    if not labels:
        raise AppError(409, "not_read", "Read the papers first.")
    await session.commit()  # hold no database connection while the model works
    reply = await gateway.complete(
        user_id=user.id, project_id=col.project_id, skill_id="02-literature-review", tier="standard",
        purpose="collection_question", system=insights.ASK, max_tokens=8000,
        messages=[{"role": "user", "content": f"<sheets>\n{text.replace('</sheets>', '< /sheets>')}\n</sheets>\n\n"
                                              f"There are {len(labels)} papers. Question: {body.question}"}])
    sources, warnings = insights.check_answer(reply.text, labels)
    if reply.truncated:
        warnings.append("The answer stopped before it was complete.")
    row = CollectionAnswer(collection_id=col.id, question=body.question, answer=reply.text, sources=sources,
                           warnings=warnings, papers_read=len(labels), model=reply.model)
    session.add(row)
    await session.commit()
    return _answer(row)
