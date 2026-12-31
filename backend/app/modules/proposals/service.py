"""Building a proposal from the project's own records, checking it and exporting it."""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.engine import engine_module, run_engine
from app.errors import AppError
from app.models import Project, User
from app.modules.gaps.models import GapAnalysis, ResearchGap
from app.modules.planner.models import JourneyStage
from app.modules.projects.service import reference_records
from app.modules.thesis.models import Chapter

from .models import Proposal, ProposalSection, ProposalVersion

COMPUTED = ("budget", "references")  # written by the program, so there is no text to edit twice
MARKS = re.compile(r"\[(?:citation needed|researcher to add[^\]]*)\]", re.I)


def cell(x) -> str:
    return " ".join(str(x).split()).replace("|", "\\|")


def money(x) -> Decimal:
    try:
        v = Decimal(str(x))
    except InvalidOperation:
        raise AppError(422, "validation_error", "A cost has to be a number.") from None
    if not v.is_finite() or v < 0 or v > Decimal("1e12"):
        raise AppError(422, "validation_error", "A cost cannot be negative or that large.")
    return v


def budget_total(rows: list[dict]) -> Decimal:
    return sum((money(r["quantity"]) * money(r["unit_cost"]) for r in rows), Decimal(0)).quantize(Decimal("0.01"))


def budget_table(p: Proposal) -> str:
    if not p.budget:
        return ""
    out = [f"| Item | Category | Quantity | Cost each ({p.currency}) | Cost ({p.currency}) | Reason |", "|---|---|---|---|---|---|"]
    for r in p.budget:
        out.append(f"| {cell(r['item'])} | {cell(r['category'])} | {cell(r['quantity'])} | {money(r['unit_cost']):,.2f} | {money(r['quantity']) * money(r['unit_cost']):,.2f} | {cell(r['reason'])} |")
    return "\n".join([*out, f"| **Total** | | | | **{budget_total(p.budget):,.2f}** | |"])


async def sections_of(session: AsyncSession, proposal_id: uuid.UUID) -> list[ProposalSection]:
    return list(await session.scalars(select(ProposalSection).where(ProposalSection.proposal_id == proposal_id).order_by(ProposalSection.position)))


async def save_version(session: AsyncSession, p: Proposal, user: User, note: str) -> ProposalVersion:
    n = await session.scalar(select(func.max(ProposalVersion.number)).where(ProposalVersion.proposal_id == p.id)) or 0
    row = ProposalVersion(proposal_id=p.id, number=n + 1, note=note, author_name=user.name, title=p.title, budget=p.budget, saved_at=datetime.now(UTC),
                          sections={s.key: {"title": s.title, "content": s.content, "included": s.included, "ai_assisted": s.ai_assisted} for s in await sections_of(session, p.id)})
    session.add(row)
    return row


def _list(items: list[str], numbered=True) -> str:
    return "\n".join(f"{n}. {x}" if numbered else f"- {x}" for n, x in enumerate(items, 1))


async def from_project(session: AsyncSession, project: Project, key: str) -> tuple[str, list[dict]]:
    """Text for a section out of what the project already holds, word for word, and what it came from. No AI."""
    direct = {"abstract": project.abstract, "methodology": project.methodology, "objectives": _list(project.objectives),
              "questions": _list(project.questions), "hypotheses": _list(project.hypotheses)}
    if key in direct:
        return direct[key] or "", [{"kind": "project", "title": project.title}] if direct[key] else []
    if key == "gap":
        gaps = list(await session.scalars(select(ResearchGap).join(GapAnalysis, GapAnalysis.id == ResearchGap.analysis_id).where(
            GapAnalysis.project_id == project.id, ResearchGap.present, ResearchGap.verification == "verified").order_by(ResearchGap.created_at).limit(5)))
        text, used = [], []
        for g in gaps:
            said = "; ".join(dict.fromkeys(f"{e.get('title') or e.get('study')}" + (f", {e['year']}" if e.get("year") else "") for e in g.supporting[:4]))
            text.append(f"{g.statement}" + (f" This rests on: {said}." if said else "") + (" It is a hypothesis and not a finding of these papers." if g.standing == "hypothesis" else ""))
            used.append({"kind": "gap", "id": str(g.id), "analysis_id": str(g.analysis_id), "title": g.statement[:300], "confidence": g.confidence,
                         "passages": [{k: e.get(k) for k in ("title", "year", "doi", "page", "quote")} for e in g.supporting[:4]]})
        return "\n\n".join(text), used
    if key in ("literature", "introduction"):
        kind = {"literature": "literature_review", "introduction": "introduction"}[key]
        c = await session.scalar(select(Chapter).where(Chapter.project_id == project.id, Chapter.kind == kind).order_by(Chapter.position).limit(1))
        return (c.content, [{"kind": "chapter", "id": str(c.id), "title": c.title}]) if c and c.content.strip() else ("", [])
    if key == "timeline":
        stages = list(await session.scalars(select(JourneyStage).where(JourneyStage.project_id == project.id, JourneyStage.status != "skipped").order_by(JourneyStage.position)))
        if any(s.start_date and s.end_date for s in stages):
            rows = [f"| {cell(s.title)} | {s.start_date:%d %B %Y} | {s.end_date:%d %B %Y} |" for s in stages if s.start_date and s.end_date]
            return "\n".join(["| Stage | Start | End |", "|---|---|---|", *rows]), [{"kind": "plan", "title": "PhD Journey Planner"}]
    return "", []


async def check(session: AsyncSession, p: Proposal) -> dict:
    """What a program can see: empty parts, open marks, citations without a source, and counts that do not fit together."""
    rows = [s for s in await sections_of(session, p.id) if s.included]
    project = await session.get(Project, p.project_id)
    problems = []

    def add(key, level, text):
        problems.append({"section": key, "level": level, "text": text})

    for s in rows:
        if s.key in COMPUTED:
            continue
        if not s.content.strip():
            add(s.key, "high" if s.key in ("problem", "objectives", "methodology", "gap") else "medium", "This section is empty.")
        for m in dict.fromkeys(MARKS.findall(s.content)):
            add(s.key, "high", f"Still open: {m}")
        if s.suggestion:
            add(s.key, "low", "An AI suggestion waits for your decision.")
    from app.modules.evidence import service as evidence  # it reads proposals too

    for s in rows:
        for x in await evidence.problems_in(session, p.project_id, s.content) if s.key not in COMPUTED else []:
            add(s.key, "high", x["text"])
    by = {s.key: s.content for s in rows}
    words = len(by.get("abstract", "").split())
    if words and not 100 <= words <= 350:
        add("abstract", "low", f"The abstract has {words} words. Most universities ask for 150 to 300.")
    if by.get("gap", "").strip() and not re.search(r"\(\D*\d{4}|\[\d+\]|rests on:", by["gap"]):
        add("gap", "high", "No source is cited for the gap.")
    if "budget" in by and not p.budget:
        add("budget", "medium", "The budget list is empty.")
    if "hypotheses" in by and project.hypotheses and by["hypotheses"].strip() and len(re.findall(r"(?m)^\s*(?:\d+[.)]|[-*]|H\d)", by["hypotheses"])) not in (0, len(project.hypotheses)):
        add("hypotheses", "low", "The number of hypotheses differs from the project's own list.")
    text = "\n\n".join(s.content for s in rows if s.key not in COMPUTED)
    records = await reference_records(session, p.project_id)
    cites = await run_in_threadpool(run_engine, engine_module("citations").check_citations, text, records) if text.strip() else {}
    for x in cites.get("missing_from_list", []):
        add("references", "high", f"{x['citation']} is not among the project's references.")
    for x in cites.get("year_mismatches", []):
        add("references", "medium", f"{x['citation']}: the year differs from the reference.")
    return {"problems": problems, "citations_found": cites.get("citations_found", 0), "ready": not any(x["level"] == "high" for x in problems)}


async def references(session: AsyncSession, p: Proposal, rows: list[ProposalSection]) -> str:
    records = await reference_records(session, p.project_id)
    text = "\n\n".join(s.content for s in rows if s.included and s.key not in COMPUTED)
    if not records or not text.strip():
        return ""
    c = engine_module("citations")

    def make() -> str:
        unused = set(run_engine(c.check_citations, text, records)["not_cited"])
        used = [r for r in records if (r.get("id") or r["title"]) not in unused]
        return run_engine(c.format_bibliography, used, p.citation_style)["text"] if used else ""

    return await run_in_threadpool(make)


async def markdown(session: AsyncSession, p: Proposal, author: str) -> str:
    rows = await sections_of(session, p.id)
    out, helped = [f"# {cell(p.title)}", "", cell(author), ""], []
    for s in rows:
        if not s.included:
            continue
        content = s.content.strip()
        if s.key == "budget":
            content = "\n\n".join(x for x in (content, budget_table(p)) if x)
        if s.key == "references":
            content = "\n\n".join(x for x in (await references(session, p, rows), content) if x)
        if not content:
            continue
        # Headings inside a section go below its own.
        out += [f"## {cell(s.title)}", "", re.sub(r"(?m)^(#{1,4})(?=\s)", lambda m: "#" * min(6, len(m[1]) + 2), content), ""]
        if s.ai_assisted:
            helped.append(s.title)
    if helped:
        out += ["## Use of AI assistance", "", "The author accepted AI suggestions from NexScholar while writing: " + ", ".join(helped) + ".", ""]
    return "\n".join(out)
