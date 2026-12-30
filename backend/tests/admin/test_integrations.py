import json
import logging

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import select, text

from app.config import settings
from app.models import AuditLog
from app.modules.admin import integrations
from app.modules.admin.service import get_provider_secret

U = "/api/v1/admin/integrations"
KEY = "sk-ant-api03-" + "a" * 40 + "WXYZ"  # invented


def code(response):
    return response.json()["error"]["code"]


@pytest_asyncio.fixture
async def boss(make_client, monkeypatch):
    monkeypatch.setattr(settings, "master_key", "a-test-secret-that-is-long-enough-000")
    monkeypatch.setattr(settings, "anthropic_api_key", "")
    return await make_client(role="admin", is_super_admin=True)


async def test_key_goes_in_and_never_comes_out(boss, session, caplog):
    caplog.set_level(logging.DEBUG)
    empty = (await boss.get(f"{U}/anthropic")).json()
    assert (empty["configured"], empty["source"], empty["last4"]) == (False, None, None)
    r = await boss.put(f"{U}/anthropic", json={"secret": f"  {KEY}\n"})
    assert r.status_code == 200, r.text
    assert (r.json()["source"], r.json()["last4"], r.json()["configured"]) == ("saved", "WXYZ", True)
    assert r.json()["updated_by_email"] == boss.user.email
    assert await get_provider_secret(session, "anthropic") == KEY

    seen = [r.text, (await boss.get(U)).text, (await boss.get("/api/v1/admin/audit")).text, caplog.text]
    seen.append(str((await session.execute(text("select * from admin_provider_secrets"))).all()))
    assert all(KEY not in s and "a" * 40 not in s for s in seen)
    entry = await session.scalar(select(AuditLog).where(AuditLog.action == "admin.integration_saved"))
    assert entry.actor_id == boss.user.id and entry.meta == {"last4": "WXYZ"}


async def test_saved_key_wins_and_removal_falls_back(boss, session, monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", "sk-ant-from-environment-ENV1")
    assert (await boss.get(f"{U}/anthropic")).json()["source"] == "environment"
    await boss.put(f"{U}/anthropic", json={"secret": KEY})
    assert await get_provider_secret(session, "anthropic") == KEY
    await boss.put(f"{U}/anthropic", json={"secret": KEY[:-4] + "NEW2"})
    assert (await get_provider_secret(session, "anthropic")).endswith("NEW2")
    r = await boss.delete(f"{U}/anthropic")
    assert (r.json()["source"], r.json()["last4"]) == ("environment", "ENV1")
    assert (await get_provider_secret(session, "anthropic")).endswith("ENV1")
    assert (await boss.delete(f"{U}/anthropic")).status_code == 404


async def test_ordinary_admins_and_weak_sessions_are_refused(admin, make_client, client):
    no_mfa = await make_client(role="admin", mfa=False, is_super_admin=True)
    not_admin = await make_client()
    for method, path in [
        ("GET", ""),
        ("GET", "/anthropic"),
        ("PUT", "/anthropic"),
        ("DELETE", "/anthropic"),
        ("POST", "/anthropic/test"),
    ]:
        r = await admin.request(method, U + path, json={"secret": KEY})
        assert (r.status_code, code(r)) == (403, "super_admin_required")
        for who, status in ((no_mfa, 403), (not_admin, 403), (client, 401)):
            assert (await who.request(method, U + path, json={"secret": KEY})).status_code == status


async def test_wrong_keys_are_not_stored_or_echoed(boss):
    for bad in ("hello", "sk-ant-admin01-" + "b" * 40, "sk-proj-" + "c" * 40, KEY + " " + KEY, ""):
        r = await boss.put(f"{U}/anthropic", json={"secret": bad})
        assert r.status_code == 422 and (not bad or bad not in r.text)
    assert (await boss.get(f"{U}/anthropic")).json()["configured"] is False
    assert (await boss.put(f"{U}/other", json={"secret": KEY})).status_code == 404


async def test_saving_needs_a_master_key(make_client, monkeypatch):
    monkeypatch.setattr(settings, "master_key", "")
    boss = await make_client(role="admin", is_super_admin=True)
    assert code(await boss.put(f"{U}/anthropic", json={"secret": KEY})) == "encryption_not_configured"


async def test_changed_master_key_is_reported(boss, make_client, session, monkeypatch):
    await boss.put(f"{U}/anthropic", json={"secret": KEY})
    monkeypatch.setattr(settings, "master_key", "another-secret-that-is-long-enough-11")
    monkeypatch.setattr(settings, "anthropic_api_key", "sk-ant-from-environment-ENV1")
    assert await get_provider_secret(session, "anthropic") is None
    state = await integrations.status(session, "anthropic")
    assert (state["readable"], state["configured"], state["source"]) == (False, False, "saved")


@pytest.mark.parametrize(
    "answer,ok,expected",
    [
        (200, True, "ok"),
        (401, False, "rejected"),
        (403, False, "forbidden"),
        (529, False, "error"),
        (None, False, "unreachable"),
    ],
)
async def test_connection_test(boss, monkeypatch, answer, ok, expected):
    def api(request):
        assert request.headers["x-api-key"] == KEY and request.url.path == "/v1/models"
        if answer is None:
            raise httpx.ConnectError("no route")
        return httpx.Response(answer, json={"data": []})

    monkeypatch.setattr(integrations, "transport", httpx.MockTransport(api))
    assert code(await boss.post(f"{U}/anthropic/test")) == "not_configured"
    await boss.put(f"{U}/anthropic", json={"secret": KEY})
    r = (await boss.post(f"{U}/anthropic/test")).json()
    assert (r["ok"], r["code"]) == (ok, expected) and KEY not in json.dumps(r)
    assert (await boss.get(f"{U}/anthropic")).json()["last_test"]["code"] == expected
    await boss.put(f"{U}/anthropic", json={"secret": KEY})  # a new key has not been tested
    assert (await boss.get(f"{U}/anthropic")).json()["last_test"] is None
