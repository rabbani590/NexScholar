"""Finding, ranking and assessing journals."""

from __future__ import annotations

from app.modules.documents.engine_bridge import call, load_engine
from app.modules.documents.sandbox import storable

from .models import JournalCandidate, JournalSearch

LABELS = {
    "publisher": "Publisher", "issn": "ISSN", "website": "Website", "country": "Country", "works": "Articles in OpenAlex", "last_year": "Newest article",
    "topics": "Topics of its articles", "model": "Publication model", "apc": "Article charge", "crossref": "Crossref registration", "doaj": "DOAJ", "subjects": "Subjects",
    "scope_page": "Aims and scope", "guidelines": "Author guidelines", "licence": "Licence", "review": "Peer review", "weeks": "Weeks to publication", "languages": "Languages",
    "apc_doaj": "Article charge",
}
DISCLAIMER = ("Facts were read from the named services on the dates shown and can change. Impact factors and coverage by Scopus or Web of Science are not shown, "
              "because they have no open source: check them on their own sites. Nothing here predicts acceptance.")


def rank(search: JournalSearch, rows: list[JournalCandidate]) -> None:
    """Words that the manuscript shares with the scope. The score is about words, never about quality."""
    load_engine()
    from phdri.journals import match

    text = "\n".join([search.title, search.abstract, "; ".join(search.keywords), search.domain, search.methodology, search.contribution])
    for r in rows:
        r.overlap, r.shared_terms = None, []
    usable = [{"name": str(i), "scope": r.scope} for i, r in enumerate(rows)]
    if not usable:
        return
    for x in call(match, text, usable)["ranking"]:
        rows[int(x["journal"])].overlap, rows[int(x["journal"])].shared_terms = x["overlap_score"], x["shared_terms"]


def assess(row: JournalCandidate) -> None:
    load_engine()
    from phdri.journals import assess as weigh

    row.assessment = storable(call(weigh, {"journal": row.name, "issn": row.issn, "checks": [{k: v for k, v in c.items() if k != "by"} for c in row.checks]}))


def questions() -> list[dict]:
    load_engine()
    from phdri.journals import CHECKS

    return [{"id": k, "question": q, "concern": bad, "where": where} for k, (q, bad, _, where) in CHECKS.items()]


def show(value) -> str:
    if isinstance(value, dict):
        if "usd" in value:
            return f"USD {value['usd']:,}" + "".join(f", {p.get('price')} {p.get('currency')}" for p in value.get("prices") or [] if p.get("currency") != "USD")
        return ", ".join(f"{v:,} DOIs" if k == "dois" and v is not None else str(v) for k, v in value.items() if v not in (None, ""))
    return ", ".join(map(str, value)) if isinstance(value, list) else str(value)


def _cell(x) -> str:
    return " ".join(str(x).split()).replace("|", "\\|")


def report(search: JournalSearch, rows: list[JournalCandidate]) -> str:
    out = [f"# Journals for: {_cell(search.title)}", "", f"Search words sent to OpenAlex: {_cell(search.query)}", "", DISCLAIMER, ""]
    for r in rows:
        out += [f"## {_cell(r.name)}", ""]
        out += [f"Shared words with the manuscript: {', '.join(r.shared_terms) or 'none'}." + (f" You cite it {r.cited_here} times." if r.cited_here else ""), ""]
        out += ["| Fact | Value | Source | Read on |", "|---|---|---|---|"]
        out += [f"| {LABELS.get(f['id'], f['id'])} | {_cell(show(f['value']))} | {f['source']}: {f['url']} | {f['retrieved_at'][:10]} |" for f in r.facts] + [""]
        out += [f"- Warning: {_cell(w['text'])} ({w['source']}, {w['retrieved_at'][:10]})" for w in r.warnings] + ([""] if r.warnings else [])
        if r.assessment:
            out += [f"Check of the journal: {r.assessment['verdict'].replace('_', ' ')}, {r.assessment['checks_completed']} checks answered.", ""]
        if r.ai_fit:
            out += ["AI assessment of fit, to be checked against recent issues:", "", *[f"- For: {_cell(x)}" for x in r.ai_fit["for"]], *[f"- Against: {_cell(x)}" for x in r.ai_fit["against"]], ""]
        if r.note:
            out += [f"Researcher's note: {_cell(r.note)}", ""]
    return "\n".join(out)
