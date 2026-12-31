from app.answers import Answer
from app.modules.literature.answers import CitationCheck


class ChapterKind(Answer):
    kind: str
    title: str


class ObjectivePlace(Answer):
    id: str
    methods: bool
    results: bool
    conclusion: bool


class ThesisProblem(Answer):
    severity: str
    check: str
    message: str
    location: str | int | None


class ThesisCheck(Answer):
    files: list[str]
    words_excluding_references: int
    chapters: list[int]
    captions: dict[str, int]
    objective_alignment: list[ObjectivePlace]
    citations: CitationCheck | None
    counts: dict[str, int]
    findings: list[ThesisProblem]
    template: str | None
    not_checked: list[str]
    note: str
