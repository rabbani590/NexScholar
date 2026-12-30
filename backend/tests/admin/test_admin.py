import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.main import app
from app.modules.admin import service, usage_source
from app.modules.billing import service as billing

A = "/api/v1/admin"
ZERO = uuid.UUID(int=0)


def code(response):
    return response.json()["error"]["code"]


async def test_every_admin_route_refuses_everyone_else(make_client, client):
    researcher = await make_client()
    university = await make_client(role="institution_admin")
    no_mfa = await make_client(role="admin", mfa=False)
    routes = [
        (m.upper(), p.replace("{", "").replace("}", ""))
        for p, ops in app.openapi()["paths"].items()
        if p.startswith(A)
        for m in ops
    ]
    assert len(routes) > 25
    for method, path in routes:
        path = "/".join(str(ZERO) if part.endswith("_id") else part for part in path.split("/"))
        assert (await client.request(method, path, json={})).status_code == 401, (method, path)
        for who in (researcher, university, no_mfa):
            assert (await who.request(method, path, json={})).status_code == 403, (method, path)


async def test_metrics_count_money_correctly(admin, make_client):
    now = datetime.now(UTC)
    empty = (await admin.get(f"{A}/metrics")).json()
    assert empty["mrr"] == [] and empty["subscriptions"]["active"] == 0
    uid = (
        await admin.post(
            f"{A}/institutions",
            json={"name": "Uni", "billing_email": "p@example.org", "admin_email": "h@example.org"},
        )
    ).json()["id"]
    contract = (
        await admin.post(
            f"{A}/institutions/{uid}/contracts",
            json={
                "seats": 10,
                "amount_minor": 1200000,
                "starts_at": now.isoformat(),
                "reference": "R1",
                "ends_at": (now + timedelta(days=365)).isoformat(),
            },
        )
    ).json()
    r = await admin.post(
        f"{A}/institutions/{uid}/contracts/{contract['id']}/payments",
        json={"amount_minor": 1200000, "reference": "BANK-1", "paid_at": now.isoformat()},
    )
    assert r.status_code == 201, r.text
    person = await make_client()
    await admin.post(
        f"{A}/subscriptions/grant",
        json={
            "user_id": str(person.user.id),
            "reason": "pilot user",
            "ends_at": (now + timedelta(days=30)).isoformat(),
        },
    )
    data = (await admin.get(f"{A}/metrics")).json()
    assert data["subscriptions"]["active"] == 2
    assert data["mrr"][0]["currency"] == "USD" and abs(data["mrr"][0]["amount_minor"] - 100000) < 100
    assert data["payments"]["received_this_month"] == [{"currency": "USD", "amount_minor": 1200000}]
    assert data["institutions"] == {"total": 1, "active": 1, "seats": 10}
    assert data["users"]["total"] == 2


async def test_mrr_uses_the_price_agreed_and_drops_cancellations(admin, make_client, fake, published):
    from tests.billing.test_billing import subscribe

    first, second = await make_client(), await make_client()
    await subscribe(first, fake)
    await subscribe(second, fake)
    r = await admin.patch(f"{A}/plans/{published['id']}", json={"amount_minor": 20000})
    assert r.json()["provider_refs"] == {}  # the old provider price can no longer be sold
    assert (await admin.get(f"{A}/metrics")).json()["mrr"] == [{"currency": "USD", "amount_minor": 30000}]
    await second.post("/api/v1/billing/cancel")
    data = (await admin.get(f"{A}/metrics")).json()
    assert data["mrr"][0]["amount_minor"] == 15000
    assert data["subscriptions"]["ending_at_period_end"] == 1 and data["subscriptions"]["active"] == 2


async def test_metrics_say_unavailable_instead_of_zero(admin, monkeypatch):
    monkeypatch.setattr(usage_source, "load", lambda *_: None)
    monkeypatch.setattr(service, "load", lambda *_: None)
    data = (await admin.get(f"{A}/metrics")).json()
    assert data["ai"] == {"available": False} and data["storage"] == {"available": False}


async def test_ai_costs_and_alerts(admin, make_client, monkeypatch):
    heavy, light = await make_client(), await make_client()

    class Usage:
        @staticmethod
        async def aggregate(session, since, until, group_by=None, user_ids=None):
            row = dict(requests=2, failed=1, input_tokens=5, output_tokens=5, cached_tokens=0)
            if group_by == "user_id":
                return [
                    {"key": light.user.id, "cost_usd": Decimal("1"), **row},
                    {"key": heavy.user.id, "cost_usd": Decimal("27"), **row},
                ]
            return [{"key": None if group_by is None else "x", "cost_usd": Decimal("28"), **row}]

    monkeypatch.setattr(usage_source, "load", lambda *_: Usage)
    ai = (await admin.get(f"{A}/metrics")).json()["ai"]
    assert ai["cost_usd"] == 28 and ai["cost_per_user_usd"] == 14 and ai["failed"] == 1
    assert [a["email"] for a in ai["cost_alerts"]] == [heavy.user.email]
    await admin.put(f"{A}/limits/users/{light.user.id}", json={"ai_budget_usd": "1.00", "reason": "small trial"})
    ai = (await admin.get(f"{A}/metrics")).json()["ai"]
    assert {a["email"] for a in ai["cost_alerts"]} == {heavy.user.email, light.user.email}


async def test_user_management(admin, make_client):
    person = await make_client(name="Ada 100%")
    found = (await admin.get(f"{A}/users", params={"q": "100%"})).json()
    assert found["total"] == 1 and "password_hash" not in found["items"][0]
    detail = (await admin.get(f"{A}/users/{person.user.id}")).json()
    assert detail["premium"] is False and detail["subscriptions"] == []
    r = await admin.patch(f"{A}/users/{person.user.id}", json={"is_active": False})
    assert r.json()["is_active"] is False
    assert (await person.get("/api/v1/billing/subscription")).status_code == 401
    assert code(await admin.patch(f"{A}/users/{admin.user.id}", json={"role": "researcher"})) == "own_account"
    log = (await admin.get(f"{A}/audit", params={"action": "admin.user"})).json()
    assert log["total"] == 1 and log["items"][0]["actor_email"] == admin.user.email


async def test_two_super_admins_cannot_remove_each_other(make_client):
    one, two = [await make_client(role="admin", is_super_admin=True) for _ in range(2)]
    results = await asyncio.gather(
        one.patch(f"{A}/users/{two.user.id}", json={"role": "researcher"}),
        two.patch(f"{A}/users/{one.user.id}", json={"role": "researcher"}),
    )
    assert sum(r.status_code == 200 for r in results) == 1


async def test_only_super_admins_manage_administrators(admin, make_client):
    boss, person = await make_client(role="admin", is_super_admin=True), await make_client()
    url = f"{A}/users/{person.user.id}"
    for target, body in [
        (url, {"role": "admin"}),
        (f"{A}/users/{boss.user.id}", {"is_active": False}),
        (f"{A}/users/{boss.user.id}", {"role": "researcher"}),
    ]:
        r = await admin.patch(target, json=body)
        assert (r.status_code, code(r)) == (403, "super_admin_required")
    assert code(await boss.patch(url, json={"is_super_admin": True})) == "admin_role_required"
    r = await boss.patch(url, json={"role": "admin", "is_super_admin": True})
    assert r.json()["role"] == "admin" and r.json()["is_super_admin"] is True
    r = await boss.patch(url, json={"role": "researcher"})
    assert r.json()["is_super_admin"] is False


async def test_budget_order(admin, make_client, session):
    person = await make_client()
    uid = person.user.id
    assert await billing.budget_for(session, uid) == 30
    await admin.patch(f"{A}/limits", json={"default_budget_usd": "12.50"})
    assert await billing.budget_for(session, uid) == Decimal("12.50")
    plan = next(p for p in (await admin.get(f"{A}/plans")).json()["items"] if p["code"] == "premium_researcher")
    await admin.patch(f"{A}/plans/{plan['id']}", json={"ai_budget_usd": "25"})
    await admin.post(
        f"{A}/subscriptions/grant",
        json={
            "user_id": str(uid),
            "reason": "pilot user",
            "ends_at": (datetime.now(UTC) + timedelta(days=9)).isoformat(),
        },
    )
    session.expire_all()
    assert await billing.budget_for(session, uid) == 25
    r = await admin.put(f"{A}/limits/users/{uid}", json={"ai_budget_usd": "40", "reason": "large review"})
    assert r.json()["overrides"][0]["ai_budget_usd"] == 40
    assert await billing.budget_for(session, uid) == 40
    assert (await admin.delete(f"{A}/limits/users/{uid}")).status_code == 204
    session.expire_all()
    assert await billing.budget_for(session, uid) == 25


async def test_grant_ends_and_does_not_block_buying(admin, make_client, fake, published, session):
    from app.modules.billing.models import Subscription

    person = await make_client()
    row = (
        await admin.post(
            f"{A}/subscriptions/grant",
            json={
                "user_id": str(person.user.id),
                "reason": "pilot user",
                "ends_at": (datetime.now(UTC) + timedelta(days=9)).isoformat(),
            },
        )
    ).json()
    assert await billing.has_premium(session, person.user.id)
    assert code(await person.post("/api/v1/billing/checkout", json={})) == "already_subscribed"
    sub = await session.get(Subscription, uuid.UUID(row["id"]))
    sub.current_period_end = datetime.now(UTC) - timedelta(minutes=1)
    await session.commit()
    assert not await billing.has_premium(session, person.user.id)
    assert (await person.post("/api/v1/billing/checkout", json={})).status_code == 201


async def test_models_and_skills(admin, session, monkeypatch):
    config = {
        "default": "claude-a",
        "allowed": ["claude-a", "claude-b"],
        "by_skill": {"01-topic-discovery": "claude-b"},
    }
    assert (await admin.put(f"{A}/models", json=config)).status_code == 200
    assert await service.model_config(session) == config
    assert (await admin.put(f"{A}/models", json={**config, "default": "claude-c"})).status_code == 422
    assert (await admin.put(f"{A}/models", json={"default": "gpt-x"})).status_code == 422

    found = [
        SimpleNamespace(id="01-topic-discovery", name="Topic"),
        SimpleNamespace(id="02-literature-review", name="Review"),
    ]
    from app.modules.admin import router

    monkeypatch.setattr(router, "load", lambda *_: SimpleNamespace(skills=lambda: found))
    assert (await admin.get(f"{A}/skills")).json()["total"] == 2
    r = await admin.patch(f"{A}/skills/01-topic-discovery", json={"enabled": False})
    assert r.json() == {"id": "01-topic-discovery", "name": "Topic", "enabled": False}
    assert not await service.is_skill_enabled(session, "01-topic-discovery")
    assert await service.is_skill_enabled(session, "02-literature-review")
    assert (await admin.patch(f"{A}/skills/99-none", json={"enabled": False})).status_code == 404
    await admin.patch(f"{A}/skills/01-topic-discovery", json={"enabled": True})
    assert await service.disabled_skills(session) == set()


async def test_plan_rules(admin, client, fake):
    items = (await admin.get(f"{A}/plans")).json()["items"]
    contract = next(p for p in items if p["amount_minor"] is None)
    assert code(await admin.post(f"{A}/plans/{contract['id']}/publish", json={"provider": "stripe"})) == "no_price"
    premium = next(p for p in items if p["amount_minor"])
    url = f"{A}/plans/{premium['id']}/publish"
    assert (await admin.post(url, json={"provider": "razorpay"})).status_code == 200
    assert code(await admin.post(url, json={"provider": "razorpay"})) == "already_published"
    assert "provider_refs" not in (await client.get("/api/v1/billing/plans")).json()["items"][0]
    await admin.patch(f"{A}/plans/{premium['id']}", json={"active": False})
    assert all(p["id"] != premium["id"] for p in (await client.get("/api/v1/billing/plans")).json()["items"])


async def test_subscription_admin(admin, make_client, fake, published):
    from tests.billing.test_billing import subscribe

    person = await make_client()
    ours, sid, _ = await subscribe(person, fake)
    listed = (await admin.get(f"{A}/subscriptions", params={"q": person.user.email})).json()
    assert listed["total"] == 1 and listed["items"][0]["plan_code"] == "premium_researcher"
    assert (await admin.get(f"{A}/subscriptions", params={"status": "past_due"})).json()["total"] == 0
    fake.subs[sid]["status"] = "pending"
    assert (await admin.post(f"{A}/subscriptions/{ours}/sync")).json()["status"] == "past_due"
    r = await admin.post(f"{A}/subscriptions/{ours}/cancel", json={"at_period_end": False})
    assert r.json()["status"] == "cancelled"
    assert (await person.get("/api/v1/billing/subscription")).json()["premium"] is False


@pytest.mark.parametrize("path", ["users", "subscriptions", "payments", "refunds", "audit", "institutions"])
async def test_lists_share_one_shape(admin, path):
    data = (await admin.get(f"{A}/{path}", params={"limit": 1})).json()
    assert set(data) == {"items", "total"}
    assert (await admin.get(f"{A}/{path}", params={"limit": 1000})).status_code == 422
