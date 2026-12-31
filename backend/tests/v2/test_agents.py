import json

import pytest

from app.modules.agents.team import AGENTS
from app.modules.agents.work import checked_conflicts, checked_handoff, clean_plan
from app.modules.skills import catalog
from tests.ai.fake_claude import reply, text
from tests.documents.samples import project, upload

from .samples import V

GOAL = "Is a survey enough to show that remote work causes burnout?"


def j(x):
    return reply(text(json.dumps(x)))


def plan(*tasks):
    return j({"understanding": "Judge the design.", "disciplines": ["social-sciences"], "tasks": [{"agent": a, "task": t, "needs": n} for a, t, n in tasks]})


def handoff(quote, basis="reasoning", source=None):
    return j({"summary": "Short.", "claims": [{"quote": quote, "basis": basis, "source": source}, {"quote": "Never said by the agent.", "basis": "source", "source": "x"}],
              "open": [], "decisions": ["Choose the design."]})


NO = "A cross-sectional survey cannot show cause and effect."
YES = "A cross-sectional survey is enough to show the cause."


async def start(c, **body):
    r = await c.post(f"{V}/team-runs", json={"objective": GOAL, "ai_consent": True, "online": False, **body})
    assert r.status_code == 202, r.text
    return (await c.get(f"{V}/team-runs/{r.json()['id']}")).json()


def test_agents_use_skills_of_the_engine():
    assert len(AGENTS) == 10 and {s for a in AGENTS.values() for s in a.skills} <= set(catalog.all_skills())


def test_a_plan_keeps_the_researchers_choice_and_only_earlier_needs():
    t = lambda a, n: {"agent": a, "task": "x", "needs": n}  # noqa: E731
    got = clean_plan([t("ghost", []), t("ethics", [3]), t("methodology", [1, 2, 2, 9])], list(AGENTS), [])
    assert [(x["agent"], x["needs"]) for x in got] == [("ethics", []), ("methodology", [1])]
    got = clean_plan([t("ethics", []), t("ethics", [])], ["ethics", "writing"], ["ethics", "writing"])
    assert [x["agent"] for x in got] == ["ethics", "writing"]


def test_claims_and_conflicts_need_words_that_were_really_written():
    h = checked_handoff({"summary": "", "open": [], "decisions": [], "claims": [
        {"quote": NO, "basis": "source", "source": None}, {"quote": "Something else entirely.", "basis": "source", "source": "S"}]}, f"Well. {NO}")
    assert [c["basis"] for c in h["claims"]] == ["unverified"] and h["dropped"] == 1

    class T:
        def __init__(self, o):
            self.output = o

    c = {"first_task": 1, "second_task": 2, "first_quote": NO, "second_quote": YES, "conflict": "", "to_settle": ""}
    assert checked_conflicts([c, {**c, "second_task": 1}, {**c, "second_quote": "Not said."}], {1: T(NO), 2: T(YES)}) == [c]


async def test_a_run_plans_hands_over_finds_conflicts_and_reports(make_client, claude, session):
    c = await make_client()
    p = await project(session, c.user)
    claude.script = [
        plan(("methodology", "Judge the survey design.", []), ("reviewer", "Review the claim.", [1])),
        reply(text(NO)), handoff(NO), reply(text(YES)), handoff(YES),
        j({"conflicts": [{"first_task": 1, "first_quote": NO, "second_task": 2, "second_quote": YES, "conflict": "Cause or not.",
                          "to_settle": "Read the design."}], "missing": ["Which survey is meant."]}),
        reply(text(f"{NO} [T1] See Invented (2019), https://doi.org/10.9999/none, [T7]."))]
    r = await start(c, project_id=str(p.id))
    assert r["job"]["status"] == "done", r["job"]
    assert [(t["agent"], t["status"], t["needs"]) for t in r["tasks"]] == [("methodology", "done", []), ("reviewer", "done", [1])]
    assert len(r["tasks"][0]["handoff"]["claims"]) == 1 and r["tasks"][0]["cost_usd"] > 0 and r["cost_usd"] < r["job"]["cost_usd"]
    assert r["conflicts"][0]["conflict"] == "Cause or not." and r["gaps"] == ["Which survey is meant."]
    said = " ".join(r["report_warnings"])
    assert "10.9999/none" in said and "Invented 2019" in said and "T7" in said
    second = json.dumps(claude.requests[3]["messages"], ensure_ascii=False)
    assert '<discipline id=\\"social-sciences' in second and "handover" in second and "24-academic-peer-review" in second and "Rules for every challenge" in second
    for fmt, magic in (("md", b"# Research"), ("docx", b"PK"), ("pdf", b"%PDF")):
        x = await c.get(f"{V}/team-runs/{r['id']}/export", params={"format": fmt})
        assert x.status_code == 200 and x.content.startswith(magic)
    usage = [q["_path"] for q in claude.requests]
    assert len(usage) == 7


async def test_a_failed_task_is_shown_and_can_be_tried_again(make_client, claude):
    c = await make_client()
    claude.script = [plan(("ethics", "Look at consent.", []), ("writing", "Write it up.", [1])), 500, reply(text(NO)), handoff(NO)]
    r = await start(c, agents=["ethics", "writing"])
    assert r["job"]["status"] == "failed" and [t["status"] for t in r["tasks"]] == ["failed", "skipped"]
    assert "secret" not in json.dumps(r)
    claude.script = [reply(text(NO)), handoff(NO), reply(text(YES)), handoff(YES), j({"conflicts": [], "missing": []}), reply(text("Done [T1]."))]
    r2 = await c.post(f"{V}/team-runs/{r['id']}/continue", json={"ai_consent": True})
    assert r2.status_code == 202, r2.text
    r = (await c.get(f"{V}/team-runs/{r['id']}")).json()
    assert r["job"]["status"] == "done" and {t["status"] for t in r["tasks"]} == {"done"} and r["report"] == "Done [T1]."
    assert (await c.post(f"{V}/team-runs/{r['id']}/continue", json={"ai_consent": True})).json()["error"]["code"] == "nothing_to_do"


async def test_the_cost_limit_stops_new_tasks_and_keeps_what_is_done(make_client, claude):
    c = await make_client()
    dear = {"input_tokens": 60_000, "output_tokens": 9_000}
    claude.script = [plan(("ethics", "a a a", []), ("writing", "b b b", [1])), reply(text(NO), usage=dear), handoff(NO)]
    r = await start(c, max_cost_usd=0.5)
    assert r["tasks"][0]["status"] == "done" and r["tasks"][1]["status"] == "failed", r
    assert r["tasks"][1]["error"]["code"] == "job_cost_limit" and r["job"]["status"] == "failed"


async def test_consent_choice_access_and_quota(make_client, claude, session):
    a, b = await make_client(), await make_client()
    p = await project(session, a.user)
    base = {"objective": GOAL, "ai_consent": True}
    assert (await a.post(f"{V}/team-runs", json={"objective": GOAL})).json()["error"]["code"] == "consent_required"
    assert (await a.post(f"{V}/team-runs", json={**base, "agents": ["boss"]})).status_code == 422
    assert (await a.post(f"{V}/team-runs", json={**base, "include_thesis": True})).status_code == 422
    assert (await b.post(f"{V}/team-runs", json={**base, "project_id": str(p.id)})).status_code == 404
    doc = await upload(a, "a.txt", b"Private words of one person.", None)
    assert (await b.post(f"{V}/team-runs", json={**base, "document_ids": [doc]})).status_code == 404
    claude.script = [plan(("ethics", "Look.", [])), reply(text(NO)), handoff(NO), reply(text("Fine."))]
    r = await start(a, document_ids=[doc])
    assert r["job"]["status"] == "done", r["job"]
    assert "Private words" in json.dumps(claude.requests[1]["messages"])
    for call in (b.get(f"{V}/team-runs/{r['id']}"), b.get(f"{V}/team-runs/{r['id']}/export"), b.delete(f"{V}/team-runs/{r['id']}")):
        assert (await call).status_code == 404
    free = await make_client(premium=False)
    assert (await free.post(f"{V}/team-runs", json=base)).status_code == 402
    assert (await free.get(f"{V}/team-runs/agents")).json()["total"] == 10


@pytest.mark.parametrize("agent", ["reviewer", "consistency", "citations"])
async def test_thesis_agents_get_the_chapters_and_a_computed_check(make_client, claude, session, agent):
    from app.modules.thesis.models import Chapter

    c = await make_client()
    p = await project(session, c.user)
    session.add(Chapter(project_id=p.id, kind="results", title="Results", content="# Results\n\nWe asked 120 nurses (Doe, 2020)."))
    await session.commit()
    claude.script = [plan((agent, "Check it.", [])), reply(text(NO)), handoff(NO), reply(text("Fine."))]
    r = await start(c, project_id=str(p.id), include_thesis=True, agents=[agent])
    assert r["job"]["status"] == "done", r["job"]
    sent = json.dumps(claude.requests[1]["messages"])
    assert "120 nurses" in sent and "computed_check" in sent
