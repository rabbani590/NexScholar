import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.answers import Answer, says
from app.db import get_session
from app.deps import current_user
from app.modules.billing import changes, service
from app.modules.billing.errors import api_error
from app.modules.billing.models import Payment, Plan, Subscription
from app.modules.billing.providers import PROVIDERS
from app.modules.billing.providers.base import NotConfigured, SignatureError
from app.modules.billing.schemas import (
    CancelIn,
    CardConfirmIn,
    ChangeIn,
    ChangeOut,
    ChangePreview,
    CheckoutIn,
    CheckoutOut,
    PaymentList,
    PlanOut,
    PlansOut,
    ProviderOut,
    SubscriptionOut,
    SubscriptionState,
    VerifyIn,
)


class WebhookOut(Answer):
    status: str


router = APIRouter(prefix="/billing", tags=["billing"])
MAX_WEBHOOK_BYTES = 1_000_000


@router.get("/plans", response_model=PlansOut)
async def plans(session: AsyncSession = Depends(get_session)):
    items = [PlanOut.model_validate(p) for p in await service.list_plans(session)]
    return PlansOut(
        items=items,
        total=len(items),
        providers=[ProviderOut(name=p.name, configured=p.configured) for p in PROVIDERS.values()],
    )


@router.post("/checkout", response_model=CheckoutOut, status_code=201)
async def checkout(data: CheckoutIn, user=Depends(current_user), session: AsyncSession = Depends(get_session)):
    subscription = await service.start_checkout(
        session,
        user,
        plan_code=data.plan_code,
        provider_name=data.provider,
        institution_id=data.institution_id,
        seats=data.seats,
    )
    return CheckoutOut(
        subscription_id=subscription.id,
        provider=subscription.provider,
        checkout=subscription.checkout_payload or {},
    )


async def _state(session: AsyncSession, user_id: uuid.UUID) -> SubscriptionState:
    active = await service.entitling_subscription(session, user_id)
    rank = case((Subscription.status.in_(service.LIVE), 0), (Subscription.status == "pending", 1), else_=2)
    shown = active or await session.scalar(
        select(Subscription)
        .where(Subscription.user_id == user_id, Subscription.institution_id.is_(None))
        .order_by(rank, Subscription.created_at.desc())
        .limit(1)
    )
    plan = await session.get(Plan, shown.plan_id) if shown else None
    return SubscriptionState(
        premium=active is not None,
        source=None if active is None else ("institution" if active.institution_id else "personal"),
        subscription=SubscriptionOut.model_validate(shown) if shown else None,
        plan=PlanOut.model_validate(plan) if plan else None,
        ai_budget_usd=float(await service.budget_for(session, user_id)),
    )


@router.post("/verify", response_model=SubscriptionState)
async def verify(data: VerifyIn, user=Depends(current_user), session: AsyncSession = Depends(get_session)):
    """Premium turns on only when the provider itself reports the subscription as active."""
    user_id = user.id
    await service.verify_checkout(session, user, data.subscription_id, data.model_dump(exclude={"subscription_id"}))
    return await _state(session, user_id)


@router.get("/subscription", response_model=SubscriptionState)
async def subscription(user=Depends(current_user), session: AsyncSession = Depends(get_session)):
    return await _state(session, user.id)


@router.get("/payments", response_model=PaymentList)
async def payments(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user=Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    mine = (Payment.user_id == user.id, Payment.institution_id.is_(None))
    rows = await session.scalars(
        select(Payment).where(*mine).order_by(Payment.created_at.desc()).limit(limit).offset(offset)
    )
    return {"items": list(rows), "total": await session.scalar(select(func.count(Payment.id)).where(*mine))}


@router.post("/cancel", response_model=SubscriptionOut)
async def cancel(
    data: CancelIn | None = None, user=Depends(current_user), session: AsyncSession = Depends(get_session)
):
    """Stops renewal. Access continues to the end of the period already paid for."""
    found = await service.find_manageable(
        session, user, data.subscription_id if data else None, (*service.LIVE, "pending")
    )
    return await service.cancel(session, found.id, user.id)


@router.post("/change-plan/preview", response_model=ChangePreview)
async def preview_change(data: ChangeIn, user=Depends(current_user), session: AsyncSession = Depends(get_session)):
    """What the change would do. Nothing is changed or charged."""
    return await changes.preview(session, user, data.subscription_id, data.plan_code, data.seats)


@router.post("/change-plan", response_model=ChangeOut)
async def change_plan(data: ChangeIn, user=Depends(current_user), session: AsyncSession = Depends(get_session)):
    """A dearer plan starts now and the provider charges the prorated difference. A cheaper one starts
    when the paid period ends. If `payment_url` is set, the person must finish paying there."""
    row = await changes.change(session, user, data.subscription_id, data.plan_code, data.seats)
    return ChangeOut(
        subscription=SubscriptionOut.model_validate(row),
        payment_url=(row.pending_change or {}).get("payment_url"),
    )


@router.post("/change-plan/undo", response_model=SubscriptionOut)
async def undo_change(
    data: CancelIn | None = None, user=Depends(current_user), session: AsyncSession = Depends(get_session)
):
    """Drop a change that has not started yet."""
    return await changes.undo(session, user, data.subscription_id if data else None)


@router.post("/payment-method", response_model=CheckoutOut)
async def payment_method(
    data: CancelIn | None = None, user=Depends(current_user), session: AsyncSession = Depends(get_session)
):
    """Opens the provider's own card page. Card details never reach NexScholar."""
    row, payload = await changes.start_card_update(session, user, data.subscription_id if data else None)
    return CheckoutOut(subscription_id=row.id, provider=row.provider, checkout=payload)


@router.post("/payment-method/confirm", response_model=SubscriptionOut)
async def confirm_payment_method(
    data: CardConfirmIn, user=Depends(current_user), session: AsyncSession = Depends(get_session)
):
    """Call when the person comes back from the card page."""
    return await changes.finish_card_update(session, user, data.subscription_id, data.session_id)


@router.post("/webhooks/{provider}", responses=says(WebhookOut))
async def webhook(
    provider: Literal["razorpay", "stripe"], request: Request, session: AsyncSession = Depends(get_session)
):
    """Called by the payment provider. Authenticated by signature, so it needs no session or CSRF token."""
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_WEBHOOK_BYTES:
            raise api_error(413, "too_large", "Webhook body is too large")
    try:
        outcome = await service.handle_webhook(session, PROVIDERS[provider], request.headers, body)
    except NotConfigured as exc:
        raise api_error(503, "payments_not_configured", "Webhooks for this provider are not configured") from exc
    except SignatureError as exc:
        raise api_error(400, "invalid_signature", "The webhook signature is not valid") from exc
    except service.ProviderError as exc:
        await session.rollback()
        raise service.provider_failure(exc) from exc  # non-2xx makes the provider deliver again
    return {"status": outcome}
