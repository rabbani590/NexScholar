import uuid
from datetime import datetime

from app.answers import Answer, columns
from app.modules.literature.answers import CitationProblem

from .models import ProposalVersion


class TemplateOut(Answer):
    id: str
    name: str
    subfields: list[str]
    approaches: list[str]


class Templates(Answer):
    items: list[TemplateOut]
    total: int
    approaches: list[str]


class BudgetLine(Answer):
    item: str
    category: str
    quantity: str
    unit_cost: str
    reason: str


class EvidencePassage(Answer):
    title: str | None
    year: int | None
    doi: str | None
    page: int | str | None
    quote: str | None


class SectionEvidence(Answer):
    kind: str
    title: str
    id: uuid.UUID | None = None
    analysis_id: uuid.UUID | None = None
    confidence: str | None = None
    passages: list[EvidencePassage] = []


class NumberChanges(Answer):
    added: list[str]
    removed: list[str]
    reordered: bool


class CitationsInText(Answer):
    citations_found: int
    missing_from_list: list[CitationProblem]
    year_mismatches: list[CitationProblem]
    ambiguous: list[CitationProblem] = []


class SectionSuggestion(Answer):
    text: str
    instruction: str
    model: str
    at: datetime
    base_revision: int
    citation_check: CitationsInText
    number_check: NumberChanges | None


class ProposalProblem(Answer):
    section: str
    level: str
    text: str


class ProposalCheck(Answer):
    problems: list[ProposalProblem]
    citations_found: int
    ready: bool


class ProposalVersionOut(columns(ProposalVersion, "id number note author_name saved_at")):
    pass
