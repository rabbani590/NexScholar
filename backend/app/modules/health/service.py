"""Research Health: eight separate scores, worked out by fixed rules from what the project already holds.

A score is the average of its checks. Each check says what was counted, so a person can follow and dispute it. No AI is asked,
nothing is guessed, and an area without material gets no score instead of a bad one. There is no total on purpose: the
areas do not weigh the same in every field, and one number would hide which of them needs work.
"""

from __future__ import annotations

import re
import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Project, ProjectActivity
from app.modules.copilot.models import ThesisAlignment, ThesisFinding
from app.modules.corpus.models import CollectionItem, PaperCollection, StudyProfile
from app.modules.documents.models import Document, DocumentAnalysis
from app.modules.evidence import service as evidence
from app.modules.gaps.models import GapAnalysis
from app.modules.literature.models import LiteratureSearch, SavedPaper
from app.modules.planner import service as planner
from app.modules.planner.models import JourneyStage, Meeting, ProjectTask
from app.modules.projects.models import Milestone, Reference
from app.modules.reprolab import service as repro
from app.modules.statistics.models import StatisticsRun
from app.modules.thesis.models import Chapter

AREAS = {
    "questions": "Research question clarity", "literature": "Literature coverage", "evidence": "Evidence completeness", "methodology": "Methodology alignment",
    "citations": "Citation quality", "reproducibility": "Reproducibility", "progress": "Research progress", "documentation": "Documentation quality",
}
NOTE = ("The scores are advice. They count what is recorded in this project by fixed rules, so they say nothing about whether your research is right, original or good enough "
        "for a degree. Work that you keep elsewhere is not seen. A low score early in a project is normal.")
VAGUE = re.compile(r"\b(good|bad|better|best|worse|effective(?:ness|ly)?|proper(?:ly)?|appropriate|various|certain|things?|stuff|etc|nice|big|successful(?:ly)?)\b", re.I)
OPENER = re.compile(r"^(what|how|why|which|who|whom|whose|where|when|to what|in what|under what|is|are|does|do|did|can|could|has|have|was|were|will|would|should)\b", re.I)


def check(text: str, value: float | bool | None, found: str, advice: str = "", link: str = "") -> dict:
    """One check. ``value`` runs from 0 to 1; None says that it does not apply yet and does not count."""
    v = None if value is None else round(min(max(float(value), 0.0), 1.0), 3)
    return {"text": text, "value": v, "found": found, "advice": advice if v is None or v < 0.995 else "", "link": link}


def area(key: str, checks: list[dict]) -> dict:
    counted = [c["value"] for c in checks if c["value"] is not None]
    return {"key": key, "title": AREAS[key], "score": round(100 * sum(counted) / len(counted)) if counted else None, "checks": checks,
            "recommendations": [{"text": c["advice"], "link": c["link"]} for c in sorted((c for c in checks if c["advice"]), key=lambda c: (c["value"] is None, c["value"] or 0))][:4]}


def of(n: int, total: int, what: str) -> str:
    return f"{n} of {total} {what}"


def question_problems(q: str) -> list[str]:
    words, out = len(q.split()), []
    if not q.rstrip().endswith("?") and not OPENER.match(q.strip()):
        out.append("is not worded as a question")
    if q.count("?") > 1:
        out.append("asks several questions at once")
    if words < 7:
        out.append("is very short, so who, what or where may be missing")
    if words > 45:
        out.append("is very long")
    if m := VAGUE.search(q):
        out.append(f"uses \"{m.group(0)}\", which needs a definition")
    return out


def questions(p: Project) -> dict:
    link, qs = f"/projects/{p.id}", [q for q in p.questions if q.strip()]
    if not qs:
        return area("questions", [check("A research question is written down", 0, "The project has no research question.", "Write your main research question in the project.", link),
                                  check("Objectives are written down", bool(p.objectives), of(len(p.objectives), len(p.objectives), "objectives stated") if p.objectives else "The project has no objective.", "Write down the objectives of the project.", link)])
    bad = [(q, x) for q in qs if (x := question_problems(q))]
    return area("questions", [
        check("A research question is written down", 1, f"{len(qs)} {'question is' if len(qs) == 1 else 'questions are'} stated.", link=link),
        check("Each question is one clear question", (len(qs) - len(bad)) / len(qs), " ".join(f"“{q[:120]}” {', and '.join(x)}." for q, x in bad[:3]) or "No problem was found in the wording. The rules look at form, not at meaning.",
              "Reword the questions named here, so that each asks one thing and its terms are defined.", link),
        check("The number of questions can be handled", 1 if len(qs) <= 5 else 0.5, f"{len(qs)} stated.", "More than five main questions are hard to answer in one thesis. Look for some that are parts of another.", link),
        check("Objectives are written down", bool(p.objectives), f"{len(p.objectives)} stated.", "Write down the objectives that lead to an answer.", link),
    ])


async def _count(session, model, *where) -> int:
    return await session.scalar(select(func.count()).select_from(model).where(*where)) or 0


async def literature(session: AsyncSession, p: Project, today: date) -> dict:
    searches = list(await session.scalars(select(LiteratureSearch).where(LiteratureSearch.project_id == p.id).order_by(LiteratureSearch.created_at.desc())))
    used = {s["source"] for x in searches for s in x.sources if s.get("status") == "ok"}
    papers = await _count(session, SavedPaper, SavedPaper.project_id == p.id)
    refs = await _count(session, Reference, Reference.project_id == p.id)
    years = [y for y in (await session.scalars(select(SavedPaper.year).where(SavedPaper.project_id == p.id))).all() if y] + [y for y in (await session.scalars(select(Reference.year).where(Reference.project_id == p.id))).all() if y]
    items = select(CollectionItem.document_id, CollectionItem.paper_id).join(PaperCollection, PaperCollection.id == CollectionItem.collection_id).where(PaperCollection.project_id == p.id).distinct()
    inside = (await session.execute(items)).all()
    read = await session.scalar(select(func.count()).select_from(StudyProfile).where(or_(StudyProfile.document_id.in_([d for d, _ in inside if d]), StudyProfile.paper_id.in_([x for _, x in inside if x])))) if inside else 0
    gaps = await _count(session, GapAnalysis, GapAnalysis.project_id == p.id, GapAnalysis.analysed_at.is_not(None))
    link = "/literature"
    if not (searches or papers or refs):
        return area("literature", [check("Literature is collected", None, "The project has no search, saved paper or reference yet.", "Search the literature and save the papers that matter to this project.", link)])
    last = searches[0].created_at.date() if searches else None
    recent = sum(y >= today.year - 5 for y in years)
    return area("literature", [
        check("Searches are recorded", min(len(searches) / 3, 1), f"{len(searches)} searches are kept with this project.", "Run your searches from the project, so that you can report them. One search with one set of words misses much.", link),
        check("More than one source was searched", None if not searches else min(len(used) / 2, 1), f"Answers came from: {', '.join(sorted(used)) or 'none'}.", "Search at least a second database. Each covers other journals and languages.", link),
        check("The search is up to date", None if last is None else 1 if (today - last).days <= 183 else 0.5 if (today - last).days <= 365 else 0, f"The last search was on {last}." if last else "No search is recorded.", "Repeat the search, so that newer work is found.", link),
        check("Recent work is included", None if not years else 1 if recent else 0, f"{of(recent, len(years), 'works with a known year')} are from the last five years. How much is right depends on your field.", "No work from the last five years is saved. Look for newer studies.", link),
        check("Collected papers are read into the analysis", None if not inside else min(read / len(inside), 1), of(min(read, len(inside)), len(inside), "papers in collections are coded") + ".", "Code the papers of your collection, so that they can be compared.", "/analysis"),
        check("The literature was searched for gaps", bool(gaps), f"{gaps} gap analyses were run.", "Run a gap analysis over your collection.", "/gaps"),
    ])


async def evidence_area(session: AsyncSession, p: Project) -> dict:
    link, rows = f"/evidence/{p.id}", evidence.rows(*await evidence.load(session, p.id))
    if not rows:
        return area("evidence", [check("Claims are recorded with their sources", None, "The evidence record is empty.", "Collect the claims of a chapter in the evidence record.", link)])
    facts = [r for r in rows if r["kind"] == "evidence"]
    n, bad = len(facts), [r for r in rows if r["standing"] == "contradicted"]
    lost = [r for r in facts if any(x["location"] in ("not_found", "other_page") for x in r["evidence"])]
    return area("evidence", [
        check("Factual claims have a source", None if not n else sum(bool(r["evidence"]) for r in facts) / n, of(sum(bool(r["evidence"]) for r in facts), n, "factual claims name a source") + ".", "Add the source of the claims that have none, or take the claims out.", link),
        check("A person confirmed the evidence", None if not n else sum(r["standing"] == "directly_supported" for r in facts) / n, of(sum(r["standing"] == "directly_supported" for r in facts), n, "factual claims are directly supported") + ".", "Read the passages of the unverified claims and record your verdict.", link),
        check("Quotations are in their sources", None if not n else 1 - len(lost) / n, f"Claims with a quotation that is missing or on another page: {', '.join(r['label'] for r in lost[:12]) or 'none'}.", "Correct the quotations or the pages.", link),
        check("Contradictions are answered", 1 - len(bad) / len(rows), f"Contradicted claims: {', '.join(r['label'] for r in bad[:12]) or 'none'}.", "Answer the contradicting evidence, or change the claims.", link),
        check("Contrary evidence was looked for", None if not n else sum(r["contradictory_evidence"] != "not_looked_for" for r in facts) / n, of(sum(r["contradictory_evidence"] != "not_looked_for" for r in facts), n, "factual claims have a record of it") + ".", "Search for studies that disagree with your main claims and note where you looked.", link),
    ])


async def methodology(session: AsyncSession, p: Project) -> dict:
    link, words = f"/thesis/{p.id}", len(p.methodology.split())
    align = list(await session.scalars(select(ThesisAlignment).where(ThesisAlignment.project_id == p.id)))
    found = list(await session.scalars(select(ThesisFinding).where(ThesisFinding.project_id == p.id, ThesisFinding.check.in_(("alignment", "methodology")), ThesisFinding.status == "open")))
    if not (words or align):
        return area("methodology", [check("The methodology is described", 0 if p.questions else None, "The project has no description of its methodology.", "Describe how you will answer your research question.", f"/projects/{p.id}")])
    n = len(align)
    have = lambda k: sum(bool(a.places.get(k)) for a in align)  # noqa: E731
    ask = "Run the objective alignment check in Thesis Studio."
    return area("methodology", [
        check("The methodology is described", min(words / 60, 1), f"The description has {words} words.", "Name the design, the data or material, the sample and the way of analysis.", f"/projects/{p.id}"),
        *(check(f"Each aim has a {name}", None if not n else have(k) / n, of(have(k), n, "objectives, questions and hypotheses have a passage for it in the thesis") + "." if n else "The alignment of the thesis was not checked yet.", advice if n else ask, link)
          for k, name, advice in (("method", "method", "Say in the methodology how each aim is met."), ("result", "result", "Report a result for each aim, also when it is negative."), ("conclusion", "conclusion", "Answer each question in the conclusion."))),
        check("Open findings on alignment are settled", None if not n and not found else 1 if not found else 0.5 if all(f.severity != "high" for f in found) else 0, f"{len(found)} are open.", "Go through the open findings and decide on each.", link),
    ])


async def citations(session: AsyncSession, p: Project) -> dict:
    refs = list(await session.scalars(select(Reference).where(Reference.project_id == p.id)))
    link, n = f"/projects/{p.id}?tab=literature", len(refs)
    if not n:
        return area("citations", [check("References are recorded", None, "The project has no reference yet.", "Add your references to the project.", link)])
    doi = [r for r in refs if r.doi]
    seen = [r for r in doi if r.verification_status not in ("unverified", "not_checked")]
    wrong = [r for r in refs if r.verification_status in ("retracted", "mismatch", "not_found")]
    whole = [r for r in refs if (r.authors or r.editors or r.institution) and r.year and (r.venue or r.publisher or r.institution or r.url)]
    keys = [re.sub(r"\W+", "", r.title.lower()) for r in refs]
    open_ = await _count(session, ThesisFinding, ThesisFinding.project_id == p.id, ThesisFinding.check == "citations", ThesisFinding.status == "open")
    return area("citations", [
        check("References are complete", len(whole) / n, of(len(whole), n, "references have an author, a year and a place of publication") + ".", "Complete the references that lack a part.", link),
        check("References with a DOI were checked", None if not doi else len(seen) / len(doi), f"{of(len(seen), len(doi), 'references with a DOI')} were compared with the registry.", "Verify the DOIs of your references.", link),
        check("No reference is retracted or wrong", None if not seen else 0 if any(r.verification_status == "retracted" for r in wrong) else 1 - len(wrong) / len(seen), "; ".join(f"“{r.title[:80]}” is {r.verification_status.replace('_', ' ')}" for r in wrong[:5]) + "." if wrong else "None of the checked references is.", "Look at these references before you cite them again.", link),
        check("No reference is there twice", 1 - (n - len(set(keys))) / n, f"{n - len(set(keys))} share a title with another one.", "Merge the references that you have twice.", link),
        check("Claims without a citation are settled", 0.5 if open_ else None, f"{open_} open findings of the citation check in Thesis Studio.", "Go through the findings on missing citations." if open_ else "Run the check for claims that need a source in Thesis Studio.", f"/thesis/{p.id}"),
    ])


async def reproducibility(session: AsyncSession, p: Project) -> dict:
    link, rows = f"/reproducibility/{p.id}", await repro.records(session, p.id)
    runs = list(await session.scalars(select(StatisticsRun).where(StatisticsRun.project_id == p.id)))
    s, by = repro.status(rows, runs), lambda k: [r for r in rows if r.kind == k]
    if not s["results"]:
        return area("reproducibility", [check("Computed results can be repeated", None, "The project has no computed result, so there is nothing to repeat. Work without computation needs no score here.")])
    x, scans = by("experiment"), by("scan")
    whole = [e for e in x if all(not t["missing"] for t in repro.trace(rows, e))]
    loose = [c for c in scans if c.data.get("need_attention")]
    return area("reproducibility", [
        check("Results were repeated", s["repeated"] / s["results"], of(s["repeated"], s["results"], "results were computed again") + ".", "Repeat the results that you report.", link),
        check("The repeats gave the same values", None if not s["repeated"] else s["matched"] / s["repeated"], of(s["matched"], s["repeated"], "repeated results matched") + ".", "Find out why the values differ before you report them.", link),
        check("The data is recorded", bool(by("dataset")), f"{len(by('dataset'))} versions of datasets are recorded.", "Record the version of the data that you analysed.", link),
        check("The environment is recorded", bool(by("environment")), f"{len(by('environment'))} are recorded.", "Record the software and its versions.", link),
        check("Experiments can be traced", None if not x else len(whole) / len(x), of(len(whole), len(x), "experiments name their data, code and environment") + ".", "Add what is missing to the experiments.", link),
        check("Random numbers have a fixed seed", None if not scans else 1 - len(loose) / len(scans), of(len(loose), len(scans), "code checks found random numbers without a seed") + ".", "Set a seed where your code draws random numbers.", link),
    ])


async def progress(session: AsyncSession, p: Project, today: date) -> dict:
    stages = list(await session.scalars(select(JourneyStage).where(JourneyStage.project_id == p.id).order_by(JourneyStage.position)))
    tasks = list(await session.scalars(select(ProjectTask).where(ProjectTask.project_id == p.id)))
    marks = list(await session.scalars(select(Milestone).where(Milestone.project_id == p.id)))
    link = f"/planner/{p.id}"
    if not (stages or tasks or marks):
        return area("progress", [check("The work is planned", None, "The project has no plan, task or milestone.", "Make a plan in the PhD Journey Planner.", link)])
    j = planner.progress(stages, today)
    due = [s for s in stages if s.end_date and s.end_date < today and s.status != "skipped"]
    dated = [x for x in (*tasks, *marks) if x.due_date and x.due_date < today]
    late = [x for x in dated if x.status != "done"]
    last = await session.scalar(select(func.max(ProjectActivity.created_at)).where(ProjectActivity.project_id == p.id))
    saved = await session.scalar(select(func.max(Chapter.updated_at)).where(Chapter.project_id == p.id, Chapter.word_count > 0))
    newest = max((x for x in (last, saved, *(t.updated_at for t in tasks)) if x), default=None)
    days = (datetime.now(UTC) - newest).days if newest else None
    return area("progress", [
        check("The stages are on time", None if not due else 1 - len(j["late"]) / len(due), f"{j['done']} of {j['stages']} stages are done. Late: {', '.join(s['title'] for s in j['late'][:4]) or 'none'}.", "Finish the late stages, or move their dates if the plan has changed." if due else "", link),
        check("Tasks and milestones are done by their date", None if not dated else 1 - len(late) / len(dated), f"{len(late)} of {len(dated)} that were due are still open.", "Finish the overdue items, or give them a new date." if dated else "", link),
        check("The next steps have dates", None if p.status == "completed" else bool(any(x.due_date and x.due_date >= today and x.status != "done" for x in (*tasks, *marks)) or any(s.end_date and s.end_date >= today and s.status != "done" for s in stages)),
              "It looks for an open task, milestone or stage with a date from today on.", "Give your next step a date.", link),
        check("There was recent activity", None if days is None else 1 if days <= 21 else 0.5 if days <= 60 else 0, "Nothing was recorded yet." if days is None else f"The last recorded change was {days} days ago.", "Nothing was recorded for some weeks. Take up a small next step.", link),
    ])


async def documentation(session: AsyncSession, p: Project, today: date) -> dict:
    chapters = list(await session.scalars(select(Chapter).where(Chapter.project_id == p.id)))
    data = list(await session.scalars(select(Document).where(Document.project_id == p.id, Document.ext.in_((".csv", ".xlsx")))))
    known = set((await session.scalars(select(DocumentAnalysis.document_id).where(DocumentAnalysis.document_id.in_([d.id for d in data]), DocumentAnalysis.kind == "dataset"))).all()) if data else set()
    named = {r.data.get("sha256") for r in await repro.records(session, p.id) if r.kind == "dataset"}
    meetings = list(await session.scalars(select(Meeting).where(Meeting.project_id == p.id, Meeting.held_at < datetime.combine(today - timedelta(days=2), datetime.min.time(), UTC))))
    ready, noted = [d for d in data if d.id in known or d.sha256 in named], [m for m in meetings if (m.notes + m.decisions).strip()]
    home, parts = f"/projects/{p.id}", [bool(p.abstract.strip()), bool(p.domain.strip()), bool(p.methodology.strip())]
    begun = [c for c in chapters if c.word_count >= 100]
    return area("documentation", [
        check("The project is described", sum(parts) / 3, f"{sum(parts)} of these 3 are filled in: summary, field, methodology.", "Fill in the summary, the field and the methodology.", home),
        check("Chapters are written down", None if not chapters else len(begun) / len(chapters), of(len(begun), len(chapters), "chapters have 100 words or more") + ".", "Start the empty chapters with a few notes, or remove those that you do not need.", f"/thesis/{p.id}"),
        check("Datasets are described", None if not data else len(ready) / len(data), of(len(ready), len(data), "data files were described or recorded as a version") + ".", "Record each data file in the Reproducibility Lab with a note on where it comes from.", f"/reproducibility/{p.id}"),
        check("Meetings have notes", None if not meetings else len(noted) / len(meetings), of(len(noted), len(meetings), "past meetings have notes or decisions") + ".", "Write down what was decided in your meetings.", f"/planner/{p.id}"),
    ])


async def assess(session: AsyncSession, p: Project, today: date | None = None) -> list[dict]:
    today = today or datetime.now(UTC).date()
    return [questions(p), await literature(session, p, today), await evidence_area(session, p), await methodology(session, p), await citations(session, p),
            await reproducibility(session, p), await progress(session, p, today), await documentation(session, p, today)]


def report(p: Project, areas: list[dict], day: date) -> str:
    out = [f"# Research health of {p.title}", "", f"As of {day}.", "", NOTE, "", "| Area | Score |", "|---|---|", *(f"| {a['title']} | {'No score yet' if a['score'] is None else str(a['score']) + ' of 100'} |" for a in areas), ""]
    for a in areas:
        out += [f"## {a['title']}", "", *(f"- {c['text']}: {'not counted' if c['value'] is None else str(round(100 * c['value'])) + '%'}. {c['found']}" for c in a["checks"]), ""]
        if a["recommendations"]:
            out += ["What you could do:", "", *(f"- {r['text']}" for r in a["recommendations"]), ""]
    return "\n".join(out)


async def snapshot_rows(session: AsyncSession, project_id: uuid.UUID) -> list:
    from .models import HealthSnapshot
    return list(await session.scalars(select(HealthSnapshot).where(HealthSnapshot.project_id == project_id).order_by(HealthSnapshot.taken_on.desc()).limit(60)))
