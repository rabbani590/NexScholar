import datetime as dt
import uuid

from app.answers import Answer, columns
from app.modules.projects.models import Milestone

from .models import JourneyPlan, ProjectTask


class ProjectName(Answer):
    id: uuid.UUID
    title: str


class PersonName(Answer):
    id: uuid.UUID
    name: str


class PlanDates(columns(JourneyPlan, "id start_date end_date reminders")):
    remind_days: list[int]


class StageEnd(Answer):
    id: uuid.UUID
    title: str
    end_date: dt.date | None


class PlanProgress(Answer):
    stages: int
    done: int
    percent: int
    current: StageEnd | None
    late: list[StageEnd]


class MilestoneRow(columns(Milestone, "id title due_date status stage_id")):
    pass


class DueItem(Answer):
    kind: str
    id: uuid.UUID
    project_id: uuid.UUID
    title: str
    date: dt.date


class UpcomingItem(DueItem):
    project: str


class StageRow(Answer):
    id: uuid.UUID
    created_at: dt.datetime
    key: str
    title: str
    position: int
    start_date: dt.date | None
    end_date: dt.date | None
    status: str
    note: str


class PlanOut(Answer):
    project: ProjectName
    access: str
    plan: PlanDates | None
    stages: list[StageRow]
    progress: PlanProgress
    milestones: list[MilestoneRow]
    due: list[DueItem]
    people: list[PersonName]
    today: dt.date


class ReminderOut(Answer):
    reminders: bool
    remind_days: list[int]


class TaskOut(columns(ProjectTask, "id project_id stage_id meeting_id title description status priority due_date assignee_id created_by "
                                   "completed_at created_at")):
    assignee: str | None
