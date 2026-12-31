import uuid
from datetime import date, datetime

from pydantic import Field

from app.answers import Answer
from app.modules.jobs.answers import JobOut


class Question(Answer):
    id: str
    question: str
    concern: str
    where: str


class Request(Answer):
    at: datetime
    about: str
    service: str
    status: str


class JournalSearchRow(Answer):
    id: uuid.UUID
    project_id: uuid.UUID | None
    title: str
    abstract: str
    keywords: list[str]
    domain: str
    methodology: str
    contribution: str
    query: str
    requests: list[Request]
    searched_at: datetime | None
    created_at: datetime


class JournalSearchStart(JournalSearchRow):
    job: JobOut | None


class Price(Answer):
    price: float | None = None
    currency: str | None = None


class FactValue(Answer):
    """A fact with parts: fees, or what a registry holds about the journal."""

    usd: float | None = None
    prices: list[Price] | None = None
    dois: int | None = None
    title: str | None = None
    publisher: str | None = None


class Fact(Answer):
    id: str
    value: str | int | float | bool | list[str] | FactValue
    source: str
    url: str | None
    retrieved_at: datetime


class JournalWarning(Answer):
    kind: str
    text: str
    source: str | None = None
    url: str | None = None
    retrieved_at: datetime | None = None


class SimilarPaper(Answer):
    title: str
    year: int | None
    doi: str | None
    source_id: str | None = None


class JournalCheck(Answer):
    id: str
    answer: str
    source: str | None
    checked_on: date | None
    note: str | None = None
    by: str | None = None


class Weighed(Answer):
    check: str
    question: str
    answer: str
    source: str | None = None
    checked_on: date | None = None
    weight: int | None = None
    note: str | None = None


class StillToCheck(Answer):
    check: str
    question: str
    where: str


class Assessment(Answer):
    journal: str
    verdict: str
    concerns: list[Weighed]
    in_favour: list[Weighed]
    still_to_check: list[StillToCheck]
    checks_completed: str
    evidence_rejected: list[object]
    issn_note: str | None
    note: str


class AiFit(Answer):
    for_: list[str] = Field(alias="for")
    against: list[str]
    at: datetime
