import uuid
from datetime import datetime
from typing import Any

from app.answers import Answer


class Problem(Answer):
    code: str
    message: str
    details: dict[str, Any] | list[Any] | None = None


class JobOut(Answer):
    id: uuid.UUID
    kind: str
    project_id: uuid.UUID | None
    subject_id: uuid.UUID | None
    step: str
    done: int
    total: int
    result: dict[str, Any] | None  # counts of this kind of work
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    status: str
    error: Problem | None
    cost_usd: float
    max_cost_usd: float | None
