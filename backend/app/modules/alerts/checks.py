"""One check of a watch: a few lookups in OpenAlex and Crossref, which both publish their metadata for reuse.

Only the words of a topic, or DOIs, are sent. The engine's client keeps the pause between requests and obeys Retry-After. Its
week-long cache is not used here, because old answers would hide the news.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from app.modules.documents.engine_bridge import load_engine
from app.modules.literature.service import _lookup

OVERLAP = 30  # days read again on each check, because services list many works days or weeks after they appear
RETRACTING = ("retract", "withdraw", "removal")


def _apis():
    load_engine()
    from integrations import crossref, http, openalex

    def works(**params):
        return http.get_json(f"{openalex.BASE}/works", params, openalex._headers(), service="OpenAlex", cache=False)

    return http, openalex, crossref, works


def _item(kind: str, key: str, title: str, url: str, detail: str = "", source: str = "OpenAlex", paper: dict | None = None, doi: str | None = None) -> dict:
    return {"doi": doi, "kind": kind, "key": f"{kind}:{key}"[:400], "title": (title or "Untitled")[:2000], "detail": detail[:2000], "source_name": source, "source_url": url, "paper": paper}


def _papers(openalex, reply: dict, kind: str) -> list[dict]:
    out = []
    for w in reply["results"]:
        if not (w.get("title") or w.get("display_name")):
            continue
        p = openalex.to_paper(w)
        page = p["id"] or (f"https://doi.org/{p['doi']}" if p["doi"] else None)
        if not page:
            continue  # news without a source is not shown
        names = [a["family"] for a in p["authors"][:3]]
        detail = ". ".join(x for x in (", ".join(names) + (" and others" if len(p["authors"]) > 3 else ""), p["container"] or "", w.get("publication_date") or "") if x)
        out.append(_item(kind, p["doi"] or page, p["title"], page, detail, paper={**p, "authors": p["authors"][:50], "abstract": (p["abstract"] or "")[:10_000] or None}))
    return out


async def topic(query: str, wants: list[str], since: date, today: date, emerging_due: bool) -> tuple[list[dict], dict]:
    _, openalex, _, works = _apis()
    out, state = [], {}
    for want, only in (("paper", "type:article|review|preprint|book|book-chapter|dissertation"), ("dataset", "type:dataset")):
        if want in wants:
            r = await _lookup(works, search=query, filter=f"from_publication_date:{since},to_publication_date:{today},{only}", per_page=25)
            out += _papers(openalex, r, want)
            state[f"{want}_matches"], state[f"{want}_shown"] = (r.get("meta") or {}).get("count"), len(r["results"])
    if "emerging" in wants and emerging_due:
        out += await _emerging(works, query, today)
        state["emerging_on"] = today.isoformat()
    return out, state


async def _emerging(works, query: str, today: date) -> list[dict]:
    """Topics whose share among the works on this subject grew by half or more from one year to the next."""
    # The latest two months are left out, because their works are still being listed.
    end = today - timedelta(days=60)
    mid, start = end - timedelta(days=365), end - timedelta(days=730)

    async def count(a, b):
        r = await _lookup(works, search=query, filter=f"from_publication_date:{a},to_publication_date:{b}", group_by="topics.id")
        return (r.get("meta") or {}).get("count") or 0, {g["key"]: (g.get("key_display_name") or g["key"], g["count"]) for g in r.get("group_by", [])}

    (total, now), (before_total, before) = await count(mid + timedelta(days=1), end), await count(start, mid)
    if total < 50 or before_total < 50:
        return []  # too few works for a trend
    out = []
    for key, (name, n) in now.items():
        # A topic that is missing in the earlier list had at most the smallest count shown there.
        old = before[key][1] if key in before else min((c for _, c in before.values()), default=0) if len(before) >= 200 else 0
        a, b = n / total, old / before_total
        if n >= 10 and a >= 1.5 * b and n - old * total / before_total >= 8:
            out.append((a - b, _item("emerging", f"{key.rsplit('/', 1)[-1]}:{today.year}", name, key if key.startswith("https://") else f"https://openalex.org/{key}",
                                     f"{n} of {total} works about “{query}” from {mid + timedelta(days=1)} to {end} have this topic, against {old} of {before_total} in the year before. A larger share is a hint and no proof of growing interest.")))
    return [x for _, x in sorted(out, key=lambda x: -x[0])[:5]]


def _notices(record: dict, name: str) -> list[dict]:
    out = []
    for n in record.get("notices") or []:
        kind = "retraction" if any(w in n["type"].lower() for w in RETRACTING) else "correction"
        at = n["doi"] or record["doi"]
        out.append(_item(kind, f"{record['doi']}:{n['type']}:{n['doi'] or ''}", name or record["title"], f"https://doi.org/{at}",
                         f"{n['type'].replace('_', ' ').replace('-', ' ').capitalize()} recorded{' on ' + n['date'] if n['date'] else ''} for {record['doi']}.", "Crossref", doi=record["doi"]))
    if record.get("retracted") and not any(x["kind"] == "retraction" for x in out):
        out.append(_item("retraction", f"{record['doi']}:title", name or record["title"], f"https://doi.org/{record['doi']}", f"The title of {record['doi']} is marked as retracted or withdrawn.", "Crossref", doi=record["doi"]))
    return out


async def notices(names: dict[str, str]) -> tuple[list[dict], dict]:
    """Corrections and retractions of these DOIs. ``names`` gives the title that the person knows each one by."""
    http, openalex, crossref, works = _apis()
    dois = [d for d in names if not set(d) & {",", "|", " "}]  # these signs would break the list
    out, found = [], set()
    for i in range(0, len(dois), 40):
        part = dois[i:i + 40]
        r = await _lookup(http.get_json, f"{crossref.BASE}/works", crossref._params(filter=",".join(f"doi:{d}" for d in part), rows=len(part)), service="Crossref", cache=False)
        for m in r["message"]["items"]:
            p = crossref.to_paper(m)
            if p["doi"] in names:
                found.add(p["doi"])
                out += _notices(p, names[p["doi"]])
    gone = {x["doi"] for x in out if x["kind"] == "retraction"}
    for i in range(0, len(dois), 80):
        part = dois[i:i + 80]
        r = await _lookup(works, filter="doi:" + "|".join(part), per_page=len(part))
        for w in r["results"]:
            p = openalex.to_paper(w)
            if p["doi"] in names:
                found.add(p["doi"])
                if p["retracted"] and p["doi"] not in gone:
                    out.append(_item("retraction", f"{p['doi']}:openalex", names[p["doi"]] or p["title"], p["id"] or f"https://doi.org/{p['doi']}", f"OpenAlex marks {p['doi']} as retracted. Crossref lists no notice, so check the page of the publisher.", doi=p["doi"]))
    return out, {"dois": len(names), "found": len(found)}


async def paper(doi: str, name: str, wants: list[str], since: date) -> tuple[list[dict], dict]:
    http, openalex, _, works = _apis()
    out, state = [], {}
    if "citation" in wants:
        w = await _lookup(http.get_json, f"{openalex.BASE}/works/https://doi.org/{doi}", {}, openalex._headers(), service="OpenAlex", cache=False)
        r = await _lookup(works, filter=f"cites:{w['id'].rsplit('/', 1)[-1]},from_publication_date:{since}", sort="publication_date:desc", per_page=50)
        out += _papers(openalex, r, "citation")
        state |= {"cited_by": w.get("cited_by_count"), "title": http.plain(w.get("title")), "citation_matches": (r.get("meta") or {}).get("count"), "citation_shown": len(r["results"])}
    if "notice" in wants:
        found, more = await notices({doi: name if name != doi else ""})
        out, state = out + found, state | more
    return out, state


def now() -> datetime:
    return datetime.now(UTC)
