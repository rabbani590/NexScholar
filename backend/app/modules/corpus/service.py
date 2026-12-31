"""Collections of papers and what each paper reports. The V2 analyses start from ``studies``."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import get_project_for
from app.errors import AppError, NotFound
from app.modules.documents import service as documents
from app.modules.documents.config import research_settings
from app.modules.documents.models import Document
from app.modules.documents.sandbox import run_engine
from app.modules.documents.validation import DATASETS, IMAGES
from app.modules.jobs.service import each
from app.modules.literature.models import SavedPaper
from app.security import audit

from . import coding
from .models import CollectionItem, PaperCollection, StudyProfile

MAX_ITEMS = 200
# Failures that every further paper would meet as well.
STOP = {"job_cost_limit", "ai_budget_exceeded", "ai_not_configured", "ai_rate_limited", "not_configured"}
DESIGN_TYPES = {  # words in the engine's design names -> class of paper
    "meta-analysis": "meta_analysis", "systematic review": "review", "review": "review", "qualitative": "empirical_qualitative",
    "interview": "empirical_qualitative", "ethnograph": "empirical_qualitative", "grounded": "empirical_qualitative",
    "mixed": "mixed_methods", "case study": "case_study", "random": "experimental", "experiment": "experimental",
    "simulation": "computational", "machine learning": "computational", "survey": "empirical_quantitative",
    "cross-sectional": "empirical_quantitative", "cohort": "empirical_quantitative", "longitudinal": "empirical_quantitative",
}


async def get_collection(session: AsyncSession, user, collection_id: uuid.UUID, write: bool = False) -> PaperCollection:
    row = await session.get(PaperCollection, collection_id)
    if row is None:
        raise NotFound("Collection")
    if row.project_id is None:
        if row.owner_id != user.id:
            raise NotFound("Collection")
        return row
    try:
        await get_project_for(user, row.project_id, session, write=write)
    except NotFound:
        raise NotFound("Collection") from None
    return row


async def members(session: AsyncSession, collection_id: uuid.UUID) -> list[tuple[CollectionItem, Document | None, SavedPaper | None]]:  # noqa: E501
    rows = await session.execute(
        select(CollectionItem, Document, SavedPaper)
        .outerjoin(Document, Document.id == CollectionItem.document_id)
        .outerjoin(SavedPaper, SavedPaper.id == CollectionItem.paper_id)
        .where(CollectionItem.collection_id == collection_id)
        .order_by(CollectionItem.created_at, CollectionItem.id)
    )
    return [tuple(r) for r in rows]


async def profiles(session: AsyncSession, items) -> dict[uuid.UUID, StudyProfile]:
    """By item. The reading of the file wins over the reading of the abstract."""
    docs, papers = [d.id for _, d, _ in items if d], [p.id for _, _, p in items if p]
    found = list(await session.scalars(select(StudyProfile).where(
        StudyProfile.document_id.in_(docs) | StudyProfile.paper_id.in_(papers))))
    by_doc = {r.document_id: r for r in found if r.document_id}
    by_paper = {r.paper_id: r for r in found if r.paper_id}
    out = {i.id: (d and by_doc.get(d.id)) or (p and by_paper.get(p.id)) for i, d, p in items}
    return {k: v for k, v in out.items() if v}


async def add(session: AsyncSession, user, col: PaperCollection, document_ids: list[uuid.UUID],
              paper_ids: list[uuid.UUID]) -> dict[str, Any]:
    """Add sources, and join a file with the record that has the same DOI. The caller commits."""
    from app.modules.literature.service import get_paper

    await session.execute(select(PaperCollection.id).where(PaperCollection.id == col.id).with_for_update())
    items = await members(session, col.id)
    have_docs, have_papers = {d.id for _, d, _ in items if d}, {p.id for _, _, p in items if p}
    hashes = {d.sha256: d for _, d, _ in items if d}
    dois = {p.doi: i for i, _, p in items if p and p.doi}
    added, skipped = [], []

    def belongs(source, name) -> None:
        # A shared collection may only hold what its project already shares.
        if col.project_id and source.project_id != col.project_id:
            if source.project_id is not None or source.owner_id != user.id:
                raise AppError(409, "other_project", f"'{name}' belongs to another project.")
            source.project_id = col.project_id

    for i in dict.fromkeys(paper_ids):
        p = await get_paper(session, user, i)
        belongs(p, p.title)
        if p.id in have_papers or (p.doi and p.doi in dois):
            skipped.append({"id": str(p.id), "title": p.title, "reason": "already in the collection"})
            continue
        row = CollectionItem(collection_id=col.id, paper_id=p.id)
        session.add(row)
        added.append(row)
        if p.doi:
            dois[p.doi] = row
    for i in dict.fromkeys(document_ids):
        d = await documents.get_document(session, user, i)
        if d.ext in DATASETS or d.ext in IMAGES:
            skipped.append({"id": str(d.id), "title": d.filename, "reason": "not a paper"})
            continue
        belongs(d, d.filename)
        if d.id in have_docs or d.sha256 in hashes:
            skipped.append({"id": str(d.id), "title": d.filename, "reason": "the same file is already in the collection"})
            continue
        hashes[d.sha256] = d
        row = CollectionItem(collection_id=col.id, document_id=d.id)
        session.add(row)
        added.append(row)
    if len(items) + len(added) > MAX_ITEMS:
        raise AppError(422, "collection_full", f"A collection can hold {MAX_ITEMS} papers.")
    await session.flush()
    return {"added": len(added), "skipped": skipped}


def paper_type(designs: list[str]) -> str:
    for d in designs:
        for word, kind in DESIGN_TYPES.items():
            if word in d.lower():
                return kind
    return "other"


async def _read(session: AsyncSession, doc: Document | None, paper: SavedPaper | None) -> tuple[dict, str, list[dict]]:
    """The engine's draft of one paper: (data, basis, pages)."""
    if doc:
        content = await documents.get_content(session, doc)
        name, blob, basis, pages = "file" + doc.ext, await documents.get_bytes(doc), "full_text", content.pages
        slow = doc.used_ocr
    else:
        text = f"{paper.title}\n\nAbstract\n{paper.abstract}\n"
        name, blob, basis, slow = "paper.txt", text.encode(), "abstract", False
        pages = [{"page": None, "text": f"{paper.title}\n{paper.abstract}"}]
    r = (await run_engine("study", {"file": name}, {name: blob},
                          timeout=research_settings().sandbox_ocr_timeout_s if slow else None)).result
    study, rec = r["study"], r["record"]
    extra = {
        "title": study.get("title"), "doi": study.get("doi"), "year": study.get("year"),
        "sample_size": study.get("sample_size"), "topics": coding._terms(r["keywords"]),
        "paper_type": paper_type(study.get("method") or []), "abstract": rec["abstract"],
        "sample_sizes": rec["sample_sizes"], "dataset_mentions": rec["datasets"], "data_links": rec["data_links"],
        "theory_mentions": study.get("theory_mentions") or [], "warnings": rec["warnings"],
    }
    data = {**{v: study.get(v) or [] for v in coding.VALUES}, **{f: study.get(f) or [] for f in coding.FIELDS}, **extra}
    return data, basis, pages


async def read_item(ctx, item_id: uuid.UUID, use_ai: bool, again: bool = False) -> str:
    """Make or renew the profile of one item. Returns 'read', 'kept' or 'no_text'."""
    async with ctx.session() as s:
        row = (await s.execute(
            select(CollectionItem, Document, SavedPaper).outerjoin(Document, Document.id == CollectionItem.document_id)
            .outerjoin(SavedPaper, SavedPaper.id == CollectionItem.paper_id).where(CollectionItem.id == item_id)
        )).first()
        if row is None:
            return "kept"
        _, doc, paper = row
        where = StudyProfile.document_id == doc.id if doc else StudyProfile.paper_id == paper.id
        old = await s.scalar(select(StudyProfile).where(where))
        # A reader's corrections are never overwritten by a machine, unless they ask for a fresh reading.
        if old and not again and (old.checked_by or old.origin == "ai" or not use_ai):
            return "kept"
        if doc is None and not (paper.abstract or "").strip():
            return "no_text"
        data, basis, pages = await _read(s, doc, paper)
        if use_ai:
            await audit(s, ctx.user_id, "document.sent_to_ai", (doc or paper).id, {"purpose": "paper_coding"})
        await s.commit()
    origin, model, lost = "draft", None, 0
    if use_ai:
        text, cut = coding.paged_text(pages)
        answer = await ctx.ask(
            system=coding.SYSTEM, tier="standard", skill_id="03-paper-analysis", purpose="paper_coding",
            output_schema=coding.SCHEMA, max_tokens=6000,
            messages=[{"role": "user", "content": f"<paper>\n{text}\n</paper>\n\nCode this paper."}],
        )
        if answer.data is None:
            raise AppError(502, "ai_bad_output", "The paper could not be coded: the answer was cut off.")
        coded, lost = coding.checked(answer.data, pages)
        data = {**data, **coded}
        if cut:
            data["warnings"] = [*data["warnings"], f"Only the first {coding.LIMIT:,} characters were read by the AI."]
        origin, model = "ai", answer.model
    async with ctx.session() as s:
        row = await s.scalar(select(StudyProfile).where(where)) or StudyProfile(
            document_id=doc.id if doc else None, paper_id=None if doc else paper.id)
        row.data, row.basis, row.origin, row.model, row.quotes_rejected = data, basis, origin, model, lost
        row.checked_by = row.checked_at = None
        s.add(row)
        await s.flush()
        await _join_same_work(s, item_id, data.get("doi"))
        await s.commit()
    return "read"


async def _join_same_work(session: AsyncSession, item_id: uuid.UUID, doi: str | None) -> None:
    """A file and a literature record with one DOI are one paper."""
    from app.modules.documents.engine_bridge import call, load_engine

    item = await session.get(CollectionItem, item_id)
    if item is None or not doi or item.paper_id or not item.document_id:
        return
    load_engine()
    from phdri.citations import normalise_doi

    doi = call(normalise_doi, doi)
    twin = await session.scalar(
        select(CollectionItem).join(SavedPaper, SavedPaper.id == CollectionItem.paper_id)
        .where(CollectionItem.collection_id == item.collection_id, SavedPaper.doi == doi,
               CollectionItem.document_id.is_(None)).limit(1).with_for_update(of=CollectionItem))
    if twin is None:
        return
    paper_id = twin.paper_id
    await session.execute(delete(CollectionItem).where(CollectionItem.id == twin.id))
    item.paper_id = paper_id


async def read_collection(ctx, collection_id: uuid.UUID, use_ai: bool, again: bool = False, first: int = 0,
                          of: int | None = None) -> dict[str, Any]:
    """Read every paper that has no profile yet, two at a time. One bad file does not stop the rest."""
    async with ctx.session() as s:
        items = await members(s, collection_id)
    names = {i.id: (d.title or d.filename) if d else p.title for i, d, p in items}
    count, failures, done = {"read": 0, "kept": 0, "no_text": 0}, [], 0
    total = of or len(items)

    async def one(item_id):
        nonlocal done
        try:
            count[await read_item(ctx, item_id, use_ai, again)] += 1
        except AppError as exc:
            if exc.code in STOP:
                raise
            failures.append({"item_id": str(item_id), "title": names[item_id], "code": exc.code, "message": exc.message})
        done += 1
        await ctx.progress(first + done, total, f"Reading papers: {names[item_id]}")

    await each([i.id for i, _, _ in items], one, 2)
    return {**count, "failures": failures}


def describe(item: CollectionItem, doc: Document | None, paper: SavedPaper | None, prof: StudyProfile | None) -> dict:
    """One paper for a list or an analysis. Bibliographic details come from the literature record where there is one."""
    d = prof.data if prof else {}
    return {
        "id": str(item.id), "document_id": str(doc.id) if doc else None, "paper_id": str(paper.id) if paper else None,
        "title": (paper.title if paper else None) or d.get("title") or (doc.title or doc.filename if doc else None),
        "authors": paper.authors if paper else [], "year": (paper.year if paper else None) or d.get("year"),
        "container": paper.container if paper else None, "doi": (paper.doi if paper else None) or d.get("doi"),
        "doi_status": paper.doi_status if paper else None, "source": paper.source if paper else "file",
        "retracted": bool(paper and (paper.doi_status == "retracted" or paper.record.get("retracted"))),
        "document_status": doc.status if doc else None, "file": doc.filename if doc else None,
        "tags": paper.tags if paper else [],
        "profile": None if prof is None else {
            "id": str(prof.id), "origin": prof.origin, "basis": prof.basis, "model": prof.model,
            "quotes_rejected": prof.quotes_rejected, "checked_by": prof.checked_by,
            "checked_at": prof.checked_at, "read_at": prof.updated_at, **d,
        },
    }


async def studies(session: AsyncSession, collection_id: uuid.UUID) -> list[dict]:
    items = await members(session, collection_id)
    found = await profiles(session, items)
    return [describe(i, d, p, found.get(i.id)) for i, d, p in items]


def as_evidence(rows: list[dict], question: str = "", search_log: list | None = None, expected: dict | None = None,
                targeted: list | None = None) -> dict:
    """The engine's coding sheet (schema gap-evidence) of papers that have a profile."""
    out = []
    for r in rows:
        p = r["profile"]
        if not p:
            continue
        out.append({
            "id": r["id"], "title": r["title"], "year": r["year"], "doi": r["doi"], "file": r["file"],
            "checked_by": p["checked_by"], "sample_size": p.get("sample_size"),
            **{v: p.get(v) or [] for v in coding.VALUES},
            **{f: [{k: v for k, v in x.items() if v is not None} for x in p.get(f) or []] for f in coding.FIELDS},
        })
    return {"question": question, "expected": expected or {}, "search_log": search_log or [],
            "targeted_searches": targeted or [], "failures": [], "studies": out}


async def mark_checked(session: AsyncSession, user, prof: StudyProfile, changes: dict) -> None:
    prof.data = {**prof.data, **changes}
    prof.checked_by, prof.checked_at = user.name, datetime.now(UTC)


async def count_unread(session: AsyncSession, collection_id: uuid.UUID, use_ai: bool, again: bool) -> int:
    items = await members(session, collection_id)
    if again:
        return len(items)
    found = await profiles(session, items)
    return sum(1 for i, _, _ in items if (p := found.get(i.id)) is None or (use_ai and p.origin != "ai" and not p.checked_by))


async def size(session: AsyncSession, collection_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    rows = await session.execute(select(CollectionItem.collection_id, func.count()).where(
        CollectionItem.collection_id.in_(collection_ids)).group_by(CollectionItem.collection_id))
    return dict(rows.all())
