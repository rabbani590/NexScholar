import uuid

from app.answers import Answer, columns
from app.modules.jobs.answers import JobOut

from .models import ThesisAlignment


class CheckOut(Answer):
    id: str
    name: str
    about: str


class ChapterQuote(Answer):
    chapter_id: uuid.UUID | None
    chapter: str
    quote: str


class AlignmentOut(columns(ThesisAlignment, "id kind text comment updated_at")):
    places: dict[str, ChapterQuote | None]


class ReviewOut(Answer):
    checks: list[CheckOut]
    open: dict[str, int]
    job: JobOut | None
    alignment: list[AlignmentOut]
