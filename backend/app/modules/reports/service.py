"""Reports as Word and PDF. Results go in with their source, and the engine refuses a numeric result that has none."""

from __future__ import annotations

import asyncio
import uuid
from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import get_project_for
from app.errors import AppError
from app.lifecycle import on_project_delete, on_user_delete
from app.modules.documents import service as documents
from app.modules.documents.errors import ResearchError
from app.modules.documents.sandbox import EngineResult, run_engine
from app.modules.documents.storage import new_key, storage
from app.modules.literature import service as literature
from app.modules.statistics import service as statistics
from app.modules.thesis import export as thesis

from .models import Report

AI_NOTE = "> **AI-generated draft.** This text was written with an AI system and has not been verified. Check every statement, number and reference against its source before you use it.\n\n"  # noqa: E501


async def render_markdown(title: str, markdown: str, fmt: Literal["docx", "pdf"]) -> bytes:
    """Any Markdown text as a Word or PDF file. For other modules, such as the thesis export."""
    made = await run_engine("document", {"markdown": markdown, "title": title, "formats": [fmt]})
    if fmt == "pdf" and made.result["pdf_problem"]:
        if data := await _other_scripts(title, markdown, {}):
            return data
        raise ResearchError("pdf_not_possible", made.result["pdf_problem"])
    return made.files[f"report.{fmt}"]


def _cell(v):
    return f"{v:.4g}" if isinstance(v, float) else v


async def _run_sections(run, n: int, files: dict) -> tuple[list[dict], list[dict]]:
    """One analysis as claims with their dataset and test, its first tables and its first figure."""
    out, source = run.output, {"dataset_sha256": run.dataset_sha256, "test": run.test}
    claims = [
        {"id": f"R{n}.{i}", "type": "evidence", "text": t, "source": source}
        for i, t in enumerate(out["interpretation"], 1)
    ]
    bad = [a for a in out["assumptions"] if a["state"] == "questionable"]
    claims += [
        {
            "id": f"R{n}.A{i}",
            "type": "evidence",
            "text": f"Assumption check, {a['check']}{' (' + str(a['applies_to']) + ')' if a['applies_to'] else ''}: this assumption is questionable.",  # noqa: E501
            "source": source,
        }
        for i, a in enumerate(bad, 1)
    ]
    claims += [{"id": f"R{n}.L{i}", "type": "suggestion", "text": t} for i, t in enumerate(out["limitations"], 1)]
    sections = [{"heading": run.title, "claims": [c["id"] for c in claims]}]
    if run.figures:
        name = f"figure-{n}.png"
        files[name] = await storage().get(run.figures[0]["png"])
        sections[0] |= {"figure": name, "figure_caption": run.figures[0]["caption"]}
    for t in out["tables"][:4]:
        rows = [[_cell(v) for v in r] for r in t["rows"][:60]]
        sections.append(
            {
                "heading": f"{run.title}: {t['caption'][:1].lower()}{t['caption'][1:]}",
                "table": {
                    "caption": t["caption"]
                    + (f" (first {len(rows)} of {t['rows_total']} rows)" if t["rows_total"] > len(rows) else ""),
                    "columns": t["columns"],
                    "rows": rows,
                },
            }
        )
    return sections, claims


async def create(
    session: AsyncSession,
    user,
    *,
    title: str,
    project_id: uuid.UUID | None,
    author: str | None,
    markdown: str | None,
    origin: str,
    sections: list[dict],
    claims: list[dict],
    run_ids: list,
    document_ids: list,
    paper_ids: list,
    style: str,
) -> Report:
    if project_id:
        await get_project_for(user, project_id, session, write=True)
    files: dict[str, bytes] = {}
    if markdown is not None:
        if sections or claims or run_ids or document_ids or paper_ids:
            raise ResearchError("invalid_input", "Give either a finished text or the parts of an evidence report.")
        body = (AI_NOTE if origin == "ai" else "") + markdown
        if not markdown.lstrip().startswith("# "):
            body = f"# {title}\n\n{body}"
        made, kind, warnings = (
            await run_engine("document", {"markdown": body, "title": title}),
            "document",
            [],
        )
        warnings = [{"problem": "A gap is left to complete", "excerpt": g} for g in made.result["to_complete"]]
    else:
        kind, origin = "evidence", "computation" if run_ids and not sections else "researcher"
        spec = {"title": title, "sections": [dict(s) for s in sections], "not_checked": []}
        if author:
            spec["author"] = author
        ledger = list(claims)
        for n, i in enumerate(dict.fromkeys(run_ids), 1):
            more, found = await _run_sections(await statistics.get_run(session, user, i), n, files)
            spec["sections"] += more
            ledger += found
        if document_ids:
            records, failures = await documents.paper_records(
                session, user, await documents.get_documents(session, user, document_ids)
            )
            if records:
                rows = (await run_engine("matrix", {"records": records, "fmt": "json"})).result["rows"]
                keep = [
                    k
                    for k in (
                        "Title",
                        "Design (draft)",
                        "Sample (draft)",
                        "Main result (draft)",
                        "Limitation (draft)",
                        "Checked by reader",
                    )
                    if k in rows[0]
                ]
                spec["sections"].append(
                    {
                        "heading": "Papers read",
                        "table": {
                            "caption": "Draft literature matrix",
                            "columns": keep,
                            "rows": [[r.get(k) or r.get("File") for k in keep] for r in rows],
                        },
                    }
                )
                spec["not_checked"].append(
                    "The literature matrix was filled in by pattern matching. Each cell has to be compared with the paper."  # noqa: E501
                )
            spec["not_checked"] += [f"{f['file']} could not be read: {f['message']}" for f in failures]
        if paper_ids:
            refs = [literature.as_reference(p) for p in await literature.collection(session, user, paper_ids, None)]
            spec["references"] = [
                ("" if style not in ("ieee", "vancouver") else f"[{n}] ") + x["text"]
                for n, x in enumerate(
                    (await run_engine("references", {"action": "format", "items": refs, "style": style})).result[
                        "items"
                    ],
                    1,
                )
            ]
        if not spec["sections"]:
            if not paper_ids:
                raise ResearchError("invalid_input", "The report has no content.")
            spec["sections"].append(
                {
                    "heading": "Collected literature",
                    "paragraphs": ["The references below were collected for this project."],
                }
            )
        if ledger:
            spec["ledger"] = {"claims": ledger}
        made = await run_engine("report", {"spec": spec}, files)
        warnings = made.result["warnings"] + [
            {"claim": c, "problem": "This claim is not used in the report"} for c in made.result["unused_claims"]
        ]
    if made.result.get("pdf_problem") and (
        data := await _other_scripts(title, made.files["report.md"].decode(), files)
    ):
        made.files["report.pdf"], made.result["pdf_problem"] = data, None
    return await _save(
        session,
        user,
        made,
        title=title,
        project_id=project_id,
        kind=kind,
        origin=origin,
        warnings=warnings,
        sources={
            "runs": [str(i) for i in run_ids],
            "documents": [str(i) for i in document_ids],
            "papers": [str(i) for i in paper_ids],
        },
    )


async def _other_scripts(title: str, markdown: str, images: dict[str, bytes]) -> bytes | None:
    """A PDF from the thesis exporter, which can shape scripts such as Telugu or Arabic when the server has
    their fonts. None if it cannot."""

    def work() -> bytes | None:
        body = markdown.removeprefix(f"# {title}\n")
        doc = thesis.Thesis(title, "", "", "", [thesis.Section(title, thesis.parse(body))], images)
        try:
            return thesis.to_pdf(doc)
        except AppError:  # no font for it
            return None

    return await asyncio.to_thread(work)


async def _save(session, user, made: EngineResult, **fields) -> Report:
    keys = {}
    try:
        for ext in ("docx", "pdf"):
            if data := made.files.get(f"report.{ext}"):
                keys[ext] = new_key("reports", user.id, "." + ext)
                await storage().put(keys[ext], data)
        row = Report(
            owner_id=user.id,
            markdown=made.files["report.md"].decode(),
            files=keys,
            pdf_problem=made.result.get("pdf_problem"),
            **fields,
        )
        session.add(row)
        await session.flush()
    except Exception:
        for k in keys.values():
            await storage().delete(k)
        raise
    return row


async def get_report(session: AsyncSession, user, report_id: uuid.UUID, write: bool = False) -> Report:
    return await statistics.owned(session, user, Report, report_id, "Report", write)


async def delete_report(session: AsyncSession, row: Report) -> None:
    documents.delete_files_after_commit(session, list(row.files.values()))
    await session.delete(row)


@on_user_delete
async def _purge_user(session, user_id):
    documents.delete_files_after_commit(
        session,
        [k for f in await session.scalars(select(Report.files).where(Report.owner_id == user_id)) for k in f.values()],
    )


@on_project_delete
async def _purge_project(session, project_id):
    for row in list(await session.scalars(select(Report).where(Report.project_id == project_id))):
        await delete_report(session, row)
