import json

import pytest

from app.modules.graph.models import GraphNode, GraphRelation
from app.modules.literature import service as literature
from tests.ai.fake_claude import reply, text
from tests.documents.samples import project

from .samples import FIELDS, V, coded, collection


async def build(c, **body):
    r = await c.post(f"{V}/graphs", json={"citations": False, **body})
    assert r.status_code == 202, r.text
    job = (await c.get(f"{V}/jobs/{r.json()['job']['id']}")).json()
    return r.json()["id"], job


@pytest.mark.parametrize("field", ["social-sciences", "medical-health", "arts-humanities"])
async def test_every_relationship_is_traceable_or_marked_as_inferred(make_client, field):
    c = await make_client()
    cid, _ = await collection(c, field)
    gid, job = await build(c, collection_id=cid)
    assert job["status"] == "done", job
    g = (await c.get(f"{V}/graphs/{gid}")).json()
    assert g["node_types"]["paper"] == 3 and {"finding", "limitation", "opportunity", "question", "topic"} <= g["node_types"].keys()
    for e in g["relations"]:
        if e["standing"] == "evidenced":
            assert e["source"] and (e["quote"] or e["origin"] in ("metadata", "service")), e
        else:
            assert e["basis"], e
    topic = next(n for n in g["nodes"] if n["type"] == "topic" and n["label"] == FIELDS[field][0])
    detail = (await c.get(f"{V}/graphs/{gid}/nodes/{topic['id']}")).json()
    assert {x["node"]["type"] for x in detail["links"]} == {"paper"} and all(x["standing"] == "inferred" for x in detail["links"])


async def test_checked_papers_turn_links_into_evidence_and_show_contradictions(make_client, claude):
    c = await make_client()
    cid, _ = await collection(c, count=2)
    both = coded("social-sciences")
    both["findings"] += coded("social-sciences", up=False)["findings"]
    claude.script = [reply(text(json.dumps(both))) for _ in range(2)]
    gid, job = await build(c, collection_id=cid, ai=True, ai_consent=True)
    assert job["status"] == "done", job
    g = (await c.get(f"{V}/graphs/{gid}", params={"relations": ["may_contradict", "uses_dataset"]})).json()
    clash = [e for e in g["relations"] if e["type"] == "may_contradict"]
    assert len(clash) == 1 and clash[0]["standing"] == "inferred" and "in one and" in clash[0]["basis"]
    assert all(e["standing"] == "inferred" for e in g["relations"])
    for p in (await c.get(f"{V}/collections/{cid}")).json()["papers"]:
        await c.patch(f"{V}/collections/{cid}/items/{p['id']}/profile", json={})
    r = await c.post(f"{V}/graphs/{gid}/rebuild", json={"citations": False})
    assert r.status_code == 202
    g = (await c.get(f"{V}/graphs/{gid}", params={"relations": ["uses_dataset"]})).json()
    assert g["relations"] and all(e["standing"] == "evidenced" and c.user.name in e["basis"] for e in g["relations"])


async def test_graph_from_a_topic_searches_logs_and_links_citations(make_client, monkeypatch, session):
    def found(q, *_):
        return {"papers": [
            {"title": f"Paper {n} on graphs", "authors": [{"family": "Doe", "given": "J"}], "year": 2020 + n, "doi": f"10.1000/g{n}",
             "abstract": "We surveyed 50 nurses. We found that graphs significantly improved recall.", "source": "openalex", "id": f"W{n}",
             "source_name": "OpenAlex", "retrieved_at": "2026-12-31T00:00:00+00:00", "container": "J", "url": None, "cited_by": 1} for n in range(3)],
            "sources": [{"source": "openalex", "status": "ok", "hits_returned": 3}, {"source": "crossref", "status": "error", "message": "busy"}],
            "duplicates_merged": 0, "retrieved_at": "2026-12-31T00:00:00+00:00"}

    async def search(q, *a):
        return found(q)

    monkeypatch.setattr(literature, "search", search)
    literature.load_engine()
    from integrations import http

    monkeypatch.setattr(http, "get_json", lambda *a, **k: {"results": [
        {"id": "W0", "doi": "https://doi.org/10.1000/g0", "referenced_works": ["W1", "X"]},
        {"id": "W1", "doi": "https://doi.org/10.1000/g1", "referenced_works": ["X"]}]})
    c = await make_client()
    p = await project(session, c.user)
    r = await c.post(f"{V}/graphs", json={"topic": "graphs and recall", "project_id": str(p.id)})
    gid = r.json()["id"]
    g = (await c.get(f"{V}/graphs/{gid}", params={"relations": ["cites"]})).json()
    assert g["job"]["status"] == "done", g["job"]
    assert [(e["standing"], e["origin"], e["source"]) for e in g["relations"]] == [("evidenced", "service", "W0")]
    assert any("crossref" in n.lower() for n in g["notes"]) and any("1 citation links" in n for n in g["notes"])
    log = (await c.get(f"{V}/literature/searches", params={"project_id": str(p.id)})).json()
    assert log["items"][0]["query"] == "graphs and recall"
    for fmt, start in (("json", b"{"), ("graphml", b"<"), ("csv", b"PK"), ("html", b"<")):
        x = await c.get(f"{V}/graphs/{gid}/export", params={"format": fmt})
        assert x.status_code == 200 and x.content.lstrip().startswith(start), (fmt, x.text[:200])


async def test_filters_search_tenants_and_deletion(make_client, session):
    a, b = await make_client(), await make_client()
    cid, _ = await collection(a, count=2)
    gid, _ = await build(a, collection_id=cid)
    g = (await a.get(f"{V}/graphs/{gid}", params={"types": ["paper"]})).json()
    assert {n["type"] for n in g["nodes"]} == {"paper"}
    g = (await a.get(f"{V}/graphs/{gid}", params={"q": "burnout"})).json()
    assert any("burnout" in n["label"].lower() for n in g["nodes"])
    for call in (b.get(f"{V}/graphs/{gid}"), b.get(f"{V}/graphs/{gid}/nodes/{g['nodes'][0]['id']}"), b.delete(f"{V}/graphs/{gid}"),
                 b.post(f"{V}/graphs", json={"collection_id": cid}), b.get(f"{V}/graphs/{gid}/export")):
        assert (await call).status_code == 404
    assert (await a.post(f"{V}/graphs", json={})).status_code == 422
    assert (await a.delete(f"{V}/graphs/{gid}")).status_code == 204
    from sqlalchemy import func, select

    for m in (GraphNode, GraphRelation):
        assert await session.scalar(select(func.count()).select_from(m)) == 0
