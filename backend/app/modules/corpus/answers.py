import uuid
from datetime import datetime

from app.answers import Answer, columns
from app.modules.jobs.answers import JobOut

from .models import CollectionAnswer

Page = int | str | None


class Person(Answer):
    family: str | None = None
    given: str | None = None


class Passage(Answer):
    text: str
    page: Page = None
    section: str | None = None


class CodedFinding(Passage):
    about: str | None = None
    direction: str | None = None
    direction_draft: str | None = None


class Sample(Answer):
    n: int
    unit: str
    page: Page = None
    section: str | None = None


class DatasetMention(Answer):
    name: str | None = None
    page: Page = None
    text: str | None = None


class ProfileOut(Answer):
    """How one paper was read. Claude, the engine's patterns and a reader fill different parts."""

    id: uuid.UUID
    origin: str
    basis: str
    model: str | None
    quotes_rejected: int
    checked_by: str | None
    checked_at: datetime | None
    read_at: datetime
    title: str | None = None
    year: int | None = None
    doi: str | None = None
    abstract: str | None = None
    paper_type: str | None = None
    topics: list[str] = []
    method: list[str] = []
    population: list[str] = []
    setting: list[str] = []
    theory: list[str] = []
    data: list[str] = []
    application: list[str] = []
    sample_size: int | None = None
    sample_sizes: list[Sample] = []
    objectives: list[Passage] = []
    findings: list[CodedFinding] = []
    limitations: list[Passage] = []
    future_work: list[Passage] = []
    warnings: list[str] = []
    data_links: list[object] = []
    theory_mentions: list[object] = []
    dataset_mentions: list[object] = []


class StudyOut(Answer):
    id: uuid.UUID
    document_id: uuid.UUID | None
    paper_id: uuid.UUID | None
    title: str | None
    authors: list[Person]
    year: int | None
    container: str | None
    doi: str | None
    doi_status: str | None
    source: str | None
    retracted: bool
    document_status: str | None
    file: str | None
    tags: list[str]
    profile: ProfileOut | None


class CollectionRow(Answer):
    id: uuid.UUID
    project_id: uuid.UUID | None
    name: str
    question: str
    created_at: datetime
    updated_at: datetime
    papers: int


class CollectionDetail(Answer):
    id: uuid.UUID
    project_id: uuid.UUID | None
    name: str
    question: str
    created_at: datetime
    updated_at: datetime
    papers: list[StudyOut]
    can_edit: bool
    job: JobOut | None


class Skipped(Answer):
    id: uuid.UUID
    title: str | None
    reason: str


class Added(Answer):
    added: int
    skipped: list[Skipped]


class Imported(Added):
    found: int
    warnings: list[str]


class Quoted(Answer):
    """Words of a study that stand behind a gap or a contradiction."""

    study: str
    title: str | None
    year: int | None
    doi: str | None
    page: Page
    section: str | None
    quote: str | None
    why: str
    checked: bool


class Count(Answer):
    value: str
    count: int
    papers: list[uuid.UUID]


class YearCount(Answer):
    year: int
    count: int


class RepeatedLimitation(Answer):
    statement: str
    kind: str
    passages: list[Quoted]


class Contradiction(Answer):
    about: str
    kind: str
    sides: dict[str, list[Quoted]]
    differences_to_examine: list[dict[str, str | list[str | int]]]
    caution: str | None


class ToCheck(Answer):
    studies: list[str]
    shared_words: list[str]
    texts: list[Quoted]


class CollectionOverview(Answer):
    papers: int
    read: int
    checked: int
    paper_types: dict[str, int]
    years: list[YearCount]
    retracted: list[object]
    frequencies: dict[str, list[Count]]
    repeated_limitations: list[RepeatedLimitation]
    contradictions: list[Contradiction]
    to_check: list[ToCheck]
    uncoded: dict[str, list[uuid.UUID]]


class AnswerSource(Answer):
    label: str
    item_id: uuid.UUID
    title: str | None
    year: int | None
    doi: str | None
    document_id: uuid.UUID | None
    pages: list[int | str]


class AnswerOut(columns(CollectionAnswer, "id question answer papers_read model created_at")):
    sources: list[AnswerSource]
    warnings: list[str]
