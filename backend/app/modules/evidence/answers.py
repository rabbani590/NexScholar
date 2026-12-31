import uuid
from datetime import datetime

from app.answers import Answer, columns

from .models import EvidenceClaim, EvidenceLink

Changed = list[str | list[str] | dict[str, str] | None]


class ClaimPlace(Answer):
    kind: str
    id: uuid.UUID
    title: str


class ClaimNote(Answer):
    kind: str
    text: str
    why: str


class OpposingSearch(Answer):
    where: str
    date: str
    result: str


class Confirmation(Answer):
    at: datetime
    by: str
    outcome: str
    reason: str
    of: str | None = None
    user_id: uuid.UUID | None = None


class ClaimChange(Answer):
    """Each change is a pair: before and after."""

    at: datetime
    by: str
    why: str
    changes: dict[str, Changed]


class LinkOut(columns(EvidenceLink, "id relation citation reference_id document_id statistics_run_id url page quote location")):
    doi: str | None
    source_status: str | None
    found_on: list[int | str]


class ClaimOut(columns(EvidenceClaim, "id label text kind origin confidence why author_name created_at updated_at")):
    opposing_search: OpposingSearch | None
    based_on: list[str]
    places: list[ClaimPlace]
    standing: str
    standing_label: str
    reason: str | None
    verification: str
    contradictory_evidence: str
    weak_basis: list[str]
    confirmed_by: str | None
    confirmation_out_of_date: bool
    confirmations: list[Confirmation]
    history: list[ClaimChange]
    notes: list[ClaimNote]
    evidence: list[LinkOut]


class EvidenceSummary(Answer):
    claims: int
    by_standing: dict[str, int]
    labels: dict[str, str]
    sources: int
    no_source: int
    contrary_not_looked_for: int
    note: str


class EvidenceRecord(Answer):
    access: str
    project_title: str
    summary: EvidenceSummary
    items: list[ClaimOut]
    total: int


class ClaimShort(Answer):
    label: str
    text: str
    standing: str
    standing_label: str


class ClaimDetail(ClaimOut):
    rests_on: list[ClaimShort]
    used_by: list[ClaimShort]


class ToLookAt(Answer):
    label: str
    text: str
    why: str


class Checked(Answer):
    summary: EvidenceSummary
    to_look_at: list[ToLookAt]
    sources_checked: int
    sources_not_reached: int


class FoundPassage(Answer):
    relation: str
    quote: str
    page: str
    why: str
    document_id: uuid.UUID
    title: str


class Looked(Answer):
    passages: list[FoundPassage]
    dropped: int
    read_in_part: list[str]


class ClaimCandidate(Answer):
    key: str
    text: str
    kind: str
    origin: str
    sources: int
    missing: list[str]
    here_as: str | None


class Candidates(Answer):
    place: ClaimPlace
    items: list[ClaimCandidate]
    total: int


class Collected(Answer):
    added: int
    already_here: int
