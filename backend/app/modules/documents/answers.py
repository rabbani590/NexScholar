import uuid
from typing import Any

from app.answers import Answer
from app.modules.literature.answers import Failure

Cell = str | int | float | bool | None


class Flag(Answer):
    kind: str
    excerpt: str
    location: str | None


class ContentPart(Answer):
    """A page has text, a table has rows."""

    page: int | None = None
    text: str | None = None
    method: str | None = None
    rows: list[list[Cell]] | None = None
    name: str | None = None
    caption: str | None = None
    sheet: str | None = None
    slide: int | None = None


class ContentAnswer(Answer):
    items: list[ContentPart]
    total: int
    content_is_untrusted: bool


class NamedDocument(Answer):
    id: uuid.UUID
    name: str


class TextChange(Answer):
    kind: str
    before: str
    after: str


class DocumentsCompared(Answer):
    """As papers: matrix, designs and records. As texts: the changes."""

    mode: str
    documents: list[NamedDocument]
    note: str | None = None
    matrix: list[dict[str, str | int | None]] | None = None
    shared_designs: list[str] | None = None
    distinct_designs: dict[str, list[str]] | None = None
    records: list[dict[str, Any]] | None = None
    changes: list[TextChange] | None = None
    changes_total: int | None = None
    sentences: list[int] | None = None
    similarity: float | None = None


class BatchAnalysis(Answer):
    items: list[dict[str, Any]]
    total: int
    failures: list[Failure]


class RefusedFile(Answer):
    filename: str | None
    code: str
    message: str
