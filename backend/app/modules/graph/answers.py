import uuid
from datetime import datetime
from typing import Any

from app.answers import Answer, columns
from app.modules.jobs.answers import JobOut

from .models import GraphNode, GraphRelation


class GraphStart(Answer):
    id: uuid.UUID
    project_id: uuid.UUID | None
    collection_id: uuid.UUID
    name: str
    topic: str
    built_at: datetime | None
    created_at: datetime
    job: JobOut | None


class NodeOut(columns(GraphNode, "id type label year degree x y")):
    retracted: bool


class RelationOut(columns(GraphRelation, "id from_id to_id type standing origin source page quote basis")):
    pass


class ThemeYear(Answer):
    count: int
    share: float | None


class Theme(Answer):
    theme: str
    state: str
    papers: int
    per_year: dict[str, ThemeYear]
    recent_share: float | None
    earlier_share: float | None


class Themes(Answer):
    """What the engine could not work out is a note without the figures."""

    note: str | None = None
    unavailable: str | None = None
    rule: str | None = None
    dimension: str | None = None
    themes: list[Theme] = []
    recent_years: list[int] = []
    papers_per_year: dict[str, int] = {}


class Ranked(Answer):
    id: str
    type: str
    label: str
    year: int | None = None
    links: int
    betweenness: float | None
    cited_in_graph: int | None = None


class Ranking(Answer):
    type: str | None = None
    note: str | None = None
    unavailable: str | None = None
    ranking: list[Ranked] = []
    betweenness: str | None = None


class Community(Answer):
    group: int
    size: int
    papers: int
    topics: list[str]
    methods: list[str]
    example_papers: list[str]


class Communities(Answer):
    note: str | None = None
    unavailable: str | None = None
    method: str | None = None
    groups: list[Community] = []
    modularity: float | None = None
    resolution: float | None = None
    seed: int | None = None
    groups_with_another_seed: int | None = None


class SharedPaper(Answer):
    id: str
    type: str
    label: str
    year: int | None = None


class SharedGroup(Answer):
    id: str
    shared: str
    count: int
    papers: list[SharedPaper]


class Shared(Answer):
    by: str | None = None
    note: str | None = None
    unavailable: str | None = None
    groups: list[SharedGroup] = []


class OneFinding(Answer):
    paper: str
    paper_id: str
    finding: str
    year: int | None = None
    page: int | str | None = None


class Candidate(Answer):
    kind: str
    outcome: str | None
    a: OneFinding
    b: OneFinding


class Disagreements(Answer):
    note: str | None = None
    recorded: list[Any] = []
    candidates: list[Candidate] = []
    candidate_total: int | None = None
    unknown_directions: list[Any] = []


class GraphAnalysis(Answer):
    """Empty until the graph is built."""

    themes: Themes | None = None
    central: dict[str, Ranking] | None = None
    summary: dict[str, Any] | None = None
    coupling: dict[str, Any] | None = None
    communities: Communities | None = None
    contradictions: Disagreements | None = None
    shared_methods: Shared | None = None
    shared_datasets: Shared | None = None


class GraphDetail(GraphStart):
    notes: list[str]
    analysis: GraphAnalysis
    nodes: list[NodeOut]
    relations: list[RelationOut]
    matching: int
    node_types: dict[str, int]
    relation_types: dict[str, int]
    standings: dict[str, int]


class NodeLink(RelationOut):
    direction: str
    node: NodeOut


class NodeDetail(NodeOut):
    data: dict[str, Any]
    links: list[NodeLink]
