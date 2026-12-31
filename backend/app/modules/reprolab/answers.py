import uuid
from datetime import datetime
from typing import Any

from pydantic import Field

from app.answers import Answer

Value = str | int | float | bool | list[Any] | dict[str, Any] | None


class ToDo(Answer):
    label: str | None
    title: str
    text: str


class ReproStatus(Answer):
    results: int
    repeated: int
    matched: int
    to_do: list[ToDo]
    note: str


class Provenance(Answer):
    test: str | None = None
    params: dict[str, Any] | None = None
    dataset: str | None = None
    dataset_sha256: str | None = None
    rows: int | None = None
    columns: int | None = None
    python: str | None = None
    packages: dict[str, str] | None = None
    computed_at: datetime | None = None
    seed: int | None = None


class RepeatableRun(Answer):
    id: uuid.UUID
    title: str
    test: str
    dataset_name: str | None
    created_at: datetime
    alpha: float
    params: dict[str, Any]
    repeatable: bool
    provenance: Provenance | None


class EnvironmentDiff(Answer):
    """Each change is a pair: before and after."""

    same: bool
    packages_changed: dict[str, list[str | None]]
    packages_only_first: list[str]
    packages_only_second: list[str]
    python: list[str | None] | None = None
    r: list[str | None] | None = None
    platform: list[str | None] | None = None


class CodeAt(Answer):
    url: str | None = None
    name: str | None = None
    version: str | None = None


class OutputFile(Answer):
    """From a run: name and fingerprint. From a repeat with the plugin: file and whether it matched."""

    name: str | None = None
    sha256: str | None = None
    file: str | None = None
    match: str | None = None


class ValueDiff(Answer):
    value: str
    before: Value
    after: Value


class ScannedFile(Answer):
    file: str
    state: str
    sha256: str | None = None
    seed_lines: list[int]
    random_lines: list[int]


class Notebook(Answer):
    notebook: str
    code_cells: int
    run_in_order: bool
    random_seed: str
    ready_to_repeat: bool
    issues: list[str]
    note: str


class ImportedFrom(Answer):
    at: datetime | None = None
    id: str | None = None
    key: str | None = None


class RanIn(Answer):
    python: str | None
    packages: dict[str, str]


class RecordData(Answer):
    """What was recorded. Which fields are there depends on the kind: dataset, environment, experiment, repeat or scan."""

    source: ImportedFrom | None = None
    # dataset
    document_id: uuid.UUID | None = None
    sha256: str | None = None
    bytes: int | None = None
    rows: int | None = None
    columns: list[str] | None = None
    parent: str | None = None
    # environment
    python: str | None = None
    r: str | None = None
    platform: str | None = None
    packages: dict[str, str] | None = None
    without_version: list[str] | None = None
    # experiment. A repeat holds the difference of two environments, a run the label of one.
    status: str | None = None
    seed: int | None = None
    no_randomness: bool | None = None
    params: dict[str, Any] | None = None
    metrics: dict[str, float] | None = None
    outputs: list[OutputFile] | None = None
    datasets: list[str] | None = None
    environment: str | EnvironmentDiff | None = None
    code: CodeAt | None = None
    log: str | None = None
    ran_at: datetime | None = None
    # repeat
    verdict: str | None = None
    tolerance: float | None = None
    compared: int | None = None
    identical: int | None = None
    within_tolerance: int | None = None
    different: int | None = None
    differences: list[ValueDiff] | None = None
    runs: list[str] | None = None
    run: str | None = None
    files_different: list[str] | None = None
    setting_differs: dict[str, list[Value]] | None = None
    same_setting: bool | None = None
    same_environment: bool | None = None
    statistics_run: uuid.UUID | None = None
    test: str | None = None
    dataset_sha256: str | None = None
    first_run_at: datetime | None = None
    ran_in: RanIn | None = None
    # scan
    files: list[ScannedFile] | None = None
    notebooks: list[Notebook] | None = None
    need_attention: list[str] | None = None
    note: str | None = None


class CellDiff(Answer):
    row: str
    column: str
    from_: Value = Field(alias="from")
    to: Value


class DatasetDiff(Answer):
    from_: str = Field(alias="from")
    to: str
    rows: list[int]
    columns_added: list[str]
    columns_removed: list[str]
    types_changed: dict[str, list[str]]
    rows_added: int | None = None
    rows_removed: int | None = None
    rows_changed: int | None = None
    cells_changed_by_column: dict[str, int] | None = None
    cells: list[CellDiff] | None = None
    added_keys: list[str] | None = None
    removed_keys: list[str] | None = None
    note: str


class TraceStep(Answer):
    role: str
    label: str | None
    title: str
    missing: str | None
    sha256: str | None = None
    version: str | None = None


class Trace(Answer):
    run: str
    steps: list[TraceStep]
    complete: bool


class TakenIn(Answer):
    added: int
    already_here: int
