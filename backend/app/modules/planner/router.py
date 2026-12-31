"""The PhD Journey Planner: timeline, tasks and meetings of a project."""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import delete, select

from app.answers import Listed, says
from app.crud import apply_changes, paged
from app.deps import CurrentUser, PageDep, SessionDep, access_to, get_project_for, is_member, note_activity, supervises
from app.errors import AppError, NotFound
from app.models import Project, User
from app.modules.features.service import feature
from app.modules.projects.models import Milestone

from . import answers, service
from .models import JourneyPlan, JourneyStage, Meeting, ProjectTask

router = APIRouter(tags=["journey planner"])
Allowed = Annotated[User, Depends(feature("planner"))]
Title = Annotated[str, Field(min_length=1, max_length=300)]
Long = Annotated[str, Field(max_length=20_000)]
StageKey = Literal["topic", "proposal", "literature", "methodology", "collection", "analysis", "results", "writing", "publication",
                   "viva", "submission"]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    created_at: datetime


class PlanIn(BaseModel):
    start_date: date
    end_date: date
    stages: list[StageKey] = Field(default=list(service.STAGES), min_length=1, max_length=11)

    @model_validator(mode="after")
    def _order(self):
        if not timedelta(days=28) <= self.end_date - self.start_date <= timedelta(days=365 * 15):
            raise ValueError("The end must be between four weeks and fifteen years after the start.")
        return self


class PlanPatch(BaseModel):
    reminders: bool | None = None
    remind_days: list[Annotated[int, Field(ge=0, le=60)]] | None = Field(None, max_length=5)


class StageIn(BaseModel):
    title: Annotated[str, Field(min_length=1, max_length=200)]
    start_date: date | None = None
    end_date: date | None = None
    position: int = Field(99, ge=1, le=200)


class StagePatch(BaseModel):
    title: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    start_date: date | None = None
    end_date: date | None = None
    status: Literal["not_started", "in_progress", "done", "skipped"] | None = None
    note: Long | None = None
    position: int | None = Field(None, ge=1, le=200)


class StageOut(Out):
    key: str
    title: str
    position: int
    start_date: date | None
    end_date: date | None
    status: str
    note: str


class TaskPatch(BaseModel):
    title: Title | None = None
    description: Long | None = None
    status: Literal["todo", "in_progress", "done"] | None = None
    priority: Literal["low", "normal", "high"] | None = None
    due_date: date | None = None
    assignee_id: uuid.UUID | None = None
    stage_id: uuid.UUID | None = None
    meeting_id: uuid.UUID | None = None


class TaskIn(TaskPatch):
    title: Title
    description: Long = ""
    status: Literal["todo", "in_progress", "done"] = "todo"
    priority: Literal["low", "normal", "high"] = "normal"


class MeetingPatch(BaseModel):
    title: Title | None = None
    held_at: datetime | None = None
    minutes: int | None = Field(None, ge=5, le=600)
    place: Annotated[str, Field(max_length=500)] | None = None
    agenda: Long | None = None
    notes: Long | None = None
    decisions: Long | None = None


class MeetingIn(MeetingPatch):
    title: Title
    held_at: datetime
    minutes: int = Field(60, ge=5, le=600)
    place: Annotated[str, Field(max_length=500)] = ""
    agenda: Long = ""
    notes: Long = ""
    decisions: Long = ""


class MeetingOut(Out):
    title: str
    held_at: datetime
    minutes: int
    place: str
    agenda: str
    notes: str
    decisions: str
    created_by: uuid.UUID | None


def _task(t: ProjectTask, names: dict) -> dict:
    return {**{k: getattr(t, k) for k in ("id", "project_id", "stage_id", "meeting_id", "title", "description", "status", "priority", "due_date",
                                          "assignee_id", "created_by", "completed_at", "created_at")}, "assignee": names.get(t.assignee_id)}


async def _stages(session, project_id) -> list[JourneyStage]:
    return list(await session.scalars(select(JourneyStage).where(JourneyStage.project_id == project_id).order_by(JourneyStage.position, JourneyStage.created_at)))


@router.get("/projects/{project_id}/plan", responses=says(answers.PlanOut))
async def read_plan(project_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    project = await get_project_for(user, project_id, session)
    plan = await session.scalar(select(JourneyPlan).where(JourneyPlan.project_id == project.id))
    stages, today = await _stages(session, project.id), datetime.now(UTC).date()
    names, access = await service.people(session, project), await access_to(user, project, session)
    meetings = [project.id] if access in ("owner", "supervisor", "co_supervisor") else []
    milestones = await session.scalars(select(Milestone).where(Milestone.project_id == project.id).order_by(Milestone.due_date.asc().nulls_last()))
    return {
        "project": {"id": project.id, "title": project.title}, "access": access,
        "plan": plan and {k: getattr(plan, k) for k in ("id", "start_date", "end_date", "reminders", "remind_days")},
        "stages": [StageOut.model_validate(s) for s in stages], "progress": service.progress(stages, today),
        "milestones": [{k: getattr(m, k) for k in ("id", "title", "due_date", "status", "stage_id")} for m in milestones],
        "due": await service.due(session, [project.id], today + timedelta(days=30), meetings=meetings),
        "people": [{"id": i, "name": n} for i, n in names.items()], "today": today,
    }


@router.get("/planner/upcoming", responses=says(Listed[answers.UpcomingItem]))
async def upcoming(user: CurrentUser, session: SessionDep, days: Annotated[int, Query(ge=1, le=90)] = 14):
    """What is close or late in all projects of this person."""
    mine = Project.owner_id == user.id
    projects = {p.id: p for p in await session.scalars(select(Project).where(
        Project.status != "archived", mine | is_member(user) | supervises(user)))}
    met = list(await session.scalars(select(Project.id).where(Project.id.in_(projects), mine | supervises(user))))
    rows = await service.due(session, list(projects), datetime.now(UTC).date() + timedelta(days=days), user.id, met)
    # In someone else's project only what this person has to do, and meetings.
    names = {p.id: p.owner_id for p in projects.values()}
    own = {t for t in await session.scalars(select(ProjectTask.id).where(ProjectTask.assignee_id == user.id))}
    rows = [x for x in rows if names[x["project_id"]] == user.id or x["kind"] == "meeting" or x["id"] in own]
    return {"items": [{**x, "project": projects[x["project_id"]].title} for x in rows[:100]], "total": len(rows)}


@router.put("/projects/{project_id}/plan", status_code=201, responses=says(answers.PlanOut, 201))
async def make_plan(project_id: uuid.UUID, body: PlanIn, user: Allowed, session: SessionDep):
    """Make a plan, or share the time out again. Stages keep their status and notes; own stages keep their dates."""
    project = await get_project_for(user, project_id, session, write=True)
    plan = await session.scalar(select(JourneyPlan).where(JourneyPlan.project_id == project.id).with_for_update())
    if plan is None:
        plan = JourneyPlan(project_id=project.id, remind_days=[7, 1])
        session.add(plan)
    plan.start_date, plan.end_date = body.start_date, body.end_date
    keys = [k for k in service.STAGES if k in body.stages]
    old = {s.key: s for s in await _stages(session, project.id) if s.key != "custom"}
    for x in service.split(body.start_date, body.end_date, keys):
        row = old.pop(x["key"], None) or JourneyStage(project_id=project.id, key=x["key"], title=x["title"])
        row.position, row.start_date, row.end_date = x["position"], x["start_date"], x["end_date"]
        session.add(row)
    for s in old.values():
        await session.delete(s)
    await note_activity(session, project.id, user, "plan.set", f"{body.start_date} to {body.end_date}", project.id)
    await session.commit()
    return await read_plan(project.id, user, session)


@router.patch("/projects/{project_id}/plan", responses=says(answers.ReminderOut))
async def change_plan(project_id: uuid.UUID, body: PlanPatch, user: Allowed, session: SessionDep):
    project = await get_project_for(user, project_id, session, write=True)
    plan = await session.scalar(select(JourneyPlan).where(JourneyPlan.project_id == project.id))
    if plan is None:
        raise NotFound("Plan")
    apply_changes(plan, body)
    await session.commit()
    return {"reminders": plan.reminders, "remind_days": plan.remind_days}


@router.delete("/projects/{project_id}/plan", status_code=204)
async def drop_plan(project_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    """Removes the timeline. Tasks, milestones and meetings stay."""
    project = await get_project_for(user, project_id, session, write=True)
    for m in (JourneyStage, JourneyPlan):
        await session.execute(delete(m).where(m.project_id == project.id))
    await note_activity(session, project.id, user, "plan.removed", "", project.id)
    await session.commit()


@router.post("/projects/{project_id}/plan/stages", response_model=StageOut, status_code=201)
async def add_stage(project_id: uuid.UUID, body: StageIn, user: Allowed, session: SessionDep):
    project = await get_project_for(user, project_id, session, write=True)
    row = JourneyStage(project_id=project.id, key="custom", **body.model_dump())
    _dates(row)
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


def _dates(row) -> None:
    if row.start_date and row.end_date and row.end_date < row.start_date:
        raise AppError(422, "validation_error", "The end is before the start.")


async def _one(session, model, project_id, item_id, name):
    row = await session.get(model, item_id)
    if row is None or row.project_id != project_id:
        raise NotFound(name)
    return row


@router.patch("/projects/{project_id}/plan/stages/{stage_id}", response_model=StageOut)
async def change_stage(project_id: uuid.UUID, stage_id: uuid.UUID, body: StagePatch, user: Allowed, session: SessionDep):
    project = await get_project_for(user, project_id, session, write=True)
    row = await _one(session, JourneyStage, project.id, stage_id, "Stage")
    changed = apply_changes(row, body)
    _dates(row)
    if "status" in changed:
        await note_activity(session, project.id, user, f"stage.{row.status}", row.title, row.id)
    await session.commit()
    await session.refresh(row)
    return row


@router.delete("/projects/{project_id}/plan/stages/{stage_id}", status_code=204)
async def delete_stage(project_id: uuid.UUID, stage_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    project = await get_project_for(user, project_id, session, write=True)
    await session.delete(await _one(session, JourneyStage, project.id, stage_id, "Stage"))
    await session.commit()


# --- tasks


async def _links(session, project, values: dict) -> None:
    """What a task points to has to belong to the same project."""
    if values.get("assignee_id") and values["assignee_id"] not in await service.people(session, project):
        raise AppError(422, "not_in_project", "This person does not take part in the project.")
    for key, model, name in (("stage_id", JourneyStage, "Stage"), ("meeting_id", Meeting, "Meeting")):
        if values.get(key):
            await _one(session, model, project.id, values[key], name)


async def _may_plan(user, project_id, session) -> Project:
    """The owner, editors and supervisors may give out tasks."""
    project = await get_project_for(user, project_id, session)
    if await access_to(user, project, session) == "viewer":
        raise AppError(403, "forbidden", "You can read this project, but not change its tasks.")
    return project


@router.get("/projects/{project_id}/tasks", responses=says(Listed[answers.TaskOut]))
async def list_tasks(project_id: uuid.UUID, user: CurrentUser, session: SessionDep, page: PageDep,
                     status: Literal["todo", "in_progress", "done", "open"] | None = None, mine: bool = False,
                     stage_id: uuid.UUID | None = None):
    project = await get_project_for(user, project_id, session)
    q = select(ProjectTask).where(ProjectTask.project_id == project.id)
    if status:
        q = q.where(ProjectTask.status != "done" if status == "open" else ProjectTask.status == status)
    if mine:
        q = q.where(ProjectTask.assignee_id == user.id)
    if stage_id:
        q = q.where(ProjectTask.stage_id == stage_id)
    found = await paged(session, q.order_by(ProjectTask.due_date.asc().nulls_last(), ProjectTask.created_at, ProjectTask.id), page)
    names = await service.people(session, project)
    return {"items": [_task(t, names) for t in found["items"]], "total": found["total"]}


@router.post("/projects/{project_id}/tasks", status_code=201, responses=says(answers.TaskOut, 201))
async def add_task(project_id: uuid.UUID, body: TaskIn, user: Allowed, session: SessionDep):
    project = await _may_plan(user, project_id, session)
    values = body.model_dump()
    await _links(session, project, values)
    row = ProjectTask(project_id=project.id, created_by=user.id, completed_at=datetime.now(UTC) if body.status == "done" else None, **values)
    session.add(row)
    await session.flush()
    await note_activity(session, project.id, user, "task.created", row.title, row.id)
    await session.commit()
    await session.refresh(row)
    return _task(row, await service.people(session, project))


@router.patch("/projects/{project_id}/tasks/{task_id}", responses=says(answers.TaskOut))
async def change_task(project_id: uuid.UUID, task_id: uuid.UUID, body: TaskPatch, user: CurrentUser, session: SessionDep):
    """A viewer may only move their own task forward."""
    project = await get_project_for(user, project_id, session)
    row = await _one(session, ProjectTask, project.id, task_id, "Task")
    if not (row.assignee_id == user.id and body.model_fields_set <= {"status"}):
        await _may_plan(user, project_id, session)
    await _links(session, project, body.model_dump(exclude_unset=True))
    changed = apply_changes(row, body)
    if "status" in changed:
        row.completed_at = datetime.now(UTC) if row.status == "done" else None
        await note_activity(session, project.id, user, f"task.{row.status}", row.title, row.id)
    await session.commit()
    await session.refresh(row)
    return _task(row, await service.people(session, project))


@router.delete("/projects/{project_id}/tasks/{task_id}", status_code=204)
async def delete_task(project_id: uuid.UUID, task_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    project = await get_project_for(user, project_id, session)
    row = await _one(session, ProjectTask, project.id, task_id, "Task")
    if user.id not in (project.owner_id, row.created_by):
        raise AppError(403, "forbidden", "Only the owner of the project or the person who made the task can delete it.")
    await note_activity(session, project.id, user, "task.deleted", row.title, row.id)
    await session.delete(row)
    await session.commit()


# --- meetings with the supervisors


async def _may_meet(user, project_id, session) -> Project:
    project = await get_project_for(user, project_id, session)
    if await access_to(user, project, session) not in ("owner", "supervisor", "co_supervisor"):
        raise NotFound("Project")
    return project


@router.get("/projects/{project_id}/meetings", responses=says(Listed[MeetingOut]))
async def list_meetings(project_id: uuid.UUID, user: CurrentUser, session: SessionDep, page: PageDep):
    """For the researcher and the supervisors, not for the team."""
    project = await _may_meet(user, project_id, session)
    found = await paged(session, select(Meeting).where(Meeting.project_id == project.id).order_by(Meeting.held_at.desc(), Meeting.id), page)
    return {"items": [MeetingOut.model_validate(m) for m in found["items"]], "total": found["total"]}


@router.post("/projects/{project_id}/meetings", response_model=MeetingOut, status_code=201)
async def add_meeting(project_id: uuid.UUID, body: MeetingIn, user: Allowed, session: SessionDep):
    project = await _may_meet(user, project_id, session)
    row = Meeting(project_id=project.id, created_by=user.id, **_utc(body.model_dump()))
    session.add(row)
    await session.flush()
    await note_activity(session, project.id, user, "meeting.planned", row.title, row.id, private=True)
    await session.commit()
    await session.refresh(row)
    return row


def _utc(values: dict) -> dict:
    if (at := values.get("held_at")) and at.tzinfo is None:
        values["held_at"] = at.replace(tzinfo=UTC)
    return values


@router.patch("/projects/{project_id}/meetings/{meeting_id}", response_model=MeetingOut)
async def change_meeting(project_id: uuid.UUID, meeting_id: uuid.UUID, body: MeetingPatch, user: CurrentUser, session: SessionDep):
    project = await _may_meet(user, project_id, session)
    row = await _one(session, Meeting, project.id, meeting_id, "Meeting")
    for k, v in _utc(body.model_dump(exclude_unset=True)).items():
        if v is not None:
            setattr(row, k, v)
    await session.commit()
    await session.refresh(row)
    return row


@router.delete("/projects/{project_id}/meetings/{meeting_id}", status_code=204)
async def delete_meeting(project_id: uuid.UUID, meeting_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    project = await _may_meet(user, project_id, session)
    row = await _one(session, Meeting, project.id, meeting_id, "Meeting")
    if user.id not in (project.owner_id, row.created_by):
        raise AppError(403, "forbidden", "Only the researcher or the person who planned the meeting can delete it.")
    await session.delete(row)
    await session.commit()
