"""Provider keys that a super admin enters in the app.

A key goes in and never comes out: the API shows only whether one is set and its last four characters.
It is encrypted with a key derived from MASTER_KEY, so a copy of the database alone does not reveal it."""

import logging
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx
from cryptography.fernet import InvalidToken
from sqlalchemy import delete, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.errors import AppError, NotFound
from app.models import User
from app.modules.admin.models import AdminSetting, ProviderSecret
from app.security import audit, decrypt, encrypt

log = logging.getLogger("nexscholar.admin")
transport: httpx.AsyncBaseTransport | None = None  # tests put a stand-in here


@dataclass(frozen=True)
class Integration:
    name: str
    env: str  # name of the field in app.config.settings
    pattern: str
    hint: str


INTEGRATIONS = {
    "anthropic": Integration(
        name="Anthropic Claude API",
        env="anthropic_api_key",
        pattern=r"sk-ant-(?!admin)[A-Za-z0-9_\-]{20,300}",
        hint="A Claude API key starts with sk-ant- and comes from the Claude Console. "
        "Admin keys and Claude subscriptions do not work here.",
    )
}


def _integration(provider: str) -> Integration:
    if provider not in INTEGRATIONS:
        raise NotFound("Integration")
    return INTEGRATIONS[provider]


def _read(row: ProviderSecret) -> str | None:
    try:
        return decrypt(row.secret_enc)
    except InvalidToken:
        # Falling back to another key would hide the problem, so the feature reports "not configured".
        log.error("the saved %s key cannot be read; was MASTER_KEY changed? Enter the key again", row.provider)
        return None


async def get_provider_secret(session: AsyncSession, provider: str) -> str | None:
    """The saved key, else the one from the environment, else None. Call it for every request."""
    integration = _integration(provider)
    row = await session.get(ProviderSecret, provider, populate_existing=True)
    if row is not None:
        return _read(row)
    return getattr(settings, integration.env, "") or None


async def status(session: AsyncSession, provider: str) -> dict[str, Any]:
    integration = _integration(provider)
    row = await session.get(ProviderSecret, provider, populate_existing=True)
    environment = getattr(settings, integration.env, "")
    readable = row is None or _read(row) is not None
    changed_by = await session.get(User, row.updated_by) if row and row.updated_by else None
    test = await session.get(AdminSetting, f"integration_test.{provider}", populate_existing=True)
    return {
        "provider": provider,
        "name": integration.name,
        "configured": bool(readable and (row or environment)),
        "source": "saved" if row else ("environment" if environment else None),
        "last4": row.last4 if row else (environment[-4:] or None),
        "readable": readable,
        "updated_at": row.changed_at if row else None,
        "updated_by_email": changed_by.email if changed_by else None,
        "last_test": test.value if test else None,
    }


async def _forget_test(session: AsyncSession, provider: str) -> None:
    await session.execute(delete(AdminSetting).where(AdminSetting.key == f"integration_test.{provider}"))


async def save(session: AsyncSession, actor_id: uuid.UUID, provider: str, secret: str) -> dict[str, Any]:
    integration = _integration(provider)
    secret = secret.strip()
    if not re.fullmatch(integration.pattern, secret):
        raise AppError(422, "invalid_key", f"This does not look like the right key. {integration.hint}")
    if len(settings.master_key) < 32:
        raise AppError(
            503,
            "encryption_not_configured",
            "Set MASTER_KEY on the server first. Without it the key could not be stored safely.",
        )
    values = {
        "secret_enc": encrypt(secret),
        "last4": secret[-4:],
        "updated_by": actor_id,
        "changed_at": datetime.now(UTC),
    }
    await session.execute(
        insert(ProviderSecret)
        .values(provider=provider, **values)
        .on_conflict_do_update(index_elements=["provider"], set_={**values, "updated_at": func.now()})
    )
    await _forget_test(session, provider)
    await audit(session, actor_id, "admin.integration_saved", provider, {"last4": secret[-4:]})
    await session.commit()
    return await status(session, provider)


async def remove(session: AsyncSession, actor_id: uuid.UUID, provider: str) -> dict[str, Any]:
    _integration(provider)
    row = await session.get(ProviderSecret, provider)
    if row is None:
        raise NotFound("Saved key")
    await session.delete(row)
    await _forget_test(session, provider)
    await audit(session, actor_id, "admin.integration_removed", provider, {"last4": row.last4})
    await session.commit()
    return await status(session, provider)


async def _ask_anthropic(secret: str) -> tuple[bool, str, str]:
    """Lists models: proves the key works without spending tokens."""
    try:
        async with httpx.AsyncClient(transport=transport, timeout=15) as client:
            response = await client.get(
                "https://api.anthropic.com/v1/models",
                params={"limit": 1},
                headers={"x-api-key": secret, "anthropic-version": "2023-06-01"},
            )
    except httpx.HTTPError as exc:
        log.warning("the Claude API could not be reached (%s)", type(exc).__name__)
        return False, "unreachable", "The server could not reach the Claude API. Check its network access."
    if response.status_code == 200:
        return True, "ok", "The Claude API accepted this key. Credit balance is not checked."
    if response.status_code == 401:
        return False, "rejected", "The Claude API rejected this key. Check it or create a new one."
    if response.status_code == 403:
        return False, "forbidden", "The key is valid but is not allowed to use the Claude API from here."
    return False, "error", f"The Claude API answered with status {response.status_code}. Try again later."


TESTS = {"anthropic": _ask_anthropic}


async def test(session: AsyncSession, actor_id: uuid.UUID, provider: str) -> dict[str, Any]:
    _integration(provider)
    secret = await get_provider_secret(session, provider)
    if secret is None:
        raise AppError(409, "not_configured", "There is no usable key to test. Save one first.")
    ok, code, message = await TESTS[provider](secret)
    result = {"ok": ok, "code": code, "message": message, "at": datetime.now(UTC).isoformat()}
    key = f"integration_test.{provider}"
    await session.execute(
        insert(AdminSetting)
        .values(key=key, value=result)
        .on_conflict_do_update(index_elements=["key"], set_={"value": result, "updated_at": func.now()})
    )
    await audit(session, actor_id, "admin.integration_tested", provider, {"result": code})
    await session.commit()
    return result
