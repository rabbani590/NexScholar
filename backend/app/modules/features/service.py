"""Which research features an account may use, and how much of each in a month.

AI spending has its own limit in the usage module; these quotas cover work that costs computing time as well. An
administrator changes them in the setting ``features``; a feature that is not in it keeps the values below.
"""

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import PremiumUser, SessionDep
from app.errors import AppError
from app.models import User
from app.modules.features.models import FeatureUse
from app.modules.registry import load
from app.modules.usage.service import month_bounds

SETTING = "features"


@dataclass(frozen=True)
class Feature:
    label: str
    monthly_limit: int | None  # None: not counted
    unit: str


FEATURES: dict[str, Feature] = {
    "multi_paper": Feature("Multi-Paper Analysis", 1500, "papers read"),
    "knowledge_graph": Feature("Research Knowledge Graph", 100, "graphs built"),
    "gap_discovery": Feature("Research Gap Discovery", 60, "analyses"),
    "agent_team": Feature("AI Research Team", 40, "team runs"),
    "thesis_copilot": Feature("Thesis Studio", 300, "AI checks"),
    "planner": Feature("PhD Journey Planner", None, ""),
    "collaboration": Feature("Research Collaboration", None, ""),
    "journal_finder": Feature("Journal Finder", 60, "searches"),
    "proposal_builder": Feature("Proposal Builder", 200, "AI drafts"),
    "viva": Feature("Viva Simulator", 30, "sessions"),
    "reproducibility": Feature("Reproducibility Lab", None, ""),
    "evidence": Feature("Evidence Intelligence", None, ""),
    "research_health": Feature("Research Health", None, ""),
    "alerts": Feature("Research Alerts", None, ""),
}


async def settings_of(session: AsyncSession) -> dict[str, dict[str, Any]]:
    admin = load("admin", "service")
    saved = (await admin.get_setting(session, SETTING) if admin else None) or {}
    return {
        key: {"enabled": True, "monthly_limit": f.monthly_limit, "plans": None, **(saved.get(key) or {})}
        for key, f in FEATURES.items()
    }


async def _plan_code(session: AsyncSession, user_id: uuid.UUID) -> str | None:
    billing = load("billing", "service")
    found = await billing.entitling_subscription(session, user_id) if billing else None
    if found is None:
        return None
    plan = await session.get(load("billing", "models").Plan, found.plan_id)
    return plan.code if plan else None


async def check(session: AsyncSession, user: User, key: str) -> dict[str, Any]:
    rule = (await settings_of(session))[key]
    if not rule["enabled"]:
        raise AppError(403, "feature_disabled", f"{FEATURES[key].label} is switched off by the administrator.")
    if rule["plans"] is not None and await _plan_code(session, user.id) not in rule["plans"]:
        raise AppError(403, "feature_not_in_plan", f"{FEATURES[key].label} is not part of your plan.")
    return rule


async def used(session: AsyncSession, user_id: uuid.UUID) -> dict[str, int]:
    rows = await session.execute(
        select(FeatureUse.feature, func.sum(FeatureUse.units))
        .where(FeatureUse.user_id == user_id, FeatureUse.created_at >= month_bounds()[0])
        .group_by(FeatureUse.feature)
    )
    return {k: int(n) for k, n in rows}


async def totals(session: AsyncSession) -> dict[str, dict[str, int]]:
    """Counted uses of every feature on the platform this month, and by how many people."""
    rows = await session.execute(
        select(FeatureUse.feature, func.sum(FeatureUse.units), func.count(FeatureUse.user_id.distinct()))
        .where(FeatureUse.created_at >= month_bounds()[0])
        .group_by(FeatureUse.feature)
    )
    return {k: {"used": int(n), "people": int(p)} for k, n, p in rows}


async def consume(session: AsyncSession, user: User, key: str, units: int = 1) -> None:
    """Count a use, or refuse it. Committed with the caller's transaction, which also holds the lock."""
    limit = (await check(session, user, key))["monthly_limit"]
    if limit is None or units <= 0:
        return
    await session.execute(text("select pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": f"feature:{user.id}:{key}"})
    spent = (await used(session, user.id)).get(key, 0)
    if spent + units > limit:
        f = FEATURES[key]
        raise AppError(
            429,
            "feature_quota_exceeded",
            f"This needs {units} of your {limit} {f.unit} for this month, and {max(limit - spent, 0)} are left.",
            {"feature": key, "limit": limit, "used": spent, "resets_at": month_bounds()[1].isoformat()},
        )
    session.add(FeatureUse(user_id=user.id, feature=key, units=units))


def feature(key: str) -> Callable[..., Awaitable[User]]:
    """Dependency: a Premium account whose plan includes this feature."""
    assert key in FEATURES

    async def allowed(user: PremiumUser, session: SessionDep) -> User:
        await check(session, user, key)
        return user

    return allowed
