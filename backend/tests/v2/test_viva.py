import json

import pytest

from app.modules.thesis.models import Chapter
from tests.ai.fake_claude import reply, text
from tests.documents.samples import project

from .samples import FIELDS
from .test_supervision import supervise

API = "/api/v1"
METHOD = "We recruited 200 nurses from three hospitals by convenience sampling. The response rate was 41 percent and wards with high turnover did not answer. " * 6


def questions(*quotes):
    return reply(text(json.dumps({"questions": [{"area": "methodology", "question": f"Why this, number {n}?", "quote": q, "listens_for": ["A reason", "An alternative"]} for n, q in enumerate(quotes)]})))


def feedback(level="weak", quote="", follow="Which wards did not answer?", against=""):
    return reply(text(json.dumps({"criteria": [{"criterion": "method", "level": level, "why": "No alternative named"}, {"criterion": "clarity", "level": "clear", "why": "Short"}],
                                  "good": [{"text": "Direct", "quote": quote}], "weak": [{"text": "No reason", "quote": "words nobody said"}], "improve": ["Name the alternative"], "contradicts_thesis": against, "follow_up": follow})))


async def thesis(session, user):
    p = await project(session, user)
    c = Chapter(project_id=p.id, kind="methodology", title="Methodology", position=1, content=METHOD)
    session.add(c)
    await session.commit()
    return p, c


async def begin(c, p, ch, **kw):
    r = await c.post(f"{API}/projects/{p.id}/viva-sessions", json={"discipline": "medical-health", "chapter_ids": [str(ch.id)], "count": 5, "ai_consent": True, **kw})
    assert r.status_code == 202, r.text
    return (await c.get(f"{API}/viva-sessions/{r.json()['id']}")).json()


GOOD = "We recruited 200 nurses from three hospitals by convenience sampling."


async def test_questions_rest_on_the_thesis_and_answers_get_feedback(make_client, session, claude):
    c = await make_client()
    p, ch = await thesis(session, c.user)
    claude.script = [questions(GOOD, "The response rate was 41 percent", "", "", "These words are nowhere in the thesis.")]
    v = await begin(c, p, ch, mode="methodology")
    assert v["status"] == "active", v["job"]
    assert [q["quote"] for q in v["questions"]] == [GOOD, "The response rate was 41 percent", ""]  # one general question in five
    assert v["questions"][0]["place"] == "Methodology" and v["questions"][0]["listens_for"] == [] and "2 questions were left out" in v["notes"][0]
    url = f"{API}/viva-sessions/{v['id']}"
    one = f"{url}/questions/{v['questions'][0]['id']}/answer"
    claude.script = [feedback(quote="It was practical", against="The thesis says 41 percent.")]
    v = (await c.post(one, json={"answer": "It was practical for us.", "spoken": True})).json()
    q, follow = v["questions"][:2]
    assert q["feedback"]["levels"]["method"]["level"] == "weak" and q["spoken"] and q["listens_for"]
    assert q["feedback"]["good"][0]["quote"] == "It was practical" and q["feedback"]["weak"][0]["quote"] == ""  # an invented quotation is removed
    assert follow["follows"] and follow["question"] == "Which wards did not answer?"
    claude.script = [feedback("strong")]
    v = (await c.post(one, json={"answer": "Random sampling was not allowed by the hospitals, so we compared the wards."})).json()
    assert len(v["questions"][0]["attempts"]) == 1 and len([x for x in v["questions"] if x["follows"]]) == 1
    assert v["summary"]["answered"] == 1 and "predict" in v["note"]
    v = (await c.patch(url, json={"status": "finished"})).json()
    assert v["questions"][2]["listens_for"] and (await c.post(one, json={"answer": "More"})).status_code == 409
    md = (await c.get(f"{url}/report", params={"format": "md"})).text
    assert "Methodological knowledge | 0 | 0 | 0 | 1" in md and "not an examination" in md and "What to practise" in md
    assert (await c.get(f"{url}/report", params={"format": "pdf"})).content.startswith(b"%PDF")


@pytest.mark.parametrize("field", FIELDS)
async def test_every_field_brings_its_own_criteria(make_client, session, claude, field):
    c = await make_client()
    p, ch = await thesis(session, c.user)
    claude.script = [questions(GOOD)]
    v = await begin(c, p, ch, discipline=field, mode="external")
    assert v["status"] == "active" and f"Pack ({field})" in json.dumps(claude.requests[-1])


async def test_refusals(make_client, session, claude):
    c, other = await make_client(), await make_client()
    p, ch = await thesis(session, c.user)
    url, body = f"{API}/projects/{p.id}/viva-sessions", {"discipline": "medical-health", "chapter_ids": [str(ch.id)]}
    assert (await c.post(url, json=body)).json()["error"]["code"] == "consent_required"
    assert (await c.post(url, json={**body, "chapter_ids": []})).json()["error"]["code"] == "too_little_text"
    assert (await other.post(url, json=body)).status_code == 404
    p2, ch2 = await thesis(session, other.user)
    assert (await c.post(url, json={**body, "chapter_ids": [str(ch2.id)]})).status_code == 404  # another person's chapter
    claude.script = [questions("Nothing of this is there at all.")]
    v = await begin(c, p, ch)
    assert v["job"]["status"] == "failed" and v["status"] == "preparing"
    assert (await c.patch(f"{API}/viva-sessions/{v['id']}", json={"status": "finished"})).status_code == 409


async def test_practice_is_private_even_from_the_supervisor(make_client, session, claude):
    c, boss = await make_client(), await make_client("supervisor")
    p, ch = await thesis(session, c.user)
    await supervise(c, p.id, boss)
    claude.script = [questions(GOOD)]
    v = await begin(c, p, ch)
    url = f"{API}/viva-sessions/{v['id']}"
    assert (await boss.get(url)).status_code == 404 and (await boss.get(f"{API}/viva-sessions")).json()["total"] == 0
    assert (await boss.delete(url)).status_code == 404 and (await c.delete(url)).status_code == 204
