"""What a supervisor sees. Everything rests on the student's authorisation, not on the account's role."""

import uuid
from datetime import UTC, date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.crud import paged
from app.deps import CurrentUser, PageDep, SessionDep, get_project_for, supervises
from app.errors import AppError, NotFound
from app.models import Project, ProjectSupervisor, User
from app.modules.projects.models import Milestone
from app.modules.projects.schemas import Listed, MilestoneOut, Out, ProjectOut
from app.modules.supervisor.models import ProjectFeedback
from app.modules.thesis import service as thesis
from app.modules.thesis.models import Chapter, ChapterComment
from app.modules.thesis.schemas import ChapterSummary, CommentOut
from app.security import audit

router = APIRouter(tags=["supervisor"])
Body = Annotated[str, Field(min_length=1, max_length=20_000)]


class InvitationOut(BaseModel):
    id: uuid.UUID
    project_title: str
    student_name: str
    created_at: datetime


class Progress(BaseModel):
    chapters_total: int
    chapters_approved: int
    chapters_in_review: int
    word_count: int
    milestones_total: int
    milestones_done: int
    milestones_overdue: int


class SupervisedOut(ProjectOut):
    student_name: str
    progress: Progress


class FeedbackIn(BaseModel):
    area: Literal["general", "methodology", "citations", "milestones"] = "general"
    kind: Literal["feedback", "revision_request"] = "feedback"
    body: Body


class FeedbackOut(Out):
    project_id: uuid.UUID
    author_id: uuid.UUID | None
    author_name: str
    area: str
    kind: str
    body: str
    resolved: bool


class SupervisedDetail(SupervisedOut):
    chapters: list[ChapterSummary]
    milestones: list[MilestoneOut]
    feedback: list[FeedbackOut]


class ReviewIn(BaseModel):
    body: Body


class ApproveIn(BaseModel):
    body: Annotated[str, Field(max_length=20_000)] = ""
    revision: int = Field(description="The revision you read. If the text changed since, approval is refused.")


class ReviewOut(BaseModel):
    chapter: ChapterSummary
    comment: CommentOut


class ResolveIn(BaseModel):
    resolved: bool


async def _supervised(user: User, project_id: uuid.UUID, session) -> Project:
    project = await session.scalar(select(Project).where(Project.id == project_id, supervises(user)))
    if project is None:
        raise NotFound("Project")
    return project


async def _progress(session, ids: list[uuid.UUID]) -> dict[uuid.UUID, Progress]:
    done = {i: dict.fromkeys(Progress.model_fields, 0) for i in ids}
    for pid, total, approved, review, words in await session.execute(
            select(Chapter.project_id, func.count(), func.count().filter(Chapter.status == "approved"),
                   func.count().filter(Chapter.status == "in_review"), func.sum(Chapter.word_count))
            .where(Chapter.project_id.in_(ids)).group_by(Chapter.project_id)):
        done[pid].update(chapters_total=total, chapters_approved=approved, chapters_in_review=review,
                         word_count=words or 0)
    for pid, total, finished, late in await session.execute(
            select(Milestone.project_id, func.count(), func.count().filter(Milestone.status == "done"),
                   func.count().filter(Milestone.status != "done", Milestone.due_date < date.today()))
            .where(Milestone.project_id.in_(ids)).group_by(Milestone.project_id)):
        done[pid].update(milestones_total=total, milestones_done=finished, milestones_overdue=late)
    return {i: Progress(**v) for i, v in done.items()}


def _with(project: Project, name: str, progress: Progress) -> dict:
    return {**ProjectOut.model_validate(project).model_dump(), "student_name": name, "progress": progress}


# --- invitations ---

def _invitation(user: User):
    return (ProjectSupervisor.invited_email == user.email, ProjectSupervisor.status == "invited")


@router.get("/supervisor/invitations", response_model=Listed[InvitationOut])
async def list_invitations(user: CurrentUser, session: SessionDep):
    rows = (await session.execute(
        select(ProjectSupervisor, Project.title, User.name).join(Project, Project.id == ProjectSupervisor.project_id)
        .join(User, User.id == Project.owner_id).where(*_invitation(user))
        .order_by(ProjectSupervisor.created_at.desc()))).all()
    items = [InvitationOut(id=g.id, project_title=title, student_name=name, created_at=g.created_at)
             for g, title, name in rows]
    return {"items": items, "total": len(items)}


async def _answer(grant_id, status, user, session) -> None:
    grant = await session.scalar(select(ProjectSupervisor).where(
        ProjectSupervisor.id == grant_id, *_invitation(user)).with_for_update())
    if grant is None:
        raise NotFound("Invitation")
    grant.supervisor_id, grant.status = user.id, status
    if status == "active":
        grant.accepted_at = datetime.now(UTC)
    await audit(session, user.id, f"supervisor.{'accepted' if status == 'active' else status}", grant.project_id)
    await session.commit()


@router.post("/supervisor/invitations/{grant_id}/accept", status_code=204)
async def accept_invitation(grant_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    await _answer(grant_id, "active", user, session)


@router.post("/supervisor/invitations/{grant_id}/decline", status_code=204)
async def decline_invitation(grant_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    await _answer(grant_id, "declined", user, session)


# --- projects ---

@router.get("/supervisor/projects", response_model=Listed[SupervisedOut])
async def list_supervised(user: CurrentUser, session: SessionDep, page: PageDep):
    result = await paged(session, select(Project).where(supervises(user))
                         .order_by(Project.updated_at.desc(), Project.id), page)
    projects = result["items"]
    progress = await _progress(session, [p.id for p in projects])
    names = dict((await session.execute(select(User.id, User.name).where(
        User.id.in_([p.owner_id for p in projects])))).all())
    return {"items": [_with(p, names[p.owner_id], progress[p.id]) for p in projects], "total": result["total"]}


@router.get("/supervisor/projects/{project_id}", response_model=SupervisedDetail)
async def get_supervised(project_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    project = await _supervised(user, project_id, session)
    owner = await session.get(User, project.owner_id)
    milestones = await session.scalars(select(Milestone).where(Milestone.project_id == project.id)
                                       .order_by(Milestone.due_date.asc().nulls_last(), Milestone.created_at))
    feedback = await session.scalars(select(ProjectFeedback).where(ProjectFeedback.project_id == project.id)
                                     .order_by(ProjectFeedback.created_at.desc()).limit(100))
    return {**_with(project, owner.name, (await _progress(session, [project.id]))[project.id]),
            "chapters": await thesis.chapters_of(session, project.id),
            "milestones": list(milestones), "feedback": list(feedback)}


@router.delete("/supervisor/projects/{project_id}", status_code=204)
async def leave_project(project_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    """Give up your own access."""
    project = await _supervised(user, project_id, session)
    for grant in await session.scalars(select(ProjectSupervisor).where(
            ProjectSupervisor.project_id == project.id, ProjectSupervisor.supervisor_id == user.id,
            ProjectSupervisor.status == "active")):
        grant.status, grant.revoked_at = "revoked", datetime.now(UTC)
    await audit(session, user.id, "supervisor.left", project.id)
    await session.commit()


# --- feedback and chapter review ---

@router.post("/supervisor/projects/{project_id}/feedback", response_model=FeedbackOut, status_code=201)
async def add_feedback(project_id: uuid.UUID, data: FeedbackIn, user: CurrentUser, session: SessionDep):
    project = await _supervised(user, project_id, session)
    row = ProjectFeedback(project_id=project.id, author_id=user.id, author_name=user.name, **data.model_dump())
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


@router.get("/projects/{project_id}/feedback", response_model=Listed[FeedbackOut])
async def list_feedback(project_id: uuid.UUID, user: CurrentUser, session: SessionDep, page: PageDep):
    """For the student and the supervisors."""
    project = await get_project_for(user, project_id, session)
    return await paged(session, select(ProjectFeedback).where(ProjectFeedback.project_id == project.id)
                       .order_by(ProjectFeedback.created_at.desc(), ProjectFeedback.id), page)


@router.patch("/projects/{project_id}/feedback/{feedback_id}", response_model=FeedbackOut)
async def resolve_feedback(project_id: uuid.UUID, feedback_id: uuid.UUID, data: ResolveIn, user: CurrentUser,
                           session: SessionDep):
    project = await get_project_for(user, project_id, session)
    row = await session.scalar(select(ProjectFeedback).where(ProjectFeedback.id == feedback_id,
                                                             ProjectFeedback.project_id == project.id))
    if row is None:
        raise NotFound("Feedback")
    if user.id not in (project.owner_id, row.author_id):
        raise AppError(403, "forbidden", "Only the student or its author can change this.")
    row.resolved = data.resolved
    await session.commit()
    await session.refresh(row)
    return row


async def _review(chapter_id, user, session, status, kind, body, revision=None) -> dict:
    chapter, _ = await thesis.get_chapter_for(user, chapter_id, session, lock=True)
    try:
        await _supervised(user, chapter.project_id, session)
    except NotFound:  # the student cannot approve their own chapter
        raise AppError(403, "forbidden", "Only a supervisor can review a chapter.") from None
    if revision is not None and revision != chapter.revision:
        raise AppError(409, "stale_revision", "The chapter changed after you opened it. Read the newest text first.",
                       {"revision": chapter.revision})
    chapter.status = status
    comment = ChapterComment(chapter_id=chapter.id, author_id=user.id, author_name=user.name, kind=kind, body=body,
                             resolved=kind == "approval")
    session.add(comment)
    await audit(session, user.id, f"chapter.{status}", chapter.id, {"revision": chapter.revision})
    await session.commit()
    await session.refresh(chapter)
    await session.refresh(comment)
    return {"chapter": chapter, "comment": comment}


@router.post("/supervisor/chapters/{chapter_id}/request-revision", response_model=ReviewOut)
async def request_revision(chapter_id: uuid.UUID, data: ReviewIn, user: CurrentUser, session: SessionDep):
    return await _review(chapter_id, user, session, "revision_requested", "revision_request", data.body)


@router.post("/supervisor/chapters/{chapter_id}/approve", response_model=ReviewOut)
async def approve_chapter(chapter_id: uuid.UUID, data: ApproveIn, user: CurrentUser, session: SessionDep):
    return await _review(chapter_id, user, session, "approved", "approval", data.body or "Approved.", data.revision)
