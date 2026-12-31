import json

import pytest
from sqlalchemy import select

from app.modules.thesis.compare import compare, number_changes, numbers
from app.modules.thesis.models import Chapter, ChapterComment
from tests.ai.fake_claude import reply, text
from tests.documents.samples import project

from .samples import V

METHOD = "We interviewed 24 nurses in two hospitals between May and July."
RESULT = "The 26 nurses described three kinds of strain."
CONCLUSION = "Remote rounds reduce strain for every nurse."


async def written(session, user, **kw):
    p = await project(session, user)
    p.objectives, p.questions = ["Describe strain in remote rounds"], ["What reduces strain?"]
    session.add_all([Chapter(project_id=p.id, kind=k, title=t, position=n, content=c) for n, (k, t, c) in enumerate((
        ("methodology", "Methodology", f"# Methodology\n\n{METHOD}"), ("results", "Results", f"# Results\n\n{RESULT}"),
        ("conclusion", "Conclusion", f"# Conclusion\n\n{CONCLUSION}")), 1)])
    await session.commit()
    chapters = {c.kind: str(c.id) for c in await session.scalars(select(Chapter).where(Chapter.project_id == p.id))}
    return str(p.id), chapters


def j(x):
    return reply(text(json.dumps(x)))


def finding(quotes, **kw):
    return {"severity": "high", "statement": "The sample differs.", "why": "w", "suggestion": "s", "absence": False,
            "quotes": [{"chapter": a, "quote": b} for a, b in quotes], **kw}


@pytest.mark.parametrize("before,after,want", [
    ("n = 24, p = 0.03", "p = 0.03 for 24 people", True),  # the order changed: the reader has to look
    ("A mean of 3.5 (SD 1.2)", "The mean was 3.5 (SD 1.2)", False),
    ("Doe (2020) agrees (Roe, 2019).", "Doe (2020) agrees.", False),
    ("1. First\n2. Second", "1. Second\n2. First\n3. Third", False),
    ("It rose by 12%.", "It rose by 21%.", True), ("1,200 people", "1200 people", False),
    ("24 nurses came.", "42 nurses came.", True), ("## 2 Aims", "## 3 Aims", False),
    ("Many people answered.", "In all, 80 people answered.", True),
])
def test_figures_are_compared(before, after, want):
    assert bool(number_changes(before, after)) is want, (numbers(before), numbers(after))


def test_a_comparison_shows_words_and_paragraphs():
    r = compare("One stays.\n\nWe asked 24 nurses here.\n\nGone.", "One stays.\n\nWe asked 26 nurses here.\n\nWholly new words follow now.")
    assert [b["kind"] for b in r["blocks"]] == ["same", "changed", "removed", "added"]
    assert r["numbers"] == {"added": ["26"], "removed": ["24"], "reordered": False}
    assert "".join(p["text"] for p in r["blocks"][1]["parts"] if p["op"] != "removed") == "We asked 26 nurses here."


async def test_ai_cannot_change_a_figure_without_approval(make_client, claude, session):
    c = await make_client()
    _, ch = await written(session, c.user)
    url = f"{V}/chapters/{ch['methodology']}"
    claude.script = [reply(text(METHOD.replace("24", "42")))]
    s = (await c.post(f"{url}/assist", json={"action": "improve", "selection": METHOD})).json()
    assert s["number_check"] == {"added": ["42"], "removed": ["24"], "reordered": False}
    r = await c.post(f"{url}/suggestions/{s['id']}/accept", json={})
    assert r.status_code == 409 and r.json()["error"]["code"] == "numbers_changed" and r.json()["error"]["details"]["added"] == ["42"]
    assert "24 nurses" in (await c.get(url)).json()["content"]
    r = await c.post(f"{url}/suggestions/{s['id']}/accept", json={"confirm_numbers": True})
    assert r.status_code == 200 and "42 nurses" in r.json()["chapter"]["content"]
    d = (await c.get(f"{url}/compare", params={"before": 1})).json()
    assert d["blocks"] and d["numbers"] is None  # version 1 is what was accepted


async def test_answering_comments(make_client, claude, session):
    c = await make_client()
    _, ch = await written(session, c.user)
    url = f"{V}/chapters/{ch['results']}/assist"
    assert (await c.post(url, json={"action": "respond"})).json()["error"]["code"] == "no_comments"
    session.add(ChapterComment(chapter_id=ch["results"], author_name="Dr Lee", body="Name the three kinds."))
    await session.commit()
    claude.script = [reply(text(f"{RESULT} [researcher to add: the three kinds]"))]
    r = await c.post(url, json={"action": "respond", "selection": RESULT})
    assert r.status_code == 201 and r.json()["number_check"] is None
    assert "Name the three kinds." in json.dumps(claude.requests[0]["messages"])


async def test_review_confirms_quotes_and_keeps_decisions(make_client, claude, session):
    c = await make_client()
    pid, ch = await written(session, c.user)
    url = f"{V}/projects/{pid}/thesis"
    assert (await c.post(f"{url}/review", json={"checks": ["argument"]})).json()["error"]["code"] == "consent_required"
    good = finding([("Methodology", METHOD), ("Methodology", RESULT)])
    claude.script = [
        j({"findings": [good, finding([("Methodology", METHOD)]), finding([("Results", "These words are nowhere.")])]}),
        j({"findings": [finding([], absence=True, statement="No limits are named.")], "alignment": [
            {"number": 1, "method": {"chapter": "Methodology", "quote": METHOD}, "result": {"chapter": "Results", "quote": "Made up entirely here."},
             "conclusion": None, "comment": "Described."}]})]
    r = await c.post(f"{url}/review", json={"checks": ["consistency", "alignment"], "ai_consent": True})
    assert r.status_code == 202, r.text
    state = (await c.get(f"{url}/review")).json()
    assert state["job"]["status"] == "done" and state["job"]["result"]["thrown_away"] == 2, state["job"]
    assert [a["kind"] for a in state["alignment"]] == ["objective", "question"]
    first = state["alignment"][0]["places"]
    assert first["method"]["chapter_id"] == ch["methodology"] and first["result"] is None and state["alignment"][1]["places"]["method"] is None
    f = (await c.get(f"{url}/findings", params={"check": "consistency"})).json()["items"]
    assert [q["chapter"] for q in f[0]["quotes"]] == ["Methodology", "Results"] and len(f) == 1
    assert (await c.patch(f"{url}/findings/{f[0]['id']}", json={"status": "dismissed", "note": "Two joined later."})).status_code == 200
    claude.script = [j({"findings": [good]})]
    await c.post(f"{url}/review", json={"checks": ["consistency"], "ai_consent": True})
    assert (await c.get(f"{url}/findings", params={"check": "consistency"})).json()["total"] == 0
    assert (await c.get(f"{url}/findings", params={"check": "alignment"})).json()["items"][0]["absence"] is True
    content = (await c.get(f"{V}/chapters/{ch['results']}")).json()
    assert content["revision"] == 1, "checks never touch the thesis"
    other = await make_client()
    for path in ("review", "findings"):
        assert (await other.get(f"{url}/{path}")).status_code == 404
    assert (await other.post(f"{url}/review", json={"checks": ["argument"], "ai_consent": True})).status_code == 404
