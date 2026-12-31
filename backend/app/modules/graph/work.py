"""Building a graph: search, read, link, store."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, insert, select

from app.errors import AppError
from app.modules.corpus import service as corpus
from app.modules.jobs.service import handler
from app.modules.literature import service as literature
from app.modules.literature.models import LiteratureSearch, SavedPaper

from .build import build
from .models import GraphNode, GraphRelation, ResearchGraph


async def fill_from_search(ctx, col_id: uuid.UUID, query: str, limit: int, from_year: int | None) -> str | None:
    """Search the scholarly services and put the results into the collection. The search is logged like any other."""
    r = await literature.search(query, None, limit, from_year)
    async with ctx.session() as s:
        user, col = await ctx.user(s), await s.get(corpus.PaperCollection, col_id)
        s.add(LiteratureSearch(owner_id=user.id, project_id=col.project_id, query=query, from_year=from_year,
                               sources=r["sources"], returned=len(r["papers"])))
        where = SavedPaper.project_id == col.project_id if col.project_id else SavedPaper.project_id.is_(None)
        known = dict((await s.execute(select(SavedPaper.doi, SavedPaper.id).where(
            SavedPaper.owner_id == user.id, where, SavedPaper.doi.is_not(None)))).all())
        ids = []
        for x in r["papers"]:
            if not x.get("title"):
                continue
            if x.get("doi") in known:
                ids.append(known[x["doi"]])
                continue
            row = literature.new_paper(user, col.project_id, {**x, "retrieved_at": datetime.fromisoformat(x["retrieved_at"])})
            s.add(row)
            await s.flush()
            if row.doi:
                known[row.doi] = row.id
            ids.append(row.id)
        await corpus.add(s, user, col, [], ids)
        await s.commit()
    failed = [f"{literature.NAMES.get(x['source'], x['source'])}: {x.get('message') or x['status']}" for x in r["sources"] if x["status"] != "ok"]
    return ("Not every service answered. " + "; ".join(failed)) if failed else None


async def _cite(graph: dict) -> str:
    literature.load_engine()
    from phdri.kgraph import add_citations

    try:
        r = await literature._lookup(add_citations, graph, wait=240)
    except AppError as exc:
        return f"Citation links could not be fetched: {exc.message} The graph has none, which does not mean that the papers do not cite each other."
    return f"{r['links_added']} citation links from OpenAlex. {len(r['not_found'])} papers were not found there. {r['note']}"


@handler("graph.build")
async def build_graph(ctx):
    p, graph_id = ctx.params, uuid.UUID(ctx.params["graph_id"])
    async with ctx.session() as s:
        g = await s.get(ResearchGraph, graph_id)
        col_id, topic = g.collection_id, g.topic
    notes = []
    if p.get("search"):
        await ctx.progress(0, 4, "Searching scholarly services")
        note = await fill_from_search(ctx, col_id, topic, p["limit"], p.get("from_year"))
        notes += [note] if note else []
    async with ctx.session() as s:
        n = len(await corpus.members(s, col_id))
    if not n:
        raise AppError(422, "no_papers", "There is no paper to build a graph from. The search may have found nothing.")
    done = await corpus.read_collection(ctx, col_id, p["ai"], first=1, of=n + 4)
    notes += [f"{x['title']}: {x['message']}" for x in done["failures"]]
    if done["no_text"]:
        notes.append(f"{done['no_text']} papers have neither a file nor an abstract, so only their bibliographic details are shown.")
    await ctx.progress(n + 2, n + 4, "Linking papers")
    async with ctx.session() as s:
        rows = await corpus.studies(s, col_id)
    r = await build(rows, topic, _cite if p.get("citations") else None)
    await ctx.progress(n + 3, n + 4, "Saving the graph")
    async with ctx.session() as s:
        g = await s.scalar(select(ResearchGraph).where(ResearchGraph.id == graph_id).with_for_update())
        if g is None:  # deleted meanwhile
            return {}
        await s.execute(delete(GraphNode).where(GraphNode.graph_id == g.id))
        ids = {x["key"]: uuid.uuid4() for x in r["nodes"]}
        await s.execute(insert(GraphNode), [{**x, "id": ids[x["key"]], "graph_id": g.id} for x in r["nodes"]])
        links = [{**{k: v for k, v in e.items() if k not in ("from", "to")}, "id": uuid.uuid4(), "graph_id": g.id,
                  "from_id": ids[e["from"][:600]], "to_id": ids[e["to"][:600]]} for e in r["relations"]]
        if links:
            await s.execute(insert(GraphRelation), links)
        g.analysis, g.notes, g.built_at = r["analysis"], notes + r["notes"], datetime.now(UTC)
        await s.commit()
    return {"graph_id": str(graph_id), "nodes": len(r["nodes"]), "relations": len(r["relations"])}
