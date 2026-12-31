import json
from collections.abc import Mapping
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

STATUS = {
    "created": "pending",
    "authenticated": "pending",
    "active": "active",
    "pending": "past_due",
    "halted": "unpaid",
    "paused": "paused",
    "cancelled": "cancelled",
    "completed": "expired",
    "expired": "expired",
}
REFUND_STATUS = {"processed": "succeeded", "failed": "failed"}


def _notes(entity: Mapping[str, Any]) -> dict[str, Any]:
    notes = entity.get("notes")
    return notes if isinstance(notes, dict) else {}  # Razorpay sends [] when there are none


def _payment(entity: Mapping[str, Any]) -> ProviderPayment | None:
    status = {"captured": "paid", "refunded": "paid", "failed": "failed"}.get(entity.get("status", ""))
    if status is None:
        return None
    return ProviderPayment(
        id=entity["id"],
        refund_ref=entity["id"],
        amount_minor=int(entity["amount"]),
        currency=entity["currency"].upper(),
        status=status,
        paid_at=ts(entity.get("created_at")),
    )


def _refund(entity: Mapping[str, Any]) -> ProviderRefund:
    return ProviderRefund(
        id=entity["id"],
        status=REFUND_STATUS.get(entity.get("status", ""), "processing"),
        amount_minor=int(entity["amount"]),
        currency=entity["currency"].upper(),
        payment_ref=entity.get("payment_id"),
        reference=_notes(entity).get("nx_refund_id"),
    )


class RazorpayProvider(PaymentProvider):
    name = "razorpay"
    base_url = "https://api.razorpay.com"

    @property
    def configured(self) -> bool:
        return bool(cfg.razorpay_key_id and cfg.razorpay_key_secret)

    @property
    def webhook_configured(self) -> bool:
        return self.configured and bool(cfg.razorpay_webhook_secret)

    def _client_args(self) -> dict[str, Any]:
        return {"auth": (cfg.razorpay_key_id, cfg.razorpay_key_secret)}

    async def create_plan(self, *, name, amount_minor, currency, interval):
        data = await self._call(
            "POST",
            "/v1/plans",
            json={
                "period": {"month": "monthly", "year": "yearly"}[interval],
                "interval": 1,
                "item": {"name": name, "amount": amount_minor, "currency": currency},
            },
        )
        return data["id"]

    async def create_checkout(
        self, *, plan_ref, plan_name, quantity, interval, reference, email, customer_name, phone=None
    ):
        count = cfg.razorpay_total_count_yearly if interval == "year" else cfg.razorpay_total_count_monthly
        data = await self._call(
            "POST",
            "/v1/subscriptions",
            json={
                "plan_id": plan_ref,
                "total_count": count,
                "quantity": quantity,
                "customer_notify": 1,
                "notes": {"nx_subscription_id": reference},
            },
        )
        return CheckoutResult(
            subscription_id=data["id"],
            client_payload={
                "key": cfg.razorpay_key_id,
                "subscription_id": data["id"],
                "name": "NexScholar",
                "description": plan_name,
                "prefill": {"email": email, "name": customer_name},
            },
        )

    async def abandon_checkout(self, *, subscription_id, session_id):
        if not subscription_id:
            return
        current = await self.fetch_subscription(subscription_id)
        if current.status in ("cancelled", "expired"):
            return
        data = await self._call("GET", f"/v1/subscriptions/{subscription_id}")
        if data.get("status") != "created":
            raise ProviderError("the earlier checkout has already been used", definite=True)
        await self.cancel(subscription_id, at_period_end=False)

    async def verify_checkout(self, *, subscription_id, session_id, reference, proof):
        if not self.configured:
            raise NotConfigured(self.name)
        payment_id, signature = proof.get("razorpay_payment_id"), proof.get("razorpay_signature")
        if not (subscription_id and payment_id and signature):
            raise SignatureError("missing payment proof")
        # The subscription id is the one stored on our server, never the one the browser sends.
        expected = hmac_hex(cfg.razorpay_key_secret, f"{payment_id}|{subscription_id}".encode())
        if not same(expected, signature):
            raise SignatureError("signature mismatch")
        payment = _payment(await self._call("GET", f"/v1/payments/{payment_id}"))
        return subscription_id, [payment] if payment else []

    async def fetch_subscription(self, subscription_id):
        data = await self._call("GET", f"/v1/subscriptions/{subscription_id}")
        return ProviderSubscription(
            id=data["id"],
            status=STATUS.get(data.get("status", ""), "pending"),
            plan_ref=data.get("plan_id"),
            quantity=int(data.get("quantity") or 1),
            period_start=ts(data.get("current_start")),
            period_end=ts(data.get("current_end")),
            reference=_notes(data).get("nx_subscription_id"),
            change_waiting=bool(data.get("has_scheduled_changes")),
        )

    async def fetch_invoice_payment(self, invoice_id):
        return None  # Razorpay events carry the payment itself

    async def cancel(self, subscription_id, *, at_period_end):
        await self._call(
            "POST",
            f"/v1/subscriptions/{subscription_id}/cancel",
            json={"cancel_at_cycle_end": 1 if at_period_end else 0},
        )

    async def change(self, subscription_id, *, plan_ref, quantity, immediately, reference):
        await self._call(
            "PATCH",
            f"/v1/subscriptions/{subscription_id}",
            json={
                "plan_id": plan_ref,
                "quantity": quantity,
                "schedule_change_at": "now" if immediately else "cycle_end",
                "customer_notify": True,
            },
        )
        return None

    async def cancel_change(self, subscription_id, *, plan_ref, quantity):
        await self._call("POST", f"/v1/subscriptions/{subscription_id}/cancel_scheduled_changes")

    async def start_card_update(self, subscription_id, *, reference):
        if not self.configured:
            raise NotConfigured(self.name)
        return {
            "key": cfg.razorpay_key_id,
            "subscription_id": subscription_id,
            "subscription_card_change": True,
            "name": "NexScholar",
            "description": "Update your card",
        }

    async def finish_card_update(self, subscription_id, *, reference, session_id):
        return None  # Razorpay links the new card itself

    async def refund(self, refund_ref, *, amount_minor, reference):
        data = await self._call(
            "POST",
            f"/v1/payments/{refund_ref}/refund",
            json={"amount": amount_minor, "receipt": reference, "notes": {"nx_refund_id": reference}},
        )
        return _refund(data)

    def parse_webhook(self, headers, body):
        if not self.webhook_configured:
            raise NotConfigured(self.name)
        if not same(hmac_hex(cfg.razorpay_webhook_secret, body), headers.get("x-razorpay-signature", "")):
            raise SignatureError("signature mismatch")
        data = json.loads(body)
        payload = data.get("payload") or {}
        # The event id travels in a header outside the signed body, so a replayed body could carry a fresh id.
        # That is harmless: state is re-read from Razorpay and payments are unique by their own id.
        event_id = headers.get("x-razorpay-event-id") or hmac_hex(cfg.razorpay_webhook_secret, b"id:" + body)
        event = ProviderEvent(id=event_id[:128], type=str(data.get("event", ""))[:80])
        kind = event.type.split(".")[0]
        if kind == "subscription":
            event.subscription_id = payload["subscription"]["entity"]["id"]
            if "payment" in payload:
                payment = _payment(payload["payment"]["entity"])
                event.payments = [payment] if payment else []
        elif kind == "refund":
            event.refund = _refund(payload["refund"]["entity"])
        return event
