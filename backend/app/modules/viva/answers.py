import uuid
from datetime import datetime

from app.answers import Answer, columns
from app.modules.jobs.answers import JobOut

from .models import VivaQuestion, VivaSession


class VivaSource(Answer):
    kind: str
    id: uuid.UUID
    title: str
    characters: int | None = None
    read: int | None = None


class VivaHead(columns(VivaSession, "id project_id mode style discipline count follow_ups status finished_at created_at")):
    sources: list[VivaSource]
    notes: list[str]


class VivaRow(VivaHead):
    project_title: str
    questions: int
    answered: int


class VivaList(Answer):
    items: list[VivaRow]
    total: int
    modes: dict[str, str]
    disciplines: dict[str, str]


class VivaStart(VivaHead):
    job: JobOut


class Remark(Answer):
    text: str
    quote: str


class Level(Answer):
    level: str
    why: str


class Feedback(Answer):
    levels: dict[str, Level]
    good: list[Remark]
    weak: list[Remark]
    improve: list[str]
    contradicts_thesis: str


class Attempt(Answer):
    answer: str
    feedback: Feedback
    at: datetime | None


class VivaQuestionOut(columns(VivaQuestion, "id position follows area question quote place answer spoken answered_at")):
    listens_for: list[str]
    feedback: Feedback | None
    attempts: list[Attempt]


class CriterionSummary(Answer):
    id: str
    name: str
    answers: int
    counts: dict[str, int]
    exposed: float


class AreaSummary(Answer):
    area: str
    answers: int
    weak_points: int


class AgainstThesis(Answer):
    position: int
    text: str


class VivaSummary(Answer):
    answered: int
    questions: int
    criteria: list[CriterionSummary]
    areas: list[AreaSummary]
    contradictions: list[AgainstThesis]
    improve: list[str]
    again: list[int]


class VivaDetail(VivaHead):
    project_title: str
    job: JobOut | None
    note: str
    criteria: dict[str, str]
    questions: list[VivaQuestionOut]
    summary: VivaSummary
