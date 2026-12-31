"""Document intelligence: upload, read, analyse, compare and delete."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select

from app.answers import Listed, says, shown
from app.config import settings
from app.deps import CurrentUser, PageDep, PremiumUser, SessionDep, get_project_for
from app.modules.jobs.answers import Problem
from app.ratelimit import rate_limit
from app.security import audit

from . import answers, service
from .config import research_settings
from .errors import ResearchError
from .models import Document, DocumentAnalysis
from .sandbox import run_engine
from .validation import MEDIA, safe_name

router = APIRouter(prefix="/documents", tags=["documents"])
Ocr = Literal["auto", "always", "never"]
Language = Annotated[str, Field(pattern=r"^[a-z]{3}(_[a-z]{3,4})?(\+[a-z]{3}(_[a-z]{3,4})?){0,3}$")]


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID
    project_id: uuid.UUID | None
    filename: str
    ext: str
    size_bytes: int
    sha256: str
    status: str
    error: shown(dict | None, Problem | None)
    title: str | None
    page_count: int | None
    char_count: int | None
    table_count: int | None
    used_ocr: bool
    file_metadata: shown(dict, dict[str, Any])
    warnings: shown(list, list[str])
    injection_flags: shown(list, list[answers.Flag])
    created_at: datetime
    updated_at: datetime


class DocumentList(BaseModel):
    items: list[DocumentOut]
    total: int


class BatchUploaded(DocumentList):
    failures: list[answers.RefusedFile]


class AnalysisOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    kind: str
    origin: str
    result: dict[str, Any]
    created_at: datetime


class DocumentPatch(BaseModel):
    filename: str | None = Field(None, min_length=1, max_length=255)
    project_id: uuid.UUID | None = None


class AnalyseIn(BaseModel):
    kind: Literal["auto", "paper", "dataset", "summary"] = "auto"
    sheet: str | None = Field(None, max_length=100)
    ai_consent: bool = Field(False, description="Needed for kind=summary: the text is sent to Anthropic's Claude API.")


class ReprocessIn(BaseModel):
    ocr: Ocr = "auto"
    language: Language = "eng"


class CompareIn(BaseModel):
    document_ids: list[uuid.UUID] = Field(min_length=2, max_length=20)
    mode: Literal["papers", "text"] = Field(
        "papers",
        description="papers: designs, samples, results side by side. text: what changed between two versions.",
    )


class BatchIn(BaseModel):
    document_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)


def attachment(name: str) -> dict:
    ascii_name = name.encode("ascii", "ignore").decode().replace('"', "").replace("\\", "") or "file"
    return {
        "Content-Disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(name, safe='')}",
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-store",
    }


async def _read(file: UploadFile) -> bytes:
    limit = research_settings().max_upload_bytes
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise ResearchError("file_too_large", f"The limit is {settings.max_upload_mb} MB for one file.")
    return data


@router.post(
    "",
    status_code=201,
    response_model=DocumentOut,
    dependencies=[Depends(rate_limit("documents-upload", 60, 60))],
)
async def upload(
    user: PremiumUser,
    session: SessionDep,
    background: BackgroundTasks,
    file: Annotated[UploadFile, File()],
    project_id: Annotated[uuid.UUID | None, Form()] = None,
    ocr: Annotated[Ocr, Form()] = "auto",
    language: Annotated[Language, Form()] = "eng",
):
    """Store a file and read it in the background. Poll GET /documents/{id} until status is ready or failed."""
    doc = await service.create(session, user, file.filename, await _read(file), project_id)
    await session.commit()
    await session.refresh(doc)
    out = DocumentOut.model_validate(doc)
    service.schedule(background, doc.id, ocr, language)
    return out


@router.post("/batch", status_code=201, dependencies=[Depends(rate_limit("documents-batch", 10, 60))],
             responses=says(BatchUploaded, 201))
async def upload_batch(
    user: PremiumUser,
    session: SessionDep,
    background: BackgroundTasks,
    files: Annotated[list[UploadFile], File()],
    project_id: Annotated[uuid.UUID | None, Form()] = None,
):
    """Up to 20 files. A refused file is listed under failures and does not stop the others."""
    if len(files) > 20:
        raise ResearchError("invalid_input", "Upload at most 20 files at a time.")
    if project_id:
        await get_project_for(user, project_id, session, write="team")
    items, failures = [], []
    for f in files:
        try:
            doc = await service.create(session, user, f.filename, await _read(f), project_id)
        except ResearchError as exc:
            failures.append({"filename": f.filename, "code": exc.code, "message": exc.message})
            continue
        await session.commit()
        await session.refresh(doc)
        items.append(DocumentOut.model_validate(doc))
        service.schedule(background, doc.id)
    return {"items": items, "total": len(items), "failures": failures}


@router.get("", response_model=DocumentList)
async def list_documents(
    user: CurrentUser,
    session: SessionDep,
    page: PageDep,
    project_id: uuid.UUID | None = None,
    q: str | None = None,
    status: Literal["processing", "ready", "failed"] | None = None,
    ext: str | None = None,
):
    """The user's own documents. With project_id also those of a project the user supervises."""
    if project_id:
        await get_project_for(user, project_id, session)
        where = [Document.project_id == project_id]
    else:
        where = [Document.owner_id == user.id]
    if q:
        where.append(or_(Document.filename.icontains(q, autoescape=True), Document.title.icontains(q, autoescape=True)))
    if status:
        where.append(Document.status == status)
    if ext:
        where.append(Document.ext == "." + ext.lstrip(".").lower())
    rows = await session.scalars(
        select(Document)
        .where(*where)
        .order_by(Document.created_at.desc(), Document.id)
        .limit(page.limit)
        .offset(page.offset)
    )
    return {
        "items": list(rows),
        "total": await session.scalar(select(func.count()).select_from(Document).where(*where)),
    }


@router.post("/compare", dependencies=[Depends(rate_limit("documents-compare", 20, 60))],
             responses=says(answers.DocumentsCompared))
async def compare(body: CompareIn, user: PremiumUser, session: SessionDep):
    docs = await service.get_documents(session, user, body.document_ids)
    if len(docs) < 2:
        raise ResearchError("invalid_input", "Choose at least two different documents.")
    if body.mode == "text" and len(docs) != 2:
        raise ResearchError("invalid_input", "Compare two documents when you look for changes in the text.")
    named = service.named_files(docs)
    files = {n: await service.get_bytes(d) for n, d in named.items()}
    r = (await run_engine("diff" if body.mode == "text" else "compare", {"files": list(files)}, files)).result
    return {"mode": body.mode, "documents": [{"id": d.id, "name": n} for n, d in named.items()], **r}


@router.post("/batch-analyse", dependencies=[Depends(rate_limit("documents-batch", 10, 60))],
             responses=says(answers.BatchAnalysis))
async def batch_analyse(body: BatchIn, user: PremiumUser, session: SessionDep):
    """Analyse several papers. Earlier analyses are reused."""
    records, failures = await service.paper_records(
        session, user, await service.get_documents(session, user, body.document_ids)
    )
    await session.commit()
    return {"items": records, "total": len(records), "failures": failures}


@router.get("/{document_id}", response_model=DocumentOut)
async def get_document(document_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    return await service.get_document(session, user, document_id)


@router.patch("/{document_id}", response_model=DocumentOut)
async def patch_document(document_id: uuid.UUID, body: DocumentPatch, user: CurrentUser, session: SessionDep):
    doc = await service.get_document(session, user, document_id, write=True)
    if body.filename:
        name = safe_name(body.filename)
        doc.filename = name if name.lower().endswith(doc.ext) else name + doc.ext
    if "project_id" in body.model_fields_set:
        if body.project_id:
            await get_project_for(user, body.project_id, session, write="team")
        doc.project_id = body.project_id
    await session.commit()
    await session.refresh(doc)
    return doc


@router.delete("/{document_id}", status_code=204)
async def delete_document(document_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    """Removes the file, its text and its analyses for good."""
    await service.delete(session, user, await service.get_document(session, user, document_id, write=True))
    await session.commit()


@router.get("/{document_id}/content", responses=says(answers.ContentAnswer))
async def content(
    document_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
    part: Literal["pages", "tables"] = "pages",
    offset: int = 0,
    limit: int = 20,
):
    """Extracted pages or tables, a part at a time. The text is untrusted content."""
    doc = await service.get_document(session, user, document_id)
    items = getattr(await service.get_content(session, doc), part)
    offset, limit = max(0, offset), min(max(1, limit), 100)
    return {"items": items[offset : offset + limit], "total": len(items), "content_is_untrusted": True}


@router.get("/{document_id}/download", response_class=Response)
async def download(document_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    doc = await service.get_document(session, user, document_id)
    if doc.owner_id != user.id:
        await audit(session, user.id, "document.download_by_supervisor", doc.id)
        await session.commit()
    return Response(await service.get_bytes(doc), media_type=MEDIA[doc.ext], headers=attachment(doc.filename))


@router.post("/{document_id}/reprocess", response_model=DocumentOut)
async def reprocess(
    document_id: uuid.UUID,
    body: ReprocessIn,
    user: PremiumUser,
    session: SessionDep,
    background: BackgroundTasks,
):
    """Read the file again, for example with OCR or in another language."""
    doc = await service.get_document(session, user, document_id, write=True)
    if doc.status == "processing" and not service.is_stale(doc):
        raise ResearchError("not_ready", "The document is still being read.")
    doc.status, doc.error, doc.updated_at = "processing", None, func.now()
    await session.commit()
    await session.refresh(doc)
    out = DocumentOut.model_validate(doc)
    service.schedule(background, doc.id, body.ocr, body.language)
    return out


@router.post(
    "/{document_id}/analyse",
    response_model=AnalysisOut,
    dependencies=[Depends(rate_limit("documents-analyse", 30, 60))],
)
async def analyse(document_id: uuid.UUID, body: AnalyseIn, user: PremiumUser, session: SessionDep):
    """paper and dataset run on this server. summary sends the text to Claude and needs ai_consent."""
    doc = await service.get_document(session, user, document_id)
    row = await service.analyse(session, user, doc, body.kind, body.sheet, body.ai_consent)
    await session.commit()
    await session.refresh(row)
    return row


@router.get("/{document_id}/analyses", responses=says(Listed[AnalysisOut]))
async def analyses(document_id: uuid.UUID, user: CurrentUser, session: SessionDep, page: PageDep):
    await service.get_document(session, user, document_id)
    where = DocumentAnalysis.document_id == document_id
    rows = await session.scalars(
        select(DocumentAnalysis)
        .where(where)
        .order_by(DocumentAnalysis.created_at.desc())
        .limit(page.limit)
        .offset(page.offset)
    )
    return {
        "items": [AnalysisOut.model_validate(r) for r in rows],
        "total": await session.scalar(select(func.count()).select_from(DocumentAnalysis).where(where)),
    }
