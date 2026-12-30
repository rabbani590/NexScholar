"""Reads AI usage from the usage module. None means unavailable, which is not the same as zero."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.registry import load

EMPTY = {
    "requests": 0,
    "failed": 0,
    "input_tokens": 0,
    "output_tokens": 0,
    "cached_tokens": 0,
    "cost_usd": 0.0,
}


def month_start(at: datetime | None = None) -> datetime:
    return (at or datetime.now(UTC)).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


async def usage_rows(
    session: AsyncSession,
    since: datetime,
    until: datetime,
    group_by: str | None = None,
    user_ids: list | None = None,
) -> list[dict[str, Any]] | None:
    service = load("usage", "service")
    if service is None or not hasattr(service, "aggregate"):
        return None
    if user_ids is not None and not user_ids:
        return []
    rows = await service.aggregate(session, since, until, group_by=group_by, user_ids=user_ids)
    return [
        {
            "key": None if r.get("key") is None else str(r["key"]),
            **{k: (float if k == "cost_usd" else int)(r.get(k) or 0) for k in EMPTY},
        }
        for r in rows
    ]


async def usage_total(
    session: AsyncSession, since: datetime, until: datetime, user_ids: list | None = None
) -> dict[str, Any] | None:
    rows = await usage_rows(session, since, until, user_ids=user_ids)
    if rows is None:
        return None
    return {k: v for k, v in rows[0].items() if k != "key"} if rows else dict(EMPTY)
