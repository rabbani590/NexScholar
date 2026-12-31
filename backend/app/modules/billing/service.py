"""Subscriptions, payments and entitlement. The provider is the source of truth: a browser message or a
webhook only tells us to look, and the state we store is always read back from the provider."""

import logging
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import and_, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.lifecycle import on_user_delete
from app.modules.billing.config import billing_settings as cfg
from app.modules.billing.errors import api_error
from app.modules.billing.models import BudgetOverride, Payment, Plan, Refund, Subscription, WebhookEvent
from app.modules.billing.providers import PROVIDERS
from app.modules.billing.providers.base import (
    NotConfigured,
    PaymentProvider,
    ProviderError,
    ProviderEvent,
    ProviderPayment,
    ProviderRefund,
    ProviderSubscription,
    SignatureError,
    Unsupported,
)
from app.security import audit

log = logging.getLogger("nexscholar.billing")
LIVE = ("active", "past_due", "unpaid", "paused")  # the provider may still charge for these
FINAL = ("cancelled", "expired")

DEFAULT_PLANS: list[dict[str, Any]] = [
    dict(
        code="premium_researcher",
        name="Premium Researcher",
        kind="individual",
        amount_minor=15000,
        currency="USD",
        interval="month",
        ai_budget_usd=Decimal("30"),
        description="The complete NexScholar research workspace for one researcher.",
        features=[
            "All 34 research skills",
            "Eight research disciplines",
            "AI research assistant",
            "Literature review intelligence",
            "Research paper analysis",
            "Research methodology",
            "Statistical analysis",
            "Systematic review",
            "Meta-analysis",
            "Qualitative analysis",
            "Citation verification",
            "Thesis development",
            "Research project management",
            "Document intelligence",
            "Evidence traceability",
            "Research exports",
            "Persistent project history",
            "Multi-Paper Analysis",
            "Research Knowledge Graph",
            "Research Gap Discovery",
            "AI Research Team",
            "Thesis Studio",
            "Supervisor and team collaboration",
            "PhD Journey Planner",
            "Journal Finder",
            "Proposal Builder",
            "Viva Simulator",
            "Reproducibility Lab",
            "Evidence Intelligence",
            "Research Health",
            "Research Alerts",
            "Monthly AI usage allowance",
        ],
    ),
    dict(
        code="institutional",
        name="Institutional",
        kind="institution",
        amount_minor=None,
        currency="USD",
        interval="year",
        ai_budget_usd=Decimal("30"),
        description="Annual contract for a university or department, priced to its size.",
        features=[
            "Everything in Premium Researcher for each seat",
            "Department accounts",
            "Student, faculty and supervisor accounts",
            "Seat allocation",
            "Centralised billing",
            "Institutional reporting",
            "Annual contract with custom pricing",
        ],
    ),
]


def now() -> datetime:
    return datetime.now(UTC)


# ---------------------------------------------------------------- plans


async def ensure_default_plans(session: AsyncSession) -> None:
    for plan in DEFAULT_PLANS:
        await session.execute(
            insert(Plan)
            .values(id=uuid.uuid4(), provider_refs={}, active=True, **plan)
            .on_conflict_do_nothing(index_elements=["code"])
        )
    await session.commit()


async def list_plans(session: AsyncSession, *, include_inactive: bool = False) -> list[Plan]:
    if not await session.scalar(select(func.count()).select_from(Plan)):
        await ensure_default_plans(session)
    query = select(Plan).order_by(Plan.kind, Plan.amount_minor.nulls_last())
    return list(await session.scalars(query if include_inactive else query.where(Plan.active)))


# ---------------------------------------------------------------- entitlement


def entitled(at: datetime | None = None):
    """SQL condition: this subscription gives access now."""
    at = at or now()
    grace = at - timedelta(days=cfg.billing_grace_days)
    end = Subscription.current_period_end
    return or_(
        and_(
            Subscription.status == "active",
            Subscription.provider == "contract",
            end > at,
            Subscription.current_period_start <= at,
        ),
        # Grace covers a renewal whose webhook is late, not a subscription that was cancelled.
        and_(
            Subscription.status == "active",
            Subscription.provider != "contract",
            or_(end > at, and_(end > grace, Subscription.cancel_at_period_end.is_(False))),
        ),
        and_(Subscription.status == "past_due", Subscription.past_due_since > grace),
        # Cancelled at the end of a paid period: the paid time is still theirs.
        and_(Subscription.status == "cancelled", Subscription.cancel_at_period_end, end > at),
    )


def _seat_subscriptions(user_id: uuid.UUID):
    from app.modules.institutions.models import Institution, Membership

    return (
        select(Subscription)
        .join(Institution, Institution.id == Subscription.institution_id)
        .join(Membership, Membership.institution_id == Institution.id)
        .where(
            Membership.user_id == user_id,
            Membership.status == "active",
            Membership.has_seat,
            Institution.active,
            entitled(),
        )
    )


async def entitling_subscription(session: AsyncSession, user_id: uuid.UUID) -> Subscription | None:
    own = select(Subscription).where(Subscription.user_id == user_id, Subscription.institution_id.is_(None), entitled())
    for query in (own, _seat_subscriptions(user_id)):
        found = await session.scalar(query.order_by(Subscription.current_period_end.desc()).limit(1))
        if found:
            return found
    return None


async def has_premium(session: AsyncSession, user_id: uuid.UUID) -> bool:
    return await entitling_subscription(session, user_id) is not None


async def budget_for(session: AsyncSession, user_id: uuid.UUID) -> Decimal:
    """Monthly AI budget in USD: personal override, then plan, then the configured default."""
    override = await session.get(BudgetOverride, user_id)
    if override:
        return override.ai_budget_usd
    subscription = await entitling_subscription(session, user_id)
    if subscription:
        plan = await session.get(Plan, subscription.plan_id)
        if plan:
            return plan.ai_budget_usd
    from app.modules.admin.service import default_budget

    return await default_budget(session)


async def seat_capacity(session: AsyncSession, institution_id: uuid.UUID) -> int:
    return int(
        await session.scalar(
            select(func.coalesce(func.sum(Subscription.seats), 0)).where(
                Subscription.institution_id == institution_id, entitled()
            )
        )
        or 0
    )


# ---------------------------------------------------------------- checkout


async def _lock(session: AsyncSession, key: str) -> None:
    await session.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": f"billing:{key}"})


def _provider(name: str) -> PaymentProvider:
    provider = PROVIDERS.get(name)
    if provider is None:
        raise api_error(422, "unknown_provider", "Unknown payment provider")
    if not provider.configured:
        raise api_error(503, "payments_not_configured", f"Payments through {name.title()} are not configured yet")
    return provider


def provider_failure(exc: Exception):
    if isinstance(exc, NotConfigured):
        return api_error(503, "payments_not_configured", "This payment provider is not configured yet")
    if isinstance(exc, Unsupported):
        return api_error(409, "not_supported", str(exc))
    log.warning("payment provider error: %s", exc)
    return api_error(
        502,
        "payment_provider_error",
        "The payment provider could not complete the request. Please try again shortly.",
    )


async def start_checkout(
    session: AsyncSession,
    user,
    *,
    plan_code: str,
    provider_name: str | None,
    institution_id: uuid.UUID | None,
    seats: int,
    phone: str | None = None,
) -> Subscription:
    if not user.email_verified:
        raise api_error(403, "email_not_verified", "Verify your email address before subscribing")
    provider = _provider(provider_name or cfg.billing_default_provider)
    await list_plans(session)
    plan = await session.scalar(select(Plan).where(Plan.code == plan_code, Plan.active))
    if plan is None:
        raise api_error(404, "plan_not_found", "This plan is not available")
    if (plan.kind == "institution") != (institution_id is not None):
        raise api_error(
            422, "wrong_plan_kind", "Institution plans need an institution, personal plans must not have one"
        )
    if institution_id:
        from app.modules.institutions.service import require_institution_admin

        await require_institution_admin(session, user, institution_id)
    elif seats != 1:
        raise api_error(422, "invalid_seats", "A personal plan has one seat")
    if plan.amount_minor is None:
        raise api_error(409, "contact_sales", "This plan is sold by contract. Please contact us for a price.")
    plan_ref = (plan.provider_refs or {}).get(provider.name)
    if not plan_ref:
        raise api_error(503, "plan_not_configured", f"This plan has not been set up with {provider.name.title()} yet")

    await _lock(session, str(institution_id or user.id))
    owner = (
        Subscription.institution_id == institution_id
        if institution_id
        else and_(Subscription.user_id == user.id, Subscription.institution_id.is_(None))
    )
    if await session.scalar(
        select(Subscription.id)
        .where(owner, or_(entitled(), and_(Subscription.status.in_(LIVE), Subscription.provider != "contract")))
        .limit(1)
    ):
        raise api_error(409, "already_subscribed", "There is already a subscription for this account")

    pending = list(await session.scalars(select(Subscription).where(owner, Subscription.status == "pending")))
    for old in pending:
        fresh = old.checkout_expires_at is None or old.checkout_expires_at > now() + timedelta(minutes=5)
        if (
            fresh
            and old.checkout_payload
            and old.provider == provider.name
            and old.seats == seats
            and old.provider_plan_ref == plan_ref
        ):
            return old
        try:
            await PROVIDERS[old.provider].abandon_checkout(
                subscription_id=old.provider_subscription_id, session_id=old.provider_session_id
            )
        except (ProviderError, NotConfigured) as exc:
            log.warning("could not close earlier checkout %s: %s", old.id, exc)
            raise api_error(
                409,
                "checkout_in_progress",
                "An earlier payment is still being processed. Please wait a few minutes and check your subscription.",
            ) from exc
        old.status, old.checkout_payload = "expired", None

    subscription = Subscription(
        id=uuid.uuid4(),
        user_id=user.id,
        institution_id=institution_id,
        plan_id=plan.id,
        provider=provider.name,
        provider_plan_ref=plan_ref,
        status="pending",
        seats=seats,
        unit_amount_minor=plan.amount_minor,
        currency=plan.currency,
        interval=plan.interval,
    )
    try:
        result = await provider.create_checkout(
            plan_ref=plan_ref,
            plan_name=plan.name,
            quantity=seats,
            interval=plan.interval,
            reference=str(subscription.id),
            email=user.email,
            customer_name=user.name or "",
            phone=phone,
        )
    except (ProviderError, NotConfigured) as exc:
        await session.rollback()
        raise provider_failure(exc) from exc
    subscription.provider_subscription_id = result.subscription_id
    subscription.provider_session_id = result.session_id
    subscription.checkout_payload = result.client_payload
    subscription.checkout_expires_at = result.expires_at
    session.add(subscription)
    await audit(
        session,
        user.id,
        "billing.checkout_started",
        str(subscription.id),
        {"plan": plan.code, "provider": provider.name, "seats": seats},
    )
    await session.commit()
    return subscription


# ---------------------------------------------------------------- state from the provider


async def _locked(session: AsyncSession, *where) -> Subscription | None:
    return await session.scalar(
        select(Subscription).where(*where).with_for_update().execution_options(populate_existing=True)
    )


def _accept_terms(subscription: Subscription, state: ProviderSubscription) -> bool:
    """Compare the provider's price and quantity with ours, putting a requested change into force when due."""
    change = subscription.pending_change
    if not change:
        if state.plan_ref != subscription.provider_plan_ref:
            return False
        subscription.seats = state.quantity
        return True
    due = datetime.fromisoformat(change["effective_at"]) if change["effective_at"] else None
    if (state.plan_ref, state.quantity) == (change["plan_ref"], change["seats"]):
        if state.status not in FINAL and (due is None or (state.period_start and state.period_start >= due)):
            subscription.plan_id = uuid.UUID(change["plan_id"])
            subscription.provider_plan_ref = change["plan_ref"]
            subscription.seats = change["seats"]
            subscription.unit_amount_minor = change["unit_amount_minor"]
            subscription.pending_change = None
        return True  # a downgrade already set at the provider: the better plan stays until the period ends
    if state.plan_ref != subscription.provider_plan_ref:
        return False
    # Still on the old terms. Give up on a change that the provider no longer knows about.
    limit = (due or datetime.fromisoformat(change["requested_at"])) + timedelta(days=1)
    if now() > limit and not state.change_waiting:
        subscription.pending_change = None
    return True


async def sync(session: AsyncSession, subscription: Subscription) -> None:
    """Copy the provider's current state. The caller holds the row lock, so events cannot interleave."""
    provider = PROVIDERS[subscription.provider]
    state = await provider.fetch_subscription(subscription.provider_subscription_id)
    if not _accept_terms(subscription, state):
        # A different price would mean access for an amount we did not agree to.
        log.error("subscription %s has unexpected plan %s", subscription.id, state.plan_ref)
        raise api_error(409, "plan_mismatch", "The payment does not match the selected plan. Please contact support.")
    subscription.current_period_start = state.period_start or subscription.current_period_start
    subscription.current_period_end = state.period_end or subscription.current_period_end
    if state.cancel_at_period_end is not None and state.status not in FINAL:
        subscription.cancel_at_period_end = state.cancel_at_period_end
    if state.ended_by_customer and subscription.status not in FINAL:
        subscription.cancel_at_period_end = True
    if state.status == "past_due":
        subscription.past_due_since = subscription.past_due_since or now()
    elif state.status == "active":
        subscription.past_due_since = None
    if state.status in FINAL:
        subscription.pending_change = None
    if state.status == "cancelled" and subscription.cancelled_at is None:
        subscription.cancelled_at = now()
    if state.status != "pending":
        subscription.checkout_payload = None
    subscription.status = state.status


async def record_payment(session: AsyncSession, subscription: Subscription, payment: ProviderPayment) -> None:
    values = dict(
        refund_ref=payment.refund_ref,
        amount_minor=payment.amount_minor,
        currency=payment.currency,
        status=payment.status,
        paid_at=payment.paid_at or (now() if payment.status == "paid" else None),
    )
    statement = insert(Payment).values(
        id=uuid.uuid4(),
        subscription_id=subscription.id,
        user_id=subscription.user_id,
        institution_id=subscription.institution_id,
        provider=subscription.provider,
        provider_payment_id=payment.id,
        **values,
    )
    # A failed attempt may later be paid; a paid one never goes back to failed.
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=["provider", "provider_payment_id"],
            set_={**values, "updated_at": func.now()},
            where=and_(Payment.status == "failed", statement.excluded.status == "paid"),
        )
    )


async def verify_checkout(
    session: AsyncSession, user, subscription_id: uuid.UUID, proof: dict[str, str | None]
) -> Subscription:
    user_id = user.id  # read now: a rollback below expires the object
    subscription = await _locked(session, Subscription.id == subscription_id, Subscription.user_id == user_id)
    if subscription is None or subscription.provider not in PROVIDERS:
        raise api_error(404, "subscription_not_found", "Subscription not found")
    provider = PROVIDERS[subscription.provider]
    try:
        provider_id, payments = await provider.verify_checkout(
            subscription_id=subscription.provider_subscription_id,
            session_id=subscription.provider_session_id,
            reference=str(subscription.id),
            proof=proof,
        )
        subscription.provider_subscription_id = subscription.provider_subscription_id or provider_id
        await sync(session, subscription)
    except SignatureError as exc:
        await session.rollback()
        await audit(session, user_id, "billing.verification_failed", str(subscription_id), {"reason": str(exc)})
        await session.commit()
        raise api_error(400, "payment_not_verified", "This payment could not be verified") from exc
    except (ProviderError, NotConfigured) as exc:
        await session.rollback()
        raise provider_failure(exc) from exc
    for payment in payments:
        await record_payment(session, subscription, payment)
    await audit(session, user_id, "billing.payment_verified", str(subscription.id), {"status": subscription.status})
    await session.commit()
    return subscription


async def handle_webhook(session: AsyncSession, provider: PaymentProvider, headers, body: bytes) -> str:
    """Returns the outcome. Any exception rolls everything back, so the provider's retry starts clean."""
    event = provider.parse_webhook(headers, body)
    inserted = await session.scalar(
        insert(WebhookEvent)
        .values(id=uuid.uuid4(), provider=provider.name, event_id=event.id, type=event.type, status="processed")
        .on_conflict_do_nothing(index_elements=["provider", "event_id"])
        .returning(WebhookEvent.id)
    )
    if inserted is None:
        await session.rollback()
        return "duplicate"
    record = await session.get(WebhookEvent, inserted)
    if not event.relevant:
        record.status = "ignored"
    elif event.refund:
        record.status = "processed" if await _apply_refund_event(session, provider, event.refund) else "unmatched"
    else:
        subscription = await _match(session, provider, event)
        if subscription is None:
            record.status = "unmatched"
            log.warning("%s event %s matches no subscription", provider.name, event.id)
        else:
            record.subscription_id = subscription.id
            before = subscription.status
            payments = list(event.payments)
            if event.card_session_id:
                try:
                    await provider.finish_card_update(
                        subscription.provider_subscription_id,
                        reference=str(subscription.id),
                        session_id=event.card_session_id,
                    )
                except SignatureError as exc:
                    log.warning("card page %s was not applied: %s", event.card_session_id, exc)
            try:
                await sync(session, subscription)
            except AppError:  # price changed at the provider: keep our state, flag it, do not ask for retries
                record.status = "mismatch"
            for invoice_id in event.invoice_ids:
                payment = await provider.fetch_invoice_payment(invoice_id)
                if payment:
                    payments.append(payment)
            for payment in payments:
                await record_payment(session, subscription, payment)
            if before != subscription.status:
                await audit(
                    session,
                    None,
                    "billing.status_changed",
                    str(subscription.id),
                    {"from": before, "to": subscription.status, "event": event.type},
                )
    outcome = record.status
    await session.commit()
    return outcome


async def _match(session: AsyncSession, provider: PaymentProvider, event: ProviderEvent) -> Subscription | None:
    provider_id = event.subscription_id
    if provider_id is None:
        try:
            return await _locked(
                session,
                Subscription.id == uuid.UUID(event.card_reference or ""),
                Subscription.provider == provider.name,
                Subscription.provider_subscription_id.is_not(None),
            )
        except ValueError:
            return None
    found = await _locked(
        session, Subscription.provider == provider.name, Subscription.provider_subscription_id == provider_id
    )
    if found:
        return found
    # Stripe creates its subscription during checkout, so the first event is matched by our own reference.
    state = await provider.fetch_subscription(provider_id)
    try:
        reference = uuid.UUID(state.reference or "")
    except ValueError:
        return None
    found = await _locked(
        session,
        Subscription.id == reference,
        Subscription.provider == provider.name,
        or_(
            Subscription.provider_subscription_id.is_(None),
            Subscription.provider_subscription_id == provider_id,
        ),
    )
    if found:
        found.provider_subscription_id = provider_id
    return found


async def refresh(session: AsyncSession, subscription_id: uuid.UUID) -> Subscription:
    subscription = await _locked(session, Subscription.id == subscription_id)
    if subscription is None:
        raise api_error(404, "subscription_not_found", "Subscription not found")
    if subscription.provider not in PROVIDERS or not subscription.provider_subscription_id:
        raise api_error(409, "nothing_to_sync", "This subscription has no payment provider record")
    try:
        await sync(session, subscription)
    except (ProviderError, NotConfigured) as exc:
        await session.rollback()
        raise provider_failure(exc) from exc
    await session.commit()
    return subscription


async def reconcile(session: AsyncSession) -> dict[str, int]:
    """Catch missed webhooks. Run on a schedule: `python -m app.modules.billing.reconcile`."""
    await session.execute(
        update(Subscription)
        .where(
            Subscription.provider == "contract",
            Subscription.status == "active",
            Subscription.current_period_end <= now(),
        )
        .values(status="expired")
    )
    ids = list(
        await session.scalars(
            select(Subscription.id).where(
                Subscription.provider.in_(list(PROVIDERS)),
                Subscription.provider_subscription_id.is_not(None),
                or_(
                    Subscription.status.in_(LIVE),
                    and_(Subscription.status == "pending", Subscription.created_at > now() - timedelta(days=7)),
                ),
            )
        )
    )
    await session.commit()
    result = {"checked": 0, "failed": 0}
    for subscription_id in ids:
        result["checked"] += 1
        try:
            await refresh(session, subscription_id)
        except Exception:
            await session.rollback()
            log.exception("reconcile failed for %s", subscription_id)
            result["failed"] += 1
    return result


# ---------------------------------------------------------------- cancellation


async def find_manageable(session: AsyncSession, user, wanted: uuid.UUID | None, statuses) -> Subscription:
    """The subscription this person may change: their own, or one of an institution they administer."""
    query = select(Subscription).where(Subscription.status.in_(statuses))
    if wanted:
        found = await session.scalar(query.where(Subscription.id == wanted))
        if found and found.institution_id:
            from app.modules.institutions.service import require_institution_admin

            await require_institution_admin(session, user, found.institution_id)
            if found.provider == "contract":
                raise api_error(
                    409,
                    "contract_subscription",
                    "This contract is changed by NexScholar staff. Please contact us.",
                )
        elif found and found.user_id != user.id:
            found = None
    else:
        found = await session.scalar(
            query.where(Subscription.user_id == user.id, Subscription.institution_id.is_(None))
            .order_by((Subscription.status == "pending"), Subscription.created_at.desc())
            .limit(1)
        )
    if found is None:
        raise api_error(404, "subscription_not_found", "Subscription not found")
    return found


async def cancel(
    session: AsyncSession,
    subscription_id: uuid.UUID,
    actor_id: uuid.UUID | None,
    *,
    at_period_end: bool = True,
    commit: bool = True,
) -> Subscription:
    subscription = await _locked(session, Subscription.id == subscription_id)
    if subscription is None:
        raise api_error(404, "subscription_not_found", "Subscription not found")
    if subscription.status in FINAL or (at_period_end and subscription.cancel_at_period_end):
        raise api_error(409, "already_cancelled", "This subscription is already cancelled")
    if subscription.provider in PROVIDERS:
        provider = PROVIDERS[subscription.provider]
        try:
            if subscription.status == "pending":
                at_period_end = False
                await provider.abandon_checkout(
                    subscription_id=subscription.provider_subscription_id,
                    session_id=subscription.provider_session_id,
                )
            else:
                # An unpaid period has no paid time left to run out.
                at_period_end = at_period_end and subscription.status == "active"
                await provider.cancel(subscription.provider_subscription_id, at_period_end=at_period_end)
        except (ProviderError, NotConfigured) as exc:
            await session.rollback()
            raise provider_failure(exc) from exc
    subscription.cancelled_at = now()
    subscription.cancel_at_period_end = at_period_end
    if not at_period_end:
        subscription.status, subscription.checkout_payload = "cancelled", None
        subscription.pending_change = None
    await audit(session, actor_id, "billing.cancelled", str(subscription.id), {"at_period_end": at_period_end})
    if commit:
        await session.commit()
    return subscription


async def on_account_deletion(session: AsyncSession, user) -> None:
    """Stop all future charges before the account goes. Raises if the provider does not confirm.

    Runs inside the caller's transaction and does not commit."""
    await _stop_charges(session, user.id)


@on_user_delete
async def _stop_charges(session: AsyncSession, user_id: uuid.UUID) -> None:
    ids = list(
        await session.scalars(
            select(Subscription.id).where(
                Subscription.user_id == user_id,
                Subscription.institution_id.is_(None),
                Subscription.status.in_((*LIVE, "pending")),
            )
        )
    )
    for subscription_id in ids:
        await cancel(session, subscription_id, user_id, at_period_end=False, commit=False)


# ---------------------------------------------------------------- refunds


async def refunded_minor(session: AsyncSession, payment_id: uuid.UUID) -> int:
    """Everything refunded or possibly refunded. Only a definite failure frees the amount again."""
    return int(
        await session.scalar(
            select(func.coalesce(func.sum(Refund.amount_minor), 0)).where(
                Refund.payment_id == payment_id, Refund.status != "failed"
            )
        )
        or 0
    )


async def refund(
    session: AsyncSession,
    actor_id: uuid.UUID,
    payment_id: uuid.UUID,
    *,
    amount_minor: int | None,
    reason: str,
) -> Refund:
    payment = await session.scalar(select(Payment).where(Payment.id == payment_id).with_for_update())
    if payment is None:
        raise api_error(404, "payment_not_found", "Payment not found")
    if payment.status != "paid" or payment.provider not in PROVIDERS or not payment.refund_ref:
        raise api_error(409, "not_refundable", "This payment cannot be refunded here")
    provider = _provider(payment.provider)
    left = payment.amount_minor - await refunded_minor(session, payment.id)
    amount = left if amount_minor is None else amount_minor
    if amount <= 0 or amount > left:
        raise api_error(
            409,
            "refund_too_large",
            "The refund is larger than the amount left on this payment",
            {"refundable_minor": left},
        )
    row = Refund(
        id=uuid.uuid4(),
        payment_id=payment.id,
        provider=payment.provider,
        amount_minor=amount,
        currency=payment.currency,
        status="requested",
        reason=reason,
        requested_by=actor_id,
    )
    session.add(row)
    await audit(
        session,
        actor_id,
        "billing.refund_requested",
        str(payment.id),
        {"refund": str(row.id), "amount_minor": amount, "reason": reason},
    )
    refund_ref, row_id = payment.refund_ref, row.id
    # Saved before the provider is called, so a crash can never lose track of money sent back.
    await session.commit()
    result: ProviderRefund | None = None
    status, error = "unknown", None
    try:
        result = await provider.refund(refund_ref, amount_minor=amount, reference=str(row_id))
    except ProviderError as exc:
        status, error = ("failed" if exc.definite else "unknown"), str(exc)[:500]
    row = await session.scalar(
        select(Refund).where(Refund.id == row_id).with_for_update().execution_options(populate_existing=True)
    )
    if result:
        row.provider_refund_id = result.id
        if row.status not in ("succeeded", "failed"):  # a webhook may have settled it already
            row.status = result.status
    elif row.status == "requested":
        row.status, row.error = status, error
    await session.commit()
    return row


async def _apply_refund_event(session: AsyncSession, provider: PaymentProvider, event: ProviderRefund) -> bool:
    row = None
    try:
        row = await session.scalar(
            select(Refund)
            .where(Refund.id == uuid.UUID(event.reference or ""), Refund.provider == provider.name)
            .with_for_update()
        )
    except ValueError:
        pass
    row = row or await session.scalar(
        select(Refund).where(Refund.provider == provider.name, Refund.provider_refund_id == event.id).with_for_update()
    )
    if row is None:  # issued from the provider's own dashboard
        payment = await session.scalar(
            select(Payment).where(
                Payment.provider == provider.name,
                or_(Payment.refund_ref == event.payment_ref, Payment.provider_payment_id == event.payment_ref),
            )
        )
        if payment is None:
            return False
        row = Refund(
            id=uuid.uuid4(),
            payment_id=payment.id,
            provider=provider.name,
            amount_minor=event.amount_minor,
            currency=event.currency or payment.currency,
            status=event.status,
            reason="Issued outside NexScholar",
        )
        session.add(row)
    row.provider_refund_id = event.id
    if event.status != "processing" and row.status != "failed":
        row.status = event.status
    await audit(
        session,
        None,
        "billing.refund_updated",
        str(row.payment_id),
        {"refund": str(row.id), "status": row.status},
    )
    return True
