import json
import logging
import time
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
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
    hmac_hex,
    same,
    ts,
)

log = logging.getLogger("nexscholar.billing")

# Pinned: here periods sit on subscription items, and invoice.subscription is under invoice.parent.
API_VERSION = "2025-03-31.basil"
STATUS = {
    "incomplete": "pending",
    "incomplete_expired": "expired",
    "trialing": "active",
    "active": "active",
    "past_due": "past_due",
    "unpaid": "unpaid",
    "canceled": "cancelled",
    "paused": "paused",
}
REFUND_STATUS = {"succeeded": "succeeded", "failed": "failed", "canceled": "failed"}


def _id(value: Any) -> str | None:
    return value.get("id") if isinstance(value, dict) else value


def _invoice_subscription(invoice: Mapping[str, Any]) -> str | None:
    details = ((invoice.get("parent") or {}).get("subscription_details")) or {}
    # Webhook endpoints may be set to an older API version than the one pinned here.
    return _id(details.get("subscription") or invoice.get("subscription"))


def _refund(data: Mapping[str, Any]) -> ProviderRefund:
    return ProviderRefund(
        id=data["id"],
        status=REFUND_STATUS.get(data.get("status") or "", "processing"),
        amount_minor=int(data["amount"]),
        currency=data["currency"].upper(),
        payment_ref=_id(data.get("payment_intent")),
        reference=(data.get("metadata") or {}).get("nx_refund_id"),
    )


class StripeProvider(PaymentProvider):
    name = "stripe"
    base_url = "https://api.stripe.com"

    @property
    def configured(self) -> bool:
        return bool(cfg.stripe_secret_key)

    @property
    def webhook_configured(self) -> bool:
        return self.configured and bool(cfg.stripe_webhook_secret)

    def _client_args(self) -> dict[str, Any]:
        return {"headers": {"Authorization": f"Bearer {cfg.stripe_secret_key}", "Stripe-Version": API_VERSION}}

    async def create_plan(self, *, name, amount_minor, currency, interval):
        data = await self._call(
            "POST",
            "/v1/prices",
            data={
                "unit_amount": amount_minor,
                "currency": currency.lower(),
                "recurring[interval]": interval,
                "product_data[name]": name,
            },
        )
        return data["id"]

    async def create_checkout(
        self, *, plan_ref, plan_name, quantity, interval, reference, email, customer_name, phone=None
    ):
        expires = datetime.now(UTC) + timedelta(hours=1)
        base = cfg.frontend_url.rstrip("/")
        data = await self._call(
            "POST",
            "/v1/checkout/sessions",
            headers={"Idempotency-Key": f"checkout-{reference}"},
            data={
                "mode": "subscription",
                "line_items[0][price]": plan_ref,
                "line_items[0][quantity]": quantity,
                "client_reference_id": reference,
                "customer_email": email,
                "subscription_data[metadata][nx_subscription_id]": reference,
                "expires_at": int(expires.timestamp()),
                "success_url": f"{base}/billing/return?provider=stripe&subscription_id={reference}"
                "&session_id={CHECKOUT_SESSION_ID}",
                "cancel_url": f"{base}/pricing",
            },
        )
        return CheckoutResult(session_id=data["id"], expires_at=expires, client_payload={"redirect_url": data["url"]})

    async def abandon_checkout(self, *, subscription_id, session_id):
        if session_id:
            session = await self._call("GET", f"/v1/checkout/sessions/{session_id}")
            if session.get("status") == "complete":
                raise ProviderError("the earlier checkout has already been used", definite=True)
            if session.get("status") == "open":
                await self._call("POST", f"/v1/checkout/sessions/{session_id}/expire")

    async def verify_checkout(self, *, subscription_id, session_id, reference, proof):
        if not self.configured:
            raise NotConfigured(self.name)
        if not session_id or not same(session_id, proof.get("session_id") or ""):
            raise SignatureError("this checkout session does not belong to the subscription")
        session = await self._call("GET", f"/v1/checkout/sessions/{session_id}")
        if session.get("client_reference_id") != reference:
            raise SignatureError("this checkout session does not belong to the subscription")
        found = _id(session.get("subscription"))
        if session.get("payment_status") not in ("paid", "no_payment_required") or not found:
            raise SignatureError("Stripe has not confirmed this payment")
        invoice = _id(session.get("invoice"))
        payment = await self.fetch_invoice_payment(invoice) if invoice else None
        return found, [payment] if payment else []

    async def fetch_subscription(self, subscription_id):
        data = await self._call("GET", f"/v1/subscriptions/{subscription_id}")
        item = ((data.get("items") or {}).get("data") or [{}])[0]
        return ProviderSubscription(
            id=data["id"],
            status=STATUS.get(data.get("status", ""), "pending"),
            plan_ref=_id(item.get("price")),
            quantity=int(item.get("quantity") or 1),
            period_start=ts(item.get("current_period_start")),
            period_end=ts(item.get("current_period_end")),
            cancel_at_period_end=bool(data.get("cancel_at_period_end") or data.get("cancel_at")),
            reference=(data.get("metadata") or {}).get("nx_subscription_id"),
            change_waiting=bool(data.get("pending_update")),
        )

    async def fetch_invoice_payment(self, invoice_id):
        invoice = await self._call("GET", f"/v1/invoices/{invoice_id}")
        paid = invoice.get("status") == "paid"
        amount = int(invoice.get("amount_paid" if paid else "amount_due") or 0)
        if amount == 0 or (not paid and not invoice.get("attempted")):
            return None
        intent = None
        if paid:
            listed = await self._call("GET", "/v1/invoice_payments", params={"invoice": invoice_id, "status": "paid"})
            for entry in listed.get("data", []):
                intent = intent or _id((entry.get("payment") or {}).get("payment_intent"))
        return ProviderPayment(
            id=invoice["id"],
            refund_ref=intent,
            amount_minor=amount,
            currency=invoice["currency"].upper(),
            status="paid" if paid else "failed",
            paid_at=ts((invoice.get("status_transitions") or {}).get("paid_at")),
        )

    async def cancel(self, subscription_id, *, at_period_end):
        if at_period_end:
            await self._call("POST", f"/v1/subscriptions/{subscription_id}", data={"cancel_at_period_end": "true"})
        else:
            await self._call("DELETE", f"/v1/subscriptions/{subscription_id}")

    async def _update_item(self, subscription_id, plan_ref, quantity, extra, key):
        current = await self._call("GET", f"/v1/subscriptions/{subscription_id}")
        return await self._call(
            "POST",
            f"/v1/subscriptions/{subscription_id}",
            headers={"Idempotency-Key": key},
            data={
                "items[0][id]": current["items"]["data"][0]["id"],
                "items[0][price]": plan_ref,
                "items[0][quantity]": quantity,
                **extra,
            },
        )

    async def change(self, subscription_id, *, plan_ref, quantity, immediately, reference):
        extra = {"proration_behavior": "none"}
        if immediately:
            # The new plan starts only once the prorated invoice is paid.
            extra = {"proration_behavior": "always_invoice", "payment_behavior": "pending_if_incomplete"}
        data = await self._update_item(subscription_id, plan_ref, quantity, extra, f"change-{reference}")
        invoice = _id(data.get("latest_invoice")) if data.get("pending_update") else None
        if invoice is None:
            return None
        return (await self._call("GET", f"/v1/invoices/{invoice}")).get("hosted_invoice_url")

    async def cancel_change(self, subscription_id, *, plan_ref, quantity):
        # Sending items again also discards an unpaid pending update and voids its invoice.
        await self._update_item(
            subscription_id, plan_ref, quantity, {"proration_behavior": "none"}, f"undo-{uuid.uuid4()}"
        )

    async def start_card_update(self, subscription_id, *, reference):
        customer = _id((await self._call("GET", f"/v1/subscriptions/{subscription_id}")).get("customer"))
        base = cfg.frontend_url.rstrip("/")
        session = await self._call(
            "POST",
            "/v1/checkout/sessions",
            data={
                "mode": "setup",
                "customer": customer,
                "payment_method_types[0]": "card",
                "client_reference_id": reference,
                "success_url": f"{base}/billing/return?provider=stripe&action=card"
                f"&subscription_id={reference}&session_id={{CHECKOUT_SESSION_ID}}",
                "cancel_url": f"{base}/billing/return?provider=stripe&action=card&cancelled=1",
            },
        )
        return {"redirect_url": session["url"]}

    async def finish_card_update(self, subscription_id, *, reference, session_id):
        if not session_id:
            raise SignatureError("missing session")
        session = await self._call("GET", f"/v1/checkout/sessions/{session_id}")
        subscription = await self._call("GET", f"/v1/subscriptions/{subscription_id}")
        if (
            session.get("mode") != "setup"
            or session.get("status") != "complete"
            or session.get("client_reference_id") != reference
            or _id(session.get("customer")) != _id(subscription.get("customer"))
        ):
            raise SignatureError("this card page does not belong to the subscription")
        intent = await self._call("GET", f"/v1/setup_intents/{_id(session['setup_intent'])}")
        method = _id(intent.get("payment_method"))
        if intent.get("status") != "succeeded" or not method:
            raise SignatureError("the card was not confirmed")
        # Set on the subscription, because its own default wins over the customer's.
        await self._call("POST", f"/v1/subscriptions/{subscription_id}", data={"default_payment_method": method})
        invoice = _id(subscription.get("latest_invoice"))
        if subscription.get("status") in ("past_due", "unpaid") and invoice:
            try:
                await self._call("POST", f"/v1/invoices/{invoice}/pay", data={"payment_method": method})
            except ProviderError as exc:
                log.warning("the new card is saved but the open invoice was not paid: %s", exc)

    async def refund(self, refund_ref, *, amount_minor, reference):
        return _refund(
            await self._call(
                "POST",
                "/v1/refunds",
                headers={"Idempotency-Key": f"refund-{reference}"},
                data={
                    "payment_intent": refund_ref,
                    "amount": amount_minor,
                    "metadata[nx_refund_id]": reference,
                },
            )
        )

    def parse_webhook(self, headers, body):
        if not self.webhook_configured:
            raise NotConfigured(self.name)
        stamp, given = None, []
        for part in headers.get("stripe-signature", "").split(","):
            key, _, value = part.strip().partition("=")
            if key == "t":
                stamp = value
            elif key == "v1":
                given.append(value)
        if not stamp or not stamp.isdigit() or not given:
            raise SignatureError("missing signature")
        if abs(time.time() - int(stamp)) > cfg.stripe_webhook_tolerance_seconds:
            raise SignatureError("signature is too old")
        expected = hmac_hex(cfg.stripe_webhook_secret, stamp.encode() + b"." + body)
        if not any(same(expected, value) for value in given):
            raise SignatureError("signature mismatch")
        data = json.loads(body)
        obj = data["data"]["object"]
        event = ProviderEvent(id=data["id"], type=data["type"][:80])
        if event.type.startswith("customer.subscription."):
            event.subscription_id = obj["id"]
        elif event.type == "checkout.session.completed":
            event.subscription_id = _id(obj.get("subscription"))
            if obj.get("mode") == "setup" and obj.get("client_reference_id"):
                event.card_session_id, event.card_reference = obj["id"], obj["client_reference_id"]
        elif event.type in ("invoice.paid", "invoice.payment_failed"):
            event.subscription_id = _invoice_subscription(obj)
            if event.subscription_id:
                event.invoice_ids = [obj["id"]]
        elif event.type in ("refund.created", "refund.updated", "refund.failed"):
            event.refund = _refund(obj)
        return event
