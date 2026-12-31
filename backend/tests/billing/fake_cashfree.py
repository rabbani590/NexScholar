"""An in-memory stand-in for Cashfree's subscription API. Its field names follow Cashfree's own Python kit
(cashfree_pg 6.0.7) and its published webhook samples. Used only in tests."""

import base64
import hashlib
import hmac
import json
import time
from datetime import UTC, datetime, timedelta, timezone

import httpx

APP_ID, SECRET = "cf_test_app", "cf_test_secret"
IST = timezone(timedelta(hours=5, minutes=30))


def day(offset: int = 0) -> str:
    return (datetime.now(UTC).astimezone(IST) + timedelta(days=offset)).strftime("%Y-%m-%dT10:00:00")


class FakeCashfree:
    def __init__(self):
        self.plans: dict[str, dict] = {}
        self.subs: dict[str, dict] = {}
        self.payments: dict[str, list[dict]] = {}
        self.calls: list[tuple[str, str, dict]] = []
        self.fail: httpx.Response | None = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.url.host == "sandbox.cashfree.com"
        assert request.headers["x-client-id"] == APP_ID and request.headers["x-client-secret"] == SECRET
        assert request.headers["x-api-version"] == "2026-01-01"
        body = json.loads(request.content or b"{}")
        path = request.url.path.removeprefix("/pg/")
        self.calls.append((request.method, path, body))
        if self.fail is not None:
            return self.fail
        return httpx.Response(200, json=self._answer(request, path.split("/"), body))

    def _answer(self, request, parts, body):
        match (request.method, *parts):
            case ("POST", "plans"):
                assert len(body["plan_id"]) <= 40 and len(body["plan_name"]) <= 40
                self.plans[body["plan_id"]] = body
                return body
            case ("GET", "plans", pid):
                return self.plans[pid]
            case ("POST", "subscriptions"):
                assert request.headers["x-idempotency-key"] == body["subscription_id"]
                sid = body["subscription_id"]
                self.subs[sid] = {
                    "subscription_id": sid,
                    "subscription_status": "INITIALIZED",
                    "subscription_session_id": f"sub_session_{sid}",
                    "plan_details": self.plans[body["plan_details"]["plan_id"]],
                    "next_schedule_date": None,
                }
                self.payments[sid] = []
                return self.subs[sid]
            case ("GET", "subscriptions", sid):
                return self.subs[sid]
            case ("GET", "subscriptions", sid, "payments"):
                return self.payments[sid]
            case ("POST", "subscriptions", sid, "manage"):
                if body["action"] == "CANCEL":
                    self.subs[sid] |= {"subscription_status": "CANCELLED", "next_schedule_date": None}
                else:
                    self.subs[sid]["plan_details"] = self.plans[body["action_details"]["plan_id"]]
                return self.subs[sid]
            case ("POST", "subscriptions", sid, "refunds"):
                paid = next(p for p in self.payments[sid] if p["payment_id"] == body["payment_id"])
                return {
                    "refund_id": body["refund_id"],
                    "cf_refund_id": "9001",
                    "payment_id": body["payment_id"],
                    "cf_payment_id": paid["cf_payment_id"],
                    "refund_amount": body["refund_amount"],
                    "refund_status": "PENDING",
                }
        raise AssertionError(f"unexpected Cashfree call {request.method} {parts}")

    # --- what a customer and time cause at Cashfree
    def approve(self, sid: str) -> None:
        self.subs[sid] |= {"subscription_status": "ACTIVE", "next_schedule_date": day(1)}
        self._add(sid, "AUTH", "SUCCESS", 1, 0)

    def charge(self, sid: str, status: str = "SUCCESS", on: int = 0) -> dict:
        self.subs[sid]["next_schedule_date"] = day(on + 30)
        return self._add(sid, "CHARGE", status, self.subs[sid]["plan_details"]["plan_recurring_amount"], on)

    def _add(self, sid, kind, status, amount, on):
        number = 1000 + sum(map(len, self.payments.values()))
        row = {
            "subscription_id": sid,
            "payment_id": f"ab-{number}",
            "cf_payment_id": str(number),
            "payment_type": kind,
            "payment_status": status,
            "payment_amount": amount,
            "payment_schedule_date": day(on),
            "payment_initiated_date": day(on),
        }
        self.payments[sid].append(row)
        return row


def event(kind: str, data: dict, secret: str = SECRET) -> dict:
    body = json.dumps({"data": data, "event_time": day(), "type": kind}).encode()
    at = str(int(time.time() * 1000))
    digest = hmac.new(secret.encode(), at.encode() + body, hashlib.sha256).digest()
    signature = base64.b64encode(digest).decode()
    return {"content": body, "headers": {"x-webhook-signature": signature, "x-webhook-timestamp": at}}
