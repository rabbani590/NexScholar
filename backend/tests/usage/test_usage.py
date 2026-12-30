import datetime as dt
from decimal import Decimal

from app.modules.usage import service
from app.modules.usage.pricing import Tokens, cost


def test_prices():
    million = Tokens(input=1_000_000, output=1_000_000)
    assert cost("claude-opus-5-6", million) == 24
    assert cost("claude-sonnet-5-6", million) == 12
    assert cost("claude-haiku-5-5", Tokens(input=100_000, output=1000)) == Decimal("0.0105")
    assert cost("claude-haiku-5-5", Tokens(input=100_001)) == Decimal("0.0500005")  # the higher rate card
    assert cost("claude-opus-5-6", Tokens(cache_read=1_000_000)) == Decimal("0.2")
    assert cost("claude-opus-5-6", Tokens(cache_write_1h=1_000_000)) == 8
    assert cost("claude-opus-5-6", million, batch=True) == 12
    assert cost("some-new-model", million) >= cost("claude-fable-5-2", million)


async def add(session, user, usd, **kw):
    await service.record(
        session,
        user_id=user.id,
        model=kw.pop("model", "claude-opus-5-6"),
        tokens=Tokens(input=10, output=5),
        cost_usd=Decimal(usd),
        **kw,
    )


async def test_my_usage_is_mine_alone(claude, client, make_client, session):
    a, b = await make_client(), await make_client()
    await add(session, a.user, "1.5", skill_id="05-statistical-analysis")
    await add(session, a.user, "0.5", model="claude-haiku-5-5", status="failed")
    await add(session, b.user, "9")
    r = (await a.get("/api/v1/usage/me")).json()
    assert (r["budget_usd"], r["spent_usd"], r["remaining_usd"], r["requests"], r["failed"]) == (
        30,
        2,
        28,
        2,
        1,
    )
    assert [g["key"] for g in r["by_model"]] == ["claude-opus-5-6", "claude-haiku-5-5"]
    assert (await b.get("/api/v1/usage/me")).json()["spent_usd"] == 9
    assert (await client.get("/api/v1/usage/me")).status_code == 401


async def test_alerts_once_for_each_threshold(claude, make_client, session):
    user = (await make_client()).user
    for usd in ("16", "1", "8", "6"):
        await add(session, user, usd)
    assert sorted(a.threshold for a in await service.alerts(session, user_id=user.id)) == [50, 80, 100]


async def test_aggregate(claude, make_client, session):
    a, b = (await make_client()).user, (await make_client()).user
    await add(session, a, "1", skill_id="x")
    await add(session, b, "2", skill_id="y")
    now = dt.datetime.now(dt.UTC)
    span = (now - dt.timedelta(hours=1), now + dt.timedelta(hours=1))
    [total] = await service.aggregate(session, *span)
    assert (total["key"], total["requests"], total["cost_usd"]) == (None, 2, 3)
    assert [r["key"] for r in await service.aggregate(session, *span, "skill_id")] == ["y", "x"]
    assert [r["key"] for r in await service.aggregate(session, *span, "user_id", [a.id])] == [a.id]
    assert (await service.aggregate(session, now + dt.timedelta(days=1), now + dt.timedelta(days=2)))[0][
        "requests"
    ] == 0
