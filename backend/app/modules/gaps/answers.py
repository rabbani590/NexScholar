import uuid
from datetime import datetime

from pydantic import Field

from app.answers import Answer
from app.modules.corpus.answers import Contradiction, ToCheck
from app.modules.jobs.answers import JobOut
from app.modules.literature.answers import PaperRecord, SourceStatus


class ConfidencePoint(Answer):
    for_: str = Field(alias="for")
    points: int
    max: int


class Confidence(Answer):
    """A hypothesis has no points, only what holds it back."""

    level: str
    score: int
    out_of: int
    points: list[ConfidencePoint] = []
    level_from_points: str | None = None
    parts: dict[str, int] = {}
    held_back_by: list[str]
    to_strengthen: list[str]


class Coverage(Answer):
    """Empty until the analysis has run."""

    years: list[int] | None = None
    limits: list[str] = []
    checked: int | None = None
    studies: int | None = None
    searches: int | None = None
    databases: list[str] = []
    last_search: str | None = None
    days_since_search: int | None = None


class Contradictions(Answer):
    note: str | None = None
    to_check: list[ToCheck] = []
    contradictions: list[Contradiction] = []
    relationships_compared: int | None = None


class Targeted(Answer):
    gap: str
    database: str
    query: str
    date: str
    hits: int | None
    relevant: list[str]


class GapAnalysisStart(Answer):
    id: uuid.UUID
    project_id: uuid.UUID | None
    collection_id: uuid.UUID
    question: str
    expected: dict[str, list[str]]
    analysed_at: datetime | None
    created_at: datetime
    job: JobOut | None


class GapSearch(Answer):
    items: list[PaperRecord]
    total: int
    sources: list[SourceStatus]
    retrieved_at: str
    database: str
