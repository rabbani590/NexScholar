"""Changing plan or seats, and replacing the saved card.

`Subscription.pending_change` holds: plan_id, plan_code, plan_ref, seats, unit_amount_minor, requested_at,
effective_at (None for an immediate change that waits for payment) and payment_url. It is saved before the
provider is called, so an early webhook recognises the new price. service.sync puts it into force."""

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.billing import service
from app.modules.billing.errors import api_error
from app.modules.billing.models import Plan, Subscription
from app.modules.billing.providers import PROVIDERS
from app.modules.billing.providers.base import NotConfigured, ProviderError, SignatureError
from app.security import audit


@dataclass
class _Target:
    subscription: Subscription
    plan: Plan
    seats: int
    immediately: bool


async def _online(session: AsyncSession, user, wanted: uuid.UUID | None, statuses) -> Subscription:
    found = await service.find_manageable(session, user, wanted, statuses)
    if found.provider not in PROVIDERS or not found.provider_subscription_id:
        raise api_error(409, "no_online_payment", "This subscription is not paid online")
    return await service._locked(session, Subscription.id == found.id)


async def _target(session: AsyncSession, user, wanted: uuid.UUID | None, plan_code: str, seats: int | None) -> _Target:
    row = await _online(session, user, wanted, service.LIVE)
    if row.status != "active":
        raise api_error(409, "subscription_not_active", "Update your card first; the last payment failed")
    if row.cancel_at_period_end:
        raise api_error(409, "subscription_ending", "This subscription has been cancelled and is ending")
    if row.pending_change:
        raise api_error(409, "change_in_progress", "A change is already waiting. Undo it first.")
    current = await session.get(Plan, row.plan_id)
    plan = await session.scalar(select(Plan).where(Plan.code == plan_code, Plan.active))
    if plan is None and plan_code == current.code:
        plan = current  # changing only the seats of a plan that is no longer on sale
    if plan is None or plan.kind != current.kind:
        raise api_error(404, "plan_not_found", "This plan is not available")
    seats = seats or row.seats
    if row.institution_id is None and seats != 1:
        raise api_error(422, "invalid_seats", "A personal plan has one seat")
    same_plan = plan.id == row.plan_id
    if same_plan and seats == row.seats:
        raise api_error(409, "same_plan", "This is already the current plan")
    amount = row.unit_amount_minor if same_plan else plan.amount_minor
    if amount is None:
        raise api_error(409, "contact_sales", "This plan is sold by contract. Please contact us for a price.")
    if not same_plan and (plan.interval, plan.currency) != (row.interval, row.currency):
        raise api_error(
            409,
            "interval_change",
            "Monthly and yearly plans, or two currencies, cannot be switched directly. "
            "Cancel, then subscribe to the new plan when the paid period ends.",
        )
    if row.institution_id and seats < row.seats:
        from app.modules.institutions.service import lock, seats_used

        await lock(session, row.institution_id)
        others = await service.seat_capacity(session, row.institution_id) - row.seats
        used = await seats_used(session, row.institution_id)
        if used > others + seats:
            raise api_error(409, "seats_in_use", "More seats than this are in use. Free some first.", {"used": used})
    return _Target(row, plan, seats, amount * seats > row.unit_amount_minor * row.seats)


def _amount(target: _Target) -> int:
    row, plan = target.subscription, target.plan
    return row.unit_amount_minor if plan.id == row.plan_id else plan.amount_minor


async def preview(
    session: AsyncSession, user, wanted: uuid.UUID | None, plan_code: str, seats: int | None
) -> dict[str, Any]:
    target = await _target(session, user, wanted, plan_code, seats)
    row = target.subscription
    note = (
        "Starts now. The payment provider charges the difference for the rest of this period."
        if target.immediately
        else "Starts when the period you have paid for ends. Nothing is charged today."
    )
    return {
        "plan": target.plan,
        "seats": target.seats,
        "starts": "now" if target.immediately else "period_end",
        "effective_at": None if target.immediately else row.current_period_end,
        "currency": row.currency,
        "interval": row.interval,
        "current_total_minor": row.unit_amount_minor * row.seats,
        "new_total_minor": _amount(target) * target.seats,
        "note": note,
    }


async def change(
    session: AsyncSession, user, wanted: uuid.UUID | None, plan_code: str, seats: int | None
) -> Subscription:
    user_id = user.id
    target = await _target(session, user, wanted, plan_code, seats)
    row, plan = target.subscription, target.plan
    provider = PROVIDERS[row.provider]
    if not provider.configured:
        raise service.provider_failure(NotConfigured(provider.name))
    plan_ref = row.provider_plan_ref
    if plan.id != row.plan_id:
        plan_ref = (plan.provider_refs or {}).get(provider.name)
    if not plan_ref:
        raise api_error(503, "plan_not_configured", f"This plan has not been set up with {provider.name.title()} yet")
    row_id, provider_id, new_seats = row.id, row.provider_subscription_id, target.seats
    change_id = str(uuid.uuid4())
    pending = {
        "id": change_id,
        "plan_id": str(plan.id),
        "plan_code": plan.code,
        "plan_ref": plan_ref,
        "seats": new_seats,
        "unit_amount_minor": _amount(target),
        "requested_at": service.now().isoformat(),
        "effective_at": None if target.immediately else row.current_period_end.isoformat(),
        "payment_url": None,
    }
    row.pending_change = pending
    await audit(
        session,
        user_id,
        "billing.change_requested",
        str(row_id),
        {"plan": plan.code, "seats": new_seats, "starts": "now" if target.immediately else "period_end"},
    )
    await session.commit()
    try:
        url = await provider.change(
            provider_id,
            plan_ref=plan_ref,
            quantity=new_seats,
            immediately=target.immediately,
            reference=change_id,
        )
    except (ProviderError, NotConfigured) as exc:
        if isinstance(exc, ProviderError) and not exc.definite:
            # It may have worked. The next webhook or reconcile run finds out.
            raise api_error(
                502,
                "change_unconfirmed",
                "The payment provider did not confirm the change. Check your subscription in a few minutes "
                "before trying again.",
            ) from exc
        row = await service._locked(session, Subscription.id == row_id)
        if (row.pending_change or {}).get("id") == change_id:
            row.pending_change = None
        await session.commit()
        if isinstance(exc, NotConfigured):
            raise service.provider_failure(exc) from exc
        raise api_error(
            409, "change_refused", "The payment provider refused this change.", {"reason": str(exc)}
        ) from exc
    row = await service._locked(session, Subscription.id == row_id)
    if url and (row.pending_change or {}).get("id") == change_id:
        row.pending_change = {**row.pending_change, "payment_url": url}
        await session.flush()
    await _sync_quietly(session, row)
    await session.commit()
    return row


async def _sync_quietly(session: AsyncSession, row: Subscription) -> None:
    """The provider already accepted the request, so a failed read is not an error for the person."""
    try:
        await service.sync(session, row)
    except (ProviderError, NotConfigured) as exc:
        service.log.warning("could not read %s back: %s", row.id, exc)


async def undo(session: AsyncSession, user, wanted: uuid.UUID | None) -> Subscription:
    user_id = user.id
    row = await _online(session, user, wanted, service.LIVE)
    if not row.pending_change:
        raise api_error(409, "nothing_to_undo", "There is no waiting change")
    provider = PROVIDERS[row.provider]
    try:
        # Read first: the change may have gone through meanwhile, and then there is nothing to undo.
        await service.sync(session, row)
        if row.pending_change:
            await provider.cancel_change(
                row.provider_subscription_id, plan_ref=row.provider_plan_ref, quantity=row.seats
            )
            row.pending_change = None
            await audit(session, user_id, "billing.change_undone", str(row.id))
    except (ProviderError, NotConfigured) as exc:
        await session.rollback()
        raise service.provider_failure(exc) from exc
    await session.commit()
    return row


async def start_card_update(
    session: AsyncSession, user, wanted: uuid.UUID | None
) -> tuple[Subscription, dict[str, Any]]:
    row = await _online(session, user, wanted, ("active", "past_due", "unpaid"))
    try:
        payload = await PROVIDERS[row.provider].start_card_update(row.provider_subscription_id, reference=str(row.id))
    except (ProviderError, NotConfigured) as exc:
        raise service.provider_failure(exc) from exc
    return row, payload


async def finish_card_update(session: AsyncSession, user, wanted: uuid.UUID, session_id: str | None) -> Subscription:
    user_id = user.id
    row = await _online(session, user, wanted, ("active", "past_due", "unpaid"))
    try:
        await PROVIDERS[row.provider].finish_card_update(
            row.provider_subscription_id, reference=str(row.id), session_id=session_id
        )
    except SignatureError as exc:
        raise api_error(400, "card_not_confirmed", "The new card could not be confirmed") from exc
    except (ProviderError, NotConfigured) as exc:
        raise service.provider_failure(exc) from exc
    await _sync_quietly(session, row)
    await audit(session, user_id, "billing.card_updated", str(row.id))
    await session.commit()
    return row
