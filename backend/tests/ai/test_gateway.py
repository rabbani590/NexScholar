import asyncio
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.modules.ai import gateway
from app.modules.ai.config import SELECTABLE, ai_settings
from app.modules.ai.errors import (
    AIError,
    BudgetExceeded,
    ModelNotAllowed,
    NotConfigured,
    RateLimited,
    Refused,
)
from app.modules.usage import service as usage
from app.modules.usage.models import UsageRecord

from .fake_claude import reply, text

HI = [{"role": "user", "content": "hi"}]


async def records(session):
    return list(
        await session.scalars(
            select(UsageRecord).order_by(UsageRecord.created_at).execution_options(populate_existing=True)
        )
    )


async def test_no_key_says_not_configured(make_client):
    gateway.get_client.cache_clear()
    with pytest.raises(NotConfigured) as e:
        await gateway.complete(user_id=(await make_client()).user.id, messages=HI)
    assert (e.value.status, e.value.code) == (503, "ai_not_configured")


async def test_answer_is_recorded_with_its_real_cost(claude, make_client, session):
    user = (await make_client()).user
    claude.script = [
        reply(
            text("Hello there"),
            usage={
                "input_tokens": 1000,
                "output_tokens": 500,
                "cache_read_input_tokens": 10_000,
                "cache_creation_input_tokens": 2000,
            },
        )
    ]
    r = await gateway.complete(
        user_id=user.id, skill_id="06-academic-writing", messages=HI, system="Be brief."
    )
    # Opus 5.6: 1000*4 + 500*20 + 10000*0.20 + 2000*5 per million
    assert (r.text, r.cost_usd) == ("Hello there", Decimal("0.026"))
    [rec] = await records(session)
    assert (rec.status, rec.model, rec.skill_id, rec.request_id) == (
        "ok",
        "claude-opus-5-6",
        "06-academic-writing",
        "req_test",
    )
    assert (
        rec.input_tokens,
        rec.output_tokens,
        rec.cache_read_tokens,
        rec.cache_write_tokens,
        rec.cost_usd,
        rec.reserved_usd,
    ) == (1000, 500, 10_000, 2000, Decimal("0.026"), 0)


async def test_request_uses_only_parameters_the_models_accept(claude, make_client):
    user = (await make_client()).user
    claude.script = [reply(text("a")), reply(text('{"x": 1}'))]
    await gateway.complete(user_id=user.id, messages=HI)
    await gateway.complete(user_id=user.id, messages=HI, tier="router", output_schema={"type": "object"})
    research, router = claude.requests
    for r in claude.requests:
        assert not {"temperature", "top_p", "top_k", "thinking"} & set(r)
    assert (
        research["fallbacks"] == "default"
        and "server-side-fallback" in research["_headers"]["anthropic-beta"]
    )
    assert (
        "fallbacks" not in router
        and router["model"] == "claude-haiku-5-5"
        and router["output_config"]["format"]["type"] == "json_schema"
    )


async def test_budget_is_checked_before_anything_is_sent(claude, make_client, session):
    user = (await make_client()).user
    await usage.record(
        session, user_id=user.id, model="claude-opus-5-6", tokens=gateway.Tokens(), cost_usd=Decimal("29.99")
    )
    with pytest.raises(BudgetExceeded) as e:
        await gateway.complete(user_id=user.id, messages=HI)
    assert e.value.details["spent_usd"] == 29.99 and claude.requests == []


async def test_output_limit_shrinks_to_what_is_left(claude, make_client, session):
    user = (await make_client()).user
    await usage.record(
        session, user_id=user.id, model="claude-opus-5-6", tokens=gateway.Tokens(), cost_usd=Decimal("29.80")
    )
    claude.script = [reply(text("ok"))]
    await gateway.complete(user_id=user.id, messages=HI)
    assert 4000 <= claude.requests[0]["max_tokens"] <= 10_000  # $0.20 buys 10,000 tokens of output


async def test_parallel_requests_cannot_overspend(claude, make_client, session, monkeypatch):
    user = (await make_client()).user
    monkeypatch.setattr(
        ai_settings(), "ai_monthly_budget_usd", Decimal("1")
    )  # one full reservation is about $0.64
    claude.script = [reply(text("ok")) for _ in range(6)]
    claude.pause = asyncio.Event()
    tasks = [asyncio.create_task(gateway.complete(user_id=user.id, messages=HI)) for _ in range(6)]
    await asyncio.sleep(0.5)
    held = sum(r.reserved_usd for r in await records(session))
    claude.pause.set()
    results = await asyncio.gather(*tasks, return_exceptions=True)
    assert (
        held <= 1
        and any(isinstance(r, BudgetExceeded) for r in results)
        and any(isinstance(r, gateway.Completion) for r in results)
    )


async def test_provider_error_is_recorded_and_its_text_stays_inside(claude, make_client, session):
    user = (await make_client()).user
    claude.script = [500, 429, 401]
    for kind in (AIError, RateLimited, NotConfigured):
        with pytest.raises(kind) as e:
            await gateway.complete(user_id=user.id, messages=HI)
        assert "secret" not in f"{e.value.message}{e.value.details}"
    assert [(r.status, r.reserved_usd) for r in await records(session)] == [("failed", 0)] * 3


async def test_refusal(claude, make_client, session):
    claude.script = [
        reply(
            text("partial"),
            stop="refusal",
            stop_details={"type": "refusal", "category": "bio", "explanation": None},
        )
    ]
    with pytest.raises(Refused) as e:
        await gateway.complete(user_id=(await make_client()).user.id, messages=HI)
    [rec] = await records(session)
    assert e.value.details == {"category": "bio"} and rec.status == "refused" and rec.cost_usd > 0


async def test_fallback_answer_is_charged_at_both_models_rates(claude, make_client, session):
    step = {"input_tokens": 1000, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
    claude.script = [
        reply(
            text("ok"),
            model="claude-opus-4-8",
            usage={
                "input_tokens": 1000,
                "output_tokens": 100,
                "iterations": [
                    {"type": "message", "model": "claude-opus-5-6", "output_tokens": 10, **step},
                    {"type": "fallback_message", "model": "claude-opus-4-8", "output_tokens": 100, **step},
                ],
            },
        )
    ]
    r = await gateway.complete(user_id=(await make_client()).user.id, messages=HI)
    assert r.cost_usd == Decimal("0.0042") + Decimal("0.0075")
    [rec] = await records(session)
    assert rec.model == "claude-opus-4-8" and rec.detail == {"requested_model": "claude-opus-5-6"}


async def test_cancelled_stream_is_settled(claude, make_client, session):
    user = (await make_client()).user
    claude.script, claude.pause = [reply(text("a long answer"))], asyncio.Event()
    task = asyncio.create_task(gateway.complete(user_id=user.id, messages=HI))
    await asyncio.sleep(0.4)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    [rec] = await records(session)
    assert rec.status == "failed" and rec.reserved_usd == 0 and rec.cost_usd > 0  # the input was paid for


async def test_calls_per_minute(claude, make_client, monkeypatch):
    user = (await make_client()).user
    monkeypatch.setattr(ai_settings(), "ai_calls_per_minute", 1)
    claude.script = [reply(text("ok"))]
    await gateway.complete(user_id=user.id, messages=HI)
    with pytest.raises(RateLimited):
        await gateway.complete(user_id=user.id, messages=HI)


async def test_administrator_chooses_models(claude, session, monkeypatch):
    async def cfg(_):
        return {
            "default": "claude-opus-5-5",
            "allowed": ["claude-opus-5-5", "claude-sonnet-5-6"],
            "by_skill": {"34-academic-translation": "claude-sonnet-5-6"},
        }

    monkeypatch.setattr(gateway, "_admin_models", cfg)
    assert await gateway.choose_model(session) == "claude-opus-5-5"
    assert await gateway.choose_model(session, skill_id="34-academic-translation") == "claude-sonnet-5-6"
    with pytest.raises(ModelNotAllowed):
        await gateway.choose_model(session, requested=SELECTABLE[0])
