"""The research knowledge graph."""

import io
import json
import uuid
import zipfile
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, or_, select

from app.answers import Listed, says
from app.crud import paged
from app.deps import CurrentUser, PageDep, SessionDep, get_project_for
from app.errors import AppError, NotFound
from app.models import User
from app.modules.corpus import service as corpus
from app.modules.corpus.coding import CONSENT
from app.modules.corpus.models import PaperCollection
from app.modules.documents.router import attachment
from app.modules.documents.sandbox import run_engine
from app.modules.features.service import consume, feature
from app.modules.jobs import service as jobs
from app.modules.jobs.answers import JobOut
from app.ratelimit import rate_limit

from . import answers
from .models import GraphNode, GraphRelation, ResearchGraph

router = APIRouter(prefix="/graphs", tags=["knowledge graph"])
Allowed = Annotated[User, Depends(feature("knowledge_graph"))]
heavy = Depends(rate_limit("graph-work", 20, 60))


class BuildOptions(BaseModel):
    ai: bool = Field(False, description="Let Claude read papers that nobody has read yet.")
    ai_consent: bool = False
    citations: bool = Field(True, description="Look up citation links in OpenAlex. Only DOIs are sent.")
    max_cost_usd: float = Field(5, gt=0, le=100)


class GraphIn(BuildOptions):
    """From a topic, which is searched, or from an existing collection."""

    name: str | None = Field(None, max_length=200)
    topic: str = Field("", max_length=500)
    collection_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    limit: int = Field(25, ge=5, le=100, description="How many papers to take from the search.")
    from_year: int | None = Field(None, ge=1500, le=2100)

    @model_validator(mode="after")
    def _one_start(self):
        if not self.collection_id and len(self.topic.strip()) < 3:
            raise ValueError("Give a topic or a collection.")
        return self


class GraphOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    project_id: uuid.UUID | None
    collection_id: uuid.UUID
    name: str
    topic: str
    built_at: datetime | None
    created_at: datetime


async def get_graph(session, user, graph_id: uuid.UUID, write: bool = False) -> ResearchGraph:
    g = await session.get(ResearchGraph, graph_id)
    if g is None or (g.project_id is None and g.owner_id != user.id):
        raise NotFound("Graph")
    if g.project_id:
        try:
            await get_project_for(user, g.project_id, session, write=write)
        except NotFound:
            raise NotFound("Graph") from None
    return g


@router.get("", responses=says(Listed[GraphOut]))
async def list_graphs(user: CurrentUser, session: SessionDep, page: PageDep, project_id: uuid.UUID | None = None):
    q = select(ResearchGraph).where(ResearchGraph.owner_id == user.id)
    if project_id:
        await get_project_for(user, project_id, session)
        q = select(ResearchGraph).where(ResearchGraph.project_id == project_id)
    found = await paged(session, q.order_by(ResearchGraph.created_at.desc(), ResearchGraph.id), page)
    return {"items": [GraphOut.model_validate(g) for g in found["items"]], "total": found["total"]}


async def _start(session, tasks, user, g: ResearchGraph, body: BuildOptions, **extra) -> dict:
    if body.ai and not body.ai_consent:
        raise AppError(409, "consent_required", CONSENT)
    await consume(session, user, "knowledge_graph")
    return jobs.as_dict(await jobs.start(
        session, tasks, user, "graph.build", project_id=g.project_id, subject_id=g.id,
        params={"graph_id": str(g.id), "ai": body.ai, "citations": body.citations, **extra},
        max_cost_usd=body.max_cost_usd if body.ai else None))


@router.post("", status_code=202, dependencies=[heavy], responses=says(answers.GraphStart, 202))
async def create_graph(body: GraphIn, user: Allowed, session: SessionDep, tasks: BackgroundTasks):
    """Build a graph in the background. The answer holds the graph's id and the job to follow."""
    topic = body.topic.strip()
    if body.collection_id:
        col = await corpus.get_collection(session, user, body.collection_id, write=True)
    else:
        if body.project_id:
            await get_project_for(user, body.project_id, session, write=True)
        col = PaperCollection(owner_id=user.id, project_id=body.project_id, name=topic[:200], question=topic)
        session.add(col)
        await session.flush()
    g = ResearchGraph(owner_id=user.id, project_id=col.project_id, collection_id=col.id, topic=topic or col.question[:500],
                      name=(body.name or topic or col.name)[:200])
    session.add(g)
    await session.flush()
    job = await _start(session, tasks, user, g, body, search=not body.collection_id, limit=body.limit, from_year=body.from_year)
    return {**GraphOut.model_validate(g).model_dump(), "job": job}


@router.post("/{graph_id}/rebuild", status_code=202, dependencies=[heavy], responses=says(JobOut, 202))
async def rebuild(graph_id: uuid.UUID, body: BuildOptions, user: Allowed, session: SessionDep, tasks: BackgroundTasks):
    """Build it again from the collection as it is now, for example after a reader checked papers."""
    return await _start(session, tasks, user, await get_graph(session, user, graph_id, write=True), body)


def _node(n: GraphNode) -> dict:
    return {k: getattr(n, k) for k in ("id", "type", "label", "year", "degree", "x", "y")} | {"retracted": bool(n.data.get("retracted"))}


def _relation(e: GraphRelation) -> dict:
    return {k: getattr(e, k) for k in ("id", "from_id", "to_id", "type", "standing", "origin", "source", "page", "quote", "basis")}


@router.get("/{graph_id}", responses=says(answers.GraphDetail))
async def read_graph(graph_id: uuid.UUID, user: CurrentUser, session: SessionDep,
                     types: Annotated[list[str] | None, Query()] = None,
                     relations: Annotated[list[str] | None, Query()] = None,
                     standing: Literal["evidenced", "inferred"] | None = None,
                     q: Annotated[str | None, Query(max_length=200)] = None,
                     limit: Annotated[int, Query(ge=10, le=1000)] = 300):
    """The nodes with the most links that fit the filters, and the links between them."""
    g = await get_graph(session, user, graph_id)
    where = [GraphNode.graph_id == g.id]
    if types:
        where.append(GraphNode.type.in_(types))
    if q:
        hit = select(GraphNode.id).where(GraphNode.graph_id == g.id, GraphNode.label.icontains(q, autoescape=True))
        near = [select(a).where(GraphRelation.graph_id == g.id, b.in_(hit))
                for a, b in ((GraphRelation.from_id, GraphRelation.to_id), (GraphRelation.to_id, GraphRelation.from_id))]
        where.append(or_(GraphNode.id.in_(hit), *(GraphNode.id.in_(x) for x in near)))
    nodes = list(await session.scalars(select(GraphNode).where(*where).order_by(
        GraphNode.degree.desc(), GraphNode.key).limit(limit)))
    ids = [n.id for n in nodes]
    links = select(GraphRelation).where(GraphRelation.graph_id == g.id, GraphRelation.from_id.in_(ids), GraphRelation.to_id.in_(ids))
    if relations:
        links = links.where(GraphRelation.type.in_(relations))
    if standing:
        links = links.where(GraphRelation.standing == standing)
    counts = lambda col: select(col, func.count()).where(col.class_.graph_id == g.id).group_by(col)  # noqa: E731
    return {
        **GraphOut.model_validate(g).model_dump(), "notes": g.notes, "analysis": g.analysis,
        "job": await jobs.latest(session, g.id),
        "nodes": [_node(n) for n in nodes], "relations": [_relation(e) for e in await session.scalars(links.limit(10_000))],
        "matching": await session.scalar(select(func.count()).select_from(GraphNode).where(*where)),
        "node_types": dict((await session.execute(counts(GraphNode.type))).all()),
        "relation_types": dict((await session.execute(counts(GraphRelation.type))).all()),
        "standings": dict((await session.execute(counts(GraphRelation.standing))).all()),
    }


@router.get("/{graph_id}/nodes/{node_id}", responses=says(answers.NodeDetail))
async def read_node(graph_id: uuid.UUID, node_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    """One node with all its links, the passages behind them and where each comes from."""
    g = await get_graph(session, user, graph_id)
    n = await session.get(GraphNode, node_id)
    if n is None or n.graph_id != g.id:
        raise NotFound("Node")
    out = []
    for mine, other, way in ((GraphRelation.from_id, GraphRelation.to_id, "out"), (GraphRelation.to_id, GraphRelation.from_id, "in")):
        rows = await session.execute(select(GraphRelation, GraphNode).join(GraphNode, GraphNode.id == other)
                                     .where(mine == n.id).order_by(GraphRelation.type, GraphNode.degree.desc()).limit(300))
        out += [{**_relation(e), "direction": way, "node": _node(x)} for e, x in rows]
    return {**_node(n), "data": n.data, "links": out}


@router.get("/{graph_id}/export", dependencies=[heavy], response_class=Response)
async def export_graph(graph_id: uuid.UUID, user: CurrentUser, session: SessionDep,
                       format: Literal["json", "graphml", "csv", "html"] = "json"):
    """html is a map that works without a connection; graphml opens in Gephi, Cytoscape and yEd; csv is two tables."""
    g = await get_graph(session, user, graph_id)
    nodes = list(await session.scalars(select(GraphNode).where(GraphNode.graph_id == g.id).order_by(GraphNode.key)))
    if not nodes:
        raise AppError(409, "not_built", "This graph was not built yet.")
    key = {n.id: n.key for n in nodes}
    edges = await session.scalars(select(GraphRelation).where(GraphRelation.graph_id == g.id))
    doc = {
        "schema_version": 1, "name": g.name, "sources": [], "notes": g.notes, "ambiguous_authors": [],
        "nodes": [{"id": n.key, "type": n.type, "label": n.label, "year": n.year, "doi": n.data.get("doi")} for n in nodes],
        "edges": [{"from": key[e.from_id], "to": key[e.to_id], "type": e.type, "source": e.source or "inferred",
                   "origin": f"{e.standing}: {e.origin}", **({"page": e.page} if e.page else {}),
                   **({"basis": e.basis or e.quote} if e.basis or e.quote else {})} for e in edges],
    }
    if format == "json":
        return Response(json.dumps(doc, ensure_ascii=False, indent=1), media_type="application/json",
                        headers=attachment("knowledge-graph.json"))
    r = await run_engine("graph_export", {"graph": doc, "fmt": format}, timeout=300)
    if format == "csv":
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for name, data in r.files.items():
                z.writestr(name, data)
        return Response(buf.getvalue(), media_type="application/zip", headers=attachment("knowledge-graph-csv.zip"))
    return Response(r.files[f"knowledge-graph.{format}"], headers=attachment(f"knowledge-graph.{format}"),
                    media_type={"html": "text/html", "graphml": "application/xml"}[format])


@router.delete("/{graph_id}", status_code=204)
async def delete_graph(graph_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    await session.delete(await get_graph(session, user, graph_id, write=True))
    await session.commit()
