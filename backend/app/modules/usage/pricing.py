# ruff: noqa: E501
"""What a response cost."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from app.modules.ai.config import model_info

M = Decimal(1_000_000)


@dataclass
class Tokens:
    input: int = 0
    output: int = 0
    cache_read: int = 0
    cache_write: int = 0  # five-minute writes
    cache_write_1h: int = 0

    def add(self, o: Tokens) -> None:
        for k in ("input", "output", "cache_read", "cache_write", "cache_write_1h"):
            setattr(self, k, getattr(self, k) + getattr(o, k))


def cost(model: str, t: Tokens, batch: bool = False) -> Decimal:
    prompt = t.input + t.cache_read + t.cache_write + t.cache_write_1h
    inp, out, read = model_info(model).rates(prompt)
    total = (
        t.input * inp
        + t.output * out
        + t.cache_read * read
        + t.cache_write * inp * Decimal("1.25")
        + t.cache_write_1h * inp * 2
    ) / M
    return total / 2 if batch else total


def _tokens(u: Any) -> Tokens:
    def get(key: str) -> int:
        return getattr(u, key, None) or 0

    split = getattr(u, "cache_creation", None)
    written, hour = get("cache_creation_input_tokens"), getattr(split, "ephemeral_1h_input_tokens", None) or 0
    return Tokens(
        get("input_tokens"),
        get("output_tokens"),
        get("cache_read_input_tokens"),
        max(written - hour, 0),
        hour,
    )


def price(requested: str, served: str, usage: Any, batch: bool = False) -> tuple[Tokens, Decimal]:
    """Tokens and cost of one response. When a fallback model answered, each attempt is charged at its own model's
    rate, the declined one too: that can overstate a refusal which is not billed, and never understates."""
    steps = getattr(usage, "iterations", None) or []
    if not any(getattr(s, "type", "") == "fallback_message" for s in steps):
        t = _tokens(usage)
        return t, cost(served, t, batch)
    total, spent = Tokens(), Decimal(0)
    for s in steps:
        t = _tokens(s)
        total.add(t)
        spent += cost(getattr(s, "model", None) or requested, t, batch)
    return total, spent
