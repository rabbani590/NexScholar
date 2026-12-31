"""Reproducibility Lab: data versions, environments, runs, repeats and where a result came from. Uploaded code is read, never run."""

import hashlib
import json
import re
import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response, UploadFile
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select

from app.answers import says, shown
from app.deps import CurrentUser, SessionDep, access_to, get_project_for, note_activity
from app.errors import AppError, NotFound
from app.models import Project, User
from app.modules.documents import service as documents
from app.modules.documents.models import Document
from app.modules.documents.router import attachment
from app.modules.documents.sandbox import run_engine
from app.modules.documents.validation import MEDIA
from app.modules.features.service import feature
from app.modules.statistics.models import StatisticsRun
from app.ratelimit import rate_limit

from . import answers, service
from .models import ReproRecord

router = APIRouter(prefix="/projects/{project_id}/repro", tags=["reproducibility lab"])
Allowed = Annotated[User, Depends(feature("reproducibility"))]
heavy = Depends(rate_limit("repro", 20, 60))
CODE = (".py", ".r", ".rmd", ".qmd", ".ipynb")
SECRET = re.compile(r"(?i)\b(?:api[-_]?key|token|secret|passw(?:or)?d)\b\s*[=:]\s*\S+")
Label = Annotated[str, Field(pattern=r"^[DEXCS]\d{1,6}$")]
Sha = Annotated[str, Field(pattern=r"^[0-9a-fA-F]{64}$")]
Note = Annotated[str, Field(max_length=2000)]


class DatasetIn(BaseModel):
    document_id: uuid.UUID
    name: str = Field("", max_length=300)
    note: Note = ""
    parent: Label | None = Field(None, description="The version that this one was made from")


class EnvironmentIn(BaseModel):
    name: str = Field(min_length=1, max_length=300)
    text: str = Field(min_length=3, max_length=200_000, description="Output of pip freeze, a requirements or conda file, or sessionInfo() of R")
    python: str | None = Field(None, max_length=30)
    platform: str | None = Field(None, max_length=200)
    note: Note = ""


class CodeRef(BaseModel):
    url: str | None = Field(None, max_length=500, pattern=r"^https?://")
    name: str | None = Field(None, max_length=300)
    version: str | None = Field(None, max_length=100, description="Commit, tag or release")


class Output(BaseModel):
    name: str = Field(min_length=1, max_length=300)
    sha256: Sha | None = None


class ExperimentIn(BaseModel):
    name: str = Field(min_length=1, max_length=300)
    status: Literal["succeeded", "failed"] = "succeeded"
    seed: int | None = None
    no_randomness: bool = Field(False, description="The method uses no random numbers, so no seed is needed")
    params: dict[Annotated[str, Field(max_length=100)], str | int | float | bool | None] = Field(default={}, max_length=100)
    metrics: dict[Annotated[str, Field(max_length=100)], float] = Field(default={}, max_length=100)
    outputs: list[Output] = Field(default=[], max_length=100)
    datasets: list[Label] = Field(default=[], max_length=20)
    environment: Label | None = None
    code: CodeRef = CodeRef()
    log: str = Field("", max_length=50_000)
    ran_at: AwareDatetime | None = None
    note: Note = ""

    @field_validator("log")
    @classmethod
    def no_secrets(cls, v):
        if SECRET.search(v):
            raise ValueError("The log seems to hold a password or a key. Take it out first.")
        return v

    @field_validator("ran_at")
    @classmethod
    def past(cls, v):
        if v and v > datetime.now(UTC):
            raise ValueError("A run cannot be in the future.")
        return v


class RepeatIn(BaseModel):
    tolerance: float = Field(0, ge=0, le=1)


class CompareIn(RepeatIn):
    first: Label
    second: Label


class DataDiffIn(BaseModel):
    first: Label
    second: Label
    key: str | None = Field(None, max_length=200, description="The column that identifies a row")
    show_values: bool = False


class RecordPatch(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=300)
    note: Note | None = None


class RecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: str
    label: str
    title: str
    note: str
    origin: str
    data: shown(dict, answers.RecordData)
    author_name: str
    created_at: datetime


class ReproOut(BaseModel):
    access: str
    project_title: str
    records: list[RecordOut]
    status: answers.ReproStatus
    verdicts: dict[str, str]
    statistics: list[answers.RepeatableRun]


async def _project(project_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> Project:
    return await get_project_for(user, project_id, session)


async def _team(project_id: uuid.UUID, user: Allowed, session: SessionDep) -> Project:
    return await get_project_for(user, project_id, session, write="team")


Reader, Writer = Annotated[Project, Depends(_project)], Annotated[Project, Depends(_team)]


async def _runs(session, project) -> list[StatisticsRun]:
    return list(await session.scalars(select(StatisticsRun).where(StatisticsRun.project_id == project.id).order_by(StatisticsRun.created_at.desc()).limit(500)))


async def _done(session, project, user, row: ReproRecord) -> RecordOut:
    await note_activity(session, project.id, user, "repro.added", f"{row.label} {row.title}"[:300], row.id)
    await session.commit()
    await session.refresh(row)
    return RecordOut.model_validate(row)


@router.get("", responses=says(ReproOut))
async def read(project: Reader, user: CurrentUser, session: SessionDep):
    rows, runs = await service.records(session, project.id), await _runs(session, project)
    return {"access": await access_to(user, project, session), "project_title": project.title, "records": [RecordOut.model_validate(r) for r in rows], "status": service.status(rows, runs), "verdicts": service.VERDICTS,
            "statistics": [{"id": r.id, "title": r.title, "test": r.test, "dataset_name": r.dataset_name, "created_at": r.created_at, "alpha": r.alpha, "params": r.params, "repeatable": r.document_id is not None,
                            "provenance": r.result.get("provenance")} for r in runs]}


@router.post("/datasets", status_code=201, dependencies=[heavy], responses=says(RecordOut, 201))
async def add_dataset(body: DatasetIn, project: Writer, user: Allowed, session: SessionDep):
    """Register an uploaded data file as a version. Its fingerprint, size and columns are measured, not typed."""
    doc = await documents.get_document(session, user, body.document_id)
    if doc.project_id != project.id:
        raise NotFound("Document")
    if doc.ext not in documents.DATASETS:
        raise AppError(422, "unsupported_type", "Register a CSV or XLSX file.")
    if body.parent:
        await service.by_label(session, project.id, body.parent, "dataset")
    same = next((r for r in await service.records(session, project.id) if r.kind == "dataset" and r.data.get("sha256") == doc.sha256), None)
    if same:
        raise AppError(409, "already_there", f"This exact content is registered as {same.label}.")
    shape = (await run_engine("data_shape", {"file": "data" + doc.ext}, {"data" + doc.ext: await documents.get_bytes(doc)})).result
    row = await service.add(session, project.id, user, "dataset", body.name or doc.filename, {"document_id": str(doc.id), "sha256": doc.sha256, "bytes": doc.size_bytes, "parent": body.parent, **shape}, "measured", body.note)
    return await _done(session, project, user, row)


@router.post("/datasets/compare", dependencies=[heavy], responses=says(answers.DatasetDiff))
async def compare_datasets(body: DataDiffIn, project: Reader, user: CurrentUser, session: SessionDep):
    """What changed between two versions. Values stay hidden unless asked for, since rows may describe people."""
    files = {}
    for name, label in (("old", body.first), ("new", body.second)):
        r = await service.by_label(session, project.id, label, "dataset")
        doc = await session.get(Document, uuid.UUID(r.data["document_id"])) if r.data.get("document_id") else None
        if doc is None or doc.project_id != project.id or doc.sha256 != r.data["sha256"]:
            raise AppError(409, "version_lost", f"The file of {label} is not stored here, so only its fingerprint is known.")
        files[name + doc.ext] = await documents.get_bytes(doc)
    if len(files) < 2 or body.first == body.second:
        raise AppError(422, "validation_error", "Choose two different versions.")
    old, new = files
    r = (await run_engine("data_versions", {"old": old, "new": new, "key": body.key, "show_values": body.show_values}, files)).result
    return {**r, "from": body.first, "to": body.second}


@router.post("/environments", status_code=201, responses=says(RecordOut, 201))
async def add_environment(body: EnvironmentIn, project: Writer, user: Allowed, session: SessionDep):
    pk, loose, told = service.packages(body.text)
    if not pk:
        raise AppError(422, "no_packages", "No package with a version was found. Paste the output of pip freeze, conda list --export or sessionInfo().")
    data = {"python": body.python or told.get("python"), "r": told.get("r"), "platform": body.platform or told.get("platform"), "packages": pk, "without_version": loose}
    return await _done(session, project, user, await service.add(session, project.id, user, "environment", body.name, data, "stated", body.note))


@router.get("/environments/compare", responses=says(answers.EnvironmentDiff))
async def compare_environments(first: Label, second: Label, project: Reader, session: SessionDep):
    a, b = [await service.by_label(session, project.id, x, "environment") for x in (first, second)]
    return service.compare_environments(a.data, b.data)


@router.post("/experiments", status_code=201, responses=says(RecordOut, 201))
async def add_experiment(body: ExperimentIn, project: Writer, user: Allowed, session: SessionDep):
    """Record a run that was made elsewhere, as you state it. Its numbers are kept and not checked."""
    for x in body.datasets:
        await service.by_label(session, project.id, x, "dataset")
    if body.environment:
        await service.by_label(session, project.id, body.environment, "environment")
    data = body.model_dump(mode="json", exclude={"name", "note"})
    data["outputs"] = [{**o, "sha256": o["sha256"].lower() if o["sha256"] else None} for o in data["outputs"]]
    return await _done(session, project, user, await service.add(session, project.id, user, "experiment", body.name, data, "stated", body.note))


@router.get("/experiments/{label}/trace", responses=says(answers.Trace))
async def trace(label: Label, project: Reader, session: SessionDep):
    x = await service.by_label(session, project.id, label, "experiment")
    steps = service.trace(await service.records(session, project.id), x)
    return {"run": x.label, "steps": steps, "complete": not any(s["missing"] for s in steps)}


@router.post("/experiments/compare", status_code=201, responses=says(RecordOut, 201))
async def compare_experiments(body: CompareIn, project: Writer, user: Allowed, session: SessionDep):
    """Compare a run with its repeat, by shared metrics and file fingerprints."""
    if body.first == body.second:
        raise AppError(422, "validation_error", "Choose two different runs.")
    a, b = [await service.by_label(session, project.id, x, "experiment") for x in (body.first, body.second)]
    data = service.compare_experiments(a, b, body.tolerance)
    if data["verdict"] == "not_comparable":
        raise AppError(409, "not_comparable", service.VERDICTS["not_comparable"])
    return await _done(session, project, user, await service.add(session, project.id, user, "repeat", f"{a.label} and {b.label}", data, "stated"))


@router.post("/statistics/{run_id}/repeat", status_code=201, dependencies=[heavy], responses=says(RecordOut, 201))
async def repeat_statistics(run_id: uuid.UUID, body: RepeatIn, project: Writer, user: Allowed, session: SessionDep):
    """Really run a stored analysis again on the same data and compare every value."""
    run = await session.get(StatisticsRun, run_id)
    if run is None or run.project_id != project.id:
        raise NotFound("Analysis")
    data = await service.repeat_statistics(session, user, run, body.tolerance)
    return await _done(session, project, user, await service.add(session, project.id, user, "repeat", f"Repeat of {run.title}", data, "measured"))


@router.post("/scan", status_code=201, dependencies=[heavy], responses=says(RecordOut, 201))
async def scan(files: list[UploadFile], project: Writer, user: Allowed, session: SessionDep):
    """Read scripts and notebooks for unset seeds, cells out of order and paths of one computer. They are not run, and only the findings and fingerprints are kept."""
    if not 1 <= len(files) <= 20:
        raise AppError(422, "validation_error", "Choose 1 to 20 files.")
    got = {}
    for f in files:
        name = re.sub(r"[^\w.\- ]", "_", (f.filename or "").replace("\\", "/").split("/")[-1])[-120:].lstrip(".")
        if not name.lower().endswith(CODE):
            raise AppError(422, "unsupported_type", "Choose Python, R, R Markdown, Quarto or notebook files.")
        data = await f.read(5 * 1024 * 1024 + 1)
        if len(data) > 5 * 1024 * 1024:
            raise AppError(413, "too_large", f"{name} is larger than 5 MB.")
        if name in got:
            raise AppError(422, "validation_error", f"Two files are called {name}.")
        got[name] = data
    r = (await run_engine("code_scan", {"files": list(got)}, got)).result
    r["files"] = [{**x, "sha256": hashlib.sha256(got[x["file"]]).hexdigest()} for x in r["files"]]
    title = ", ".join(got)
    return await _done(session, project, user, await service.add(session, project.id, user, "scan", title, r, "measured"))


@router.post("/import", dependencies=[heavy], responses=says(answers.TakenIn))
async def take_in(file: UploadFile, project: Writer, user: Allowed, session: SessionDep):
    """Bring in .phd-research/repro.json, which the plugin writes when it runs and repeats scripts on your own computer."""
    data = await file.read(5 * 1024 * 1024 + 1)
    if len(data) > 5 * 1024 * 1024:
        raise AppError(413, "too_large", "The record is larger than 5 MB.")
    st = (await run_engine("repro_record", {"file": "repro.json"}, {"repro.json": data})).result
    try:
        r = await service.take_in(session, project.id, user, st)
    except (KeyError, TypeError, ValueError, AttributeError):
        raise AppError(422, "bad_format", "This record is damaged or was not written by the plugin.") from None
    await note_activity(session, project.id, user, "repro.added", f"{r['added']} entries from the plugin's record", project.id)
    await session.commit()
    return r


async def _record(session, project, record_id) -> ReproRecord:
    r = await session.get(ReproRecord, record_id)
    if r is None or r.project_id != project.id:
        raise NotFound("Entry")
    return r


@router.patch("/records/{record_id}", response_model=RecordOut)
async def change(record_id: uuid.UUID, body: RecordPatch, project: Writer, session: SessionDep):
    """Name and note can change. What was recorded cannot, so that the history stays honest."""
    r = await _record(session, project, record_id)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(r, k, v)
    await session.commit()
    await session.refresh(r)
    return r


@router.delete("/records/{record_id}", status_code=204)
async def delete(record_id: uuid.UUID, project: Writer, user: Allowed, session: SessionDep):
    r = await _record(session, project, record_id)
    if r.author_id != user.id and project.owner_id != user.id:
        raise NotFound("Entry")
    used = [x.label for x in await service.records(session, project.id) if r.label in [*(x.data.get("datasets") or []), *(x.data.get("runs") or []), x.data.get("environment"), x.data.get("parent"), x.data.get("run")]]
    if used:
        raise AppError(409, "in_use", f"{', '.join(used[:10])} refer to {r.label}. Delete those first.")
    await note_activity(session, project.id, user, "repro.deleted", f"{r.label} {r.title}"[:300], r.id)
    await session.delete(r)
    await session.commit()


@router.get("/report", dependencies=[Depends(rate_limit("repro-report", 20, 60))], response_class=Response)
async def report(project: Reader, session: SessionDep, format: Literal["docx", "pdf", "md", "json"] = "docx"):
    rows, runs = await service.records(session, project.id), await _runs(session, project)
    if format == "json":
        body = {"project": project.title, "generated": datetime.now(UTC).isoformat(), "status": service.status(rows, runs), "records": [RecordOut.model_validate(r).model_dump(mode="json") for r in rows],
                "statistics": [{"id": str(r.id), "title": r.title, "test": r.test, "params": r.params, "alpha": r.alpha, "dataset_sha256": r.dataset_sha256, "result": r.result} for r in runs]}
        return Response(json.dumps(body, ensure_ascii=False, indent=2), media_type="application/json", headers=attachment("reproducibility.json"))
    text = service.report(project, rows, runs)
    if format == "md":
        return Response(text, media_type="text/markdown; charset=utf-8", headers=attachment("reproducibility.md"))
    r = await run_engine("document", {"markdown": text, "title": "Reproducibility report", "formats": [format]})
    if f"report.{format}" not in r.files:
        raise AppError(422, "export_failed", r.result.get("pdf_problem") or "The report could not be written in this format.")
    return Response(r.files[f"report.{format}"], media_type=MEDIA["." + format], headers=attachment(f"reproducibility.{format}"))
