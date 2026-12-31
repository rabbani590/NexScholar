"""Literature workspace: search, DOI checks, a collection of papers, matrices, gaps, trends and reference export."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import func, or_, select

from app.answers import Listed, says, shown
from app.deps import CurrentUser, PageDep, PremiumUser, SessionDep, get_project_for
from app.modules.corpus.answers import Person
from app.modules.documents import service as documents
from app.modules.documents.errors import ResearchError
from app.modules.documents.router import attachment
from app.modules.documents.sandbox import run_engine
from app.modules.documents.validation import MEDIA
from app.ratelimit import rate_limit

from . import answers, service
from .models import LiteratureSearch, SavedPaper

router = APIRouter(prefix="/literature", tags=["literature"])
Source = Literal["openalex", "crossref", "semantic_scholar", "pubmed", "all"]
Style = Literal["apa", "ieee", "harvard", "mla", "chicago", "vancouver"]
outside = Depends(rate_limit("literature-lookup", 40, 60))
heavy = Depends(rate_limit("literature-work", 20, 60))


class Author(BaseModel):
    family: str = Field(max_length=300)
    given: str = Field("", max_length=300)


class PaperIn(BaseModel):
    """A record as search or metadata returned it, or typed by the user. Unknown fields are ignored."""

    model_config = ConfigDict(extra="ignore")

    id: str | None = Field(None, max_length=500)
    type: Literal["article", "book", "chapter", "conference", "thesis", "webpage"] = "article"
    title: str = Field(min_length=1, max_length=2000)
    authors: list[Author] = Field(default=[], max_length=5000)
    year: int | None = Field(None, ge=1, le=2100)
    container: str | None = Field(None, max_length=1000)
    volume: str | None = Field(None, max_length=50)
    issue: str | None = Field(None, max_length=50)
    pages: str | None = Field(None, max_length=50)
    publisher: str | None = Field(None, max_length=500)
    doi: str | None = Field(None, max_length=300)
    url: str | None = Field(None, max_length=2000, pattern=r"^https?://")
    abstract: str | None = Field(None, max_length=50_000)
    cited_by: int | None = None
    open_access_url: str | None = Field(None, max_length=2000, pattern=r"^https?://")
    retracted: bool | None = None
    source: str | None = Field(None, max_length=40)
    retrieved_at: datetime | None = None

    def record(self) -> dict:
        d = self.model_dump(exclude={"retrieved_at"})
        return {**d, "retrieved_at": self.retrieved_at}


class SaveIn(BaseModel):
    project_id: uuid.UUID | None = None
    papers: list[PaperIn] = Field(min_length=1, max_length=200)


class PaperOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID | None
    title: str
    authors: shown(list, list[Person])
    year: int | None
    container: str | None
    doi: str | None
    abstract: str | None
    source: str
    retrieved_at: datetime
    record: shown(dict[str, Any], answers.PaperRecord)
    doi_status: str | None
    doi_checked_at: datetime | None
    notes: str
    tags: shown(list, list[str])
    created_at: datetime


class SavedPapers(BaseModel):
    items: list[PaperOut]
    total: int
    skipped_duplicates: int


class ImportedPapers(SavedPapers):
    warnings: list[str]


class PaperPatch(BaseModel):
    notes: str | None = Field(None, max_length=20_000)
    tags: list[Annotated[str, Field(max_length=60)]] | None = Field(None, max_length=30)


class DoiIn(BaseModel):
    doi: str = Field(min_length=3, max_length=300)
    title: str | None = Field(None, max_length=2000)
    year: int | None = None
    first_author: str | None = Field(None, max_length=300)
    paper_id: uuid.UUID | None = Field(None, description="Store the result on this saved paper.")


class ReferencesIn(BaseModel):
    """References as saved papers, a project's collection, BibTeX text, or records. Give one of them."""

    paper_ids: list[uuid.UUID] = Field(default=[], max_length=1000)
    project_id: uuid.UUID | None = None
    bibtex: str | None = Field(None, max_length=2_000_000)
    references: list[PaperIn] = Field(default=[], max_length=1000)


class VerifyIn(ReferencesIn):
    references: list[PaperIn] = Field(default=[], max_length=50)


class CitationCheckIn(ReferencesIn):
    text: str | None = Field(None, max_length=2_000_000)
    document_id: uuid.UUID | None = None


class ImportIn(BaseModel):
    bibtex: str = Field(min_length=1, max_length=2_000_000)
    project_id: uuid.UUID | None = None


class ExportIn(ReferencesIn):
    format: Literal["bibtex", "ris", "csl", "apa", "ieee", "harvard", "mla", "chicago", "vancouver"] = "bibtex"
    download: bool = False


class MatrixIn(BaseModel):
    document_ids: list[uuid.UUID] = Field(default=[], max_length=50)
    rows: list[dict[str, str | int | float | None]] = Field(
        default=[],
        max_length=500,
        description="Corrected rows from an earlier matrix. Used instead of the documents when given.",
    )
    format: Literal["json", "xlsx", "csv", "docx"] = "json"


class GapsIn(BaseModel):
    document_ids: list[uuid.UUID] = Field(min_length=2, max_length=50)
    project_id: uuid.UUID | None = Field(
        None, description="The project's search log is used as evidence of what was searched."
    )
    question: str = Field("", max_length=2000)
    expected: dict[Literal["method", "population", "setting", "theory", "data", "application"], list[str]] = {}
    coding: dict[
        uuid.UUID,
        dict[Literal["method", "population", "setting", "theory", "data", "application"], list[str]],
    ] = Field(default={}, description="The researcher's own coding, by document.")


class ZoteroIn(BaseModel):
    library: str = Field(description="users/12345 or groups/12345")
    api_key: SecretStr = Field(description="A read-only Zotero key. Used for this request and not stored.")
    q: str = Field("", max_length=300)
    limit: int = Field(25, ge=1, le=100)


# ---------- lookups


@router.get("/search", dependencies=[outside], responses=says(answers.SearchAnswer))
async def search(
    user: PremiumUser,
    session: SessionDep,
    q: Annotated[str, Query(min_length=2, max_length=500)],
    source: Source | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    from_year: Annotated[int | None, Query(ge=1500, le=2100)] = None,
    project_id: uuid.UUID | None = None,
):
    """Search scholarly services. Without a source, OpenAlex, Crossref and Semantic Scholar are tried in turn. Each search goes into the log."""  # noqa: E501
    if project_id:
        await get_project_for(user, project_id, session, write="team")
    r = await service.search(q, source, limit, from_year)
    session.add(
        LiteratureSearch(
            owner_id=user.id,
            project_id=project_id,
            query=q,
            from_year=from_year,
            sources=r["sources"],
            returned=len(r["papers"]),
        )
    )
    await session.commit()
    return {
        "items": r.pop("papers"),
        "total": sum(s.get("hits_returned", 0) for s in r["sources"]) - r["duplicates_merged"],
        **r,
    }


@router.get("/searches", responses=says(Listed[answers.SearchRow]))
async def searches(user: CurrentUser, session: SessionDep, page: PageDep, project_id: uuid.UUID | None = None):
    if project_id:
        await get_project_for(user, project_id, session)
    where = LiteratureSearch.project_id == project_id if project_id else LiteratureSearch.owner_id == user.id
    rows = await session.scalars(
        select(LiteratureSearch)
        .where(where)
        .order_by(LiteratureSearch.created_at.desc())
        .limit(page.limit)
        .offset(page.offset)
    )
    return {
        "items": [
            {k: getattr(r, k) for k in ("id", "project_id", "query", "from_year", "sources", "returned", "created_at")}
            for r in rows
        ],
        "total": await session.scalar(select(func.count()).select_from(LiteratureSearch).where(where)),
    }


@router.get("/metadata", dependencies=[outside], responses=says(answers.RecordFound))
async def metadata(user: PremiumUser, identifier: Annotated[str, Query(min_length=3, max_length=300)]):
    """Metadata and, where the service has it, the abstract, for a DOI or PMID:12345."""
    return await service.metadata(identifier)


@router.get("/trends", dependencies=[outside], responses=says(answers.Trends))
async def trends(
    user: PremiumUser,
    q: Annotated[str, Query(min_length=2, max_length=500)],
    from_year: int | None = None,
    to_year: int | None = None,
):
    return await service.trends(q, from_year, to_year)


@router.post("/zotero", dependencies=[outside], responses=says(answers.ZoteroAnswer))
async def zotero(body: ZoteroIn, user: PremiumUser):
    r = await service.zotero(body.library, body.api_key.get_secret_value(), body.q, body.limit)
    return {"items": r["papers"], "total": len(r["papers"]), "retrieved_at": r["retrieved_at"]}


@router.post("/verify-doi", dependencies=[outside], responses=says(answers.DoiCheck))
async def verify_doi(body: DoiIn, user: PremiumUser, session: SessionDep):
    """Status is verified, mismatch, not_found, retracted, resolved (exists, nothing to compare) or unverified (could not be checked)."""  # noqa: E501
    paper = await service.get_paper(session, user, body.paper_id, write=True) if body.paper_id else None
    title, year, author = body.title, body.year, body.first_author
    if paper:
        title, year, author = (
            title or paper.title,
            year or paper.year,
            author or ((paper.authors or [{}])[0].get("family")),
        )
    r = await service.verify_doi(body.doi, title, year, author)
    if paper:
        paper.doi_status, paper.doi_check, paper.doi_checked_at = r["status"], r, datetime.now(UTC)
        await session.commit()
    return r


async def _references(body: ReferencesIn, user, session) -> tuple[list[dict], list[str]]:
    if body.bibtex:
        r = (await run_engine("references", {"action": "parse", "bibtex": body.bibtex})).result
        refs, warnings = r["references"], r["warnings"]
    elif body.references:
        refs, warnings = (
            [{k: v for k, v in x.model_dump().items() if k in service.REFERENCE_FIELDS} for x in body.references],
            [],
        )
    else:
        refs, warnings = (
            [service.as_reference(p) for p in await service.collection(session, user, body.paper_ids, body.project_id)],
            [],
        )
    if not refs:
        raise ResearchError("invalid_input", "No references were given or found.")
    return refs, warnings


@router.post("/verify-references", dependencies=[Depends(rate_limit("literature-verify-list", 6, 60))],
             responses=says(answers.ReferenceChecks))
async def verify_references(body: VerifyIn, user: PremiumUser, session: SessionDep):
    """Check up to 50 references. One without a DOI stays unverified, which does not mean that it is false."""
    refs, warnings = await _references(body, user, session)
    if len(refs) > 50:
        raise ResearchError("invalid_input", "Verify at most 50 references at a time.")
    return {**await service.verify_references(refs), "warnings": warnings}


@router.post("/check-citations", dependencies=[heavy], responses=says(answers.CitationsAnswer))
async def check_citations(body: CitationCheckIn, user: PremiumUser, session: SessionDep):
    """Match the citations in a text with a reference list in both directions, and find duplicate references."""
    if bool(body.text) == bool(body.document_id):
        raise ResearchError("invalid_input", "Give either a text or a document.")
    refs, warnings = await _references(body, user, session)
    text = body.text or await documents.get_text(session, user, body.document_id)
    r = (await run_engine("references", {"action": "check", "items": refs, "text": text})).result
    return {**r, "warnings": warnings}


# ---------- collection


@router.post("/papers", status_code=201, responses=says(SavedPapers, 201))
async def save_papers(body: SaveIn, user: PremiumUser, session: SessionDep):
    """Save records to the collection. A paper whose DOI is already there is skipped."""
    return await _save(body.papers, body.project_id, user, session)


async def _save(papers: list[PaperIn], project_id, user, session) -> dict:
    if project_id:
        await get_project_for(user, project_id, session, write="team")
    same = SavedPaper.project_id == project_id if project_id else SavedPaper.project_id.is_(None)
    have = set(
        await session.scalars(
            select(SavedPaper.doi).where(SavedPaper.owner_id == user.id, same, SavedPaper.doi.is_not(None))
        )
    )
    rows, skipped = [], 0
    for p in papers:
        row = service.new_paper(user, project_id, p.record())
        if row.doi and row.doi in have:
            skipped += 1
            continue
        have.add(row.doi)
        rows.append(row)
    session.add_all(rows)
    await session.commit()
    for r in rows:
        await session.refresh(r)
    return {
        "items": [PaperOut.model_validate(r) for r in rows],
        "total": len(rows),
        "skipped_duplicates": skipped,
    }


@router.post("/import", status_code=201, dependencies=[heavy], responses=says(ImportedPapers, 201))
async def import_bibtex(body: ImportIn, user: PremiumUser, session: SessionDep):
    r = (await run_engine("references", {"action": "parse", "bibtex": body.bibtex})).result
    papers = []
    for x in r["references"][:1000]:
        year = x["year"] if isinstance(x["year"], int) else None
        if x["title"]:
            papers.append(
                PaperIn.model_validate(
                    {
                        **x,
                        "year": year,
                        "source": "bibtex",
                        "url": x["url"] if str(x["url"]).startswith("http") else None,
                    }
                )
            )
    if not papers:
        raise ResearchError("invalid_input", "No references with a title were found.", r["warnings"])
    return {**await _save(papers, body.project_id, user, session), "warnings": r["warnings"]}


@router.get("/papers", responses=says(Listed[PaperOut]))
async def list_papers(
    user: CurrentUser,
    session: SessionDep,
    page: PageDep,
    project_id: uuid.UUID | None = None,
    q: str | None = None,
    tag: str | None = None,
):
    if project_id:
        await get_project_for(user, project_id, session)
    where = [SavedPaper.project_id == project_id] if project_id else [SavedPaper.owner_id == user.id]
    if q:
        where.append(
            or_(
                *(
                    c.icontains(q, autoescape=True)
                    for c in (SavedPaper.title, SavedPaper.abstract, SavedPaper.container, SavedPaper.doi)
                )
            )
        )
    if tag:
        where.append(SavedPaper.tags.contains([tag]))
    rows = await session.scalars(
        select(SavedPaper)
        .where(*where)
        .order_by(SavedPaper.created_at.desc(), SavedPaper.id)
        .limit(page.limit)
        .offset(page.offset)
    )
    return {
        "items": [PaperOut.model_validate(r) for r in rows],
        "total": await session.scalar(select(func.count()).select_from(SavedPaper).where(*where)),
    }


@router.get("/papers/{paper_id}", response_model=PaperOut)
async def get_paper(paper_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    return await service.get_paper(session, user, paper_id)


@router.patch("/papers/{paper_id}", response_model=PaperOut)
async def patch_paper(paper_id: uuid.UUID, body: PaperPatch, user: CurrentUser, session: SessionDep):
    p = await service.get_paper(session, user, paper_id, write=True)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(p, k, v)
    await session.commit()
    return p


@router.delete("/papers/{paper_id}", status_code=204)
async def delete_paper(paper_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    await session.delete(await service.get_paper(session, user, paper_id, write=True))
    await session.commit()


@router.get("/overview", dependencies=[heavy], responses=says(dict[str, Any]))
async def overview(user: PremiumUser, session: SessionDep, project_id: uuid.UUID):
    """Growth, authors, journals and most cited papers of a project's collection. It describes the collection, not the field."""  # noqa: E501
    papers = await service.collection(session, user, None, project_id)
    if not papers:
        raise ResearchError("no_data", "The collection is empty.")
    rows = [
        {
            "id": str(p.id),
            "title": p.title,
            "authors": p.authors,
            "year": p.year,
            "journal": p.container,
            "doi": p.doi,
            "url": None,
            "abstract": p.abstract,
            "cited_by": p.record.get("cited_by"),
            "pages": None,
            "volume": None,
            "issue": None,
        }
        for p in papers
    ]
    return (await run_engine("bibliometrics", {"papers": rows})).result


# ---------- work on papers


@router.post("/matrix", dependencies=[heavy], responses=says(answers.MatrixAnswer))
async def matrix(body: MatrixIn, user: PremiumUser, session: SessionDep):
    """A literature matrix from uploaded papers. Every cell is a draft to check against the paper."""
    if not (body.document_ids or body.rows):
        raise ResearchError("invalid_input", "Give documents or rows.")
    records, failures = (
        ([], [])
        if body.rows
        else await documents.paper_records(
            session, user, await documents.get_documents(session, user, body.document_ids)
        )
    )
    await session.commit()
    if not (records or body.rows):
        raise ResearchError("no_text", "None of the documents could be read as a paper.", failures)
    r = await run_engine("matrix", {"records": records, "rows": body.rows, "fmt": body.format})
    if body.format != "json":
        return Response(
            r.files[f"matrix.{body.format}"],
            media_type=MEDIA["." + body.format],
            headers=attachment(f"literature-matrix.{body.format}"),
        )
    rows = (
        [{**row, "document_id": x["document_id"]} for row, x in zip(r.result["rows"], records, strict=True)]
        if records
        else r.result["rows"]
    )
    return {"items": rows, "total": len(rows), "failures": failures, "status": "draft_unverified"}


@router.post("/gaps", dependencies=[heavy], responses=says(dict[str, Any]))
async def gaps(body: GapsIn, user: PremiumUser, session: SessionDep):
    """Candidate research gaps, each with the papers, pages and the search record behind it."""
    docs = await documents.get_documents(session, user, body.document_ids)
    log = []
    if body.project_id:
        await get_project_for(user, body.project_id, session)
        log = await service.search_log(session, body.project_id)
    named = documents.named_files([d for d in docs if d.ext not in documents.DATASETS])
    files = {n: await documents.get_bytes(d) for n, d in named.items()}
    coding = {n: body.coding[d.id] for n, d in named.items() if d.id in body.coding}
    r = (
        await run_engine(
            "gaps",
            {"question": body.question, "expected": body.expected, "search_log": log, "coding": coding},
            files,
        )
    ).result
    return {**r, "documents": [{"id": d.id, "name": n} for n, d in named.items()]}


@router.post("/export", dependencies=[heavy], responses=says(answers.ReferenceExport))
async def export(body: ExportIn, user: PremiumUser, session: SessionDep):
    """References as BibTeX, RIS, CSL JSON or a formatted list. Missing details are reported and never filled in."""
    refs, warnings = await _references(body, user, session)
    items = None
    if body.format == "bibtex":
        text, ext, media = service.bibtex(refs), "bib", "application/x-bibtex"
    elif body.format == "csl":
        text, ext, media = (
            json.dumps(service.csl(refs), ensure_ascii=False, indent=2),
            "json",
            "application/json",
        )
    elif body.format == "ris":
        text, ext, media = (
            (await run_engine("references", {"action": "ris", "items": refs})).result["text"],
            "ris",
            "application/x-research-info-systems",
        )
    else:
        r = (await run_engine("references", {"action": "format", "items": refs, "style": body.format})).result
        text, ext, media, items = r["text"], "txt", "text/plain", r["items"]
        warnings += [f"{x['text'][:60]}: {w}" for x in items for w in x["warnings"]]
    if body.download:
        return Response(text.encode(), media_type=media + "; charset=utf-8", headers=attachment(f"references.{ext}"))
    return {"format": body.format, "count": len(refs), "text": text, "items": items, "warnings": warnings}
