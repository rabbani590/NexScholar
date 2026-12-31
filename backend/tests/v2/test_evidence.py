import json
import uuid

import pytest

from app.modules.agents.models import TeamRun, TeamTask
from app.modules.projects.models import Finding, Reference
from app.modules.thesis.models import Chapter
from tests.ai.fake_claude import reply, text
from tests.documents.samples import PAPER, docx, project, upload

from .samples import FIELDS, collection
from .test_supervision import join, supervise

API = "/api/v1"
PASSAGE = "Remote work was associated with lower burnout in small teams, although the effect was not significant in large teams."
FILE = ("# Results\n\n" + PASSAGE + "\n\nWe surveyed 200 nurses in three hospitals during one year.\n").encode()


@pytest.fixture
async def record(make_client, session):
    c = await make_client()
    p = await project(session, c.user)
    ref = Reference(project_id=p.id, title="Burnout in teams", authors=[{"family": "Aiken", "given": "L"}], year=2020, venue="Care", doi="10.1/aiken")
    session.add(ref)
    await session.commit()
    return c, p, f"{API}/projects/{p.id}/evidence", ref


async def test_standing_follows_from_evidence_and_a_person(record):
    c, p, url, ref = record
    doc = await upload(c, "paper.txt", FILE, p.id)
    r = await c.post(f"{url}/claims", json={"text": "Remote work reduces burnout in small teams.", "evidence": [{"reference_id": str(ref.id), "document_id": doc, "quote": "Remote work was associated with lower burnout in small teams"}]})
    assert r.status_code == 201, r.text
    x = r.json()
    assert (x["label"], x["standing"], x["verification"]) == ("C1", "unverified", "words_found")
    assert x["evidence"][0]["location"] == "found_no_page" and x["evidence"][0]["doi"] == "10.1/aiken"
    assert x["notes"][0]["kind"] == "stronger_than_source"  # "reduces" where the source says "associated"
    one = f"{url}/claims/C1"
    chk = (await c.post(f"{url}/check")).json()
    assert "not significant in large teams" in chk["to_look_at"][0]["text"]  # the words that were left out
    x = (await c.post(f"{one}/judge", json={"outcome": "supports", "reason": "I read the results section."})).json()
    assert x["standing"] == "directly_supported" and x["confirmed_by"] == c.user.name
    # New words need a new confirmation, and the old ones stay in the history.
    x = (await c.patch(one, json={"text": "Remote work is associated with lower burnout in small teams.", "reason": "The source reports a relation only"})).json()
    assert x["standing"] == "unverified" and x["confirmation_out_of_date"] and x["history"][-1]["changes"]["text"][0].startswith("Remote work reduces")
    await c.post(f"{one}/judge", json={"outcome": "supports", "reason": "The wording now fits the source."})
    x = (await c.post(f"{one}/links", json={"relation": "contradicts", "citation": "Unpublished interviews, 2025", "quote": "It made no difference to us."})).json()
    assert x["standing"] == "contradicted" and x["contradictory_evidence"] == "present"
    await c.post(f"{one}/judge", json={"outcome": "contradiction_answered", "reason": "The interviews come from large teams only."})
    x = (await c.post(f"{one}/judge", json={"outcome": "supports", "reason": "Still fits after the interviews."})).json()
    assert x["standing"] == "directly_supported" and x["contradictory_evidence"] == "answered"
    link = next(e for e in x["evidence"] if e["relation"] == "contradicts")
    x = (await c.delete(f"{one}/links/{link['id']}")).json()
    assert "Unpublished interviews" in x["history"][-1]["changes"]["evidence"][0]  # it does not disappear without a trace


async def test_a_false_quotation_cannot_be_confirmed(record):
    c, p, url, _ = record
    doc = await upload(c, "paper.txt", FILE, p.id)
    x = (await c.post(f"{url}/claims", json={"text": "Burnout doubled in every hospital.", "evidence": [{"document_id": doc, "quote": "Burnout doubled in every single hospital."}]})).json()
    assert x["evidence"][0]["location"] == "not_found" and x["verification"] == "quotation_not_found"
    r = await c.post(f"{url}/claims/C1/judge", json={"outcome": "supports", "reason": "Trust me, it is there."})
    assert r.json()["error"]["code"] == "quotation_not_found"
    await c.post(f"{url}/claims", json={"text": "Nothing stands behind this one."})
    assert (await c.post(f"{url}/claims/C2/judge", json={"outcome": "supports", "reason": "I simply know it."})).json()["error"]["code"] == "no_evidence"


async def test_retracted_source_and_chain(record, session, monkeypatch):
    c, p, url, ref = record

    async def verify(doi, *a):
        return {"checked": True, "status": "retracted", "reason": "x"}

    monkeypatch.setattr("app.modules.literature.service.verify_doi", verify)
    await c.post(f"{url}/claims", json={"text": "Burnout is common among nurses.", "evidence": [{"reference_id": str(ref.id)}]})
    await c.post(f"{url}/claims", json={"text": "Policy should therefore change now.", "kind": "interpretation", "based_on": ["C1"]})
    r = (await c.post(f"{url}/check", params={"online": True})).json()
    assert r["sources_checked"] == 1
    items = {x["label"]: x for x in (await c.get(url)).json()["items"]}
    assert items["C1"]["verification"] == "source_problem" and "retracted" in items["C1"]["reason"] and items["C2"]["weak_basis"] == ["C1"]
    t = (await c.get(f"{url}/claims/C2")).json()
    assert t["rests_on"][0]["label"] == "C1" and (await c.get(f"{url}/claims/C1")).json()["used_by"][0]["label"] == "C2"
    assert (await c.patch(f"{url}/claims/C1", json={"based_on": ["C2"], "reason": "Trying a circle"})).json()["error"]["code"] == "circular"
    assert (await c.delete(f"{url}/claims/C1")).json()["error"]["code"] == "in_use"


async def test_a_silent_registry_changes_nothing(record, session, monkeypatch):
    c, p, url, ref = record

    async def verify(*a):
        return {"checked": False, "status": "unverified", "reason": "offline"}

    monkeypatch.setattr("app.modules.literature.service.verify_doi", verify)
    ref.verification_status = "retracted"
    await session.commit()
    await c.post(f"{url}/claims", json={"text": "Burnout is common among nurses.", "evidence": [{"reference_id": str(ref.id)}]})
    r = (await c.post(f"{url}/check", params={"online": True})).json()
    assert r["sources_not_reached"] == 1 and (await c.get(url)).json()["items"][0]["evidence"][0]["source_status"] == "retracted"


async def test_claims_are_collected_from_chapters_findings_and_agents(record, session):
    c, p, url, ref = record
    body = "# Review\n\nBurnout is common among nurses in many countries (Aiken, 2020). It costs 4.6 billion each year according to nobody. Smaller studies agree with this view (Ghost, 1999). This sentence has no figure and no source."
    ch = Chapter(project_id=p.id, kind="literature_review", title="Review", position=1, content=body)
    run = TeamRun(owner_id=c.user.id, project_id=p.id, objective="Is burnout common?")
    f = Finding(project_id=p.id, title="F", content="The model found 3 clusters in the data of the wards.", origin="ai")
    session.add_all([ch, run, f])
    await session.flush()
    session.add(TeamTask(run_id=run.id, number=1, agent="literature", task="t", status="done", handoff={"claims": [{"quote": "Burnout rises with overtime.", "basis": "source", "source": "Aiken 2020"}, {"quote": "So overtime should fall soon.", "basis": "reasoning", "source": None}]}))
    await session.commit()
    got = (await c.get(f"{url}/candidates", params={"kind": "chapter", "id": str(ch.id)})).json()
    assert [(x["sources"], x["missing"]) for x in got["items"]] == [(1, []), (0, []), (0, ["Ghost, 1999"])]
    r = await c.post(f"{url}/collect", json={"kind": "chapter", "id": str(ch.id), "keys": [x["key"] for x in got["items"]]})
    assert r.json() == {"added": 3, "already_here": 0}
    for kind, i in (("finding", f.id), ("team", run.id)):
        k = [x["key"] for x in (await c.get(f"{url}/candidates", params={"kind": kind, "id": str(i)})).json()["items"]]
        assert (await c.post(f"{url}/collect", json={"kind": kind, "id": str(i), "keys": k})).json()["added"] == len(k) > 0
    items = (await c.get(url)).json()["items"]
    assert next(x for x in items if x["text"].startswith("Burnout is common"))["evidence"][0]["reference_id"] == str(ref.id)
    assert next(x for x in items if x["text"].startswith("So overtime"))["standing"] == "model_hypothesis"
    assert next(x for x in items if "3 clusters" in x["text"])["origin"] == "model"
    seen = (await c.get(f"{url}/in-chapter/{ch.id}")).json()
    assert seen["total"] == 3
    assert (await c.post(f"{url}/collect", json={"kind": "chapter", "id": str(ch.id), "keys": ["nonsense"]})).json()["error"]["code"] == "text_changed"
    from app.modules.evidence.service import digest
    assert len(await digest(session, p.id)) == len(items)
    for fmt, head in (("docx", b"PK"), ("pdf", b"%PDF"), ("md", b"# Evidence"), ("json", b"{")):
        assert (await c.get(f"{url}/report", params={"format": fmt})).content.startswith(head)


@pytest.mark.parametrize("field", FIELDS)
async def test_gaps_of_every_field_bring_their_passages(make_client, session, field):
    c = await make_client()
    p = await project(session, c.user)
    cid, _ = await collection(c, field, count=3)
    from sqlalchemy import update

    from app.modules.gaps.models import GapAnalysis
    r = await c.post(f"{API}/gap-analyses", json={"collection_id": cid, "question": "Does it work for everyone?"})
    await session.execute(update(GapAnalysis).where(GapAnalysis.id == uuid.UUID(r.json()["id"])).values(project_id=p.id))
    await session.commit()
    url = f"{API}/projects/{p.id}/evidence"
    got = (await c.get(f"{url}/candidates", params={"kind": "gaps", "id": r.json()["id"]})).json()["items"]
    with_source = [x for x in got if x["sources"]]
    assert with_source
    await c.post(f"{url}/collect", json={"kind": "gaps", "id": r.json()["id"], "keys": [with_source[0]["key"]]})
    x = (await c.get(url)).json()["items"][0]
    assert x["evidence"][0]["quote"] and x["evidence"][0]["citation"] and x["places"][0]["kind"] == "gaps"


async def test_a_contradicted_claim_is_reported_in_the_proposal(record):
    c, p, url, _ = record
    prop = (await c.post(f"{API}/projects/{p.id}/proposals", json={"title": "Plan", "discipline": "medical-health"})).json()
    await c.patch(f"{API}/proposals/{prop['id']}/sections/problem", json={"content": "Every nurse is burnt out by now. More follows."})
    await c.post(f"{url}/claims", json={"text": "Every nurse is burnt out by now.", "evidence": [{"relation": "contradicts", "citation": "Aiken 2020"}]})
    said = (await c.get(f"{API}/proposals/{prop['id']}")).json()["check"]["problems"]
    assert any(x["section"] == "problem" and "C1 is contradicted" in x["text"] for x in said)


async def test_claude_looks_for_both_sides_and_invents_nothing(record, claude):
    c, p, url, _ = record
    doc = await upload(c, "paper.docx", docx(PAPER + "\n\n" + PASSAGE), p.id)
    await c.post(f"{url}/claims", json={"text": "Remote work lowers burnout."})
    body = {"document_ids": [doc]}
    assert (await c.post(f"{url}/claims/C1/look", json=body)).json()["error"]["code"] == "consent_required"
    claude.script = [reply(text(json.dumps({"passages": [{"file": 1, "relation": "contradicts", "quote": "the effect was not significant in large teams", "why": "Limits it"}, {"file": 1, "relation": "supports", "quote": "It is proven beyond doubt.", "why": "No"}]})))]
    r = (await c.post(f"{url}/claims/C1/look", json={**body, "ai_consent": True})).json()
    assert len(r["passages"]) == 1 and r["dropped"] == 1 and r["passages"][0]["relation"] == "contradicts"
    assert (await c.get(url)).json()["items"][0]["evidence"] == []  # the researcher adds it


async def test_access(record, make_client):
    c, p, url, ref = record
    mate, viewer, boss, stranger = await make_client(), await make_client(), await make_client("supervisor"), await make_client()
    await join(c, p.id, mate)
    await join(c, p.id, viewer, "viewer")
    await supervise(c, p.id, boss)
    body = {"text": "Burnout is common among nurses.", "evidence": [{"reference_id": str(ref.id)}]}
    assert (await mate.post(f"{url}/claims", json=body)).status_code == 201
    assert (await viewer.post(f"{url}/claims", json={"text": "Another one here."})).status_code == 404 and (await stranger.get(url)).status_code == 404
    j = {"outcome": "supports", "reason": "I read the paper itself."}
    assert (await viewer.post(f"{url}/claims/C1/judge", json=j)).status_code == 404
    assert (await boss.post(f"{url}/claims/C1/judge", json=j)).json()["confirmed_by"] == boss.user.name
    other = await project_of(stranger)
    r = await stranger.post(f"{API}/projects/{other}/evidence/claims", json=body)
    assert r.status_code == 404  # a reference of someone else's project


async def project_of(c):
    return (await c.post(f"{API}/projects", json={"title": "Other"})).json()["id"]
