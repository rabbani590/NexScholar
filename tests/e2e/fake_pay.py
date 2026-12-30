"""A stand-in for the Razorpay API, for tests only. It moves no money.

POST /_customer_pays/<subscription> plays the part of the customer paying in Razorpay's window and
returns what the browser would then receive. Every other path follows Razorpay's API.
"""

import hashlib
import hmac
import json
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KEY_SECRET = b"e2e-key-secret"
plans, subs, payments = {}, {}, {}


def new(prefix):
    return prefix + uuid.uuid4().hex[:14]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def answer(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parts = self.path.strip("/").split("/")
        if parts == [""]:
            return self.answer(200, {"ok": True})
        found = {"subscriptions": subs, "payments": payments}.get(parts[1], {}).get(parts[2])
        self.answer(200 if found else 404, found or {"error": {"description": "not found"}})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        parts = self.path.strip("/").split("/")
        if parts[0] == "_customer_pays":
            sub, now = subs[parts[1]], int(time.time())
            sub.update(status="active", current_start=now, current_end=now + 30 * 86400)
            item = plans[sub["plan_id"]]["item"]
            pay = {"id": new("pay_"), "status": "captured", "amount": item["amount"] * sub["quantity"],
                   "currency": item["currency"], "created_at": now}
            payments[pay["id"]] = pay
            signature = hmac.new(KEY_SECRET, f"{pay['id']}|{sub['id']}".encode(), hashlib.sha256).hexdigest()
            return self.answer(200, {"razorpay_payment_id": pay["id"], "razorpay_signature": signature})
        if parts[1:] == ["plans"]:
            plan = plans.setdefault(new("plan_"), body)
            plan["id"] = next(k for k, v in plans.items() if v is plan)
            return self.answer(200, plan)
        if parts[1:] == ["subscriptions"]:
            sub = {**body, "id": new("sub_"), "status": "created"}
            subs[sub["id"]] = sub
            return self.answer(200, sub)
        if parts[1] == "subscriptions" and parts[3] == "cancel":
            if not body.get("cancel_at_cycle_end"):
                subs[parts[2]]["status"] = "cancelled"
            return self.answer(200, subs[parts[2]])
        if parts[1] == "payments" and parts[3] == "refund":
            return self.answer(200, {"id": new("rfnd_"), "status": "processed", "payment_id": parts[2],
                                     "amount": body["amount"], "currency": payments[parts[2]]["currency"],
                                     "notes": body.get("notes", {})})
        self.answer(404, {"error": {"description": self.path}})


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 9200), Handler).serve_forever()
