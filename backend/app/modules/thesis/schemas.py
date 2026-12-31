import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.answers import Answer, shown
from app.modules.projects.schemas import Out, Title
from app.modules.proposals.answers import CitationsInText, NumberChanges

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
    submit_note: Annotated[str, Field(max_length=5000)] = Field("", description="For the supervisors, with 'in_review'")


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
    access: str
    ai_assisted: bool
    open_comments: int


class SubmissionOut(Out):
    chapter_id: uuid.UUID
    title: str
    revision: int
    word_count: int
    note: str
    status: str
    submitted_by: uuid.UUID | None
    decided_by_name: str
    decided_at: datetime | None
    decision_note: str


class SubmissionDetail(SubmissionOut):
    content: str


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


class Part(Answer):
    op: str
    text: str


class Block(Answer):
    kind: str
    parts: list[Part]


class CompareOut(BaseModel):
    blocks: shown(list[dict], list[Block])
    words_added: int
    words_removed: int
    numbers: shown(dict | None, NumberChanges | None)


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
    action: Literal["outline", "draft", "improve", "shorten", "expand", "proofread", "critique", "respond"]
    instruction: Annotated[str, Field(max_length=4000)] = ""
    selection: Annotated[str, Field(max_length=60_000)] = ""
    comment_ids: list[uuid.UUID] = Field(default=[], max_length=20, description="Comments that 'respond' answers. "
                                                                              "Empty: every open one of this chapter.")


class SuggestionOut(Out):
    chapter_id: uuid.UUID
    action: str
    instruction: str
    selection: str
    text: str
    model: str
    citation_check: shown(dict | None, CitationsInText | None)
    number_check: shown(dict | None, NumberChanges | None)
    status: str
    decided_at: datetime | None


class AcceptIn(BaseModel):
    content: Content | None = Field(None, description="The whole chapter with the suggestion worked in. "
                                    "Left out: the selected passage is replaced, or the text is added at the end.")
    base_revision: int | None = None
    confirm_numbers: bool = Field(False, description="The researcher has compared the figures that change and approves them.")  # noqa: E501


class AcceptOut(BaseModel):
    chapter: ChapterOut
    suggestion: SuggestionOut
