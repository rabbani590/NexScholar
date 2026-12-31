"""Facts about journals from OpenAlex, DOAJ and Crossref. Each fact keeps its source and the day it was read.

What a service does not say stays unknown. Impact factors, Scopus and Web of Science are not read, because they have no open
source; the researcher checks them there and records the answer.
"""

from __future__ import annotations

from datetime import UTC, datetime
from urllib.parse import quote

from app.modules.documents.errors import ResearchError
from app.modules.literature.service import _lookup

OPENALEX, DOAJ = "https://api.openalex.org", "https://doaj.org/api/search/journals"


def _now() -> str:
    return datetime.now(UTC).isoformat()


async def _get(url: str, params: dict, service: str) -> dict:
    from app.modules.documents.engine_bridge import load_engine

    load_engine()
    from integrations import http, openalex

    return await _lookup(http.get_json, url, params, openalex._headers() if service == "OpenAlex" else None, service)


async def publishing(query: str) -> tuple[list[dict], list[dict]]:
    """Journals in which works that match the words appeared, and some of these works."""
    base = {"search": query, "filter": "type:article,primary_location.source.type:journal"}
    groups = await _get(f"{OPENALEX}/works", {**base, "group_by": "primary_location.source.id"}, "OpenAlex")
    found = [{"id": str(g["key"]).rsplit("/", 1)[-1], "name": g.get("key_display_name"), "count": g["count"]}
             for g in groups.get("group_by", []) if str(g.get("key", "")).rsplit("/", 1)[-1].startswith("S")]
    works = (await _get(f"{OPENALEX}/works", {**base, "per_page": 100}, "OpenAlex")).get("results", [])
    papers = []
    for w in works:
        src = ((w.get("primary_location") or {}).get("source") or {}).get("id")
        if src and w.get("title"):
            papers.append({"source_id": src.rsplit("/", 1)[-1], "title": w["title"][:500], "year": w.get("publication_year"),
                           "doi": (w.get("doi") or "").removeprefix("https://doi.org/") or None})
    return found, papers


async def source(source_id: str) -> dict:
    return await _get(f"{OPENALEX}/sources/{quote(source_id, safe='')}", {}, "OpenAlex")


async def by_issn(issn: str) -> dict:
    return await _get(f"{OPENALEX}/sources/issn:{quote(issn, safe='')}", {}, "OpenAlex")


async def by_name(name: str) -> dict | None:
    r = await _get(f"{OPENALEX}/sources", {"search": name, "filter": "type:journal", "per_page": 5}, "OpenAlex")
    same = " ".join(name.lower().split())
    return next((x for x in r.get("results", []) if " ".join((x.get("display_name") or "").lower().split()) == same), None)


async def retracted(source_id: str) -> int | None:
    r = await _get(f"{OPENALEX}/works", {"filter": f"primary_location.source.id:{source_id},is_retracted:true", "per_page": 1}, "OpenAlex")
    return (r.get("meta") or {}).get("count")


async def doaj(issn: str) -> dict | None:
    r = await _get(f"{DOAJ}/issn:{quote(issn, safe='')}", {}, "DOAJ")
    return next(iter(r.get("results") or []), None)


async def crossref(issn: str) -> dict | None:
    from app.modules.documents.engine_bridge import load_engine

    load_engine()
    from integrations.crossref import journal

    return await _lookup(journal, issn)


def _web(url) -> str | None:
    return url if isinstance(url, str) and url.startswith(("https://", "http://")) else None


async def describe(raw: dict, log: list[dict]) -> dict:
    """Everything the open services say about one journal. A service that does not answer is named, not guessed over."""
    sid, at = str(raw.get("id", "")).rsplit("/", 1)[-1], _now()
    link, facts, warnings, checks = f"https://openalex.org/{sid}", [], [], []

    def fact(id_, value, source_, url, when=None):
        if value not in (None, "", []):
            facts.append({"id": id_, "value": value, "source": source_, "url": url, "retrieved_at": when or _now()})

    issn = raw.get("issn_l")
    fact("publisher", raw.get("host_organization_name"), "OpenAlex", link, at)
    fact("issn", [i for i in raw.get("issn") or [] if i], "OpenAlex", link, at)
    fact("website", _web(raw.get("homepage_url")), "OpenAlex", link, at)
    fact("country", raw.get("country_code"), "OpenAlex", link, at)
    fact("works", raw.get("works_count"), "OpenAlex", link, at)
    fact("last_year", raw.get("last_publication_year"), "OpenAlex", link, at)
    topics = [t["display_name"] for t in raw.get("topics") or [] if t.get("display_name")][:15]
    fact("topics", topics, "OpenAlex", link, at)
    if raw.get("is_oa") is not None:
        fact("model", "Open access: every article is free to read" if raw["is_oa"] else "Subscription or hybrid", "OpenAlex", link, at)
    if raw.get("apc_usd") is not None:
        fact("apc", {"usd": raw["apc_usd"], "prices": (raw.get("apc_prices") or [])[:4]}, "OpenAlex", link, at)

    async def ask(service, call, *args):
        try:
            answer = await call(*args)
            log.append({"service": service, "about": raw.get("display_name"), "at": _now(), "status": "ok"})
            return answer
        except ResearchError as exc:
            if exc.code == "not_found":
                log.append({"service": service, "about": raw.get("display_name"), "at": _now(), "status": "not found"})
                return False
            log.append({"service": service, "about": raw.get("display_name"), "at": _now(), "status": exc.code})
            return None

    keywords: list[str] = []
    if issn:
        reg = await ask("Crossref", crossref, issn)
        if reg:
            fact("crossref", {"title": reg.get("title"), "publisher": reg.get("publisher"), "dois": reg.get("dois")}, "Crossref",
                 f"https://api.crossref.org/journals/{issn}")
        d = await ask("DOAJ", doaj, issn)
        if d:
            b, page, day = d.get("bibjson") or {}, f"https://doaj.org/toc/{d.get('id') or issn}", _now()[:10]
            ref, apc = b.get("ref") or {}, b.get("apc") or {}
            keywords = [k for k in b.get("keywords") or [] if isinstance(k, str)] + [s["term"] for s in b.get("subject") or [] if s.get("term")]
            fact("doaj", "Listed", "DOAJ", page)
            fact("subjects", keywords[:15], "DOAJ", page)
            fact("scope_page", _web(ref.get("aims_scope")), "DOAJ", page)
            fact("guidelines", _web(ref.get("author_instructions")), "DOAJ", page)
            fact("licence", [x["type"] for x in b.get("license") or [] if x.get("type")], "DOAJ", page)
            fact("review", (b.get("editorial") or {}).get("review_process"), "DOAJ", page)
            fact("weeks", b.get("publication_time_weeks"), "DOAJ", page)
            fact("languages", b.get("language"), "DOAJ", page)
            if apc.get("has_apc") is not None:
                fact("apc_doaj", [f"{x.get('price')} {x.get('currency')}" for x in apc.get("max") or []] or ("Has a charge" if apc["has_apc"] else "No charge"), "DOAJ", page)
                checks.append({"id": "fees_transparent", "answer": "yes", "source": _web(apc.get("url")) or page, "checked_on": day, "note": "Fee information is recorded in DOAJ."})
            checks.append({"id": "doaj_listed", "answer": "yes", "source": page, "checked_on": day})
            if (b.get("editorial") or {}).get("review_process"):
                checks.append({"id": "peer_review_described", "answer": "yes", "source": _web((b["editorial"]).get("review_url")) or page, "checked_on": day})
            if (b.get("preservation") or {}).get("has_preservation"):
                checks.append({"id": "archive_policy", "answer": "yes", "source": page, "checked_on": day})
        elif d is None and raw.get("is_in_doaj"):
            fact("doaj", "Listed, according to OpenAlex", "OpenAlex", link)
    else:
        warnings.append({"kind": "no_issn", "text": "OpenAlex has no ISSN for this journal.", "source": "OpenAlex", "url": link, "retrieved_at": at})
    n = await ask("OpenAlex", retracted, sid)
    if n:
        warnings.append({"kind": "retractions", "text": f"{n:,} of its articles are marked as retracted in OpenAlex. Large journals have some; look at the reasons.",
                         "source": "OpenAlex", "url": f"https://openalex.org/works?filter=primary_location.source.id:{sid},is_retracted:true", "retrieved_at": _now()})
    last = raw.get("last_publication_year")
    if last and last < datetime.now(UTC).year - 1:
        warnings.append({"kind": "inactive", "text": f"The newest article in OpenAlex is from {last}. The journal may have stopped.", "source": "OpenAlex", "url": link, "retrieved_at": at})
    return {"name": (raw.get("display_name") or "")[:500], "issn": issn, "facts": facts, "warnings": warnings, "checks": checks,
            "scope": "; ".join(dict.fromkeys(topics + keywords)), "source_id": sid}
