"""Cashfree Subscriptions, API version 2026-01-01.

How it differs from the other providers:
- The customer approves the mandate with a small amount that Cashfree gives back. The first real charge
  follows a day or two later, because Indian rules ask for a notice at least 24 hours before each charge.
- One subscription is one seat, and a mandate can never charge more than it was approved for. A dearer plan
  therefore needs a new subscription.
- Cancelling takes effect at Cashfree at once. The paid time that is left is kept on our side.
- Webhooks are signed with the app's secret key. There is no separate webhook secret."""

import base64
import hashlib
import hmac
import json
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from app.modules.billing.config import billing_settings as cfg
from app.modules.billing.providers.base import (
    CheckoutResult,
    NotConfigured,
    PaymentProvider,
    ProviderError,
    ProviderEvent,
    ProviderPayment,
    ProviderRefund,
    ProviderSubscription,
    SignatureError,
    Unsupported,
    same,
)

IST = timezone(timedelta(hours=5, minutes=30))
CHECKOUT_MINUTES = 30
# Bank mandates are left out: they cannot take the approval amount and start four days later.
METHODS = {"INR": ["card", "upi"], "USD": ["card"]}
STATUS = {
    "INITIALIZED": "pending",
    "BANK_APPROVAL_PENDING": "pending",
    "ACTIVE": "active",
    "ON_HOLD": "past_due",
    "PAUSED": "paused",
    "CUSTOMER_PAUSED": "paused",
    "CANCELLED": "cancelled",
    "CUSTOMER_CANCELLED": "cancelled",
    "CARD_EXPIRED": "cancelled",  # Cashfree cannot swap the card, so the customer subscribes again
    "COMPLETED": "expired",
    "EXPIRED": "expired",
    "LINK_EXPIRED": "expired",
}
ENDED_BY_CUSTOMER = ("CUSTOMER_CANCELLED", "CARD_EXPIRED")
REFUND_STATUS = {"SUCCESS": "succeeded", "FAILED": "failed", "CANCEL": "failed", "CANCELLED": "failed"}


def _minor(amount: Any) -> int:
    return round(Decimal(str(amount)) * 100)


def _time(value: Any) -> datetime | None:
    """Cashfree writes Indian time, sometimes without saying so."""
    if not value:
        return None
    try:
        found = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return (found if found.tzinfo else found.replace(tzinfo=IST)).astimezone(UTC)


def _day(value: Any) -> datetime | None:
    """Noon of that day in India, so that most of the world sees the same date. Charges are planned by day, so
    periods are compared by day."""
    found = _time(value)
    return found and found.astimezone(IST).replace(hour=12, minute=0, second=0, microsecond=0).astimezone(UTC)


def _charge(entity: Mapping[str, Any], subscription_id: str, currency: str) -> ProviderPayment | None:
    """A real charge that has ended. The approval amount goes back to the customer and is not a payment."""
    status = {"SUCCESS": "paid", "FAILED": "failed"}.get(entity.get("payment_status") or "")
    if entity.get("payment_type") != "CHARGE" or status is None:
        return None
    return ProviderPayment(
        id=str(entity["cf_payment_id"]),
        refund_ref=f"{subscription_id}/{entity['payment_id']}",
        amount_minor=_minor(entity["payment_amount"]),
        currency=(entity.get("payment_currency") or currency).upper(),
        status=status,
        paid_at=_time(entity.get("payment_initiated_date")) if status == "paid" else None,
    )


def _refund(entity: Mapping[str, Any]) -> ProviderRefund:
    return ProviderRefund(
        id=str(entity["cf_refund_id"]),
        status=REFUND_STATUS.get(entity.get("refund_status") or "", "processing"),
        amount_minor=_minor(entity["refund_amount"]),
        currency="",  # Cashfree does not say; it is the payment's
        payment_ref=str(entity["cf_payment_id"]) if entity.get("cf_payment_id") else None,
        reference=entity.get("refund_id"),
    )


class CashfreeProvider(PaymentProvider):
    name = "cashfree"

    @property
    def base_url(self) -> str:
        host = "api" if cfg.cashfree_environment == "production" else "sandbox"
        return f"https://{host}.cashfree.com/pg"

    @property
    def configured(self) -> bool:
        return bool(cfg.cashfree_app_id and cfg.cashfree_secret_key)

    @property
    def webhook_configured(self) -> bool:
        return self.configured

    def _client_args(self) -> dict[str, Any]:
        return {
            "headers": {
                "x-client-id": cfg.cashfree_app_id,
                "x-client-secret": cfg.cashfree_secret_key,
                "x-api-version": "2026-01-01",
            }
        }

    async def create_plan(self, *, name, amount_minor, currency, interval):
        if currency not in METHODS:
            raise Unsupported("Cashfree plans can be priced in INR or USD")
        amount = amount_minor / 100
        data = await self._call(
            "POST",
            "/plans",
            json={
                "plan_id": f"nx-{uuid.uuid4().hex}",
                "plan_name": name[:40],
                "plan_type": "PERIODIC",
                "plan_currency": currency,
                "plan_recurring_amount": amount,
                "plan_max_amount": amount,
                "plan_intervals": 1,
                "plan_interval_type": {"month": "MONTH", "year": "YEAR"}[interval],
            },
        )
        return data["plan_id"]

    async def create_checkout(
        self, *, plan_ref, plan_name, quantity, interval, reference, email, customer_name, phone=None
    ):
        if quantity != 1:
            raise Unsupported("Cashfree subscriptions have one seat. Please contact us for more seats.")
        if not phone:
            raise Unsupported("Enter a phone number. Cashfree needs one for the payment.")
        plan = await self._call("GET", f"/plans/{plan_ref}")
        expires = datetime.now(IST).replace(microsecond=0) + timedelta(minutes=CHECKOUT_MINUTES)
        customer = {"customer_email": email, "customer_phone": phone}
        if customer_name:
            customer["customer_name"] = customer_name
        data = await self._call(
            "POST",
            "/subscriptions",
            headers={"x-idempotency-key": reference},
            json={
                "subscription_id": reference,
                "customer_details": customer,
                "plan_details": {"plan_id": plan_ref},
                "authorization_details": {
                    "authorization_amount": 1,
                    "authorization_amount_refund": True,
                    "payment_methods": METHODS[plan["plan_currency"]],
                },
                "subscription_meta": {
                    "return_url": f"{cfg.frontend_url}/billing/return?subscription_id={reference}",
                    "notification_channel": ["EMAIL"],
                    "session_id_expiry": expires.isoformat(),
                },
            },
        )
        return CheckoutResult(
            subscription_id=reference,
            expires_at=expires.astimezone(UTC),
            client_payload={
                "cashfree_session_id": data["subscription_session_id"],
                "mode": cfg.cashfree_environment,
            },
        )

    async def abandon_checkout(self, *, subscription_id, session_id):
        if not subscription_id:
            return
        data = await self._call("GET", f"/subscriptions/{subscription_id}")
        status = self._status(data)
        if STATUS.get(status) in ("cancelled", "expired"):
            return
        if status != "INITIALIZED":
            raise ProviderError("the earlier checkout has already been used", definite=True)
        await self.cancel(subscription_id, at_period_end=False)

    async def verify_checkout(self, *, subscription_id, session_id, reference, proof):
        """The browser brings no proof, so nothing it says counts: the answer is read from Cashfree."""
        if not self.configured:
            raise NotConfigured(self.name)
        if not subscription_id:
            raise SignatureError("no checkout to verify")
        data = await self._call("GET", f"/subscriptions/{subscription_id}")
        charges = await self._charges(subscription_id, data["plan_details"]["plan_currency"])
        return subscription_id, [payment for _, payment in charges]

    @staticmethod
    def _status(data: Mapping[str, Any]) -> str:
        return str(data.get("subscription_status") or "").replace(" ", "_")

    async def _charges(self, subscription_id: str, currency: str) -> list[tuple[datetime, ProviderPayment]]:
        """Finished charges with the day each was planned for, oldest first."""
        rows = await self._call("GET", f"/subscriptions/{subscription_id}/payments")
        found = []
        for row in rows:
            payment = _charge(row, subscription_id, currency)
            day = _day(row.get("payment_schedule_date")) or _day(row.get("payment_initiated_date"))
            if payment and day:
                found.append((day, payment))
        # On one day a paid attempt counts over a failed one.
        return sorted(found, key=lambda x: (x[0], x[1].status == "paid"))

    async def fetch_subscription(self, subscription_id):
        data = await self._call("GET", f"/subscriptions/{subscription_id}")
        plan = data["plan_details"]
        raw = self._status(data)
        status = STATUS.get(raw, "pending")
        charges = [] if status == "pending" else await self._charges(subscription_id, plan["plan_currency"])
        paid = [day for day, payment in charges if payment.status == "paid"]
        if status == "active" and charges and charges[-1][1].status == "failed":
            status = "past_due"  # a card can fail while the mandate itself stays active
        if status == "past_due" and not paid:
            status = "unpaid"  # nothing was ever paid, so there are no days of grace
        return ProviderSubscription(
            id=data["subscription_id"],
            status=status,
            plan_ref=plan.get("plan_id"),
            quantity=1,
            period_start=paid[-1] if paid else None,
            # The day of the next charge. Once the subscription has ended, the last known day stands.
            period_end=_day(data.get("next_schedule_date")) if status == "active" else None,
            reference=data["subscription_id"],
            ended_by_customer=raw in ENDED_BY_CUSTOMER,
        )

    async def fetch_invoice_payment(self, invoice_id):
        return None  # Cashfree events carry the payment itself

    async def _manage(self, subscription_id: str, action: str, **details: str) -> None:
        body: dict[str, Any] = {"subscription_id": subscription_id, "action": action}
        if details:
            body["action_details"] = details
        await self._call("POST", f"/subscriptions/{subscription_id}/manage", json=body)

    async def cancel(self, subscription_id, *, at_period_end):
        await self._manage(subscription_id, "CANCEL")

    async def change(self, subscription_id, *, plan_ref, quantity, immediately, reference):
        if immediately or quantity != 1:
            raise Unsupported(
                "Cashfree cannot charge more than you approved. Cancel this subscription, then subscribe to "
                "the new plan when the paid period ends."
            )
        await self._manage(subscription_id, "CHANGE_PLAN", plan_id=plan_ref)
        return None

    async def cancel_change(self, subscription_id, *, plan_ref, quantity):
        await self._manage(subscription_id, "CHANGE_PLAN", plan_id=plan_ref)

    async def start_card_update(self, subscription_id, *, reference):
        raise Unsupported(
            "Cashfree cannot replace a card. Cancel this subscription, then subscribe again with the new card."
        )

    async def finish_card_update(self, subscription_id, *, reference, session_id):
        raise Unsupported("Cashfree cannot replace a card")

    async def refund(self, refund_ref, *, amount_minor, reference):
        subscription_id, payment_id = refund_ref.split("/", 1)
        data = await self._call(
            "POST",
            f"/subscriptions/{subscription_id}/refunds",
            headers={"x-idempotency-key": reference},
            json={
                "subscription_id": subscription_id,
                "payment_id": payment_id,
                "refund_id": reference,
                "refund_amount": amount_minor / 100,
                "refund_speed": "STANDARD",
            },
        )
        return _refund(data)

    def parse_webhook(self, headers, body):
        if not self.webhook_configured:
            raise NotConfigured(self.name)
        signed = headers.get("x-webhook-timestamp", "").encode() + body
        digest = hmac.new(cfg.cashfree_secret_key.encode(), signed, hashlib.sha256).digest()
        if not same(base64.b64encode(digest).decode(), headers.get("x-webhook-signature", "")):
            raise SignatureError("signature mismatch")
        payload = json.loads(body)
        data = payload.get("data") or {}
        # Cashfree sends no event id. The body holds the time of the event, so a repeat has the same digest.
        # An old message sent again is harmless: state is read from Cashfree, never from the message.
        event = ProviderEvent(id=hashlib.sha256(body).hexdigest(), type=str(payload.get("type", ""))[:80])
        if event.type == "SUBSCRIPTION_REFUND_STATUS":
            event.refund = _refund(data)
        elif event.type.startswith("SUBSCRIPTION_"):
            details = data.get("subscription_details") or {}
            event.subscription_id = data.get("subscription_id") or details.get("subscription_id")
            if event.subscription_id and data.get("payment_currency"):
                payment = _charge(data, event.subscription_id, data["payment_currency"])
                event.payments = [payment] if payment else []
        return event
