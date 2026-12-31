"""The evidence record of a project: what stands behind each claim, who confirmed it and what speaks against it.

The rules are the engine's own (phdri.evidence). A program finds words and compares numbers. Only a named person can confirm that a
source supports a claim, and nothing here makes a claim true.
"""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime

from sqlalchemy import Integer, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.errors import AppError, NotFound
from app.models import Project, User
from app.modules.agents.models import TeamRun, TeamTask
from app.modules.corpus.models import CollectionItem
from app.modules.documents.engine_bridge import call, load_engine
from app.modules.documents.models import Document, DocumentContent
from app.modules.gaps.models import GapAnalysis, ResearchGap
from app.modules.projects.models import Finding, Reference
from app.modules.projects.service import reference_records
from app.modules.proposals.models import Proposal, ProposalSection
from app.modules.statistics.models import StatisticsRun
from app.modules.thesis.models import Chapter

from .models import EvidenceClaim, EvidenceLink

MOST = 2000
KINDS = {"chapter": "Thesis chapter", "proposal": "Proposal", "gaps": "Research gaps", "finding": "Finding", "team": "AI Research Team report"}
now = lambda: datetime.now(UTC).isoformat(timespec="seconds")  # noqa: E731


def engine():
    load_engine()
    from phdri import evidence

    return evidence


def flat(text: str) -> str:
    return engine().flat(text)


# ---------- reading


async def load(session: AsyncSession, project_id: uuid.UUID) -> tuple[list[EvidenceClaim], dict[uuid.UUID, list[EvidenceLink]], dict[uuid.UUID, Reference]]:
    claims = list(await session.scalars(select(EvidenceClaim).where(EvidenceClaim.project_id == project_id)))
    claims.sort(key=lambda c: int(c.label[1:]))
    links: dict = {c.id: [] for c in claims}
    for x in await session.scalars(select(EvidenceLink).join(EvidenceClaim, EvidenceClaim.id == EvidenceLink.claim_id).where(EvidenceClaim.project_id == project_id).order_by(EvidenceLink.created_at, EvidenceLink.id)):
        links[x.claim_id].append(x)
    refs = {r.id: r for r in await session.scalars(select(Reference).where(Reference.project_id == project_id))}
    return claims, links, refs


def _as_engine(c: EvidenceClaim, links: list[EvidenceLink]) -> dict:
    return {"id": c.label, "text": c.text, "class": c.kind, "origin": c.origin, "confidence": c.confidence, "why": c.why, "opposing_search": c.opposing_search, "based_on": c.based_on, "confirmations": c.confirmations, "history": c.history,
            "evidence": [{"source": str(x.id), "relation": x.relation, "page": x.page or None, "quote": x.quote or None, "location": {"status": x.location, "found_on": x.found_on}} for x in links]}


def rows(claims, links, refs) -> list[dict]:
    """Every claim with its standing, worked out by the engine from evidence, checks and confirmations."""
    e = engine()
    status = {x.id: refs[x.reference_id].verification_status if x.reference_id in refs else "not_checked" for xs in links.values() for x in xs}
    d = {"sources": [{"id": str(x.id), "citation": x.citation, "check": {"status": status[x.id]}} for xs in links.values() for x in xs], "claims": [_as_engine(c, links[c.id]) for c in claims]}
    known, out = {}, []
    for c, raw in zip(claims, d["claims"], strict=True):
        r = call(e.row, d, raw, known)
        notes = call(e._compare, raw)
        out.append({"id": c.id, "label": c.label, "text": c.text, "kind": c.kind, "origin": c.origin, "confidence": c.confidence, "why": c.why, "opposing_search": c.opposing_search, "based_on": c.based_on, "places": c.places, "author_name": c.author_name,
                    "standing": r["standing"], "standing_label": r["label"], "reason": r["why"], "verification": r["verification"], "contradictory_evidence": r["contradictory_evidence"], "weak_basis": r["weak_basis"],
                    "confirmed_by": r["confirmed_by"], "confirmation_out_of_date": r["confirmation_out_of_date"], "confirmations": c.confirmations, "history": c.history, "notes": [{"kind": n["kind"], "text": n["text"], "why": n["why"]} for n in notes],
                    "evidence": [{"id": x.id, "relation": x.relation, "citation": x.citation, "reference_id": x.reference_id, "document_id": x.document_id, "statistics_run_id": x.statistics_run_id, "url": x.url,
                                  "doi": refs[x.reference_id].doi if x.reference_id in refs else None, "source_status": status[x.id], "page": x.page, "quote": x.quote, "location": x.location, "found_on": x.found_on} for x in links[c.id]],
                    "created_at": c.created_at, "updated_at": c.updated_at})
    return out


def summary(items: list[dict]) -> dict:
    e = engine()
    return {"claims": len(items), "by_standing": {k: sum(r["standing"] == k for r in items) for k in e.STANDING}, "labels": e.STANDING, "sources": len({(x["reference_id"] or x["document_id"] or x["statistics_run_id"] or x["citation"]) for r in items for x in r["evidence"]}),
            "no_source": sum(r["kind"] == "evidence" and not r["evidence"] for r in items), "contrary_not_looked_for": sum(r["contradictory_evidence"] == "not_looked_for" and r["kind"] == "evidence" for r in items), "note": e.NOTE}


async def get(session: AsyncSession, project_id: uuid.UUID, label: str, lock: bool = False) -> EvidenceClaim:
    q = select(EvidenceClaim).where(EvidenceClaim.project_id == project_id, EvidenceClaim.label == label)
    c = await session.scalar(q.with_for_update() if lock else q)
    if c is None:
        raise NotFound("Claim")
    return c


async def links_of(session: AsyncSession, claim_id: uuid.UUID) -> list[EvidenceLink]:
    return list(await session.scalars(select(EvidenceLink).where(EvidenceLink.claim_id == claim_id).order_by(EvidenceLink.created_at, EvidenceLink.id)))


# ---------- changing


async def first_label(session: AsyncSession, project_id: uuid.UUID, more: int = 1) -> int:
    await session.execute(select(Project.id).where(Project.id == project_id).with_for_update())  # one at a time, so no number is given twice
    n, top = (await session.execute(select(func.count(), func.max(cast(func.substr(EvidenceClaim.label, 2), Integer))).where(EvidenceClaim.project_id == project_id))).one()
    if n + more > MOST:
        raise AppError(409, "too_many_claims", f"A project keeps at most {MOST} claims.")
    return (top or 0) + 1


def short(r: Reference) -> str:
    who = (r.authors or r.editors or [{}])[0].get("family") or "Unknown author"
    return f"{who}{' et al.' if len(r.authors or []) > 1 else ''} ({r.year or 'n.d.'}). {r.title}"[:600]


async def make_link(session: AsyncSession, project_id: uuid.UUID, claim_id: uuid.UUID, x: dict) -> EvidenceLink:
    """A link to something that really belongs to the project, with its quotation looked up at once."""
    row = EvidenceLink(claim_id=claim_id, relation=x["relation"], url=x.get("url"), page=str(x.get("page") or ""), quote=(x.get("quote") or "").strip(), citation=(x.get("citation") or "")[:600], found_on=[])
    if x.get("reference_id"):
        r = await session.get(Reference, x["reference_id"])
        if r is None or r.project_id != project_id:
            raise NotFound("Reference")
        row.reference_id, row.citation, row.url = r.id, short(r), row.url or (f"https://doi.org/{r.doi}" if r.doi else r.url)
    if x.get("document_id"):
        d = await session.get(Document, x["document_id"])
        if d is None or d.project_id != project_id:
            raise NotFound("Document")
        row.document_id, row.citation = d.id, row.citation or (d.title or d.filename)[:600]
    if x.get("statistics_run_id"):
        s = await session.get(StatisticsRun, x["statistics_run_id"])
        if s is None or s.project_id != project_id:
            raise NotFound("Analysis")
        row.statistics_run_id, row.citation = s.id, row.citation or f"Analysis in NexScholar: {s.title}"[:600]
    if not row.citation:
        raise AppError(422, "validation_error", "Name the source.")
    await locate(session, row)
    session.add(row)
    return row


async def locate(session: AsyncSession, x: EvidenceLink) -> str | None:
    """Look the quotation up in the file, or in the abstract of the reference. Returns the whole sentence when words that turn it were left out."""
    if not x.quote:
        x.location, x.found_on, x.checked_at = "no_quote", [], datetime.now(UTC)
        return None
    pages = None
    if x.document_id and (text := await session.get(DocumentContent, x.document_id)):
        pages = text.pages or [{"page": None, "text": text.text}]
    elif x.reference_id and (r := await session.get(Reference, x.reference_id)) and r.abstract:
        pages = [{"page": None, "text": r.abstract}]
    if pages is None:
        x.location, x.found_on, x.checked_at = "not_checked", [], None
        return None
    e = engine()

    def look():
        q = e.flat(x.quote)
        texts = [(p.get("page"), e.flat(re.sub(r"-\s*\n\s*", "", p["text"]))) for p in pages]
        hits = [i for i, (_, t) in enumerate(texts) if len(q) > 11 and q in t]
        if hits:
            return [texts[i][0] for i in hits], e._around(pages[hits[0]]["text"], x.quote)
        for (a, s), (b, t) in zip(texts, texts[1:], strict=False):  # it runs over the end of a page
            if len(q) > 11 and q in s + t:
                return [a, b], None
        return None, None

    on, around = await run_in_threadpool(look)
    x.checked_at = datetime.now(UTC)
    if on is None:
        # An abstract that lacks the words says nothing about the paper itself.
        x.location, x.found_on = ("not_found" if x.document_id else "not_checked"), []
    else:
        x.found_on = [p for p in on if p is not None]
        x.location = "found_no_page" if not x.page or not x.found_on else "on_page" if x.page in map(str, x.found_on) else "other_page"
    return around


def check_basis(claims: list[EvidenceClaim], label: str, based_on: list[str]) -> None:
    known = {c.label: c.based_on for c in claims} | {label: based_on}
    if gone := [b for b in based_on if b not in known or b == label]:
        raise AppError(422, "unknown_claim", f"Not in this record: {', '.join(gone)}")
    seen, todo = set(), list(based_on)
    while todo:
        b = todo.pop()
        if b == label:
            raise AppError(422, "circular", "These claims would rest on each other in a circle.")
        if b not in seen:
            seen.add(b)
            todo += known.get(b, [])


def judge(c: EvidenceClaim, links: list[EvidenceLink], outcome: str, reason: str, user: User) -> None:
    """The person who read the passage records whether it supports the claim. The rules are those of the engine."""
    if outcome in ("supports", "partly"):
        if c.kind == "evidence" and not any(x.relation == "supports" for x in links):
            raise AppError(409, "no_evidence", "There is no supporting source to confirm. Add the source and the passage first.")
        if lost := [x.citation for x in links if x.location == "not_found"]:
            raise AppError(409, "quotation_not_found", f"The quotation is not in its source: {lost[0]}. Correct it first.")
    if outcome == "contradiction_answered" and not any(x.relation == "contradicts" for x in links):
        raise AppError(409, "no_contradiction", "There is no contradicting evidence on record.")
    c.confirmations = [*c.confirmations, {"outcome": outcome, "by": user.name, "user_id": str(user.id), "reason": reason, "at": now(), "of": engine()._print_of(_as_engine(c, links))}]


# ---------- collecting claims from the rest of the project


def _key(text: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_OID, flat(text)))


async def _from_text(session, project_id, text: str) -> list[dict]:
    """Sentences that cite a work, and sentences with figures that cite none."""
    records = await reference_records(session, project_id)
    load_engine()
    from phdri.citations import check_citations
    from phdri.papers import split_sentences

    def read():
        out = []
        body = re.sub(r"(?m)^(#.*|\|.*|```.*)$", "", text)
        for para in re.split(r"\n\s*\n", body):
            for s in split_sentences(para):
                s = re.sub(r"^[-*\d.)\s]+(?=[A-Z])", "", s)
                if not 6 <= len(s.split()) <= 90:
                    continue
                cites = bool(re.search(r"\((?:[^()]*\D)?(?:1[89]|20)\d\d[a-z]?[^()]*\)|\[\d+(?:[,\s–-]+\d+)*\]", s))
                if not cites and not re.search(r"\d", s):
                    continue
                found, missing = [], []
                if cites and records:
                    r = check_citations(s, records)
                    unused = set(r["not_cited"])
                    found, missing = [x["id"] for x in records if x["id"] not in unused], [x["citation"] for x in r["missing_from_list"]]
                out.append({"text": s, "kind": "evidence", "origin": "researcher", "evidence": [{"relation": "supports", "reference_id": uuid.UUID(i)} for i in found], "missing": missing})
                if len(out) >= 300:
                    return out
        return out

    return await run_in_threadpool(read)


async def candidates(session: AsyncSession, project: Project, kind: str, item_id: uuid.UUID) -> tuple[dict, list[dict]]:
    """Claims that a part of the project makes, with the sources it names. Nothing is added until the researcher chooses."""
    pid = project.id
    if kind == "chapter":
        c = await session.get(Chapter, item_id)
        if c and c.project_id == pid:
            return {"kind": kind, "id": str(c.id), "title": c.title}, await _from_text(session, pid, c.content)
    if kind == "proposal":
        p = await session.get(Proposal, item_id)
        if p and p.project_id == pid:
            out = []
            for s in await session.scalars(select(ProposalSection).where(ProposalSection.proposal_id == p.id, ProposalSection.included, ProposalSection.key.not_in(("budget", "references", "timeline"))).order_by(ProposalSection.position)):
                out += [{**x, "origin": "model" if s.ai_assisted else "researcher"} for x in await _from_text(session, pid, s.content)]
            return {"kind": kind, "id": str(p.id), "title": p.title}, out[:300]
    if kind == "gaps":
        a = await session.get(GapAnalysis, item_id)
        if a and a.project_id == pid:
            refs = {r.doi.lower(): r.id for r in await session.scalars(select(Reference).where(Reference.project_id == pid, Reference.doi.is_not(None)))}
            docs = {str(i): d for i, d in await session.execute(select(CollectionItem.id, CollectionItem.document_id).join(Document, Document.id == CollectionItem.document_id).where(
                CollectionItem.collection_id == a.collection_id, Document.project_id == pid))}

            def passage(x, relation):
                return {"relation": relation, "reference_id": refs.get((x.get("doi") or "").lower()), "document_id": docs.get(str(x.get("study"))), "url": f"https://doi.org/{x['doi']}" if x.get("doi") else None,
                        "citation": f"{x.get('title') or x.get('study') or 'Paper'}" + (f" ({x['year']})" if x.get("year") else ""), "page": x.get("page"), "quote": x.get("quote")}

            gaps = await session.scalars(select(ResearchGap).where(ResearchGap.analysis_id == a.id, ResearchGap.present, ResearchGap.verification != "rejected").order_by(ResearchGap.created_at))
            return {"kind": kind, "id": str(a.id), "title": a.question[:300]}, [
                {"text": g.statement, "kind": "hypothesis" if g.standing == "hypothesis" else "evidence", "origin": "model" if g.standing == "hypothesis" else "researcher", "missing": [],
                 "evidence": [passage(x, "supports") for x in g.supporting] + [passage(x, "contradicts") for x in g.contradicting]} for g in gaps]
    if kind == "finding":
        f = await session.get(Finding, item_id)
        if f and f.project_id == pid:
            run = await session.get(StatisticsRun, f.source_id) if f.source_type == "statistics_run" and f.source_id else None
            ev = [{"relation": "supports", "statistics_run_id": run.id}] if run and run.project_id == pid else []
            found = [{**x, "evidence": [*x["evidence"], *ev]} for x in await _from_text(session, pid, f.content)] or [{"text": f.content[:2000] or f.title, "kind": "evidence", "evidence": ev, "missing": []}]
            return {"kind": kind, "id": str(f.id), "title": f.title}, [{**x, "origin": "model" if f.origin == "ai" else "researcher"} for x in found]
    if kind == "team":
        r = await session.get(TeamRun, item_id)
        if r and r.project_id == pid:
            out = []
            for t in await session.scalars(select(TeamTask).where(TeamTask.run_id == r.id, TeamTask.status == "done").order_by(TeamTask.number)):
                for c in (t.handoff or {}).get("claims", []):
                    ev = [{"relation": "supports", "citation": c["source"]}] if c["basis"] == "source" and c["source"] else []
                    out.append({"text": c["quote"], "kind": {"source": "evidence", "reasoning": "interpretation"}.get(c["basis"], "assumption"), "origin": "model", "evidence": ev, "missing": []})
            return {"kind": kind, "id": str(r.id), "title": r.objective[:300]}, out
    raise NotFound(KINDS.get(kind, "Source"))


def keyed(found: list[dict]) -> dict[str, dict]:
    out = {}
    for x in found:
        out.setdefault(_key(x["text"]), x)
    return out


async def collect(session: AsyncSession, project: Project, user: User, place: dict, chosen: list[dict]) -> dict:
    """Add claims. One that is here already gets a further place and no copy."""
    claims, _, _ = await load(session, project.id)
    have = {_key(c.text): c for c in claims}
    n, added, linked = await first_label(session, project.id, len(chosen)), 0, 0
    for x in chosen:
        old = have.get(_key(x["text"]))
        if old:
            if place not in old.places:
                old.places = [*old.places, place]
                linked += 1
            continue
        c = EvidenceClaim(project_id=project.id, label=f"C{n}", text=x["text"][:5000], kind=x["kind"], origin=x["origin"], based_on=[], places=[place], confirmations=[], history=[], author_name=user.name)
        session.add(c)
        await session.flush()
        for ev in x["evidence"][:20]:
            await make_link(session, project.id, c.id, ev)
        have[_key(x["text"])] = c
        n, added = n + 1, added + 1
    return {"added": added, "already_here": linked}


# ---------- for the other modules


async def used_in(session: AsyncSession, project_id: uuid.UUID, text: str) -> list[dict]:
    """The claims of the record that stand in this text."""
    claims, links, refs = await load(session, project_id)
    if not claims or not text.strip():
        return []
    items = await run_in_threadpool(rows, claims, links, refs)
    whole = flat(text)
    return [r for r in items if (q := flat(r["text"])) and q in whole]


PROBLEM = {"contradicted": "is contradicted by evidence on record", "source_problem": "rests on a source with a problem", "quotation_not_found": "rests on a quotation that is not in its source"}


async def problems_in(session: AsyncSession, project_id: uuid.UUID, text: str) -> list[dict]:
    """Claims in this text that should not stay as they are."""
    out = []
    for r in await used_in(session, project_id, text):
        k = "contradicted" if r["standing"] == "contradicted" else r["verification"]
        if k in PROBLEM:
            out.append({"label": r["label"], "text": f"Claim {r['label']} {PROBLEM[k]}: \"{r['text'][:160]}\""})
    return out


async def digest(session: AsyncSession, project_id: uuid.UUID, most: int = 40) -> list[dict]:
    """The record in short, for the AI Research Team: what is confirmed, what is contradicted and what is open."""
    claims, links, refs = await load(session, project_id)
    order = {"contradicted": 0, "directly_supported": 1, "unverified": 2, "interpretation": 3, "model_hypothesis": 4}
    items = sorted(await run_in_threadpool(rows, claims, links, refs), key=lambda r: order[r["standing"]]) if claims else []
    return [{"claim": r["label"], "text": r["text"][:400], "standing": r["standing_label"], "for": [x["citation"][:160] for x in r["evidence"] if x["relation"] == "supports"][:3], "against": [x["citation"][:160] for x in r["evidence"] if x["relation"] == "contradicts"][:3]} for r in items[:most]]


def _cell(x) -> str:
    return " ".join(str("" if x is None else x).split()).replace("|", "\\|").replace("<", "&lt;")


def report(project: Project, items: list[dict]) -> str:
    s = summary(items)
    out = [f"# Evidence record: {_cell(project.title)}", "", s["note"], "", "| Standing | Claims |", "|---|---|", *[f"| {s['labels'][k]} | {n} |" for k, n in s["by_standing"].items()], ""]
    where = {"on_page": "words found on this page", "other_page": "words found on another page", "found_no_page": "words found", "not_found": "words not found", "not_checked": "not looked up", "no_quote": "no quotation"}
    for k, name in s["labels"].items():
        part = [r for r in items if r["standing"] == k]
        if part:
            out += [f"## {name}", ""]
        for r in part:
            out += [f"### {r['label']}. {_cell(r['text'])}", ""]
            out += [f"- Written by: {'AI' if r['origin'] == 'model' else 'researcher'}" + (f". Confidence: {r['confidence']}" if r["confidence"] else "")]
            out += [f"- {_cell(r['reason'])}"] if r["reason"] else []
            for x in r["evidence"]:
                link = f"https://doi.org/{x['doi']}" if x["doi"] else x["url"]
                out.append(f"- {x['relation'].capitalize()}: {_cell(x['citation'])}" + (f", page {_cell(x['page'])}" if x["page"] else "") + (f". {link}" if link else "") + f" ({where[x['location']]}; source {x['source_status'].replace('_', ' ')})" + (f". \"{_cell(x['quote'])}\"" if x["quote"] else ""))
            out += [f"- Rests on: {', '.join(r['based_on'])}"] if r["based_on"] else []
            out += [f"- {c['outcome'].replace('_', ' ').capitalize()}, by {_cell(c['by'])} on {c['at'][:10]}: {_cell(c['reason'])}" for c in r["confirmations"]]
            out += [f"- Used in: {'; '.join(_cell(p['title']) for p in r['places'])}"] if r["places"] else []
            out.append("")
    return "\n".join(out)
