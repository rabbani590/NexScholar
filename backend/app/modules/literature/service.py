"""Lookups in scholarly services through the research engine. Only search terms and identifiers are sent, never documents or user details."""  # noqa: E501

from __future__ import annotations

import asyncio
import re
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import get_project_for
from app.errors import AppError, NotFound
from app.modules.documents.engine_bridge import call, load_engine
from app.modules.documents.errors import ResearchError
from app.modules.documents.sandbox import storable

from .models import LiteratureSearch, SavedPaper

NAMES = {
    "openalex": "OpenAlex",
    "crossref": "Crossref",
    "semantic_scholar": "Semantic Scholar",
    "pubmed": "PubMed",
    "zotero": "Zotero",
}
REFERENCE_FIELDS = (
    "id",
    "type",
    "title",
    "authors",
    "year",
    "container",
    "volume",
    "issue",
    "pages",
    "publisher",
    "doi",
    "url",
)


async def _lookup(fn, *args, wait: float = 60, **kwargs):
    """The engine's client blocks and retries, so it runs in a thread and is not waited for without end."""
    try:
        return storable(await asyncio.wait_for(asyncio.to_thread(call, fn, *args, **kwargs), wait))
    except TimeoutError as exc:
        raise ResearchError(
            "service_error",
            "The literature service did not answer in time.",
            {"hint": "Try again, or choose another source. Nothing was shown to be missing."},
        ) from exc


async def search(query: str, source: str | None, limit: int, from_year: int | None) -> dict:
    load_engine()
    from integrations.search import search_papers

    r = await _lookup(search_papers, query, source, limit, from_year)
    at = datetime.now(UTC).isoformat()
    for p in r["papers"]:
        p["source_name"], p["retrieved_at"] = NAMES.get(p["source"], p["source"]), at
    return {**r, "retrieved_at": at}


async def metadata(identifier: str) -> dict:
    load_engine()
    from integrations.search import get_metadata

    r = await _lookup(get_metadata, identifier)
    return {
        **r,
        "source_name": NAMES.get(r["source"], r["source"]),
        "retrieved_at": datetime.now(UTC).isoformat(),
    }


async def verify_doi(doi: str, title=None, year=None, first_author=None) -> dict:
    load_engine()
    from phdri.citations import verify_doi as verify

    return {
        **await _lookup(verify, doi, title, year, first_author),
        "checked_at": datetime.now(UTC).isoformat(),
    }


async def verify_references(refs: list[dict]) -> dict:
    load_engine()
    from phdri.citations import as_records
    from phdri.citations import verify_references as verify

    return {
        **await _lookup(verify, call(as_records, refs), wait=240),
        "checked_at": datetime.now(UTC).isoformat(),
    }


async def zotero(library: str, api_key: str, query: str, limit: int) -> dict:
    """Read a user's own Zotero library. The key is used for this request and is not stored."""
    load_engine()
    from integrations import http
    from integrations.zotero import to_paper

    if not re.fullmatch(r"(users|groups)/\d{1,12}", library):
        raise ResearchError("invalid_input", "The library must look like users/12345 or groups/12345.")

    def read():
        items = http.get_json(
            f"https://api.zotero.org/{library}/items/top",
            {"q": query or None, "limit": limit, "itemType": "-attachment"},
            {"Zotero-API-Version": "3", "Zotero-API-Key": api_key},
            service="Zotero",
            cache=False,
        )
        return [
            to_paper(i) for i in items if i.get("data", i).get("itemType") not in ("attachment", "note", "annotation")
        ]

    at = datetime.now(UTC).isoformat()
    return {
        "papers": [{**p, "source_name": "Zotero", "retrieved_at": at} for p in await _lookup(read)],
        "retrieved_at": at,
    }


async def trends(query: str, from_year: int | None, to_year: int | None) -> dict:
    """Works per year that match a query, counted by OpenAlex."""
    load_engine()
    from integrations import http, openalex

    this = datetime.now(UTC).year
    first, last = from_year or this - 20, to_year or this
    if not 1500 <= first <= last <= this + 1:
        raise ResearchError("invalid_input", "Check the years.")

    def read():
        return http.get_json(
            f"{openalex.BASE}/works",
            {
                "search": query,
                "group_by": "publication_year",
                "filter": f"from_publication_date:{first}-01-01,to_publication_date:{last}-12-31",
            },
            openalex._headers(),
            service="OpenAlex",
        )

    r = await _lookup(read)
    found = {int(g["key"]): g["count"] for g in r.get("group_by", []) if str(g.get("key", "")).isdigit()}
    return {
        "query": query,
        "source_name": "OpenAlex",
        "retrieved_at": datetime.now(UTC).isoformat(),
        "total": (r.get("meta") or {}).get("count"),
        "per_year": [{"year": y, "count": found.get(y, 0)} for y in range(first, last + 1)],
        "current_year_incomplete": last >= this,
        "note": "Counts of works that match these words in OpenAlex. The whole literature also grew in this time, so a rise alone does not show growing interest.",  # noqa: E501
    }


# ---------- collection


async def get_paper(session: AsyncSession, user, paper_id: uuid.UUID, write: bool = False) -> SavedPaper:
    p = await session.get(SavedPaper, paper_id)
    if p is not None and p.owner_id != user.id:
        try:
            if write or p.project_id is None:
                raise NotFound("Paper")
            await get_project_for(user, p.project_id, session)
        except AppError:
            p = None
    if p is None:
        raise NotFound("Paper")
    return p


async def collection(
    session: AsyncSession, user, paper_ids: list[uuid.UUID] | None, project_id: uuid.UUID | None
) -> list[SavedPaper]:
    if paper_ids:
        return [await get_paper(session, user, i) for i in dict.fromkeys(paper_ids)]
    if project_id is None:
        return []
    await get_project_for(user, project_id, session)
    return list(
        await session.scalars(
            select(SavedPaper)
            .where(SavedPaper.project_id == project_id)
            .order_by(SavedPaper.created_at, SavedPaper.id)
            .limit(1000)
        )
    )


async def search_log(session: AsyncSession, project_id: uuid.UUID) -> list[dict]:
    """The project's searches in the form that the gap engine reads."""
    rows = await session.scalars(
        select(LiteratureSearch)
        .where(LiteratureSearch.project_id == project_id)
        .order_by(LiteratureSearch.created_at)
        .limit(200)
    )
    return [
        {
            "database": NAMES.get(x["source"], x["source"]),
            "query": s.query,
            "date": s.created_at.date().isoformat(),
            "hits": x.get("hits_returned"),
        }
        for s in rows
        for x in s.sources
        if x["status"] == "ok"
    ]


def as_reference(p: SavedPaper) -> dict:
    r = {k: p.record.get(k) for k in REFERENCE_FIELDS} | {
        "title": p.title,
        "authors": p.authors,
        "year": p.year,
        "container": p.container,
        "doi": p.doi,
    }
    return {**r, "type": r.get("type") or "article", "id": str(p.id)}


def new_paper(user, project_id, record: dict) -> SavedPaper:
    """Keep a record as it was given. Nothing that is missing gets filled in."""
    load_engine()
    from phdri.citations import normalise_doi

    record = storable(record)
    title = str(record.get("title") or "").strip()
    if not title:
        raise ResearchError("invalid_input", "A paper needs a title.")
    return SavedPaper(
        owner_id=user.id,
        project_id=project_id,
        title=title,
        authors=record.get("authors") or [],
        year=record.get("year"),
        container=record.get("container"),
        doi=normalise_doi(record.get("doi")),
        abstract=record.get("abstract"),
        source=record.get("source") or "manual",
        retrieved_at=record.pop("retrieved_at", None) or datetime.now(UTC),
        record=record,
    )


# ---------- export

_BIB = {
    "article": "article",
    "book": "book",
    "chapter": "incollection",
    "conference": "inproceedings",
    "thesis": "phdthesis",
    "webpage": "misc",
}
_CSL = {
    "article": "article-journal",
    "book": "book",
    "chapter": "chapter",
    "conference": "paper-conference",
    "thesis": "thesis",
    "webpage": "webpage",
}
_TEX = str.maketrans(
    {
        "\\": r"\textbackslash{}",
        "{": r"\{",
        "}": r"\}",
        "&": r"\&",
        "%": r"\%",
        "#": r"\#",
        "_": r"\_",
        "$": r"\$",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
)


def bibtex(refs: list[dict]) -> str:
    out, used = [], set()
    for r in refs:
        kind = _BIB.get(r["type"], "misc")
        first = (r["authors"] or [{"family": "anon"}])[0]["family"]
        word = next((w for w in re.findall(r"[A-Za-z]{4,}", r["title"] or "")), "")
        base = re.sub(r"[^A-Za-z0-9]", "", f"{first}{r['year'] or 'nd'}{word}") or "ref"
        key, n = base, 2
        while key.lower() in used:
            key, n = f"{base}{n}", n + 1
        used.add(key.lower())
        tex = lambda v: str(v).translate(_TEX)  # noqa: E731
        place = {"article": "journal", "incollection": "booktitle", "inproceedings": "booktitle"}.get(
            kind, "howpublished"
        )
        fields = {
            "title": "{" + tex(r["title"]) + "}",
            "author": " and ".join(
                ", ".join(tex(x) for x in (a.get("family"), a.get("given")) if x) for a in r["authors"]
            ),
            "year": r["year"],
            place: r["container"] and tex(r["container"]),
            "volume": r["volume"],
            "number": r["issue"],
            "pages": r["pages"] and re.sub(r"[-–—]+", "--", str(r["pages"])),
            "school" if kind == "phdthesis" else "publisher": r["publisher"] and tex(r["publisher"]),
            "doi": r["doi"],
            "url": r["url"] if not r["doi"] else None,
        }
        out.append(
            f"@{kind}{{{key},\n"
            + "".join(f"  {k} = {{{v}}},\n" for k, v in fields.items() if v not in (None, ""))
            + "}\n"
        )
    return "\n".join(out)


def csl(refs: list[dict]) -> list[dict]:
    out = []
    for r in refs:
        item = {
            "id": r["id"],
            "type": _CSL.get(r["type"], "article"),
            "title": r["title"],
            "author": [{k: v for k, v in a.items() if v} for a in r["authors"]],
            "issued": {"date-parts": [[r["year"]]]} if r["year"] else None,
            "container-title": r["container"],
            "volume": r["volume"],
            "issue": r["issue"],
            "page": r["pages"],
            "publisher": r["publisher"],
            "DOI": r["doi"],
            "URL": r["url"],
        }
        out.append({k: v for k, v in item.items() if v not in (None, "", [])})
    return out
