import json

import pytest
from sqlalchemy import func, select

from app.config import settings
from app.modules.ai import demo, gateway
from app.modules.ai.config import AISettings, ai_settings
from app.modules.projects.models import Finding
from app.modules.usage.models import UsageRecord
from tests.ai.fake_claude import reply, routed, text

from .test_chat import API, ask, new, project


@pytest.fixture
def demo_on(monkeypatch):
    monkeypatch.setattr(ai_settings(), "ai_demo_mode", True)
    monkeypatch.setattr(demo, "PAUSE", 0)
    monkeypatch.setattr(settings, "anthropic_api_key", "")


async def test_demo_reply_is_labelled_free_and_never_saved(demo_on, make_client, session):
    c = await make_client()
    p = await project(session, c.user)
    status = (await c.get("/api/v1/ai/status")).json()
    assert (status["configured"], status["demo"]) == (False, True) and "not AI output" in status["message"]
    cid = await new(c, project_id=str(p.id), skill_ids=["05-statistical-analysis", "15-meta-analysis"])
    ev, done = await ask(c, cid, "Compare the groups in my data")
    assert [k for k, _ in ev[:2]] == ["start", "route"] and ev[-1][0] == "done"
    assert "".join(d["text"] for k, d in ev if k == "delta") == done["content"]
    assert done["demo"] is True and done["content"].startswith(f"**{demo.NOTICE}**") and demo.NOTICE in done["warnings"]
    assert not any((done["tools"], done["citations"], done["usage"], done["files"], done["finding_id"]))
    assert "doi" not in done["content"].lower()
    stored = (await c.get(f"{API}/{cid}/messages")).json()["items"]
    assert [m["demo"] for m in stored] == [False, True]
    r = await c.post(f"{API}/{cid}/messages/{done['id']}/save")
    assert r.status_code == 409 and r.json()["error"]["code"] == "demo_reply"
    assert "demo reply (not AI output)" in (await c.get(f"{API}/{cid}/export")).text
    assert (
        await session.scalar(select(func.count()).select_from(UsageRecord).where(UsageRecord.user_id == c.user.id)) == 0
    )
    assert await session.scalar(select(func.count()).select_from(Finding).where(Finding.project_id == p.id)) == 0


async def test_real_key_ends_the_demo_and_claude_never_sees_it(demo_on, claude, make_client, monkeypatch):
    c = await make_client()
    cid = await new(c)
    assert (await ask(c, cid, "first question"))[1]["demo"] is True and claude.requests == []
    monkeypatch.setattr(settings, "anthropic_api_key", "a-key")
    status = (await c.get("/api/v1/ai/status")).json()
    assert (status["configured"], status["demo"]) == (True, False)
    claude.script = [routed(), reply(text("A real answer"))]
    done = (await ask(c, cid, "second question"))[1]
    assert done["demo"] is False and done["content"] == "A real answer"
    sent = json.dumps(claude.requests, default=str)
    assert "second question" in sent and "demo reply" not in sent and "first question" not in sent


async def test_demo_is_refused_in_production(demo_on, session, monkeypatch):
    assert await gateway.demo_mode(session)
    for env in ("production", "staging"):
        monkeypatch.setattr(settings, "environment", env)
        assert not await gateway.demo_mode(session)
        with pytest.raises(ValueError, match="AI_DEMO_MODE"):
            AISettings(ai_demo_mode=True)
    assert AISettings(_env_file=None).ai_demo_mode is False
