"""Statistical analyses on uploaded or typed data. Every number comes from the research engine."""

from __future__ import annotations

import hashlib
import json
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import get_project_for
from app.errors import AppError, NotFound
from app.lifecycle import on_project_delete, on_user_delete
from app.modules.documents import service as documents
from app.modules.documents.errors import ResearchError
from app.modules.documents.sandbox import run_engine
from app.modules.documents.storage import new_key, storage

from .catalogue import BY_ID
from .models import QualitativeProject, StatisticsRun
from .present import present


async def run(
    session: AsyncSession,
    user,
    *,
    test: str,
    params: dict,
    document_id: uuid.UUID | None = None,
    data: dict | list | None = None,
    sheet: str | None = None,
    alpha: float = 0.05,
    project_id: uuid.UUID | None = None,
    title: str | None = None,
    charts: bool = True,
) -> StatisticsRun:
    """Run one analysis and keep it. Give a dataset document or inline data. The caller commits."""
    spec = BY_ID.get(test)
    if spec is None:
        raise ResearchError("unknown_test", f"Unknown analysis '{test}'.", {"available": list(BY_ID)})
    if (document_id is None) == (data is None):
        raise ResearchError("no_data", "Give either a dataset document or inline data. Results are never invented.")
    params = {k: v for k, v in params.items() if v not in (None, "", [])}
    _check_params(spec, params)
    name, files, args = None, {}, {"data": data}
    if document_id:
        doc = await documents.get_document(session, user, document_id)
        if doc.ext not in documents.DATASETS:
            raise ResearchError("unsupported_type", "Statistics need a CSV or XLSX file.")
        name, digest = doc.filename, doc.sha256
        project_id = project_id or (doc.project_id if doc.owner_id == user.id else None)
        files, args = (
            {"dataset" + doc.ext: await documents.get_bytes(doc)},
            {"file": "dataset" + doc.ext, "sheet": sheet},
        )
    else:
        digest = hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    if project_id:
        await get_project_for(user, project_id, session, write=True)
    made = await run_engine(
        "statistics", {"test": test, "params": params, "alpha": alpha, "charts": charts, **args}, files
    )
    r = made.result
    res = r["result"]
    if isinstance(res.get("provenance"), dict):
        res["provenance"] |= {"dataset": name or "typed data", "dataset_sha256": digest}
    output = present(
        test,
        res,
        params,
        {
            k: v.replace("dataset.csv", name or "data.csv").replace("dataset.xlsx", name or "data.csv")
            if isinstance(v, str)
            else v
            for k, v in r["code"].items()
        },
    )
    output["chart_problems"] = r["chart_problems"]
    output["sheet"] = sheet  # without it the analysis could not be repeated
    figures = []
    try:
        for f in r["figures"]:
            fig = {"caption": f["caption"]}
            for kind, path in (("png", f["file"]), ("pdf", f["vector"])):
                fig[kind] = new_key("figures", user.id, "." + kind)
                await storage().put(fig[kind], made.files[path])
            figures.append(fig)
        row = StatisticsRun(
            owner_id=user.id,
            project_id=project_id,
            document_id=document_id,
            dataset_name=name,
            dataset_sha256=digest,
            test=test,
            family=spec["family"],
            title=title or f"{spec['name']}{': ' + name if name else ''}"[:300],
            params=params,
            alpha=alpha,
            result=res,
            output=output,
            figures=figures,
        )
        session.add(row)
        await session.flush()
    except Exception:
        for key in _keys(figures):
            await storage().delete(key)
        raise
    return row


def _check_params(spec: dict, params: dict) -> None:
    known = {p["name"]: p for p in spec["params"]}
    wrong, absent = (
        sorted(set(params) - set(known)),
        [p["name"] for p in spec["params"] if p["required"] and p["name"] not in params],
    )
    if wrong or absent:
        raise ResearchError(
            "invalid_input",
            f"{spec['name']}: "
            + "; ".join(
                filter(
                    None,
                    [
                        f"unknown option(s) {', '.join(wrong)}" if wrong else "",
                        f"missing {', '.join(absent)}" if absent else "",
                    ],
                )
            )
            + ".",
            {"params": spec["params"]},
        )
    for k, v in params.items():
        if isinstance(v, int) and "max" in known[k] and known[k]["kind"] == "integer" and v > known[k]["max"]:
            raise ResearchError("invalid_input", f"{k} can be at most {known[k]['max']}.")


def _keys(figures: list) -> list[str]:
    return [f[k] for f in figures for k in ("png", "pdf") if k in f]


async def get_run(session: AsyncSession, user, run_id: uuid.UUID, write: bool = False) -> StatisticsRun:
    return await owned(session, user, StatisticsRun, run_id, "Analysis", write)


async def owned(session: AsyncSession, user, model, item_id: uuid.UUID, what: str, write: bool = False):
    """A row that belongs to the user or, for reading, to a project the user supervises. Otherwise 404."""
    row = await session.get(model, item_id)
    if row is not None and row.owner_id != user.id:
        try:
            if write or row.project_id is None:
                raise NotFound(what)
            await get_project_for(user, row.project_id, session)
        except AppError:
            row = None
    if row is None:
        raise NotFound(what)
    return row


async def delete_run(session: AsyncSession, row: StatisticsRun) -> None:
    documents.delete_files_after_commit(session, _keys(row.figures))
    await session.delete(row)


@on_user_delete
async def _purge_user(session, user_id):
    documents.delete_files_after_commit(
        session,
        [
            k
            for f in await session.scalars(select(StatisticsRun.figures).where(StatisticsRun.owner_id == user_id))
            for k in _keys(f)
        ],
    )


@on_project_delete
async def _purge_project(session, project_id):
    for row in list(await session.scalars(select(StatisticsRun).where(StatisticsRun.project_id == project_id))):
        await delete_run(session, row)


# ---------- qualitative


async def qualitative_step(
    session: AsyncSession,
    row: QualitativeProject,
    action: str,
    args: dict | None = None,
    files: dict[str, bytes] | None = None,
    change: bool = False,
) -> dict:
    """One step of the engine on the stored record. A change locks the row, so two coders cannot overwrite each other."""  # noqa: E501
    if change:
        await session.refresh(row, with_for_update=True)
    r = (
        await run_engine(
            "qualitative",
            {"action": action, "state": row.state, "args": args or {}, "files": list(files or {})},
            files,
        )
    ).result
    if change:
        row.state = r["state"]
        await session.flush()
    return r["result"]
