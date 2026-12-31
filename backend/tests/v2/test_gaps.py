import json

import pytest

from app.modules.literature import service as literature
from tests.ai.fake_claude import reply, text
from tests.documents.samples import project

from .samples import FIELDS, V, coded, collection

LIMIT = "The sample was small and limited to one company, so the results may not generalize."


async def analyse(c, cid, **body):
    r = await c.post(f"{V}/gap-analyses", json={"collection_id": cid, "question": "Does it work for everyone?", **body})
    assert r.status_code == 202, r.text
    a = (await c.get(f"{V}/gap-analyses/{r.json()['id']}")).json()
    return a


@pytest.mark.parametrize("field", FIELDS)
async def test_gaps_of_every_discipline_carry_their_evidence(make_client, field):
    c = await make_client()
    cid, _ = await collection(c, field, count=4)
    a = await analyse(c, cid, expected={"setting": ["kenya"]})
    assert a["job"]["status"] == "done", a["job"]
    assert a["gaps"] and all(g["standing"] == "observation" and g["verification"] == "unverified" for g in a["gaps"])
    reported = [g for g in a["gaps"] if g["supporting"]]
    assert {"methodological", "geographical"} <= {g["kind"] for g in reported}
    for g in reported:
        assert all(e["quote"] and e["title"] for e in g["supporting"]) and g["opportunity"]
        assert g["confidence"] in ("unsupported", "weak"), "unread papers and no search cannot give more"


async def test_hypotheses_without_a_real_passage_are_thrown_away(make_client, claude):
    c = await make_client()
    cid, _ = await collection(c, count=3)
    both = coded("social-sciences")
    both["findings"] += coded("social-sciences", up=False)["findings"]
    gap = {"kind": "technological", "statement": "Sensors may show strain earlier than surveys do.", "against": [],
           "supporting": [{"paper": "P1", "quote": LIMIT}], "opportunity": "A sensor study.", "search": "wearable AND burnout"}
    claude.script = [reply(text(json.dumps(both))) for _ in range(3)] + [reply(text(json.dumps({"gaps": [
        gap, {**gap, "statement": "Invented.", "supporting": [{"paper": "P1", "quote": "No paper says this at all."}]},
        {**gap, "statement": "Wrong paper.", "supporting": [{"paper": "P44", "quote": LIMIT}]}]})))]
    a = await analyse(c, cid, ai=True, ai_consent=True)
    assert a["job"]["status"] == "done", a["job"]
    ideas = [g for g in a["gaps"] if g["standing"] == "hypothesis"]
    assert [g["statement"] for g in ideas] == [gap["statement"]] and ideas[0]["supporting"][0]["quote"] == LIMIT
    assert any("2 AI proposals were thrown away" in n for n in a["notes"])
    assert any(g["kind"] == "conflicting" for g in a["gaps"])
    text_ = (await c.get(f"{V}/gap-analyses/{a['id']}/report", params={"format": "md"})).text
    assert text_.index("Observations from the papers") < text_.index("Hypotheses written by AI") < text_.index("Sensors may")


async def test_a_targeted_search_lowers_a_filled_gap_and_verdicts_survive(make_client, monkeypatch, session):
    c = await make_client()
    p = await project(session, c.user)
    cid, _ = await collection(c, count=3, project_id=p.id)
    a = await analyse(c, cid)
    g = next(x for x in a["gaps"] if x["kind"] == "methodological")
    url = f"{V}/gap-analyses/{a['id']}/gaps/{g['id']}"

    async def search(q, source, limit, year):
        return {"papers": [{"title": "A longitudinal study"}], "sources": [{"source": source, "status": "ok", "hits_returned": 1}],
                "duplicates_merged": 0, "retrieved_at": "2026-12-31"}

    monkeypatch.setattr(literature, "search", search)
    r = await c.post(f"{url}/search", json={"query": g["search_query"][:400]})
    assert r.json()["items"][0]["title"] == "A longitudinal study"
    r = await c.patch(url, json={"verification": "verified", "note": "Read all three."})
    assert r.json()["reviewed_by"] == c.user.name
    r = await c.post(f"{url}/searches", json={"database": "OpenAlex", "query": "x AND y", "relevant": ["Doe 2020, A longitudinal study"]})
    assert r.status_code == 200, r.text
    assert r.json()["confidence"] == "unsupported" and "already addresses it" in " ".join(r.json()["confidence_detail"]["held_back_by"])
    again = await c.post(f"{V}/gap-analyses/{a['id']}/run", json={})
    assert again.status_code == 202
    a = (await c.get(f"{V}/gap-analyses/{a['id']}")).json()
    assert next(x for x in a["gaps"] if x["id"] == g["id"])["verification"] == "verified"
    assert a["coverage"]["databases"] == ["OpenAlex"]


async def test_too_few_papers_access_and_export(make_client):
    a, b = await make_client(), await make_client()
    cid, _ = await collection(a, count=2)
    r = await analyse(a, cid)
    assert r["job"]["status"] == "failed" and r["job"]["error"]["code"] == "too_few_papers"
    assert (await a.get(f"{V}/gap-analyses/{r['id']}/report")).status_code == 409
    assert (await b.get(f"{V}/gap-analyses/{r['id']}")).status_code == 404
    cid, _ = await collection(a, "medical-health", count=3)
    done = await analyse(a, cid)
    for fmt, magic in (("docx", b"PK"), ("pdf", b"%PDF")):
        x = await a.get(f"{V}/gap-analyses/{done['id']}/report", params={"format": fmt})
        assert x.status_code == 200 and x.content.startswith(magic), x.text[:300]
