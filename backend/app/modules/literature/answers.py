import uuid
from datetime import datetime
from typing import Any

from app.answers import Answer, columns
from app.modules.corpus.answers import Person, YearCount

from .models import LiteratureSearch


class Notice(Answer):
    type: str | None = None
    doi: str | None = None
    date: str | None = None
    label: str | None = None
    source: str | None = None


class PaperRecord(Answer):
    """A work as an index describes it. What the index does not say is null or missing."""

    title: str
    id: str | None = None
    type: str | None = None
    authors: list[Person] = []
    year: int | None = None
    container: str | None = None
    volume: str | None = None
    issue: str | None = None
    pages: str | None = None
    publisher: str | None = None
    doi: str | None = None
    url: str | None = None
    abstract: str | None = None
    cited_by: int | None = None
    open_access_url: str | None = None
    retracted: bool | None = None
    notices: list[Notice] | None = None
    source: str | None = None
    source_name: str | None = None
    agency: str | None = None
    retrieved_at: datetime | None = None


class RecordFound(PaperRecord):
    content_is_untrusted: bool


class SourceStatus(Answer):
    source: str
    status: str
    hits_returned: int | None = None
    message: str | None = None


class SearchRecord(Answer):
    query: str
    date: datetime
    from_year: int | None
    limit_per_source: int
    sources_answered: list[str]


class SearchAnswer(Answer):
    items: list[PaperRecord]
    total: int
    duplicates_merged: int
    sources: list[SourceStatus]
    content_is_untrusted: bool
    search_record: SearchRecord
    note: str
    retrieved_at: datetime


class SearchRow(columns(LiteratureSearch, "id project_id query from_year returned created_at")):
    sources: list[SourceStatus]


class Trends(Answer):
    query: str
    source_name: str
    retrieved_at: datetime
    total: int
    per_year: list[YearCount]
    current_year_incomplete: bool
    note: str


class ZoteroAnswer(Answer):
    items: list[PaperRecord]
    total: int
    retrieved_at: datetime


class Compared(Answer):
    given: str | int | None
    found: str | int | None
    similarity: float | None = None
    ok: bool | None


class DoiCheck(Answer):
    doi: str | None = None
    status: str
    reason: str
    hint: str | None = None
    checked: bool | None = None
    checked_at: datetime | None = None
    retracted: bool | None = None
    notices: list[Notice] | None = None
    comparison: dict[str, Compared] | None = None
    record: PaperRecord | None = None
    agency: str | None = None
    note: str | None = None


class ReferenceCheck(DoiCheck):
    id: str
    looked_up_by: str | None = None


class ToLookAt(Compared):
    """A notice of the registry, or a journal that does not fit."""

    id: str
    why: str
    given: str | int | None = None
    found: str | int | None = None
    ok: bool | None = None
    notices: list[Notice] | None = None


class ReferenceChecks(Answer):
    summary: dict[str, int]
    items: list[ReferenceCheck]
    to_look_at: list[ToLookAt]
    all_verified: bool
    checked_at: datetime
    warnings: list[str]


class CitationProblem(Answer):
    citation: str
    problem: str


class CitationCheck(Answer):
    citation_style: str | None
    citations_found: int
    references: int
    missing_from_list: list[CitationProblem]
    year_mismatches: list[CitationProblem]
    ambiguous: list[CitationProblem]
    not_cited: list[Any]
    out_of_order: list[Any]
    mixed_styles: bool
    reference_section_ignored: bool
    consistent: bool
    note: str


class CitationsAnswer(Answer):
    check: CitationCheck
    duplicates: list[Any]
    warnings: list[str]


class Failure(Answer):
    document_id: uuid.UUID | None = None
    file: str | None = None
    code: str
    message: str


class MatrixAnswer(Answer):
    items: list[dict[str, str | int | None]]
    total: int
    failures: list[Failure]
    status: str


class FormattedReference(Answer):
    id: str | None
    style: str
    text: str
    missing: list[str]
    warnings: list[str]
    complete: bool
    in_text: str | None


class ReferenceExport(Answer):
    format: str
    count: int
    text: str
    items: list[FormattedReference] | None
    warnings: list[str]
