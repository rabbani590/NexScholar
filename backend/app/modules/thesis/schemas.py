import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.modules.projects.schemas import Out, Title

Kind = Literal["introduction", "literature_review", "methodology", "results", "discussion", "conclusion",
               "references", "appendices", "custom"]
Content = Annotated[str, Field(max_length=1_000_000)]


class ChapterCreate(BaseModel):
    title: Title
    kind: Kind = "custom"
    position: Annotated[int, Field(ge=0, le=1000)] | None = None
    content: Content = ""


class ChapterUpdate(BaseModel):
    title: Title | None = None
    position: Annotated[int, Field(ge=0, le=1000)] | None = None
    status: Literal["draft", "in_review"] | None = Field(
        None, description="Only a supervisor can approve a chapter or ask for a revision.")
    content: Content | None = Field(None, description="Markdown")
    base_revision: int | None = Field(None, description="The revision you edited. A newer one gives 409.")
    autosave: bool = Field(False, description="Autosaves within ten minutes share one version.")
    summary: Annotated[str, Field(max_length=300)] = ""


class ChapterSummary(Out):
    project_id: uuid.UUID
    kind: str
    title: str
    position: int
    status: str
    revision: int
    word_count: int


class ChapterOut(ChapterSummary):
    content: str


class ChapterDetail(ChapterOut):
    can_edit: bool
    ai_assisted: bool
    open_comments: int


class VersionSummary(Out):
    number: int
    word_count: int
    author_id: uuid.UUID | None
    origin: str
    autosave: bool
    summary: str
    suggestion_id: uuid.UUID | None


class VersionOut(VersionSummary):
    content: str


class RestoreIn(BaseModel):
    base_revision: int | None = None


class CommentCreate(BaseModel):
    body: Annotated[str, Field(min_length=1, max_length=20_000)]
    quote: Annotated[str, Field(max_length=5000)] = ""


class CommentUpdate(BaseModel):
    body: Annotated[str, Field(min_length=1, max_length=20_000)] | None = None
    resolved: bool | None = None


class CommentOut(Out):
    chapter_id: uuid.UUID
    author_id: uuid.UUID | None
    author_name: str
    kind: str
    body: str
    quote: str
    resolved: bool


class ImageOut(Out):
    filename: str
    media_type: str
    width: int
    height: int
    size: int
    url: str
    markdown: str


class AssistIn(BaseModel):
    action: Literal["outline", "draft", "improve", "shorten", "expand", "proofread", "critique"]
    instruction: Annotated[str, Field(max_length=4000)] = ""
    selection: Annotated[str, Field(max_length=60_000)] = ""


class SuggestionOut(Out):
    chapter_id: uuid.UUID
    action: str
    instruction: str
    selection: str
    text: str
    model: str
    citation_check: dict | None
    status: str
    decided_at: datetime | None


class AcceptIn(BaseModel):
    content: Content | None = Field(None, description="The whole chapter with the suggestion worked in. "
                                    "Left out: the selected passage is replaced, or the text is added at the end.")
    base_revision: int | None = None


class AcceptOut(BaseModel):
    chapter: ChapterOut
    suggestion: SuggestionOut
