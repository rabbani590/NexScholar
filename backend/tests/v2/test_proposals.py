import pytest

from app.modules.corpus.models import PaperCollection
from app.modules.gaps.models import GapAnalysis, ResearchGap
from app.modules.projects.models import Reference
from tests.ai.fake_claude import reply, text
from tests.documents.samples import project

from .samples import FIELDS
from .test_supervision import join

API = "/api/v1"


async def start(c, session, **kw):
    p = await project(session, c.user)
    p.objectives, p.questions, p.hypotheses, p.methodology = ["Measure strain", "Explain it"], ["What reduces strain?"], ["H1 Remote rounds reduce strain"], "A survey of 200 nurses."
    session.add(Reference(project_id=p.id, title="Burnout", authors=[{"family": "Aiken", "given": "L"}], year=2020, venue="Care"))
    await session.commit()
    r = await c.post(f"{API}/projects/{p.id}/proposals", json={"title": "Strain of nurses", "discipline": "medical-health", **kw})
    assert r.status_code == 201, r.text
    return p, r.json(), f"{API}/proposals/{r.json()['id']}"


def part(x, key):
    return next(s for s in x["sections"] if s["key"] == key)


@pytest.mark.parametrize("field", FIELDS)
async def test_every_field_has_its_own_template(make_client, session, field):
    c = await make_client()
    _, x, url = await start(c, session, discipline=field, approach="qualitative")
    assert len(x["sections"]) == 19 and all(s["guidance"] and s["title"] for s in x["sections"])
    assert part(x, "hypotheses")["included"] is False and "field and approach" in part(x, "hypotheses")["guidance"]
    assert part(x, "ethics")["guidance"].count("\n- ") >= 4  # from the discipline pack
    assert part(x, "objectives")["content"] == "1. Measure strain\n2. Explain it"
    r = await c.patch(f"{url}/sections/hypotheses", json={"included": True})  # the researcher has the last word
    assert r.json()["included"] is True
    assert (await c.get(f"{url}/export", params={"format": "md"})).status_code == 200


async def test_the_gap_comes_from_verified_gaps_only(make_client, session):
    c = await make_client()
    p, x, url = await start(c, session)
    assert (await c.post(f"{url}/sections/gap/fill")).json()["error"]["code"] == "nothing_to_use"
    col = PaperCollection(owner_id=c.user.id, project_id=p.id, name="C")
    session.add(col)
    await session.flush()
    a = GapAnalysis(owner_id=c.user.id, project_id=p.id, collection_id=col.id, question="Q?", expected={})
    session.add(a)
    await session.flush()
    quote = {"title": "Burnout", "year": 2020, "quote": "Only one hospital was studied.", "page": 4}
    for n, state in enumerate(("verified", "unverified")):
        session.add(ResearchGap(analysis_id=a.id, key=str(n), kind="population", standing="observation", statement=f"Gap {state}", confidence="weak", verification=state, supporting=[quote]))
    await session.commit()
    s = (await c.post(f"{url}/sections/gap/fill")).json()
    assert "Gap verified This rests on: Burnout, 2020." in s["content"] and "Gap unverified" not in s["content"]
    assert s["evidence"][0]["passages"][0]["page"] == 4


async def test_budget_and_checks(make_client, session):
    c = await make_client()
    _, x, url = await start(c, session)
    assert (await c.patch(url, json={"budget": [{"item": "x", "unit_cost": "many"}]})).status_code == 422
    r = await c.patch(url, json={"currency": "INR", "budget": [{"item": "Travel", "quantity": "3", "unit_cost": "0.10", "reason": "Two | sites"}, {"item": "Software", "quantity": "1", "unit_cost": "0.20"}]})
    assert r.status_code == 200, r.text
    await c.patch(f"{url}/sections/problem", json={"content": "Strain is common (Aiken, 2020) and costly (Smith, 2019). [citation needed]"})
    x = (await c.get(url)).json()
    assert x["budget_total"] == "0.50"
    said = {(p["section"], p["level"]) for p in x["check"]["problems"]}
    assert ("problem", "high") in said and ("references", "high") in said and x["check"]["ready"] is False
    assert "Aiken" in x["references"] and "Smith" not in x["references"]
    md = (await c.get(f"{url}/export", params={"format": "md"})).text
    assert "| Travel |  | 3 | 0.10 | 0.30 | Two \\| sites |" in md and "**0.50**" in md
    for f, head in (("docx", b"PK"), ("pdf", b"%PDF")):
        assert (await c.get(f"{url}/export", params={"format": f})).content.startswith(head)


async def test_ai_text_waits_and_figures_need_approval(make_client, session, claude):
    c = await make_client()
    _, x, url = await start(c, session)
    s = f"{url}/sections/methodology"
    assert (await c.post(f"{s}/draft", json={})).json()["error"]["code"] == "consent_required"
    assert (await c.post(f"{url}/sections/budget/draft", json={"ai_consent": True})).status_code == 422
    claude.script = [reply(text("A survey of 350 nurses (Aiken, 2020; Ghost, 1999)."))]
    d = (await c.post(f"{s}/draft", json={"ai_consent": True})).json()
    assert d["content"] == "A survey of 200 nurses." and d["suggestion"]["number_check"]["added"] == ["350"]
    assert "Ghost" in str(d["suggestion"]["citation_check"]["missing_from_list"])
    assert (await c.post(f"{s}/accept", json={})).json()["error"]["code"] == "numbers_changed"
    done = (await c.post(f"{s}/accept", json={"confirm_numbers": True})).json()
    assert "350" in done["content"] and done["ai_assisted"] and done["suggestion"] is None
    assert "Use of AI assistance" in (await c.get(f"{url}/export", params={"format": "md"})).text
    v = (await c.get(f"{url}/versions")).json()["items"][0]
    back = (await c.post(f"{url}/versions/{v['number']}/restore")).json()
    assert part(back, "methodology")["content"] == "A survey of 200 nurses." and (await c.get(f"{url}/versions")).json()["total"] == 2


async def test_access(make_client, session):
    c, mate, reader, stranger = [await make_client() for _ in range(4)]
    p, _, url = await start(c, session)
    await join(c, p.id, mate)
    await join(c, p.id, reader, "viewer")
    s = f"{url}/sections/background"
    r = await mate.patch(s, json={"content": "By the editor", "base_revision": 1})
    assert r.status_code == 200 and r.json()["revision"] == 2
    assert (await c.patch(s, json={"content": "Older", "base_revision": 1})).json()["error"]["code"] == "stale_revision"
    assert (await reader.get(url)).status_code == 200 and (await reader.patch(s, json={"content": "x"})).status_code == 404
    assert (await mate.post(f"{s}/draft", json={"ai_consent": True})).status_code == 404  # AI spends the owner's allowance
    assert (await mate.delete(url)).status_code == 404 and (await stranger.get(url)).status_code == 404
