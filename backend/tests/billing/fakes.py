"""An in-memory stand-in for the Razorpay and Stripe HTTP APIs. Used only in tests."""

import hashlib
import hmac
import json
import time
import uuid
from urllib.parse import parse_qs

import httpx

RZP_SECRET, RZP_HOOK, STRIPE_HOOK = "rzp_test_secret", "rzp_hook_secret", "whsec_test"


class FakeProviders:
    def __init__(self):
        self.subs: dict[str, dict] = {}
        self.payments: dict[str, dict] = {}
        self.sessions: dict[str, dict] = {}
        self.invoices: dict[str, dict] = {}
        self.calls: list[tuple[str, str, dict]] = []
        self.scheduled: dict[str, dict] = {}
        self.decline = False
        self.fail: httpx.Response | Exception | None = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        raw = request.content.decode()
        body = json.loads(raw) if raw.startswith("{") else {k: v[0] for k, v in parse_qs(raw).items()}
        method, path = request.method, request.url.path
        self.calls.append((method, path, body))
        if self.fail is not None:
            if isinstance(self.fail, Exception):
                raise self.fail
            return self.fail
        parts = path.strip("/").split("/")[1:]
        handler = self._razorpay if request.url.host == "api.razorpay.com" else self._stripe
        return httpx.Response(200, json=handler(method, parts, body, request))

    def _razorpay(self, method, parts, body, request):
        assert request.headers["authorization"].startswith("Basic ")
        match (method, *parts):
            case ("POST", "plans"):
                return {"id": f"plan_{uuid.uuid4().hex[:14]}"}
            case ("POST", "subscriptions"):
                sid = f"sub_{uuid.uuid4().hex[:14]}"
                self.subs[sid] = {
                    "id": sid,
                    "status": "created",
                    "current_start": None,
                    "current_end": None,
                    "plan_id": body["plan_id"],
                    "quantity": body["quantity"],
                    "notes": body["notes"],
                }
                return self.subs[sid]
            case ("GET", "subscriptions", sid):
                return self.subs[sid]
            case ("POST", "subscriptions", sid, "cancel"):
                if not body["cancel_at_cycle_end"]:
                    self.subs[sid]["status"] = "cancelled"
                return self.subs[sid]
            case ("PATCH", "subscriptions", sid):
                new = {"plan_id": body["plan_id"], "quantity": body["quantity"]}
                if body["schedule_change_at"] == "now":
                    self.subs[sid] |= new
                else:
                    self.scheduled[sid] = new
                    self.subs[sid]["has_scheduled_changes"] = True
                return self.subs[sid]
            case ("POST", "subscriptions", sid, "cancel_scheduled_changes"):
                del self.scheduled[sid]
                self.subs[sid]["has_scheduled_changes"] = False
                return self.subs[sid]
            case ("GET", "payments", pid):
                return self.payments[pid]
            case ("POST", "payments", pid, "refund"):
                return {
                    "id": f"rfnd_{uuid.uuid4().hex[:10]}",
                    "amount": body["amount"],
                    "currency": "USD",
                    "payment_id": pid,
                    "status": "processed",
                    "notes": body["notes"],
                }
        raise AssertionError(f"unexpected Razorpay call {method} {parts}")

    def _stripe(self, method, parts, body, request):
        assert request.headers["authorization"] == "Bearer sk_test"
        match (method, *parts):
            case ("POST", "prices"):
                return {"id": f"price_{uuid.uuid4().hex[:14]}"}
            case ("POST", "checkout", "sessions") if body["mode"] == "setup":
                cid = f"cs_{uuid.uuid4().hex[:14]}"
                self.sessions[cid] = {
                    "id": cid,
                    "mode": "setup",
                    "status": "open",
                    "url": f"https://stripe.test/{cid}",
                    "client_reference_id": body["client_reference_id"],
                    "customer": body["customer"],
                    "setup_intent": f"seti_{cid}",
                }
                return self.sessions[cid]
            case ("GET", "setup_intents", _):
                return {"status": "succeeded", "payment_method": "pm_new"}
            case ("POST", "invoices", iid, "pay"):
                self.invoices.setdefault(iid, {"id": iid})["status"] = "paid"
                for sub in self.subs.values():
                    if sub.get("latest_invoice") == iid:
                        sub["status"] = "active"
                return self.invoices[iid]
            case ("POST", "checkout", "sessions"):
                cid = f"cs_{uuid.uuid4().hex[:14]}"
                self.sessions[cid] = {
                    "id": cid,
                    "status": "open",
                    "payment_status": "unpaid",
                    "url": f"https://stripe.test/{cid}",
                    "client_reference_id": body["client_reference_id"],
                    "price": body["line_items[0][price]"],
                    "quantity": int(body["line_items[0][quantity]"]),
                }
                return self.sessions[cid]
            case ("GET", "checkout", "sessions", cid):
                return self.sessions[cid]
            case ("POST", "checkout", "sessions", cid, "expire"):
                self.sessions[cid]["status"] = "expired"
                return self.sessions[cid]
            case ("GET", "subscriptions", sid):
                return self.subs[sid]
            case ("POST", "subscriptions", sid):
                sub = self.subs[sid]
                if "cancel_at_period_end" in body:
                    sub["cancel_at_period_end"] = body["cancel_at_period_end"] == "true"
                if "default_payment_method" in body:
                    sub["default_payment_method"] = body["default_payment_method"]
                if "items[0][price]" in body:
                    item = sub["items"]["data"][0]
                    assert body["items[0][id]"] == item["id"]
                    sub["pending_update"] = None
                    if self.decline and body["proration_behavior"] == "always_invoice":
                        assert body["payment_behavior"] == "pending_if_incomplete"
                        self.invoices["in_due"] = {"id": "in_due", "hosted_invoice_url": "https://stripe.test/due"}
                        sub |= {"pending_update": {"expires_at": 1}, "latest_invoice": "in_due"}
                    else:
                        item["price"] = {"id": body["items[0][price]"]}
                        item["quantity"] = int(body["items[0][quantity]"])
                return sub
            case ("DELETE", "subscriptions", sid):
                self.subs[sid]["status"] = "canceled"
                return self.subs[sid]
            case ("GET", "invoices", iid):
                return self.invoices[iid]
            case ("GET", "invoice_payments"):
                iid = request.url.params["invoice"]
                return {"data": [{"payment": {"type": "payment_intent", "payment_intent": f"pi_{iid}"}}]}
            case ("POST", "refunds"):
                assert request.headers["idempotency-key"].startswith("refund-")
                return {
                    "id": f"re_{uuid.uuid4().hex[:10]}",
                    "amount": int(body["amount"]),
                    "currency": "usd",
                    "status": "pending",
                    "payment_intent": body["payment_intent"],
                    "metadata": {"nx_refund_id": body["metadata[nx_refund_id]"]},
                }
        raise AssertionError(f"unexpected Stripe call {method} {parts}")

    # --- what a paying customer causes at the provider
    def pay_razorpay(self, sid: str, days: int = 30) -> dict:
        now = int(time.time())
        self.subs[sid] |= {"status": "active", "current_start": now, "current_end": now + days * 86400}
        pid = f"pay_{uuid.uuid4().hex[:14]}"
        self.payments[pid] = {
            "id": pid,
            "amount": 15000,
            "currency": "USD",
            "status": "captured",
            "created_at": now,
        }
        return {"razorpay_payment_id": pid, "razorpay_signature": razorpay_signature(pid, sid)}

    def renew(self, sid: str, days: int = 30) -> None:
        """The next period starts, with whatever was scheduled for it."""
        sub = self.subs[sid]
        if "items" in sub:
            item = sub["items"]["data"][0]
            start = item["current_period_end"]
            item |= {"current_period_start": start, "current_period_end": start + days * 86400}
        else:
            start = sub["current_end"]
            sub |= {"current_start": start, "current_end": start + days * 86400, "has_scheduled_changes": False}
            sub |= self.scheduled.pop(sid, {})

    def pay_stripe(self, cid: str) -> tuple[str, str]:
        now, session = int(time.time()), self.sessions[cid]
        sid, iid = f"sub_{uuid.uuid4().hex[:14]}", f"in_{uuid.uuid4().hex[:14]}"
        self.subs[sid] = {
            "id": sid,
            "status": "active",
            "customer": f"cus_{sid}",
            "cancel_at_period_end": False,
            "metadata": {"nx_subscription_id": session["client_reference_id"]},
            "items": {
                "data": [
                    {
                        "id": f"si_{sid}",
                        "price": {"id": session["price"]},
                        "quantity": session["quantity"],
                        "current_period_start": now,
                        "current_period_end": now + 2592000,
                    }
                ]
            },
        }
        self.invoices[iid] = {
            "id": iid,
            "status": "paid",
            "attempted": True,
            "amount_paid": 15000,
            "currency": "usd",
            "status_transitions": {"paid_at": now},
        }
        session |= {"status": "complete", "payment_status": "paid", "subscription": sid, "invoice": iid}
        return sid, iid


def razorpay_signature(payment_id: str, subscription_id: str, secret: str = RZP_SECRET) -> str:
    return hmac.new(secret.encode(), f"{payment_id}|{subscription_id}".encode(), hashlib.sha256).hexdigest()


def razorpay_event(event: str, payload: dict, event_id: str | None = None, secret: str = RZP_HOOK):
    body = json.dumps(
        {"entity": "event", "event": event, "payload": {k: {"entity": v} for k, v in payload.items()}}
    ).encode()
    return {
        "content": body,
        "headers": {
            "X-Razorpay-Signature": hmac.new(secret.encode(), body, hashlib.sha256).hexdigest(),
            "X-Razorpay-Event-Id": event_id or uuid.uuid4().hex,
        },
    }


def stripe_event(kind: str, obj: dict, event_id: str | None = None, at: int | None = None, secret: str = STRIPE_HOOK):
    body = json.dumps({"id": event_id or f"evt_{uuid.uuid4().hex}", "type": kind, "data": {"object": obj}}).encode()
    at = at or int(time.time())
    signature = hmac.new(secret.encode(), f"{at}.".encode() + body, hashlib.sha256).hexdigest()
    return {"content": body, "headers": {"Stripe-Signature": f"t={at},v1={signature}"}}
