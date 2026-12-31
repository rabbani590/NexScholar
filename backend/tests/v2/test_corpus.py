import json

import pytest

from app.modules.features.models import FeatureUse
from app.modules.features.service import SETTING
from app.modules.jobs import service as jobs
from tests.ai.fake_claude import reply, text
from tests.documents.samples import project

from .samples import FIELDS, V, coded, collection, paper, read

RIS = """TY  - JOUR
TI  - Remote work and strain
AU  - Doe, Jane
PY  - 2020
JO  - Work Letters
DO  - 10.1000/ris.1
AB  - We surveyed 120 nurses about remote work. We found that remote work significantly reduced strain. The sample was small.
KW  - remote work
ER  -

TY  - JOUR
TI  - Remote work and strain
AU  - Doe, Jane
PY  - 2020
DO  - 10.1000/RIS.1
ER  -
"""


@pytest.mark.parametrize("field", FIELDS)
async def test_every_discipline_can_be_read_compared_and_exported(make_client, field):
    c = await make_client()
    cid, _ = await collection(c, field)
    job = await read(c, cid)
    assert job["result"]["read"] == 3 and not job["result"]["failures"]
    papers = (await c.get(f"{V}/collections/{cid}")).json()["papers"]
    p = papers[0]["profile"]
    assert p["origin"] == "draft" and p["basis"] == "full_text" and p["checked_by"] is None
    assert FIELDS[field][0] in p["topics"] and p["limitations"] and p["findings"]
    o = (await c.get(f"{V}/collections/{cid}/overview")).json()
    assert o["read"] == 3 and o["repeated_limitations"], o
    assert all(x["quote"] for x in o["repeated_limitations"][0]["passages"])
    m = await c.get(f"{V}/collections/{cid}/matrix", params={"format": "xlsx"})
    assert m.status_code == 200 and m.content[:2] == b"PK"


async def test_ai_reading_keeps_only_passages_that_are_in_the_paper(make_client, claude):
    c = await make_client()
    cid, _ = await collection(c, count=2)
    assert (await c.post(f"{V}/collections/{cid}/read", json={"ai": True})).json()["error"]["code"] == "consent_required"
    # Two papers are read at the same time, so each answer has to fit either of them.
    both = coded("social-sciences")
    both["findings"] += coded("social-sciences", up=False, bad_quote=True)["findings"]
    claude.script = [reply(text(json.dumps(both))) for _ in range(2)]
    job = await read(c, cid, ai=True, ai_consent=True)
    assert job["cost_usd"] > 0
    papers = (await c.get(f"{V}/collections/{cid}")).json()["papers"]
    for p in papers:
        prof = p["profile"]
        assert prof["origin"] == "ai" and prof["quotes_rejected"] == 2 and len(prof["findings"]) == 1
        assert prof["data"] == ["example open data"]
    o = (await c.get(f"{V}/collections/{cid}/overview")).json()
    assert o["contradictions"][0]["about"] == "remote work > burnout"
    assert o["frequencies"]["data"][0]["count"] == 2


async def test_reader_corrections_survive_and_are_signed(make_client):
    c = await make_client()
    cid, _ = await collection(c, count=2)
    await read(c, cid)
    item = (await c.get(f"{V}/collections/{cid}")).json()["papers"][0]
    r = await c.patch(f"{V}/collections/{cid}/items/{item['id']}/profile", json={"population": ["software staff"]})
    assert r.json()["profile"]["checked_by"] == c.user.name and r.json()["profile"]["population"] == ["software staff"]
    r = await c.post(f"{V}/collections/{cid}/read", json={})
    assert r.status_code == 409 and r.json()["error"]["code"] == "nothing_to_do"


async def test_import_merges_duplicates_and_reads_abstracts(make_client):
    c = await make_client()
    cid = (await c.post(f"{V}/collections", json={"name": "Refs"})).json()["id"]
    r = await c.post(f"{V}/collections/{cid}/import", files={"file": ("x.ris", RIS.encode())})
    assert r.status_code == 200, r.text
    assert r.json()["added"] == 1 and r.json()["found"] == 2
    await read(c, cid)
    p = (await c.get(f"{V}/collections/{cid}")).json()["papers"][0]
    assert p["doi"] == "10.1000/ris.1" and p["profile"]["basis"] == "abstract" and p["authors"][0]["family"] == "Doe"
    assert (await c.post(f"{V}/collections/{cid}/import", files={"file": ("x.exe", b"x")})).status_code == 415


async def test_same_file_twice_is_one_paper(make_client):
    c = await make_client()
    cid, docs = await collection(c, count=2)
    from tests.documents.samples import upload

    again = await upload(c, "copy.txt", paper("social-sciences", 1, year=2019).encode())
    r = await c.post(f"{V}/collections/{cid}/items", json={"document_ids": [docs[0], again]})
    assert r.json()["added"] == 0 and len(r.json()["skipped"]) == 2


async def test_question_is_answered_with_checked_sources(make_client, claude):
    c = await make_client()
    cid, _ = await collection(c, count=2)
    await read(c, cid)
    claude.script = [reply(text("Both used a survey [P1] [P2]. One more did too [P9]. See [P1, p. 77]."))]
    r = await c.post(f"{V}/collections/{cid}/ask", json={"question": "Compare the methods", "ai_consent": True})
    assert r.status_code == 201, r.text
    a = r.json()
    assert [s["label"] for s in a["sources"]] == ["P1", "P2"]
    assert any("P9" in w for w in a["warnings"]) and any("P1, p. 77" in w for w in a["warnings"])
    assert (await c.get(f"{V}/collections/{cid}/answers")).json()["total"] == 1


async def test_tenants_and_supervisors(make_client, session):
    a, b, sup = await make_client(), await make_client(), await make_client(role="supervisor", premium=False)
    p = await project(session, a.user, sup.user)
    cid, docs = await collection(a, count=2, project_id=p.id if p else None)
    assert (await b.get(f"{V}/collections/{cid}")).status_code == 404
    assert (await b.post(f"{V}/collections", json={"name": "x", "project_id": str(p.id)})).status_code == 404
    seen = await sup.get(f"{V}/collections/{cid}")
    assert seen.status_code == 200 and seen.json()["can_edit"] is False
    assert (await sup.delete(f"{V}/collections/{cid}")).status_code == 404
    mine = (await b.post(f"{V}/collections", json={"name": "B"})).json()["id"]
    assert (await b.post(f"{V}/collections/{mine}/items", json={"document_ids": docs})).status_code == 404
    job = (await a.post(f"{V}/collections/{cid}/read", json={})).json()
    assert (await b.get(f"{V}/jobs/{job['id']}")).status_code == 404


async def test_features_are_gated_by_subscription_switch_and_quota(make_client, session):
    free = await make_client(premium=False)
    assert (await free.post(f"{V}/collections", json={"name": "x"})).status_code == 402
    c, admin = await make_client(), await make_client(role="admin")
    cid, _ = await collection(c, count=2)
    r = await admin.put(f"{V}/admin/features/multi_paper", json={"enabled": True, "monthly_limit": 1})
    assert r.status_code == 200, r.text
    r = await c.post(f"{V}/collections/{cid}/read", json={})
    assert r.status_code == 429 and r.json()["error"]["code"] == "feature_quota_exceeded"
    row = next(x for x in (await admin.get(f"{V}/admin/features")).json()["items"] if x["id"] == "multi_paper")
    assert row["monthly_limit"] == 1 and (row["used"], row["people"]) == ((row["used"], 1) if row["used"] else (0, 0))
    await admin.put(f"{V}/admin/features/multi_paper", json={"enabled": False})
    assert (await c.post(f"{V}/collections", json={"name": "x"})).json()["error"]["code"] == "feature_disabled"
    assert (await c.put(f"{V}/admin/features/multi_paper", json={})).status_code == 403
    row = next(x for x in (await c.get(f"{V}/features")).json()["items"] if x["id"] == "multi_paper")
    assert row["used"] == 0 and row["enabled"] is False
    assert SETTING and FeatureUse


async def test_job_cost_limit_stops_before_spending(make_client, claude):
    c = await make_client()
    cid, _ = await collection(c, count=2)
    r = await c.post(f"{V}/collections/{cid}/read", json={"ai": True, "ai_consent": True, "max_cost_usd": 0.01})
    job = (await c.get(f"{V}/jobs/{r.json()['id']}")).json()
    assert job["status"] == "failed" and job["error"]["code"] == "job_cost_limit"
    assert claude.requests == []


async def test_a_job_can_be_cancelled_and_never_runs_twice(make_client, session):
    c = await make_client()
    seen = []

    @jobs.handler("test.steps")
    async def steps(ctx):
        for n in range(3):
            await ctx.progress(n, 3, f"step {n}")
            seen.append(n)
            await c.post(f"{V}/jobs/{ctx.id}/cancel")

    class Later:
        def add_task(self, fn, *a):
            self.run = lambda: fn(*a)

    later = Later()
    job = await jobs.start(session, later, c.user, "test.steps")
    await later.run()
    assert seen == [0] and (await c.get(f"{V}/jobs/{job.id}")).json()["status"] == "cancelled"
    await later.run()
    assert seen == [0]
