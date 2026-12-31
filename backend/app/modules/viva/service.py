"""What the examiner reads, which questions are kept, and the report. Levels describe an answer. They are not a mark."""

from __future__ import annotations

import re
import uuid

from sqlalchemy import select

from app.errors import AppError
from app.models import Project
from app.modules.corpus.coding import _flat
from app.modules.documents.models import Document, DocumentContent
from app.modules.thesis.models import Chapter

from .models import VivaQuestion, VivaSession

MODES = {
    "basic": "Open and friendly questions on what the work is about, why it matters, what was done and found.",
    "advanced": "Demanding questions across the whole thesis: theory, alternatives, robustness and implications. Mostly justify and challenge.",
    "methodology": "Only the design: fit with the questions, alternatives, sampling, quality criteria and ethics.",
    "literature": "Only the literature: positioning, debates, omissions that the text itself admits, use of theory. Name no work that the thesis does not name.",
    "statistical": "Only the analysis: choice of tests, assumptions, missing data, multiple tests, effect sizes, uncertainty and the reading of the results. Where the thesis is not statistical, ask about its own kind of analysis.",
    "contribution": "Only the claimed contribution: what is new, on which evidence, for whom, and what would be lost without it.",
    "external": "An external examiner who was not involved: overview, the weakest points, inconsistencies between chapters, limits, and one question from outside the tradition of the field.",
}
CRITERIA = {
    "understanding": "Conceptual understanding", "method": "Methodological knowledge", "evidence": "Evidence-based reasoning",
    "contribution": "Research contribution", "clarity": "Clarity of explanation", "critical": "Critical thinking",
}
LEVELS = ("weak", "developing", "clear", "strong")
AREAS = ("overview", "literature", "methodology", "results", "contribution", "limits", "future")
MOST = 400_000  # characters of thesis that one session reads
NOTE = "This is practice with an AI. It is not an examination, and it does not predict the questions, the examiners or the result."


async def material(session, project: Project, sources: list[dict]) -> list[dict]:
    """The chosen chapters and documents with their text, cut to what one session can read. What was not read is named."""
    out = []
    for s in sources:
        if s["kind"] == "chapter":
            c = await session.get(Chapter, uuid.UUID(s["id"]))
            row = (c.title, c.content) if c and c.project_id == project.id else None
        else:
            d = await session.get(Document, uuid.UUID(s["id"]))
            text = await session.get(DocumentContent, d.id) if d and d.project_id == project.id and d.status == "ready" else None
            row = (d.title or d.filename, text.text) if text else None
        if row is None:
            raise AppError(422, "source_missing", "A chapter or document that you chose is not in this project any more.")
        if row[1].strip():
            out.append({"kind": s["kind"], "id": s["id"], "title": row[0][:300], "text": row[1]})
    if sum(len(x["text"].split()) for x in out) < 100:
        raise AppError(422, "too_little_text", "Choose chapters or documents with at least 100 words, so that the questions can be about your work.")
    share = MOST // len(out)
    room = MOST - sum(min(len(x["text"]), share) for x in out)
    for x in out:
        full = len(x["text"])
        take = min(full, share + room) if full > share else full
        room -= max(0, take - share)
        x.update(text=x["text"][:take], characters=full, read=take)
    return out


def keep(found: list[dict], texts: list[dict], count: int) -> tuple[list[dict], int]:
    """Questions whose words stand in the thesis. A quote that is not there loses the question; at most one in five may be general."""
    flat = [(x["title"], _flat(x["text"])) for x in texts]
    kept, general, dropped = [], 0, 0
    for q in found:
        quote = _flat(q["quote"])
        place = next((t for t, body in flat if len(quote) > 12 and quote in body), None)
        if place is None:
            if q["quote"].strip() or general >= max(1, count // 5):
                dropped += 1
                continue
            general += 1
        kept.append({**q, "place": place or ""})
    return kept[:count], dropped


def checked(feedback: dict, answer: str) -> dict:
    """Feedback with only the passages that the candidate really said."""
    said = _flat(answer)
    quoted = lambda x: bool(_flat(x)) and _flat(x) in said  # noqa: E731
    return {
        "levels": {c["criterion"]: {"level": c["level"], "why": c["why"]} for c in feedback["criteria"] if c["criterion"] in CRITERIA and c["level"] in LEVELS},
        "good": [{"text": x["text"], "quote": x["quote"] if quoted(x["quote"]) else ""} for x in feedback["good"][:3]],
        "weak": [{"text": x["text"], "quote": x["quote"] if quoted(x["quote"]) else ""} for x in feedback["weak"][:3]],
        "improve": feedback["improve"][:3], "contradicts_thesis": feedback["contradicts_thesis"],
    }


async def questions_of(session, session_id) -> list[VivaQuestion]:
    return list(await session.scalars(select(VivaQuestion).where(VivaQuestion.session_id == session_id).order_by(VivaQuestion.position, VivaQuestion.follows)))


def summary(rows: list[VivaQuestion]) -> dict:
    """Counted from the feedback on each answer. No new judgement is made here."""
    done = [q for q in rows if q.feedback]
    criteria = []
    for k, name in CRITERIA.items():
        levels = [q.feedback["levels"][k]["level"] for q in done if k in q.feedback["levels"]]
        if levels:
            criteria.append({"id": k, "name": name, "answers": len(levels), "counts": {v: levels.count(v) for v in LEVELS}, "exposed": sum(v in ("weak", "developing") for v in levels) / len(levels)})
    criteria.sort(key=lambda c: -c["exposed"])
    areas = {}
    for q in done:
        low = sum(v["level"] == "weak" for v in q.feedback["levels"].values())
        a = areas.setdefault(q.area, {"area": q.area, "answers": 0, "weak_points": 0})
        a["answers"] += 1
        a["weak_points"] += low
    return {"answered": len(done), "questions": len(rows), "criteria": criteria, "areas": sorted(areas.values(), key=lambda a: -a["weak_points"]),
            "contradictions": [{"position": q.position, "text": q.feedback["contradicts_thesis"]} for q in done if q.feedback["contradicts_thesis"]],
            "improve": list(dict.fromkeys(x for q in done for x in q.feedback["improve"]))[:12], "again": [q.position for q in done if sum(v["level"] == "weak" for v in q.feedback["levels"].values()) >= 2]}


def _line(x) -> str:
    return re.sub(r"\s+", " ", str(x)).strip()


def report(v: VivaSession, project: Project, rows: list[VivaQuestion]) -> str:
    s = summary(rows)
    out = [f"# Viva practice: {_line(project.title)}", "", NOTE, "", f"Mode: {v.mode}. Questions: {s['questions']}, answered: {s['answered']}. Read: {'; '.join(_line(x['title']) for x in v.sources)}.", "", *[f"- {n}" for n in v.notes], ""]
    if s["criteria"]:
        out += ["## Your answers by criterion", "", "| Criterion | Weak | Developing | Clear | Strong |", "|---|---|---|---|---|"]
        out += [f"| {c['name']} | " + " | ".join(str(c["counts"][k]) for k in LEVELS) + " |" for c in s["criteria"]] + [""]
    if s["contradictions"]:
        out += ["## Where an answer differed from the thesis", "", *[f"- Question {c['position']}: {_line(c['text'])}" for c in s["contradictions"]], ""]
    if s["improve"]:
        out += ["## What to practise", "", *[f"- {_line(x)}" for x in s["improve"]], ""]
    out += ["## Questions and answers", ""]
    for q in rows:
        out += [f"### {q.position}{', follow-up' if q.follows else ''}. {_line(q.question)}", ""]
        if q.quote:
            out += [f"> {_line(q.quote)}", "", f"From: {_line(q.place)}", ""]
        out += [f"Your answer: {q.answer.strip() or 'not answered'}", ""]
        if f := q.feedback:
            out += [f"- Good: {_line(x['text'])}" for x in f["good"]] + [f"- Weak: {_line(x['text'])}" for x in f["weak"]] + [f"- Improve: {_line(x)}" for x in f["improve"]] + [""]
    return "\n".join(out)
