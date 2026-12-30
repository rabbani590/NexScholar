"""Seams with the usage and skills modules, against their real code."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

A = "/api/v1/admin"


async def test_metrics_read_real_usage_records(admin, make_client, session):
    usage = pytest.importorskip("app.modules.usage.models")
    person = await make_client()
    session.add_all(
        [
            usage.UsageRecord(
                user_id=person.user.id,
                skill_id="01-topic-discovery",
                model="claude-a",
                status=status,
                input_tokens=10,
                output_tokens=5,
                cost_usd=Decimal("13"),
            )
            for status in ("ok", "failed")
        ]
    )
    await session.commit()
    ai = (await admin.get(f"{A}/metrics")).json()["ai"]
    assert ai["available"] is True
    assert (ai["requests"], ai["failed"], ai["cost_usd"], ai["cost_per_user_usd"]) == (2, 1, 26, 26)
    assert ai["by_model"][0]["key"] == "claude-a" and ai["by_skill"][0]["key"] == "01-topic-discovery"
    assert ai["cost_alerts"][0]["user_id"] == str(person.user.id)  # 26 of 30 is above 80%
    detail = (await admin.get(f"{A}/users/{person.user.id}")).json()
    assert detail["ai_usage_this_month"]["cost_usd"] == 26


async def test_all_34_engine_skills_can_be_switched(admin, make_client):
    pytest.importorskip("app.modules.skills.catalog")
    items = (await admin.get(f"{A}/skills")).json()["items"]
    assert len(items) == 34 and all(s["enabled"] and s["name"] for s in items)
    r = await admin.patch(f"{A}/skills/{items[0]['id']}", json={"enabled": False})
    assert r.status_code == 200
    shown = (await (await make_client()).get(f"/api/v1/skills/{items[0]['id']}")).json()
    assert items[0]["id"] == shown["id"] and False in shown.values()


async def test_real_premium_gate(admin, make_client):
    from app.deps import require_premium
    from app.main import app

    person = await make_client()
    app.dependency_overrides.pop(require_premium)
    me = (await person.get("/api/v1/me")).json()
    assert me.get("premium") is False
    r = await admin.post(
        f"{A}/subscriptions/grant",
        json={
            "user_id": str(person.user.id),
            "reason": "pilot user",
            "ends_at": (datetime.now(UTC) + timedelta(days=9)).isoformat(),
        },
    )
    assert uuid.UUID(r.json()["id"])
    assert (await person.get("/api/v1/me")).json()["premium"] is True
