# ruff: noqa: E501
"""Message Batches: half the price, for work nobody waits for (results usually arrive within an hour, at most a day)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from anthropic.types.messages.batch_create_params import Request

from app.modules.usage import service as usage
from app.modules.usage.pricing import price

from . import gateway
from .config import ai_settings, model_info
from .db import session_scope
from .gateway import _failure, _size, choose_model


@dataclass
class BatchItem:
    key: str  # 1 to 64 letters, digits, _ or -
    messages: list[dict]
    system: str | None = None
    max_tokens: int = 8000
    record_id: uuid.UUID | None = field(default=None, init=False)


async def submit(
    items: list[BatchItem],
    *,
    user_id: uuid.UUID,
    project_id: uuid.UUID | None = None,
    skill_id: str | None = None,
    purpose: str = "batch",
) -> tuple[str, dict[str, str]]:
    """Send a batch. Returns its id, and the usage record of each key: keep both, `collect` needs them.

    The allowance is checked for every item before the batch is sent."""
    client, s = await gateway.get_client(), ai_settings()
    records: dict[str, str] = {}
    try:
        async with session_scope() as session:
            model = await choose_model(session, "research", skill_id)
            info = model_info(model)
            for it in items:
                size = _size([it.system, it.messages])
                in_rate, out_rate, _ = info.rates(size)
                rid, limit = await usage.reserve(
                    session,
                    user_id=user_id,
                    project_id=project_id,
                    skill_id=skill_id,
                    model=model,
                    purpose=purpose,
                    input_cost=size * in_rate / 2_000_000,
                    output_rate=out_rate / 2_000_000,
                    max_tokens=it.max_tokens,
                    min_tokens=min(it.max_tokens, 1000),
                )
                records[it.key], it.max_tokens = str(rid), limit
        batch = await client.messages.batches.create(
            requests=[
                Request(
                    custom_id=it.key,
                    params={
                        "model": model,
                        "max_tokens": it.max_tokens,
                        "messages": it.messages,
                        "output_config": {"effort": s.ai_effort_research},
                        **({"system": it.system} if it.system else {}),
                    },
                )
                for it in items
            ]
        )
    except Exception as exc:
        await _release(records.values(), "batch_not_sent")
        raise _failure(exc) from exc
    return batch.id, records


async def _release(record_ids, code: str) -> None:
    from app.modules.usage.pricing import Tokens

    async with session_scope() as session:
        for rid in record_ids:
            await usage.settle(
                session,
                uuid.UUID(rid),
                model=ai_settings().ai_model_research,
                tokens=Tokens(),
                cost_usd=Decimal(0),
                status="failed",
                error_code=code,
            )


async def collect(batch_id: str, records: dict[str, str]) -> dict[str, dict[str, Any]] | None:
    """None while the batch runs. Then, for each key, {"ok", "text", "stop_reason"} or {"ok": False, "error"}. Settles the usage records; call it once."""
    client = await gateway.get_client()
    try:
        if (await client.messages.batches.retrieve(batch_id)).processing_status != "ended":
            return None
        out: dict[str, dict[str, Any]] = {}
        async for row in await client.messages.batches.results(batch_id):
            if row.result.type != "succeeded":
                out[row.custom_id] = {"ok": False, "error": row.result.type}
                await _release([records[row.custom_id]], f"batch_{row.result.type}")
                continue
            m = row.result.message
            tokens, spent = price(m.model, m.model, m.usage, batch=True)
            refused = m.stop_reason == "refusal"
            async with session_scope() as session:
                await usage.settle(
                    session,
                    uuid.UUID(records[row.custom_id]),
                    model=m.model,
                    tokens=tokens,
                    cost_usd=spent,
                    status="refused" if refused else "ok",
                    detail={"batch_id": batch_id},
                )
            out[row.custom_id] = (
                {"ok": False, "error": "refused"}
                if refused
                else {
                    "ok": True,
                    "text": "".join(b.text for b in m.content if b.type == "text"),
                    "stop_reason": m.stop_reason,
                }
            )
        return out
    except Exception as exc:
        raise _failure(exc) from exc
