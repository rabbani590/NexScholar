from datetime import date, datetime

from app.answers import Answer


class HealthCheck(Answer):
    text: str
    value: float | None
    found: str
    advice: str
    link: str


class Recommendation(Answer):
    text: str
    link: str


class HealthArea(Answer):
    key: str
    title: str
    score: int | None
    checks: list[HealthCheck]
    recommendations: list[Recommendation]


class HealthDay(Answer):
    taken_on: date
    scores: dict[str, int | None]


class HealthOut(Answer):
    access: str
    project_title: str
    as_of: datetime
    areas: list[HealthArea]
    note: str
    history: list[HealthDay]
