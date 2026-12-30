# ruff: noqa: E501
"""The only code that calls Claude.

Every request is paid for in advance: the most it can cost is set aside from the user's monthly allowance, the
request is sent, and the reservation is replaced by the real cost, also when the request fails or is cut off.
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal
from weakref import WeakKeyDictionary

import anthropic
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.modules.registry import load
from app.modules.usage import service as usage
from app.modules.usage.pricing import Tokens, price

from .config import SELECTABLE, ai_settings, model_info
from .db import session_scope
from .errors import AIError, ModelNotAllowed, NotConfigured, RateLimited, Refused

log = logging.getLogger("nexscholar.ai")
Tier = Literal["research", "standard", "router"]
FALLBACK_BETA = "server-side-fallback-2026-07-01"
MIN_OUTPUT = {"research": 4000, "standard": 2000, "router": 500}


@dataclass
class Completion:
    """A finished response. `content` holds every block and goes back unchanged in a tool loop."""

    text: str
    stop_reason: str | None
    model: str
    tokens: Tokens
    cost_usd: Decimal
    request_id: str | None
    content: list[Any] = field(default_factory=list)
    data: Any = None  # the parsed object, when output_schema was given

    @property
    def tool_uses(self) -> list[Any]:
        return [b for b in self.content if b.type == "tool_use"] if self.stop_reason == "tool_use" else []

    @property
    def truncated(self) -> bool:
        return self.stop_reason == "max_tokens"


async def api_key(session: AsyncSession) -> str | None:
    """The key an administrator entered, or ANTHROPIC_API_KEY. Read for every request, so a new key works at once
    in every process. Never log the return value."""
    admin = load("admin", "service")
    if admin and hasattr(admin, "get_provider_secret"):
        # It looks in the environment itself. None may also mean a saved key that cannot be read, so nothing is tried after it.
        try:
            key = await admin.get_provider_secret(session, "anthropic")
        except Exception as exc:
            log.error("the stored Claude API key could not be read: %s", type(exc).__name__)
            raise NotConfigured(
                "The stored Claude API key cannot be read. An administrator has to enter it again."
            ) from None
    else:
        key = settings.anthropic_api_key
    return (key or "").strip() or None


async def demo_mode(session: AsyncSession) -> bool:
    """Whether the assistant gives demo answers now: switched on, not production, and no key was ever saved or set."""
    if not ai_settings().ai_demo_mode or settings.is_production or await api_key(session):
        return False
    store = load("admin", "integrations")  # a saved key that cannot be read is a fault to show, not a reason for a demo
    return store is None or (await store.status(session, "anthropic"))["source"] is None


# One client for each event loop, because its connections belong to the loop. Replaced when the key changes.
_clients: WeakKeyDictionary[asyncio.AbstractEventLoop, tuple[str, anthropic.AsyncAnthropic]] = WeakKeyDictionary()


async def get_client(session: AsyncSession | None = None) -> anthropic.AsyncAnthropic:
    if session is None:
        async with session_scope() as own:
            key = await api_key(own)
    else:
        key = await api_key(session)
    if not key:
        raise NotConfigured("The AI service is not configured. An administrator has to enter a Claude API key.")
    loop = asyncio.get_running_loop()
    known = _clients.get(loop)
    if known is None or known[0] != key:
        # The old client is not closed: answers that are being written still use it.
        known = (key, anthropic.AsyncAnthropic(api_key=key, timeout=ai_settings().ai_request_timeout_seconds))
        _clients[loop] = known
    return known[1]


async def check_key(key: str | None = None) -> dict[str, Any]:
    """Try a key without spending anything: it asks which of the configured models the key may use.

    Without an argument, the key in use is tried. Never raises and never repeats the key. It cannot tell whether the
    account has credit; the first real request shows that."""

    def answer(ok: bool, code: str, message: str, missing: list[str] | None = None) -> dict[str, Any]:
        return {"ok": ok, "code": code, "message": message, "missing_models": missing or []}

    try:
        async with session_scope() as session:
            key = (key or "").strip() or await api_key(session)
            if not key:
                return answer(False, "not_configured", "No Claude API key has been entered.")
            wanted = {await choose_model(session, t) for t in ("research", "standard", "router")}
        missing = []
        async with anthropic.AsyncAnthropic(
            api_key=key, timeout=15, max_retries=1, http_client=_check_transport()
        ) as client:
            for model in sorted(wanted):
                try:
                    await client.models.retrieve(model)
                except anthropic.NotFoundError:
                    missing.append(model)
    except NotConfigured as exc:
        return answer(False, "unreadable", exc.message)
    except anthropic.AuthenticationError:
        return answer(
            False,
            "rejected",
            "Anthropic did not accept this key. Check that it was copied completely and is still active.",
        )
    except anthropic.PermissionDeniedError:
        return answer(False, "no_permission", "Anthropic knows this key, but it may not be used for this.")
    except anthropic.RateLimitError:
        return answer(False, "rate_limited", "Anthropic is limiting requests for this key. Try again in a minute.")
    except anthropic.APIStatusError as exc:
        return answer(False, "provider_error", f"Anthropic answered with an error ({exc.status_code}). Try again.")
    except Exception as exc:  # no connection, or a key with characters that cannot be sent
        log.warning("key check failed: %s", type(exc).__name__)
        return answer(
            False,
            "unreachable",
            "Anthropic could not be reached with this key. Check the key and the server's network, then try again.",
        )
    if missing:
        return answer(
            False,
            "models_missing",
            f"The key works, but it cannot use: {', '.join(missing)}. Choose other models in the settings.",
            missing,
        )
    return answer(True, "ok", "The key works. Whether the account has credit shows with the first question.")


def _check_transport() -> Any:
    """Replaced in tests."""
    return None


async def _admin_models(session) -> dict:
    try:
        from app.modules.admin.service import model_config
    except ImportError:
        return {}
    return await model_config(session) or {}


async def choose_model(
    session, tier: Tier = "research", skill_id: str | None = None, requested: str | None = None
) -> str:
    """The model for a request: what the caller asked for, the administrator's choice for the skill, the
    administrator's default, then the setting of the tier."""
    cfg, s = await _admin_models(session), ai_settings()
    allowed = [m for m in (cfg.get("allowed") or []) if m] or list(SELECTABLE)
    if requested:
        if requested not in allowed:
            raise ModelNotAllowed(f"The model '{requested}' is not available.", {"allowed": allowed})
        return requested
    if tier == "router":
        return s.ai_model_router
    if skill_id and (m := (cfg.get("by_skill") or {}).get(skill_id)):
        return m
    if tier == "research":
        return cfg.get("default") or s.ai_model_research
    standard = s.ai_model_standard
    return standard if standard in allowed else cfg.get("default") or s.ai_model_research


def _size(value: Any) -> int:
    """Upper estimate of the tokens in a request: three characters each. It only has to be safe for the budget check."""

    def dump(o: Any) -> Any:
        return o.model_dump(mode="json") if hasattr(o, "model_dump") else str(o)

    return len(json.dumps(value, default=dump, ensure_ascii=False)) // 3 + 50


def _failure(exc: Exception) -> AIError:
    if isinstance(exc, AIError):
        return exc
    if isinstance(exc, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)):
        return NotConfigured(
            "The AI service rejected its credentials. An administrator has to check the Claude API key."
        )
    if isinstance(exc, anthropic.NotFoundError):
        return AIError("The configured AI model is not available.", code="ai_model_unavailable")
    if isinstance(exc, anthropic.RateLimitError):
        return RateLimited("The AI service is busy. Please try again in a minute.", {"source": "provider"})
    if isinstance(exc, anthropic.APIStatusError):
        return AIError(
            "The AI service could not process this request."
            if 400 <= exc.status_code < 500
            else "The AI service had an error. Please try again.",
            {"provider_status": exc.status_code},
            code="ai_provider_error",
        )
    if isinstance(exc, anthropic.APIConnectionError):
        return AIError("The AI service could not be reached. Please try again.", code="ai_unreachable")
    return AIError("The AI request failed unexpectedly.", code="ai_error")


async def _settle(
    record_id: uuid.UUID,
    requested: str,
    message: Any,
    status: str,
    request_id: str | None,
    error: AIError | None,
) -> tuple[Tokens, Decimal]:
    tokens, spent, served = Tokens(), Decimal(0), requested
    if message is not None:
        served = message.model or requested
        tokens, spent = price(requested, served, message.usage)
    async with session_scope() as session:
        await usage.settle(
            session,
            record_id,
            model=served,
            tokens=tokens,
            cost_usd=spent,
            status=status,
            request_id=request_id,
            error_code=error.code if error else None,
            detail={"requested_model": requested} if served != requested else None,
        )
    return tokens, spent


async def stream(
    *,
    user_id: uuid.UUID,
    messages: list[dict],
    system: str | list[dict] | None = None,
    project_id: uuid.UUID | None = None,
    skill_id: str | None = None,
    tier: Tier = "research",
    model: str | None = None,
    effort: str | None = None,
    max_tokens: int | None = None,
    tools: list[dict] | None = None,
    tool_choice: dict | None = None,
    output_schema: dict | None = None,
    cache: bool = True,
    purpose: str = "chat",
) -> AsyncIterator[str | Completion]:
    """Yield text as it is written, then one Completion.

    Raises AIError before anything is sent (no key, no allowance, too many requests) or when the request fails.
    After `Refused`, text that was already yielded must be discarded.
    """
    s = ai_settings()
    async with session_scope() as session:
        client = await get_client(session)
        chosen = await choose_model(session, tier, skill_id, model)
        info = model_info(chosen)
        size = _size([system, tools, messages])
        in_rate, out_rate, _ = info.rates(size)
        record_id, limit = await usage.reserve(
            session,
            user_id=user_id,
            project_id=project_id,
            skill_id=skill_id,
            model=chosen,
            purpose=purpose,
            input_cost=size * in_rate * Decimal("1.25") / 1_000_000,
            output_rate=out_rate / 1_000_000,
            max_tokens=max_tokens or s.ai_max_output_tokens,
            min_tokens=min(MIN_OUTPUT[tier], max_tokens or 10**9),
        )

    config: dict[str, Any] = {"effort": effort or getattr(s, f"ai_effort_{tier}")}
    if output_schema:
        config["format"] = {"type": "json_schema", "schema": output_schema}
    params: dict[str, Any] = {
        "model": chosen,
        "max_tokens": limit,
        "messages": messages,
        "output_config": config,
    }
    if system:
        params["system"] = system
    if tools:
        params["tools"] = tools
    if tool_choice:
        params["tool_choice"] = tool_choice
    if cache:
        params["cache_control"] = {"type": "ephemeral"}
    if info.fallbacks:  # another model answers when a safety classifier declines legitimate research
        params["betas"], params["fallbacks"] = [FALLBACK_BETA], "default"

    message = error = request_id = None
    status = "failed"
    try:
        async with client.beta.messages.stream(**params) as events:
            request_id = getattr(events, "request_id", None)
            async for event in events:
                if event.type == "message_start":
                    message = event.message
                elif event.type == "text":
                    yield event.text
                if event.type in ("message_delta", "content_block_stop"):
                    message = events.current_message_snapshot
            message = await events.get_final_message()
        if message.stop_reason == "refusal":
            status = "refused"
            details = getattr(message, "stop_details", None)
            raise Refused(
                "The AI service declined this request for safety reasons. Try rewording it, or describe the academic purpose.",
                {"category": getattr(details, "category", None)},
            )
        if message.stop_reason == "schema_enforcement_failed":
            raise AIError(
                "The AI service returned an answer in the wrong shape. Please try again.",
                code="ai_bad_output",
            )
        status = "ok"
    except Exception as exc:
        error = _failure(exc)
        if error is not exc:
            log.warning(
                "claude request failed: %s request_id=%s error=%s",
                error.code,
                request_id,
                type(exc).__name__,
                exc_info=not isinstance(exc, anthropic.APIError),
            )
        raise error from exc
    finally:  # also when the caller stops listening
        done = asyncio.ensure_future(_settle(record_id, chosen, message, status, request_id, error))
        tokens, spent = await asyncio.shield(done)

    text = "".join(b.text for b in message.content if b.type == "text")
    data = None
    if output_schema and message.stop_reason != "max_tokens":
        try:
            data = json.loads(text)
        except ValueError as exc:
            raise AIError(
                "The AI service returned an answer in the wrong shape. Please try again.",
                code="ai_bad_output",
            ) from exc
    yield Completion(
        text=text,
        stop_reason=message.stop_reason,
        model=message.model,
        tokens=tokens,
        cost_usd=spent,
        request_id=request_id,
        content=list(message.content),
        data=data,
    )


async def complete(**kwargs: Any) -> Completion:
    """The same request, answered in one piece. Takes the arguments of `stream`."""
    async for item in stream(**kwargs):
        if isinstance(item, Completion):
            return item
    raise AIError("The AI request ended without an answer.")
