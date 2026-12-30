# ruff: noqa: E501
"""Budget, rate limits and records for every request to Claude."""

from __future__ import annotations

import datetime as dt
import logging
import uuid
from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from sqlalchemy import case, func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.ai.config import ai_settings
from app.modules.ai.errors import BudgetExceeded, RateLimited

from . import alerts_mail
from .models import UsageAlert, UsageRecord
from .pricing import Tokens

log = logging.getLogger("nexscholar.usage")
ZERO = Decimal(0)


def now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


def month_bounds(when: dt.datetime | None = None) -> tuple[dt.datetime, dt.datetime]:
    start = (when or now()).astimezone(dt.UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return start, (start + dt.timedelta(days=32)).replace(day=1)


async def budget_for(session: AsyncSession, user_id: uuid.UUID) -> Decimal:
    """Monthly budget in USD: from the billing module (plan, administrator's override), or the default."""
    try:
        from app.modules.billing.service import budget_for as from_billing
    except ImportError:
        return ai_settings().ai_monthly_budget_usd
    return Decimal(await from_billing(session, user_id))


def _live_reservation():
    return (UsageRecord.status == "reserved") & (
        UsageRecord.created_at >= now() - dt.timedelta(seconds=ai_settings().ai_reservation_ttl_seconds)
    )


async def _spent(session: AsyncSession, user_id: uuid.UUID) -> tuple[Decimal, Decimal]:
    """Settled spending this month, and what running requests have set aside."""
    start, end = month_bounds()
    row = (
        await session.execute(
            select(
                func.coalesce(func.sum(UsageRecord.cost_usd), 0),
                func.coalesce(func.sum(case((_live_reservation(), UsageRecord.reserved_usd), else_=0)), 0),
            ).where(UsageRecord.user_id == user_id, UsageRecord.created_at >= start, UsageRecord.created_at < end)
        )
    ).one()
    return Decimal(str(row[0])), Decimal(str(row[1]))


async def reserve(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    project_id: uuid.UUID | None,
    skill_id: str | None,
    model: str,
    purpose: str,
    input_cost: Decimal,
    output_rate: Decimal,
    max_tokens: int,
    min_tokens: int,
) -> tuple[uuid.UUID, int]:
    """Set aside the most this request can cost, before it is sent. Returns the record and the output limit, which is
    lowered when the rest of the budget does not cover the full one. Commits."""
    if session.get_bind().dialect.name == "postgresql":  # one reservation at a time for each user
        await session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": f"ai-usage:{user_id}"}
        )
    recent = await session.scalar(
        select(func.count())
        .select_from(UsageRecord)
        .where(UsageRecord.user_id == user_id, UsageRecord.created_at >= now() - dt.timedelta(minutes=1))
    )
    if recent >= ai_settings().ai_calls_per_minute:
        await session.rollback()
        raise RateLimited("Too many AI requests in the last minute. Please wait a moment and try again.")
    budget = await budget_for(session, user_id)
    spent, held = await _spent(session, user_id)
    left = budget - spent - held
    affordable = int((left - input_cost) / output_rate) if left > input_cost else 0
    if affordable < min_tokens:
        await session.rollback()
        raise BudgetExceeded(
            "This month's AI allowance does not cover this request."
            if held == 0
            else "The rest of this month's AI allowance is held by requests that are still running. Try again when they finish.",
            {
                "budget_usd": float(budget),
                "spent_usd": float(spent),
                "held_usd": float(held),
                "resets_at": month_bounds()[1].isoformat(),
            },
        )
    limit = min(max_tokens, affordable)
    rec = UsageRecord(
        id=uuid.uuid4(),
        user_id=user_id,
        project_id=project_id,
        skill_id=skill_id,
        model=model,
        purpose=purpose,
        status="reserved",
        reserved_usd=input_cost + limit * output_rate,
    )
    session.add(rec)
    await session.commit()
    return rec.id, limit


async def settle(
    session: AsyncSession,
    record_id: uuid.UUID,
    *,
    model: str,
    tokens: Tokens,
    cost_usd: Decimal,
    status: str = "ok",
    request_id: str | None = None,
    error_code: str | None = None,
    detail: dict | None = None,
) -> None:
    """Replace a reservation by what was really used. Commits."""
    await session.execute(
        update(UsageRecord)
        .where(UsageRecord.id == record_id)
        .values(
            model=model,
            status=status,
            input_tokens=tokens.input,
            output_tokens=tokens.output,
            cache_read_tokens=tokens.cache_read,
            cache_write_tokens=tokens.cache_write + tokens.cache_write_1h,
            cost_usd=cost_usd,
            reserved_usd=ZERO,
            request_id=request_id,
            error_code=error_code,
            detail=detail,
        )
    )
    await session.commit()
    user_id = await session.scalar(select(UsageRecord.user_id).where(UsageRecord.id == record_id))
    if user_id:
        await _alert(session, user_id)


async def record(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    model: str,
    tokens: Tokens,
    cost_usd: Decimal,
    project_id: uuid.UUID | None = None,
    skill_id: str | None = None,
    purpose: str = "chat",
    status: str = "ok",
    request_id: str | None = None,
    detail: dict | None = None,
) -> UsageRecord:
    """Record a request that needed no reservation, such as one result of a batch. Commits."""
    rec = UsageRecord(
        id=uuid.uuid4(),
        user_id=user_id,
        project_id=project_id,
        skill_id=skill_id,
        model=model,
        purpose=purpose,
        status=status,
        input_tokens=tokens.input,
        output_tokens=tokens.output,
        cache_read_tokens=tokens.cache_read,
        cache_write_tokens=tokens.cache_write + tokens.cache_write_1h,
        cost_usd=cost_usd,
        request_id=request_id,
        detail=detail,
    )
    session.add(rec)
    await session.commit()
    await _alert(session, user_id)
    return rec


async def _alert(session: AsyncSession, user_id: uuid.UUID) -> None:
    budget = await budget_for(session, user_id)
    spent, _ = await _spent(session, user_id)
    month = month_bounds()[0].strftime("%Y-%m")
    if budget <= 0:
        return
    reached = [t for t in ai_settings().thresholds if spent * 100 >= budget * t]
    known = set(
        await session.scalars(
            select(UsageAlert.threshold).where(UsageAlert.user_id == user_id, UsageAlert.month == month)
        )
    )
    new = False
    for t in reached:
        if t in known:
            continue
        try:
            async with session.begin_nested():
                session.add(
                    UsageAlert(
                        id=uuid.uuid4(),
                        user_id=user_id,
                        month=month,
                        threshold=t,
                        spent_usd=spent,
                        budget_usd=budget,
                    )
                )
        except Exception:  # another request wrote the same alert first
            log.debug("usage alert %s%% already recorded", t)
            continue
        new = True
        log.warning(
            "ai budget alert: user=%s month=%s threshold=%s%% spent=%s budget=%s",
            user_id,
            month,
            t,
            spent,
            budget,
        )
    await session.commit()
    if new:
        alerts_mail.send_soon(user_id)


async def alerts(
    session: AsyncSession, *, user_id: uuid.UUID | None = None, month: str | None = None
) -> list[UsageAlert]:
    q = select(UsageAlert).order_by(UsageAlert.created_at.desc())
    if user_id:
        q = q.where(UsageAlert.user_id == user_id)
    if month:
        q = q.where(UsageAlert.month == month)
    return list(await session.scalars(q))


_COUNTS = ("requests", "failed", "input_tokens", "output_tokens", "cached_tokens", "cache_write_tokens")
_GROUPS = {"model", "skill_id", "user_id", "project_id"}


async def aggregate(
    session: AsyncSession,
    since: dt.datetime,
    until: dt.datetime,
    group_by: str | None = None,
    user_ids: Iterable[uuid.UUID] | None = None,
) -> list[dict[str, Any]]:
    """Totals between two times, for dashboards. `failed` counts failed and refused requests."""
    if group_by is not None and group_by not in _GROUPS:
        raise ValueError(f"group_by must be one of {sorted(_GROUPS)}")
    U = UsageRecord

    def s(column: Any) -> Any:
        return func.coalesce(func.sum(column), 0)

    cols = [
        func.count(),
        s(case((or_(U.status == "failed", U.status == "refused"), 1), else_=0)),
        s(U.input_tokens),
        s(U.output_tokens),
        s(U.cache_read_tokens),
        s(U.cache_write_tokens),
        s(U.cost_usd),
    ]
    key = getattr(U, group_by) if group_by else None
    q = select(*([key] if group_by else []), *cols).where(U.created_at >= since, U.created_at < until)
    if user_ids is not None:
        q = q.where(U.user_id.in_(list(user_ids)))
    if group_by:
        q = q.group_by(key).order_by(s(U.cost_usd).desc())
    out = []
    for row in (await session.execute(q)).all():
        k, vals = (row[0], row[1:]) if group_by else (None, row)
        out.append(
            {
                "key": k,
                **dict(zip(_COUNTS, map(int, vals[:6]), strict=True)),
                "cost_usd": Decimal(str(vals[6])),
            }
        )
    return out


async def month_summary(session: AsyncSession, user_id: uuid.UUID) -> dict[str, Any]:
    start, end = month_bounds()
    budget = await budget_for(session, user_id)
    spent, held = await _spent(session, user_id)
    total = (await aggregate(session, start, end, user_ids=[user_id]))[0]

    def group(rows: list[dict]) -> list[dict]:
        return [
            {**r, "key": str(r["key"]) if r["key"] is not None else None, "cost_usd": float(r["cost_usd"])}
            for r in rows
        ]

    return {
        "month": start.strftime("%Y-%m"),
        "resets_at": end.isoformat(),
        "budget_usd": float(budget),
        "spent_usd": float(spent),
        "held_usd": float(held),
        "remaining_usd": float(max(budget - spent - held, ZERO)),
        "percent_used": round(float(spent / budget * 100), 1) if budget > 0 else 100.0,
        "requests": total["requests"],
        "failed": total["failed"],
        "input_tokens": total["input_tokens"],
        "output_tokens": total["output_tokens"],
        "cached_tokens": total["cached_tokens"],
        "by_model": group(await aggregate(session, start, end, "model", [user_id])),
        "by_skill": group(await aggregate(session, start, end, "skill_id", [user_id])),
        "by_project": group(await aggregate(session, start, end, "project_id", [user_id])),
        "alerts": [
            {"threshold": a.threshold, "at": a.created_at.isoformat() if a.created_at else None}
            for a in await alerts(session, user_id=user_id, month=start.strftime("%Y-%m"))
        ],
    }
