from datetime import datetime
from typing import Any

from app.answers import Answer, columns

from .models import QualitativeProject

Cell = str | int | float | bool | None


class TestParam(Answer):
    name: str
    kind: str
    required: bool
    label: str
    numeric: bool | None = None
    min: float | None = None
    max: float | None = None
    options: list[str] | None = None
    default: str | bool | int | float | list[int] | None = None
    help: str | None = None
    length: int | None = None


class TestOut(Answer):
    id: str
    family: str
    family_name: str
    name: str
    use: str
    params: list[TestParam]


class Tests(Answer):
    items: list[TestOut]
    total: int
    families: dict[str, str]


class PowerOut(Answer):
    """The other figures depend on the design."""

    model_config = {"extra": "allow"}
    design: str
    n_total: int | None = None
    n_per_group: int | None = None
    inputs: dict[str, Any]
    note: str | None = None


class OutputTable(Answer):
    caption: str
    columns: list[str]
    rows: list[list[Cell]]
    rows_total: int


class Assumption(Answer):
    check: str
    state: str
    applies_to: str | None
    values: dict[str, Any]


class RunRecipe(Answer):
    code: dict[str, str | None]
    test: str
    params: dict[str, Any]
    alpha: float | None
    engine: str
    dataset: str | None
    dataset_sha256: str
    computed_at: datetime | None
    python: str | None
    packages: dict[str, str] | None
    rows: int | None
    columns: int | None
    seed: int | None


class RunOutput(Answer):
    sheet: str | None = None
    tables: list[OutputTable]
    assumptions: list[Assumption]
    assumptions_note: str | None
    interpretation: list[str]
    limitations: list[str]
    chart_problems: list[str]
    reproducibility: RunRecipe


class QualitativeHead(columns(QualitativeProject, "id project_id title approach created_at updated_at")):
    pass


class Code(Answer):
    name: str
    definition: str | None = None
    include: str | None = None
    exclude: str | None = None
    example: str | None = None
    parent: str | None = None
    status: str | None = None
    version: int | None = None
    segments: int | None = None
    documents: int | None = None


class ThemeSupport(Answer):
    coding: str
    quote: str
    speaker: str | None
    document: str
    document_id: str
    segment: int
    time: str | None
    code: str
    coder: str
    origin: str
    accepted_by: str | None
    matches_source: bool


class ThemeOut(Answer):
    id: str
    name: str
    claim: str
    contrary_note: str | None
    by: str
    speakers: int
    documents: int
    codes: list[str]
    support: list[ThemeSupport]
    contrary: list[ThemeSupport]
    warnings: list[str]


class TranscriptHead(Answer):
    id: str
    name: str
    kind: str
    segments: int
    speakers: dict[str, int]
    possible_identifiers: dict[str, int] | None = None
    injection_flags: list[Any] = []
    warnings: list[str] = []


class Transcripts(Answer):
    documents: list[TranscriptHead]
    warnings: list[str]
    content_is_untrusted: bool


class Segment(Answer):
    n: int
    speaker: str | None
    text: str
    start: str | float | None
    end: str | float | None


class TranscriptOut(Answer):
    id: str
    name: str
    kind: str
    segments: list[Segment]
    of: int
    content_is_untrusted: bool


class CodeSet(Answer):
    code: Code
    codebook_version: int
    recheck_codings: list[str]


class CodingRow(Answer):
    id: str
    code: str
    document: str
    segment: int
    start: int | None
    end: int | None
    quote: str
    speaker: str | None
    memo: str | None
    status: str
    origin: str
    coder: str


class CodingFull(CodingRow):
    scheme: str
    reviewed_by: str | None
    codebook_version: int | None


class CodingSet(Answer):
    coding: CodingFull
    warnings: list[str]
    note: str | None


class DictionaryCount(Answer):
    category: str
    unit: str
    count: int
    per_1000_words: float | None


class CodeCount(Answer):
    code: str
    segments: int
    by_unit: dict[str, int]


class CodePair(Answer):
    codes: list[str]
    segments: int


class ContentAnalysis(Answer):
    units: str
    words: dict[str, int]
    left_out_speakers: list[str]
    dictionary: list[DictionaryCount]
    dictionary_totals: dict[str, int]
    codes: list[CodeCount]
    code_pairs_in_one_segment: list[CodePair]
    note: str




class CodeRow(Answer):
    code: str
    parent: str | None
    definition: str | None
    include: str | None
    exclude: str | None
    example: str | None
    status: str
    version: int
    times_changed: int
    segments: int


class TranscriptProgress(Answer):
    id: str
    name: str
    kind: str
    segments: int
    coded_segments: int


class CodingReviewed(Answer):
    coding: str
    status: str
    by: str
    note: str | None


class QualitativeData(Answer):
    """The view that was asked for: status, codebook, trace or saturation. Each fills its own fields."""

    model_config = {"extra": "allow"}
    title: str | None = None
    approach: str | None = None
    note: str | None = None
    codebook_version: int | None = None
    documents: list[TranscriptProgress] | None = None
    codes: int | list[CodeRow] | None = None
    codings: dict[str, int] | None = None
    themes: int | list[ThemeOut] | None = None
    history: dict[str, list[Any]] | None = None
    rows: list[dict[str, Any]] | None = None
    uncoded_documents: list[Any] | None = None
    recheck_after_codebook_change: list[Any] | None = None
    suggestions: list[dict[str, Any]] | None = None
    open_suggestions: int | None = None
    codings_not_used_in_a_theme: int | None = None


class QualitativeView(QualitativeHead):
    view: str
    data: QualitativeData
