# ruff: noqa: E501
import logging

import anthropic
import httpx2
import pytest

from app.config import settings
from app.modules.ai import gateway
from app.modules.ai.config import ai_settings
from app.modules.ai.errors import NotConfigured
from app.modules.registry import load

KEY = "sk-ant-very-secret-key"


@pytest.fixture
def vault(monkeypatch):
    """Stands for the administrator's encrypted store."""
    store = {"anthropic": None}

    class Admin:
        @staticmethod
        async def get_provider_secret(session, provider):
            if isinstance(store[provider], Exception):
                raise store[provider]
            return store[provider] or settings.anthropic_api_key or None

        @staticmethod
        async def model_config(session):
            return {}

    monkeypatch.setattr(gateway, "load", lambda m, part: Admin if m == "admin" else load(m, part))
    return store


async def test_entered_key_wins_and_changes_at_once(vault, session, monkeypatch, make_client):
    with pytest.raises(NotConfigured):
        await gateway.get_client(session)
    monkeypatch.setattr(settings, "anthropic_api_key", "from-environment")
    first = await gateway.get_client(session)
    assert first.api_key == "from-environment"
    vault["anthropic"] = KEY
    second = await gateway.get_client(session)
    assert second.api_key == KEY and await gateway.get_client() is second
    r = await (await make_client()).get("/api/v1/ai/status")
    assert r.json()["configured"] is True and KEY not in r.text
    vault["anthropic"] = None
    assert (await gateway.get_client(session)).api_key == "from-environment"


async def test_unreadable_key_is_not_replaced_quietly(vault, session, monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", "from-environment")
    vault["anthropic"] = ValueError(KEY)
    with pytest.raises(NotConfigured) as e:
        await gateway.get_client(session)
    assert KEY not in str(e.value)
    assert (await gateway.check_key())["code"] == "unreadable"


@pytest.mark.parametrize(
    "status,code",
    [
        (200, "ok"),
        (401, "rejected"),
        (403, "no_permission"),
        (404, "models_missing"),
        (429, "rate_limited"),
        (500, "provider_error"),
        (None, "unreachable"),
    ],
)
async def test_check_costs_nothing_and_says_what_is_wrong(vault, monkeypatch, caplog, status, code):
    seen = []

    def handle(request):
        seen.append((request.method, request.url.path, request.headers["authorization"]))
        if status is None:
            raise httpx2.ConnectError("no route")
        if status == 200:
            return httpx2.Response(
                200, json={"id": "m", "type": "model", "display_name": "M", "created_at": "2026-01-01T00:00:00Z"}
            )
        return httpx2.Response(status, json={"type": "error", "error": {"type": "x", "message": f"bad {KEY}"}})

    monkeypatch.setattr(
        gateway, "_check_transport", lambda: anthropic.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(handle))
    )
    with caplog.at_level(logging.DEBUG):
        r = await gateway.check_key(f" {KEY}\n")
    assert (r["ok"], r["code"]) == (code == "ok", code) and KEY not in str(r) and KEY not in caplog.text
    assert all(m == "GET" and p.startswith("/v1/models/") and k == f"Bearer {KEY}" for m, p, k in seen)


async def test_check_with_nothing_entered_or_an_impossible_key(vault):
    assert (await gateway.check_key())["code"] == "not_configured"
    assert (await gateway.check_key("sk-ключ"))["ok"] is False


async def test_key_saved_in_the_admin_area(make_client, session, monkeypatch):
    if load("admin", "integrations") is None:
        pytest.skip("no key store")
    monkeypatch.setattr(settings, "master_key", "a-test-secret-that-is-long-enough-000")
    monkeypatch.setattr(settings, "anthropic_api_key", "")
    monkeypatch.setattr(ai_settings(), "ai_demo_mode", True)
    assert await gateway.demo_mode(session)
    boss = await make_client(role="admin", is_super_admin=True)
    key = "sk-ant-api03-" + "b" * 40  # invented
    r = await boss.put("/api/v1/admin/integrations/anthropic", json={"secret": key})
    assert r.status_code == 200, r.text
    assert (await gateway.get_client(session)).api_key == key and not await gateway.demo_mode(session)
    # Unreadable after the master key changed: neither the environment's key nor a demo steps in quietly.
    monkeypatch.setattr(settings, "master_key", "another-secret-that-is-long-enough-000")
    monkeypatch.setattr(settings, "anthropic_api_key", "from-environment")
    with pytest.raises(NotConfigured):
        await gateway.get_client(session)
    assert not await gateway.demo_mode(session)
