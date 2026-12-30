import uuid
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError, NotFound
from app.models import User, UserSession
from app.modules.admin.integrations import get_provider_secret as get_provider_secret  # for other modules
from app.modules.admin.models import AdminSetting
from app.modules.admin.usage_source import month_start, usage_rows, usage_total
from app.modules.billing import service as billing
from app.modules.billing.config import billing_settings
from app.modules.billing.models import BudgetOverride, Payment, Plan, Refund, Subscription, WebhookEvent
from app.modules.institutions.models import Institution
from app.modules.registry import load
from app.security import audit

DEFAULTS: dict[str, Any] = {
    "ai.alert_threshold_pct": 80,
    "ai.models": {"default": None, "allowed": [], "by_skill": {}},
    "skills.disabled": [],
}
DAYS_PER_MONTH = Decimal("30.4375")


# ---------------------------------------------------------------- settings other modules read


async def get_setting(session: AsyncSession, key: str) -> Any:
    row = await session.get(AdminSetting, key, populate_existing=True)
    return row.value if row else DEFAULTS.get(key)


async def set_setting(session: AsyncSession, actor_id: uuid.UUID, key: str, value: Any) -> None:
    await session.execute(
        insert(AdminSetting)
        .values(key=key, value=value)
        .on_conflict_do_update(index_elements=["key"], set_={"value": value, "updated_at": func.now()})
    )
    await audit(session, actor_id, "admin.setting_changed", key, {"value": value})
    await session.commit()


async def default_budget(session: AsyncSession) -> Decimal:
    value = await get_setting(session, "ai.default_budget_usd")
    return billing_settings.ai_monthly_budget_usd if value is None else Decimal(str(value))


async def disabled_skills(session: AsyncSession) -> set[str]:
    return set(await get_setting(session, "skills.disabled"))


async def is_skill_enabled(session: AsyncSession, skill_id: str) -> bool:
    return skill_id not in await disabled_skills(session)


async def model_config(session: AsyncSession) -> dict[str, Any]:
    return await get_setting(session, "ai.models")


# ---------------------------------------------------------------- dashboard


def _monthly_minor(s: Subscription) -> Decimal:
    if s.provider == "contract":
        days = max((s.current_period_end - s.current_period_start).days, 1)
        return Decimal(s.unit_amount_minor) / max(Decimal(days) / DAYS_PER_MONTH, Decimal(1))
    return Decimal(s.unit_amount_minor * s.seats) / (12 if s.interval == "year" else 1)


async def _by_currency(session: AsyncSession, column, *where) -> list[dict[str, Any]]:
    table = column.class_
    rows = await session.execute(select(table.currency, func.sum(column)).where(*where).group_by(table.currency))
    return [{"currency": c, "amount_minor": int(a)} for c, a in rows]


async def metrics(session: AsyncSession) -> dict[str, Any]:
    now = datetime.now(UTC)
    since = month_start(now)
    count = func.count

    roles = dict((await session.execute(select(User.role, count(User.id)).group_by(User.role))).all())
    live = list(await session.scalars(select(Subscription).where(billing.entitled())))
    mrr: dict[str, Decimal] = {}
    for s in live:
        # Someone who has already cancelled is not recurring revenue any more.
        if s.unit_amount_minor and s.status == "active" and not s.cancel_at_period_end:
            mrr[s.currency] = mrr.get(s.currency, Decimal(0)) + _monthly_minor(s)
    plans = {p.id: p for p in await billing.list_plans(session, include_inactive=True)}
    by_plan: dict[str, int] = {}
    for s in live:
        by_plan[plans[s.plan_id].code] = by_plan.get(plans[s.plan_id].code, 0) + 1

    total = await usage_total(session, since, now)
    ai: dict[str, Any] = {"available": total is not None}
    if total is not None:
        by_user = await usage_rows(session, since, now, "user_id") or []
        by_user.sort(key=lambda r: -r["cost_usd"])
        spenders = [r for r in by_user if r["key"]]
        alerts = await cost_alerts(session, spenders)
        names = await _emails(session, [r["key"] for r in spenders[:10]])
        ai |= {
            **total,
            "cost_per_user_usd": round(total["cost_usd"] / len(spenders), 4) if spenders else 0.0,
            "users_with_usage": len(spenders),
            "by_model": await usage_rows(session, since, now, "model"),
            "by_skill": await usage_rows(session, since, now, "skill_id"),
            "top_users": [{**r, "email": names.get(r["key"])} for r in spenders[:10]],
            "cost_alerts": alerts,
        }

    documents = load("documents", "service")
    storage = None
    if documents is not None and hasattr(documents, "storage_totals"):
        storage = await documents.storage_totals(session)

    async def tally(model, *where) -> int:
        return int(await session.scalar(select(count()).select_from(model).where(*where)) or 0)

    return {
        "generated_at": now,
        "period_start": since,
        "users": {
            "total": sum(roles.values()),
            "by_role": roles,
            "suspended": await tally(User, User.is_active.is_(False)),
            "new_this_month": await tally(User, User.created_at >= since),
        },
        "subscriptions": {
            "active": len(live),
            "by_plan": by_plan,
            "past_due": await tally(Subscription, Subscription.status.in_(("past_due", "unpaid"))),
            "ending_at_period_end": sum(1 for s in live if s.cancel_at_period_end),
            "cancelled_this_month": await tally(
                Subscription, Subscription.cancelled_at >= since, Subscription.current_period_end.is_not(None)
            ),
        },
        "mrr": [
            {"currency": c, "amount_minor": int(a.quantize(Decimal(1), ROUND_HALF_UP))} for c, a in sorted(mrr.items())
        ],
        "payments": {
            "received_this_month": await _by_currency(
                session, Payment.amount_minor, Payment.status == "paid", Payment.paid_at >= since
            ),
            "refunded_this_month": await _by_currency(
                session, Refund.amount_minor, Refund.status == "succeeded", Refund.created_at >= since
            ),
            "failed_this_month": await tally(Payment, Payment.status == "failed", Payment.created_at >= since),
            "refunds_needing_attention": await tally(Refund, Refund.status.in_(("unknown", "requested"))),
            "unmatched_webhooks": await tally(
                WebhookEvent,
                WebhookEvent.status.in_(("unmatched", "mismatch")),
                WebhookEvent.created_at >= since,
            ),
            "providers": {
                n: {"payments": p.configured, "webhooks": p.webhook_configured} for n, p in billing.PROVIDERS.items()
            },
        },
        "ai": ai,
        "storage": {"available": storage is not None, **(storage or {})},
        "institutions": {
            "total": await tally(Institution),
            "active": await tally(Institution, Institution.active),
            "seats": sum(s.seats for s in live if s.institution_id),
        },
    }


async def _emails(session: AsyncSession, ids: list[str]) -> dict[str, str]:
    rows = await session.execute(select(User.id, User.email).where(User.id.in_([uuid.UUID(i) for i in ids])))
    return {str(i): e for i, e in rows}


async def cost_alerts(session: AsyncSession, spenders: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """People at or above the alert threshold of their own budget."""
    threshold = float(await get_setting(session, "ai.alert_threshold_pct")) / 100
    found = []
    # Spenders come sorted, so everyone below the smallest possible trigger can be skipped.
    smallest = [
        await default_budget(session),
        await session.scalar(select(func.min(Plan.ai_budget_usd))),
        await session.scalar(select(func.min(BudgetOverride.ai_budget_usd))),
    ]
    floor = float(min(b for b in smallest if b is not None)) * threshold
    for row in spenders:
        if row["cost_usd"] < floor or len(found) >= 50:
            break
        budget = float(await billing.budget_for(session, uuid.UUID(row["key"])))
        if row["cost_usd"] >= budget * threshold:
            found.append({"user_id": row["key"], "cost_usd": row["cost_usd"], "budget_usd": budget})
    names = await _emails(session, [f["user_id"] for f in found])
    return [{**f, "email": names.get(f["user_id"])} for f in found]


# ---------------------------------------------------------------- users


def is_super(user: User) -> bool:
    return user.role == "admin" and user.is_super_admin


async def update_user(session: AsyncSession, actor: User, user_id: uuid.UUID, changes: dict[str, Any]) -> User:
    # Serialises administrator changes, so two admins cannot demote each other at the same moment.
    await billing._lock(session, "admin-users")
    await session.refresh(actor)
    if actor.role != "admin" or not actor.is_active:
        raise AppError(403, "forbidden", "Your account does not have access to this.")
    user = await session.scalar(select(User).where(User.id == user_id).with_for_update())
    if user is None:
        raise NotFound("User")
    if user.id == actor.id:
        raise AppError(409, "own_account", "You cannot change your own role or suspend yourself")
    role = changes.get("role") or user.role
    if "admin" in (role, user.role) and not is_super(actor):
        raise AppError(403, "super_admin_required", "Only a super admin can manage administrators.")
    active = user.is_active if changes.get("is_active") is None else changes["is_active"]
    super_admin = is_super(user) if changes.get("is_super_admin") is None else changes["is_super_admin"]
    if changes.get("is_super_admin") and role != "admin":
        raise AppError(422, "admin_role_required", "Only an administrator can become a super admin")
    super_admin = super_admin and role == "admin"
    before = {"role": user.role, "is_active": user.is_active, "is_super_admin": is_super(user)}
    after = {"role": role, "is_active": active, "is_super_admin": super_admin}
    user.role, user.is_active, user.is_super_admin = role, active, super_admin
    if before != after:
        await session.execute(delete(UserSession).where(UserSession.user_id == user.id))
        await audit(
            session,
            actor.id,
            "admin.user_updated",
            str(user.id),
            {"before": before, "after": after},
        )
    await session.commit()
    return user


async def set_override(
    session: AsyncSession, actor_id: uuid.UUID, user_id: uuid.UUID, amount: Decimal, reason: str
) -> None:
    if await session.get(User, user_id) is None:
        raise NotFound("User")
    values = {"ai_budget_usd": amount, "reason": reason}
    await session.execute(
        insert(BudgetOverride)
        .values(user_id=user_id, **values)
        .on_conflict_do_update(index_elements=["user_id"], set_={**values, "updated_at": func.now()})
    )
    await audit(
        session,
        actor_id,
        "admin.budget_override_set",
        str(user_id),
        {"ai_budget_usd": str(amount), "reason": reason},
    )
    await session.commit()


# ---------------------------------------------------------------- contracts and complimentary access


async def create_contract(
    session: AsyncSession,
    actor_id: uuid.UUID,
    *,
    user_id: uuid.UUID | None,
    institution_id: uuid.UUID | None,
    plan: Plan,
    seats: int,
    amount_minor: int,
    currency: str,
    starts_at: datetime,
    ends_at: datetime,
    reference: str,
) -> Subscription:
    if ends_at <= starts_at or ends_at <= datetime.now(UTC):
        raise AppError(422, "invalid_period", "The end date must be in the future and after the start date")
    await billing._lock(session, str(institution_id or user_id))
    owner = (
        Subscription.institution_id == institution_id
        if institution_id
        else and_(Subscription.user_id == user_id, Subscription.institution_id.is_(None))
    )
    overlapping = await session.scalar(
        select(Subscription.id)
        .where(
            owner,
            or_(
                and_(Subscription.provider != "contract", Subscription.status.in_(billing.LIVE)),
                and_(
                    Subscription.provider == "contract",
                    Subscription.status == "active",
                    Subscription.current_period_start < ends_at,
                    Subscription.current_period_end > starts_at,
                ),
            ),
        )
        .limit(1)
    )
    if overlapping:
        raise AppError(409, "already_subscribed", "There is already a subscription covering part of this period")
    row = Subscription(
        id=uuid.uuid4(),
        user_id=user_id,
        institution_id=institution_id,
        plan_id=plan.id,
        provider="contract",
        status="active",
        seats=seats,
        unit_amount_minor=amount_minor,
        currency=currency,
        interval=plan.interval,
        current_period_start=starts_at,
        current_period_end=ends_at,
        contract_reference=reference,
    )
    session.add(row)
    await audit(
        session,
        actor_id,
        "admin.contract_created",
        str(row.id),
        {
            "institution": str(institution_id or ""),
            "user": str(user_id or ""),
            "seats": seats,
            "amount_minor": amount_minor,
            "currency": currency,
            "ends_at": ends_at.isoformat(),
            "reference": reference,
        },
    )
    await session.commit()
    return row
