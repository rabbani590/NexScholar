import re
import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import undefer
from starlette.concurrency import run_in_threadpool

from app.answers import says
from app.crud import apply_changes, paged
from app.deps import (
    CurrentUser,
    PageDep,
    PremiumUser,
    SessionDep,
    access_to,
    get_project_for,
    note_activity,
    note_visit,
)
from app.engine import engine_module, run_engine
from app.errors import AppError, NotFound
from app.models import User
from app.modules.projects.schemas import Listed
from app.modules.projects.service import reference_records
from app.modules.thesis import compare, export, images, service
from app.modules.thesis import schemas as s
from app.modules.thesis.models import (
    KINDS,
    Chapter,
    ChapterComment,
    ChapterSubmission,
    ChapterVersion,
    Suggestion,
    ThesisImage,
)
from app.ratelimit import rate_limit
from app.security import audit

from . import answers

router = APIRouter(tags=["thesis"])


# --- chapters ---

@router.get("/projects/{project_id}/chapters", response_model=Listed[s.ChapterSummary])
async def list_chapters(project_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    project = await get_project_for(user, project_id, session)
    items = await service.chapters_of(session, project.id)
    return {"items": items, "total": len(items)}


@router.post("/projects/{project_id}/chapters", response_model=s.ChapterOut, status_code=201)
async def create_chapter(project_id: uuid.UUID, data: s.ChapterCreate, user: PremiumUser, session: SessionDep):
    """A new project already has the eight standard chapters; this adds another."""
    project = await get_project_for(user, project_id, session, write=True)
    position = data.position
    if position is None:
        position = (await session.scalar(select(func.max(Chapter.position)).where(
            Chapter.project_id == project.id)) or 0) + 1
    chapter = Chapter(project_id=project.id, title=data.title, kind=data.kind, position=position, content="",
                      revision=1, status="draft")
    session.add(chapter)
    await session.flush()
    await service.save_content(session, chapter, data.content, user.id)
    await session.commit()
    await session.refresh(chapter)
    return chapter


@router.get("/chapters/{chapter_id}", response_model=s.ChapterDetail)
async def get_chapter(chapter_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    chapter, project = await service.get_chapter_for(user, chapter_id, session)
    access = await access_to(user, project, session)
    detail = {**{c.key: getattr(chapter, c.key) for c in Chapter.__table__.columns},
            "access": access, "can_edit": access in ("owner", "editor"),
            "ai_assisted": chapter.id in await service.ai_assisted_ids(session, [chapter.id]),
            "open_comments": await service.open_comment_count(session, chapter.id)}
    await note_visit(session, project, user, chapter.title, chapter.id)
    return detail


@router.patch("/chapters/{chapter_id}", response_model=s.ChapterOut)
async def update_chapter(chapter_id: uuid.UUID, data: s.ChapterUpdate, user: PremiumUser, session: SessionDep):
    """Team members with editing rights change the text. Title, order and submission are the owner's."""
    fields = data.model_fields_set & {"title", "position", "status"}
    chapter, _ = await service.get_chapter_for(user, chapter_id, session, write=True if fields else "team", lock=True)
    if data.content is not None:
        before, was = chapter.revision, chapter.word_count
        await service.save_content(session, chapter, data.content, user.id, base_revision=data.base_revision,
                                   autosave=data.autosave, summary=data.summary)
        if chapter.revision != before and not data.autosave:
            await note_activity(session, chapter.project_id, user, "chapter.saved", chapter.title, chapter.id,
                                words=chapter.word_count - was)
    if data.status == "in_review" and (chapter.status != "in_review" or data.submit_note):
        await service.submit(session, chapter, user, data.submit_note)
    elif data.status == "draft" and chapter.status == "in_review":
        await service.close_submission(session, chapter, "withdrawn")
        await note_activity(session, chapter.project_id, user, "chapter.withdrawn", chapter.title, chapter.id)
    apply_changes(chapter, s.ChapterUpdate(**{f: getattr(data, f) for f in fields}))
    await session.commit()
    await session.refresh(chapter)
    return chapter


@router.delete("/chapters/{chapter_id}", status_code=204)
async def delete_chapter(chapter_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    chapter, project = await service.get_chapter_for(user, chapter_id, session, write=True)
    await audit(session, user.id, "chapter.deleted", chapter.id, {"project": str(project.id)})
    await session.delete(chapter)
    await session.commit()


# --- versions ---

@router.get("/chapters/{chapter_id}/versions", response_model=Listed[s.VersionSummary])
async def list_versions(chapter_id: uuid.UUID, user: CurrentUser, session: SessionDep, page: PageDep):
    chapter, _ = await service.get_chapter_for(user, chapter_id, session)
    return await paged(session, select(ChapterVersion).where(ChapterVersion.chapter_id == chapter.id)
                       .order_by(ChapterVersion.number.desc()), page)


async def _version(session, chapter_id, number) -> ChapterVersion:
    row = await session.scalar(select(ChapterVersion).where(ChapterVersion.chapter_id == chapter_id,
                                                            ChapterVersion.number == number))
    if row is None:
        raise NotFound("Version")
    return row


@router.get("/chapters/{chapter_id}/versions/{number}", response_model=s.VersionOut)
async def get_version(chapter_id: uuid.UUID, number: int, user: CurrentUser, session: SessionDep):
    chapter, _ = await service.get_chapter_for(user, chapter_id, session)
    return await _version(session, chapter.id, number)


@router.get("/chapters/{chapter_id}/compare", response_model=s.CompareOut)
async def compare_versions(chapter_id: uuid.UUID, user: CurrentUser, session: SessionDep,
                           before: Annotated[int, Query(ge=1)], after: Annotated[int | None, Query(ge=1)] = None):
    """What changed between two versions, or since a version when ``after`` is left out."""
    chapter, _ = await service.get_chapter_for(user, chapter_id, session)
    old = (await _version(session, chapter.id, before)).content
    new = (await _version(session, chapter.id, after)).content if after else chapter.content
    return await run_in_threadpool(compare.compare, old, new)


@router.post("/chapters/{chapter_id}/versions/{number}/restore", response_model=s.ChapterOut)
async def restore_version(chapter_id: uuid.UUID, number: int, data: s.RestoreIn, user: PremiumUser,
                          session: SessionDep):
    """Puts the old text back as a new version, so nothing is lost."""
    chapter, _ = await service.get_chapter_for(user, chapter_id, session, write="team", lock=True)
    old = await _version(session, chapter.id, number)
    await service.save_content(session, chapter, old.content, user.id, base_revision=data.base_revision,
                               origin="restore", summary=f"Restored version {number}")
    await note_activity(session, chapter.project_id, user, "chapter.restored", f"{chapter.title}, version {number}", chapter.id)  # noqa: E501
    await session.commit()
    await session.refresh(chapter)
    return chapter


# --- submissions to the supervisors ---

async def _reviewers_only(user, project, session) -> None:
    if await access_to(user, project, session) not in ("owner", "supervisor", "co_supervisor"):
        raise NotFound("Submission")


@router.get("/projects/{project_id}/submissions", response_model=Listed[s.SubmissionOut])
async def list_submissions(project_id: uuid.UUID, user: CurrentUser, session: SessionDep, page: PageDep,
                           chapter_id: uuid.UUID | None = None):
    project = await get_project_for(user, project_id, session)
    await _reviewers_only(user, project, session)
    query = select(ChapterSubmission).where(ChapterSubmission.project_id == project.id)
    if chapter_id:
        query = query.where(ChapterSubmission.chapter_id == chapter_id)
    return await paged(session, query.order_by(ChapterSubmission.created_at.desc(), ChapterSubmission.id), page)


@router.get("/projects/{project_id}/submissions/{submission_id}", response_model=s.SubmissionDetail)
async def get_submission(project_id: uuid.UUID, submission_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    """The text exactly as it was submitted."""
    project = await get_project_for(user, project_id, session)
    await _reviewers_only(user, project, session)
    row = await session.scalar(select(ChapterSubmission).options(undefer(ChapterSubmission.content)).where(
        ChapterSubmission.id == submission_id, ChapterSubmission.project_id == project.id))
    if row is None:
        raise NotFound("Submission")
    return row


# --- comments ---

@router.get("/chapters/{chapter_id}/comments", response_model=Listed[s.CommentOut])
async def list_comments(chapter_id: uuid.UUID, user: CurrentUser, session: SessionDep, page: PageDep):
    chapter, _ = await service.get_chapter_for(user, chapter_id, session)
    return await paged(session, select(ChapterComment).where(ChapterComment.chapter_id == chapter.id)
                       .order_by(ChapterComment.created_at, ChapterComment.id), page)


@router.post("/chapters/{chapter_id}/comments", response_model=s.CommentOut, status_code=201)
async def add_comment(chapter_id: uuid.UUID, data: s.CommentCreate, user: CurrentUser, session: SessionDep):
    chapter, _ = await service.get_chapter_for(user, chapter_id, session)
    row = ChapterComment(chapter_id=chapter.id, author_id=user.id, author_name=user.name, **data.model_dump())
    session.add(row)
    await note_activity(session, chapter.project_id, user, "chapter.comment", chapter.title, chapter.id)
    await session.commit()
    await session.refresh(row)
    return row


async def _comment(session, chapter_id, comment_id) -> ChapterComment:
    row = await session.scalar(select(ChapterComment).where(ChapterComment.id == comment_id,
                                                            ChapterComment.chapter_id == chapter_id))
    if row is None:
        raise NotFound("Comment")
    return row


@router.patch("/chapters/{chapter_id}/comments/{comment_id}", response_model=s.CommentOut)
async def update_comment(chapter_id: uuid.UUID, comment_id: uuid.UUID, data: s.CommentUpdate,
                         user: CurrentUser, session: SessionDep):
    """The author can edit the text. The author and the thesis owner can mark it resolved."""
    chapter, project = await service.get_chapter_for(user, chapter_id, session)
    row = await _comment(session, chapter.id, comment_id)
    if row.author_id != user.id and (data.body is not None or project.owner_id != user.id):
        raise AppError(403, "forbidden", "Only its author can change this comment.")
    apply_changes(row, data)
    await session.commit()
    await session.refresh(row)
    return row


@router.delete("/chapters/{chapter_id}/comments/{comment_id}", status_code=204)
async def delete_comment(chapter_id: uuid.UUID, comment_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    chapter, _ = await service.get_chapter_for(user, chapter_id, session)
    row = await _comment(session, chapter.id, comment_id)
    if row.author_id != user.id:
        raise AppError(403, "forbidden", "Only its author can delete this comment.")
    await session.delete(row)
    await session.commit()


# --- pictures ---

@router.post("/projects/{project_id}/images", response_model=s.ImageOut, status_code=201,
             dependencies=[Depends(rate_limit("image", 60, 60))])
async def upload_image(project_id: uuid.UUID, user: PremiumUser, session: SessionDep,
                       file: Annotated[UploadFile, File()]):
    """Use the returned ``markdown`` in a chapter. Location and camera details are removed from the file."""
    project = await get_project_for(user, project_id, session, write="team")
    count = await session.scalar(select(func.count()).select_from(ThesisImage).where(
        ThesisImage.project_id == project.id))
    if count >= images.MAX_PER_PROJECT:
        raise AppError(409, "too_many_images", f"A project can hold {images.MAX_PER_PROJECT} pictures.")
    data, media_type, width, height = await run_in_threadpool(images.clean, await file.read(images.MAX_BYTES + 1))
    row = ThesisImage(project_id=project.id, filename=(file.filename or "")[:200], media_type=media_type,
                      width=width, height=height, size=len(data), data=data)
    session.add(row)
    await session.commit()
    return _image(row)


def _image(row: ThesisImage) -> dict:
    url = images.path_of(row.project_id, row.id)
    label = re.sub(r"[\[\]\\\n\r]", " ", row.filename.rsplit(".", 1)[0]).strip() or "Picture"
    return {**{f: getattr(row, f) for f in ("id", "created_at", "updated_at", "filename", "media_type", "width",
                                            "height", "size")}, "url": url, "markdown": f"![{label}]({url})"}


@router.get("/projects/{project_id}/images", response_model=Listed[s.ImageOut])
async def list_images(project_id: uuid.UUID, user: CurrentUser, session: SessionDep, page: PageDep):
    project = await get_project_for(user, project_id, session)
    found = await paged(session, select(ThesisImage).where(ThesisImage.project_id == project.id)
                        .order_by(ThesisImage.created_at.desc(), ThesisImage.id), page)
    return {"items": [_image(r) for r in found["items"]], "total": found["total"]}


async def _find_image(session, project_id, image_id, *options) -> ThesisImage:
    row = await session.scalar(select(ThesisImage).where(ThesisImage.id == image_id,
                                                         ThesisImage.project_id == project_id).options(*options))
    if row is None:
        raise NotFound("Picture")
    return row


@router.get("/projects/{project_id}/images/{image_id}", response_class=Response)
async def get_image(project_id: uuid.UUID, image_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    project = await get_project_for(user, project_id, session)
    row = await _find_image(session, project.id, image_id, undefer(ThesisImage.data))
    return Response(row.data, media_type=row.media_type,
                    headers={"Cache-Control": "private, max-age=3600", "Content-Disposition": "inline"})


@router.delete("/projects/{project_id}/images/{image_id}", status_code=204)
async def delete_image(project_id: uuid.UUID, image_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    project = await get_project_for(user, project_id, session, write=True)
    await session.delete(await _find_image(session, project.id, image_id))
    await session.commit()


# --- AI assistance ---

@router.post("/chapters/{chapter_id}/assist", response_model=s.SuggestionOut, status_code=201,
             dependencies=[Depends(rate_limit("assist", 20, 60))])
async def assist(chapter_id: uuid.UUID, data: s.AssistIn, user: PremiumUser, session: SessionDep):
    """Returns a suggestion and leaves the chapter as it is. The chapter text is sent to the Claude API."""
    chapter, project = await service.get_chapter_for(user, chapter_id, session, write=True)
    return await service.assist(session, user, chapter, project, data)


@router.get("/chapters/{chapter_id}/suggestions", response_model=Listed[s.SuggestionOut])
async def list_suggestions(chapter_id: uuid.UUID, user: CurrentUser, session: SessionDep, page: PageDep,
                           status: Literal["pending", "accepted", "rejected"] | None = None):
    chapter, _ = await service.get_chapter_for(user, chapter_id, session, write=True)
    query = select(Suggestion).where(Suggestion.chapter_id == chapter.id)
    if status:
        query = query.where(Suggestion.status == status)
    return await paged(session, query.order_by(Suggestion.created_at.desc(), Suggestion.id), page)


async def _pending(session, chapter_id, suggestion_id) -> Suggestion:
    row = await session.scalar(select(Suggestion).where(
        Suggestion.id == suggestion_id, Suggestion.chapter_id == chapter_id).with_for_update())
    if row is None:
        raise NotFound("Suggestion")
    if row.status != "pending":
        raise AppError(409, "already_decided", f"This suggestion was already {row.status}.")
    row.decided_at = datetime.now(UTC)
    return row


@router.post("/chapters/{chapter_id}/suggestions/{suggestion_id}/accept", response_model=s.AcceptOut)
async def accept_suggestion(chapter_id: uuid.UUID, suggestion_id: uuid.UUID, data: s.AcceptIn,
                            user: PremiumUser, session: SessionDep):
    """Works the suggestion into the chapter; the new version is recorded as AI-assisted."""
    chapter, _ = await service.get_chapter_for(user, chapter_id, session, write=True, lock=True)
    row = await _pending(session, chapter.id, suggestion_id)
    if row.action == "critique" and data.content is None:
        raise AppError(422, "not_insertable", "A critique is advice, not chapter text.")
    content = data.content if data.content is not None else service.merge(chapter.content, row)
    changed = compare.number_changes(chapter.content, content)
    if changed and not data.confirm_numbers:
        raise AppError(409, "numbers_changed", "This suggestion changes figures in your chapter. Compare them with your "  # noqa: E501
                       "results, and accept again if every one is right.", changed)
    await service.save_content(session, chapter, content, user.id, base_revision=data.base_revision,
                               origin="ai_assisted", summary=f"AI suggestion accepted ({row.action})",
                               suggestion_id=row.id)
    row.status = "accepted"
    await session.commit()
    await session.refresh(chapter)
    await session.refresh(row)
    return {"chapter": chapter, "suggestion": row}


@router.post("/chapters/{chapter_id}/suggestions/{suggestion_id}/reject", response_model=s.SuggestionOut)
async def reject_suggestion(chapter_id: uuid.UUID, suggestion_id: uuid.UUID, user: CurrentUser,
                            session: SessionDep):
    chapter, _ = await service.get_chapter_for(user, chapter_id, session, write=True)
    row = await _pending(session, chapter.id, suggestion_id)
    row.status = "rejected"
    await session.commit()
    await session.refresh(row)
    return row


# --- whole thesis ---

@router.get("/projects/{project_id}/thesis/check", responses=says(answers.ThesisCheck))
async def check_thesis(project_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> dict:
    """The engine's consistency check: numbering, objectives, acronyms, sample sizes and citations."""
    project = await get_project_for(user, project_id, session)
    return await service.check_thesis(session, project.id)


MEDIA = {"docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
         "pdf": "application/pdf"}


@router.get("/projects/{project_id}/thesis/export", response_class=Response,
            responses={200: {"content": {m: {} for m in MEDIA.values()}}},
            dependencies=[Depends(rate_limit("export", 20, 60))])
async def export_thesis(project_id: uuid.UUID, user: CurrentUser, session: SessionDep,
                        format: Literal["docx", "pdf"] = "docx",
                        style: Literal["apa", "ieee", "harvard", "mla", "chicago", "vancouver"] = "apa",
                        ai_statement: Annotated[bool, Query(description="Add a list of the chapters that hold "
                                                            "accepted AI suggestions")] = True):
    project = await get_project_for(user, project_id, session)
    owner = await session.get(User, project.owner_id)
    chapters = await service.chapters_of(session, project.id)
    assisted = await service.ai_assisted_ids(session, [c.id for c in chapters])
    records = await reference_records(session, project.id)
    pictures = await images.load_used(session, project.id, [c.content for c in chapters])

    def build() -> bytes:
        sections, number = [], 0
        for c in chapters:
            content = c.content
            if c.kind == "references" and not content.strip() and records:
                content = run_engine(engine_module("citations").format_bibliography, records, style)["text"]
            if not content.strip():
                continue
            if c.kind in service.UNNUMBERED:
                title = c.title
            else:
                number += 1
                title = f"Chapter {number}: {c.title}"
            sections.append(export.Section(title, export.parse(content)))
        if not sections:
            raise AppError(422, "empty_thesis", "There is no chapter text to export yet.")
        names = [c.title for c in chapters if c.id in assisted and c.content.strip()]
        if ai_statement and names:
            text = ("AI suggestions from NexScholar were accepted by the author, at least once, while writing "
                    "these chapters:\n\n" + "\n".join(f"- {n}" for n in names))
            sections.append(export.Section("Use of AI assistance", export.parse(text)))
        thesis = export.Thesis(project.title, owner.name, owner.affiliation or "", project.abstract, sections, pictures)
        return export.to_docx(thesis) if format == "docx" else export.to_pdf(thesis)

    data = await run_in_threadpool(build)
    name = re.sub(r"[^A-Za-z0-9]+", "-", project.title).strip("-")[:80] or "thesis"
    return Response(data, media_type=MEDIA[format],
                    headers={"Content-Disposition": f'attachment; filename="{name}.{format}"'})


@router.get("/thesis/chapter-kinds", responses=says(list[answers.ChapterKind]))
async def chapter_kinds() -> list[dict[str, str]]:
    return [{"kind": k, "title": t} for k, t in KINDS.items()]
