"""What a supervisor sees. Everything rests on the student's authorisation, not on the account's role."""

import uuid
from datetime import UTC, date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select

from app.crud import apply_changes, paged
from app.deps import (
    CurrentUser,
    PageDep,
    SessionDep,
    access_to,
    get_project_for,
    note_activity,
    note_visit,
    supervises,
)
from app.errors import AppError, NotFound
from app.models import Project, ProjectSupervisor, User
from app.modules.projects.models import Milestone
from app.modules.projects.schemas import Listed, MilestoneOut, Out, ProjectOut
from app.modules.supervisor.models import ProgressReport, ProjectFeedback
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
    role: str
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
    access: str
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


async def _between_us(user: User, project_id: uuid.UUID, session) -> Project:
    """For the student and the supervisors, not for the team."""
    project = await get_project_for(user, project_id, session)
    if await access_to(user, project, session) not in ("owner", "supervisor", "co_supervisor"):
        raise NotFound("Project")
    return project


async def progress_of(session, ids: list[uuid.UUID]) -> dict[uuid.UUID, Progress]:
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
    items = [InvitationOut(id=g.id, project_title=title, student_name=name, role=g.role, created_at=g.created_at)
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
    await note_activity(session, grant.project_id, user, f"supervisor.{'accepted' if status == 'active' else status}",
                        grant.role.replace("_", "-"), grant.id)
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
    progress = await progress_of(session, [p.id for p in projects])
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
    detail = {**_with(project, owner.name, (await progress_of(session, [project.id]))[project.id]),
            "chapters": await thesis.chapters_of(session, project.id),
            "access": await access_to(user, project, session),
            "milestones": [MilestoneOut.model_validate(m) for m in milestones],
            "feedback": [FeedbackOut.model_validate(f) for f in feedback]}
    detail["chapters"] = [ChapterSummary.model_validate(c) for c in detail["chapters"]]
    await note_visit(session, project, user, project.title)
    return detail


@router.delete("/supervisor/projects/{project_id}", status_code=204)
async def leave_project(project_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    """Give up your own access."""
    project = await _supervised(user, project_id, session)
    for grant in await session.scalars(select(ProjectSupervisor).where(
            ProjectSupervisor.project_id == project.id, ProjectSupervisor.supervisor_id == user.id,
            ProjectSupervisor.status == "active")):
        grant.status, grant.revoked_at = "revoked", datetime.now(UTC)
    await note_activity(session, project.id, user, "supervisor.left", "", project.id)
    await audit(session, user.id, "supervisor.left", project.id)
    await session.commit()


# --- feedback and chapter review ---

@router.post("/supervisor/projects/{project_id}/feedback", response_model=FeedbackOut, status_code=201)
async def add_feedback(project_id: uuid.UUID, data: FeedbackIn, user: CurrentUser, session: SessionDep):
    project = await _supervised(user, project_id, session)
    row = ProjectFeedback(project_id=project.id, author_id=user.id, author_name=user.name, **data.model_dump())
    session.add(row)
    await note_activity(session, project.id, user, f"feedback.{data.kind}", data.area, project.id, private=True)
    await session.commit()
    await session.refresh(row)
    return row


@router.get("/projects/{project_id}/feedback", response_model=Listed[FeedbackOut])
async def list_feedback(project_id: uuid.UUID, user: CurrentUser, session: SessionDep, page: PageDep):
    """For the student and the supervisors."""
    project = await _between_us(user, project_id, session)
    return await paged(session, select(ProjectFeedback).where(ProjectFeedback.project_id == project.id)
                       .order_by(ProjectFeedback.created_at.desc(), ProjectFeedback.id), page)


@router.patch("/projects/{project_id}/feedback/{feedback_id}", response_model=FeedbackOut)
async def resolve_feedback(project_id: uuid.UUID, feedback_id: uuid.UUID, data: ResolveIn, user: CurrentUser,
                           session: SessionDep):
    project = await _between_us(user, project_id, session)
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
        project = await _supervised(user, chapter.project_id, session)
    except NotFound:  # the student cannot approve their own chapter
        raise AppError(403, "forbidden", "Only a supervisor can review a chapter.") from None
    if status == "approved" and await access_to(user, project, session) != "supervisor":
        raise AppError(403, "forbidden", "A co-supervisor can comment and ask for a revision. Approval is for a supervisor.")  # noqa: E501
    if revision is not None and revision != chapter.revision:
        raise AppError(409, "stale_revision", "The chapter changed after you opened it. Read the newest text first.",
                       {"revision": chapter.revision})
    chapter.status = status
    comment = ChapterComment(chapter_id=chapter.id, author_id=user.id, author_name=user.name, kind=kind, body=body,
                             resolved=kind == "approval")
    session.add(comment)
    await thesis.close_submission(session, chapter, "approved" if status == "approved" else "changes_requested", user, body)  # noqa: E501
    await note_activity(session, project.id, user, f"chapter.{status}", chapter.title, chapter.id)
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


# --- progress reports ---

class ReportPatch(BaseModel):
    period_start: date | None = None
    period_end: date | None = None
    done: Annotated[str, Field(max_length=20_000)] | None = None
    problems: Annotated[str, Field(max_length=20_000)] | None = None
    next_steps: Annotated[str, Field(max_length=20_000)] | None = None
    questions: Annotated[str, Field(max_length=20_000)] | None = None

    @model_validator(mode="after")
    def _order(self):
        if self.period_start and self.period_end and self.period_end < self.period_start:
            raise ValueError("The end is before the start.")
        return self


class ReportIn(ReportPatch):
    period_start: date
    period_end: date
    done: Annotated[str, Field(max_length=20_000)] = ""
    problems: Annotated[str, Field(max_length=20_000)] = ""
    next_steps: Annotated[str, Field(max_length=20_000)] = ""
    questions: Annotated[str, Field(max_length=20_000)] = ""


class ReportOut(Out):
    project_id: uuid.UUID
    period_start: date
    period_end: date
    done: str
    problems: str
    next_steps: str
    questions: str
    figures: dict | None
    status: str
    submitted_at: datetime | None
    response: str
    responded_by_name: str
    responded_at: datetime | None


async def _report(session, project: Project, user: User, report_id: uuid.UUID) -> ProgressReport:
    row = await session.scalar(select(ProgressReport).where(
        ProgressReport.id == report_id, ProgressReport.project_id == project.id).with_for_update())
    if row is None or (row.status == "draft" and project.owner_id != user.id):
        raise NotFound("Report")
    return row


@router.get("/projects/{project_id}/progress-reports", response_model=Listed[ReportOut])
async def list_reports(project_id: uuid.UUID, user: CurrentUser, session: SessionDep, page: PageDep):
    project = await _between_us(user, project_id, session)
    query = select(ProgressReport).where(ProgressReport.project_id == project.id)
    if project.owner_id != user.id:
        query = query.where(ProgressReport.status == "submitted")
    return await paged(session, query.order_by(ProgressReport.period_end.desc(), ProgressReport.created_at.desc()), page)  # noqa: E501


@router.post("/projects/{project_id}/progress-reports", response_model=ReportOut, status_code=201)
async def write_report(project_id: uuid.UUID, data: ReportIn, user: CurrentUser, session: SessionDep):
    project = await get_project_for(user, project_id, session, write=True)
    row = ProgressReport(project_id=project.id, **data.model_dump())
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


@router.patch("/projects/{project_id}/progress-reports/{report_id}", response_model=ReportOut)
async def change_report(project_id: uuid.UUID, report_id: uuid.UUID, data: ReportPatch, user: CurrentUser, session: SessionDep):  # noqa: E501
    project = await get_project_for(user, project_id, session, write=True)
    row = await _report(session, project, user, report_id)
    if row.status != "draft":
        raise AppError(409, "already_submitted", "A report that was sent stays as it is.")
    apply_changes(row, data)
    if row.period_end < row.period_start:
        raise AppError(422, "validation_error", "The end is before the start.")
    await session.commit()
    await session.refresh(row)
    return row


@router.post("/projects/{project_id}/progress-reports/{report_id}/submit", response_model=ReportOut)
async def submit_report(project_id: uuid.UUID, report_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    project = await get_project_for(user, project_id, session, write=True)
    row = await _report(session, project, user, report_id)
    if row.status != "draft":
        raise AppError(409, "already_submitted", "This report was sent already.")
    if not (row.done.strip() or row.problems.strip()):
        raise AppError(422, "empty_report", "Say what you did, or what stands in the way.")
    row.status, row.submitted_at = "submitted", datetime.now(UTC)
    row.figures = (await progress_of(session, [project.id]))[project.id].model_dump()
    await note_activity(session, project.id, user, "report.submitted", f"{row.period_start} to {row.period_end}", row.id, private=True)  # noqa: E501
    await session.commit()
    await session.refresh(row)
    return row


@router.delete("/projects/{project_id}/progress-reports/{report_id}", status_code=204)
async def delete_report(project_id: uuid.UUID, report_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    project = await get_project_for(user, project_id, session, write=True)
    row = await _report(session, project, user, report_id)
    if row.status != "draft":
        raise AppError(409, "already_submitted", "A report that was sent stays as it is.")
    await session.delete(row)
    await session.commit()


@router.post("/supervisor/projects/{project_id}/progress-reports/{report_id}/respond", response_model=ReportOut)
async def respond_to_report(project_id: uuid.UUID, report_id: uuid.UUID, data: ReviewIn, user: CurrentUser, session: SessionDep):  # noqa: E501
    project = await _supervised(user, project_id, session)
    row = await _report(session, project, user, report_id)
    row.response, row.responded_by_name, row.responded_at = data.body, user.name, datetime.now(UTC)
    await note_activity(session, project.id, user, "report.answered", f"{row.period_start} to {row.period_end}", row.id, private=True)  # noqa: E501
    await session.commit()
    await session.refresh(row)
    return row
