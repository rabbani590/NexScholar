"""The administrator's settings really reach the assistant. Needs the billing and admin modules."""

import pytest

from app.modules.ai import gateway
from app.modules.registry import load
from app.modules.usage import service as usage

from .fake_claude import reply, text
from .fixtures import _giving

pytestmark = pytest.mark.skipif(load("admin", "router") is None, reason="the admin module is not present")


async def test_skill_model_and_budget_settings(make_client):
    admin, c = await make_client(role="admin"), await make_client()
    sid = "05-statistical-analysis"
    assert (await admin.patch(f"/api/v1/admin/skills/{sid}", json={"enabled": False})).status_code == 200
    assert (await c.get(f"/api/v1/skills/{sid}")).json()["available"] is False
    r = await c.post("/api/v1/conversations", json={"skill_ids": [sid]})
    assert r.json()["error"]["code"] == "skill_unavailable"
    r = await admin.put(
        "/api/v1/admin/models",
        json={"default": "claude-opus-5-5", "allowed": ["claude-opus-5-5", "claude-sonnet-5-6"], "by_skill": {}},
    )
    assert r.status_code == 200, r.text
    assert (await c.get("/api/v1/ai/status")).json()["research_model"]["id"] == "claude-opus-5-5"


async def test_budget_and_dashboard(make_client, session, monkeypatch, claude):
    admin, c = await make_client(role="admin"), await make_client()
    monkeypatch.undo()  # the real budget from billing
    monkeypatch.setattr(gateway, "get_client", _giving(claude))
    r = await admin.put(f"/api/v1/admin/limits/users/{c.user.id}", json={"ai_budget_usd": 2, "reason": "test"})
    assert r.status_code == 200, r.text
    claude.script = [reply(text("ok"))]
    await gateway.complete(user_id=c.user.id, messages=[{"role": "user", "content": "x"}])
    assert (await usage.month_summary(session, c.user.id))["budget_usd"] == 2
    m = (await admin.get("/api/v1/admin/metrics")).json()["ai"]
    assert m["available"] is True
