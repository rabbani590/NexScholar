import asyncio
import json
import time
import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import func, select

from app.lifecycle import run_user_delete
from app.models import AuditLog, User
from app.modules.billing import service
from app.modules.billing.models import Payment, Refund, Subscription, WebhookEvent
from tests.billing.fakes import razorpay_event, razorpay_signature, stripe_event

B = "/api/v1/billing"


async def checkout(client, provider="razorpay", **extra):
    r = await client.post(f"{B}/checkout", json={"provider": provider, **extra})
    assert r.status_code == 201, r.text
    return r.json()


async def subscribe(client, fake):
    """Buy Premium through Razorpay; returns (our id, Razorpay id, payment proof)."""
    c = await checkout(client)
    sid = c["checkout"]["subscription_id"]
    proof = fake.pay_razorpay(sid)
    r = await client.post(f"{B}/verify", json={"subscription_id": c["subscription_id"], **proof})
    assert r.status_code == 200, r.text
    assert r.json()["premium"] is True
    return c["subscription_id"], sid, proof


async def premium(client):
    return (await client.get(f"{B}/subscription")).json()["premium"]


def code(response):
    return response.json()["error"]["code"]


# --- plans and configuration


async def test_plans_are_public_and_honest_about_configuration(client):
    data = (await client.get(f"{B}/plans")).json()
    plan = next(p for p in data["items"] if p["code"] == "premium_researcher")
    assert (plan["amount_minor"], plan["currency"], plan["interval"]) == (15000, "USD", "month")
    assert data["providers"] == [
        {"name": "razorpay", "configured": False},
        {"name": "stripe", "configured": False},
    ]
    assert not any("unlimited" in f.lower() for p in data["items"] for f in p["features"])


async def test_without_keys_nothing_pretends_to_work(make_client, client):
    user = await make_client()
    r = await user.post(f"{B}/checkout", json={})
    assert (r.status_code, code(r)) == (503, "payments_not_configured")
    for provider in ("razorpay", "stripe"):
        assert (await client.post(f"{B}/webhooks/{provider}", content=b"{}")).status_code == 503


async def test_unpublished_plan_cannot_be_bought(make_client, fake):
    r = await (await make_client()).post(f"{B}/checkout", json={})
    assert (r.status_code, code(r)) == (503, "plan_not_configured")


async def test_signed_out_and_unverified_people_cannot_buy(client, make_client, published):
    for method, path in (
        ("POST", "checkout"),
        ("POST", "verify"),
        ("GET", "subscription"),
        ("GET", "payments"),
        ("POST", "cancel"),
    ):
        assert (await client.request(method, f"{B}/{path}", json={})).status_code == 401
    r = await (await make_client(email_verified=False)).post(f"{B}/checkout", json={})
    assert (r.status_code, code(r)) == (403, "email_not_verified")


# --- Razorpay purchase


async def test_razorpay_purchase(make_client, fake, published, session):
    user = await make_client()
    c = await checkout(user)
    assert c["checkout"]["key"] == "rzp_test"
    assert "secret" not in json.dumps(c)
    assert not await premium(user)
    sid = c["checkout"]["subscription_id"]
    proof = fake.pay_razorpay(sid)
    body = {"subscription_id": c["subscription_id"], **proof}
    for _ in range(2):  # repeating the call is harmless
        r = await user.post(f"{B}/verify", json=body)
        assert r.json()["premium"] is True and r.json()["source"] == "personal"
    assert await service.has_premium(session, user.user.id)
    paid = (await user.get(f"{B}/payments")).json()
    assert paid["total"] == 1 and paid["items"][0]["amount_minor"] == 15000
    r = await user.post(f"{B}/checkout", json={})
    assert (r.status_code, code(r)) == (409, "already_subscribed")


async def test_forged_signature_is_refused_and_logged(make_client, fake, published, session):
    user = await make_client()
    c = await checkout(user)
    proof = fake.pay_razorpay(c["checkout"]["subscription_id"])
    for bad in (
        "0" * 64,
        "é",
        razorpay_signature(proof["razorpay_payment_id"], "sub_other"),
        razorpay_signature(proof["razorpay_payment_id"], c["checkout"]["subscription_id"], "wrong"),
    ):
        r = await user.post(
            f"{B}/verify", json={"subscription_id": c["subscription_id"], **proof, "razorpay_signature": bad}
        )
        assert (r.status_code, code(r)) == (400, "payment_not_verified")
    assert not await premium(user)
    assert (
        await session.scalar(
            select(func.count(AuditLog.id)).where(AuditLog.action == "billing.verification_failed")
        )
        == 4
    )


async def test_valid_signature_is_not_enough_when_razorpay_disagrees(make_client, fake, published):
    user = await make_client()
    c = await checkout(user)
    sid = c["checkout"]["subscription_id"]
    proof = fake.pay_razorpay(sid)
    fake.subs[sid]["status"] = "created"
    r = await user.post(f"{B}/verify", json={"subscription_id": c["subscription_id"], **proof})
    assert r.status_code == 200 and r.json()["premium"] is False
    fake.subs[sid] |= {"status": "active", "plan_id": "plan_cheap"}
    r = await user.post(f"{B}/verify", json={"subscription_id": c["subscription_id"], **proof})
    assert (r.status_code, code(r)) == (409, "plan_mismatch")
    assert not await premium(user)


async def test_one_person_cannot_use_anothers_subscription(make_client, fake, published):
    owner, other = await make_client(), await make_client()
    ours, _, proof = await subscribe(owner, fake)
    r = await other.post(f"{B}/verify", json={"subscription_id": ours, **proof})
    assert r.status_code == 404
    assert (await other.post(f"{B}/cancel", json={"subscription_id": ours})).status_code == 404
    assert not await premium(other)
    assert (await other.get(f"{B}/payments")).json()["total"] == 0
    assert (await other.get(f"{B}/subscription")).json()["subscription"] is None


async def test_open_checkout_is_reused_and_a_double_click_creates_one(make_client, fake, published):
    user = await make_client()
    results = await asyncio.gather(*(checkout(user) for _ in range(4)))
    assert len({r["subscription_id"] for r in results}) == 1
    assert len(fake.subs) == 1


async def test_switching_provider_closes_the_first_checkout(make_client, fake, published):
    user = await make_client()
    first = (await checkout(user))["checkout"]["subscription_id"]
    await checkout(user, "stripe")
    assert fake.subs[first]["status"] == "cancelled"
    # A checkout that was paid meanwhile must never be thrown away for a new one.
    other = await make_client()
    sid = (await checkout(other))["checkout"]["subscription_id"]
    fake.pay_razorpay(sid)
    r = await other.post(f"{B}/checkout", json={"provider": "stripe"})
    assert (r.status_code, code(r)) == (409, "checkout_in_progress")
    assert fake.subs[sid]["status"] == "active"


async def test_provider_outage_gives_a_clean_error(make_client, fake, published, session):
    user = await make_client()
    fake.fail = httpx.ConnectError("down")
    r = await user.post(f"{B}/checkout", json={})
    assert (r.status_code, code(r)) == (502, "payment_provider_error")
    assert await session.scalar(select(func.count(Subscription.id))) == 0


# --- Razorpay webhooks


async def test_webhook_alone_activates(make_client, client, fake, published, session):
    """The browser may close before /verify is called."""
    user = await make_client()
    sid = (await checkout(user))["checkout"]["subscription_id"]
    proof = fake.pay_razorpay(sid)
    event = razorpay_event(
        "subscription.charged",
        {"subscription": fake.subs[sid], "payment": fake.payments[proof["razorpay_payment_id"]]},
        "evt1",
    )
    r = await client.post(f"{B}/webhooks/razorpay", **event)
    assert r.json() == {"status": "processed"}
    assert await premium(user)
    assert (await client.post(f"{B}/webhooks/razorpay", **event)).json() == {"status": "duplicate"}
    # Same body under a new event id: still only one payment.
    event["headers"]["X-Razorpay-Event-Id"] = "evt2"
    await client.post(f"{B}/webhooks/razorpay", **event)
    assert await session.scalar(select(func.count(Payment.id))) == 1


async def test_concurrent_delivery_is_processed_once(make_client, client, fake, published, session):
    sid = (await checkout(await make_client()))["checkout"]["subscription_id"]
    fake.pay_razorpay(sid)
    event = razorpay_event("subscription.activated", {"subscription": fake.subs[sid]}, "same")
    results = await asyncio.gather(*(client.post(f"{B}/webhooks/razorpay", **event) for _ in range(5)))
    assert sorted(r.json()["status"] for r in results) == ["duplicate"] * 4 + ["processed"]


@pytest.mark.parametrize("change", ["secret", "body", "missing"])
async def test_webhook_with_bad_signature(client, fake, published, session, change):
    event = razorpay_event(
        "subscription.activated",
        {"subscription": {"id": "sub_x"}},
        secret="wrong" if change == "secret" else "rzp_hook_secret",
    )
    if change == "body":
        event["content"] += b" "
    if change == "missing":
        del event["headers"]["X-Razorpay-Signature"]
    r = await client.post(f"{B}/webhooks/razorpay", **event)
    assert (r.status_code, code(r)) == (400, "invalid_signature")
    assert await session.scalar(select(func.count(WebhookEvent.id))) == 0


async def test_failed_processing_can_be_delivered_again(make_client, client, fake, published):
    user = await make_client()
    sid = (await checkout(user))["checkout"]["subscription_id"]
    fake.pay_razorpay(sid)
    event = razorpay_event("subscription.activated", {"subscription": fake.subs[sid]})
    fake.fail = httpx.Response(500, json={})
    assert (await client.post(f"{B}/webhooks/razorpay", **event)).status_code == 502
    fake.fail = None
    assert (await client.post(f"{B}/webhooks/razorpay", **event)).json() == {"status": "processed"}
    assert await premium(user)


async def test_late_event_cannot_revive_a_cancelled_subscription(make_client, client, fake, published):
    user = await make_client()
    _, sid, _ = await subscribe(user, fake)
    old = dict(fake.subs[sid])
    fake.subs[sid]["status"] = "cancelled"
    await client.post(
        f"{B}/webhooks/razorpay", **razorpay_event("subscription.cancelled", {"subscription": fake.subs[sid]})
    )
    assert not await premium(user)
    await client.post(
        f"{B}/webhooks/razorpay", **razorpay_event("subscription.activated", {"subscription": old})
    )
    assert not await premium(user)


async def test_price_changed_at_the_provider_is_flagged(make_client, client, admin, fake, published):
    user = await make_client()
    _, sid, _ = await subscribe(user, fake)
    fake.subs[sid] |= {"plan_id": "plan_other", "quantity": 50}
    event = razorpay_event("subscription.updated", {"subscription": fake.subs[sid]})
    r = await client.post(f"{B}/webhooks/razorpay", **event)
    assert (r.status_code, r.json()) == (200, {"status": "mismatch"})
    assert (await user.get(f"{B}/subscription")).json()["subscription"]["seats"] == 1
    assert (await admin.get("/api/v1/admin/metrics")).json()["payments"]["unmatched_webhooks"] == 1


async def test_unknown_and_unrelated_events(client, fake, published):
    fake.subs["sub_else"] = {"id": "sub_else", "status": "active", "plan_id": "p", "notes": []}
    r = await client.post(
        f"{B}/webhooks/razorpay",
        **razorpay_event("subscription.activated", {"subscription": fake.subs["sub_else"]}),
    )
    assert r.json() == {"status": "unmatched"}
    r = await client.post(
        f"{B}/webhooks/razorpay", **razorpay_event("payment.captured", {"payment": {"id": "p"}})
    )
    assert r.json() == {"status": "ignored"}


async def test_oversized_webhook_is_refused(client, fake):
    assert (await client.post(f"{B}/webhooks/razorpay", content=b"x" * 1_000_001)).status_code == 413


# --- Stripe


async def test_stripe_purchase_and_webhooks(make_client, client, fake, published, session):
    user = await make_client()
    c = await checkout(user, "stripe")
    assert c["checkout"]["redirect_url"].startswith("https://")
    cid = next(iter(fake.sessions))
    ours = {"subscription_id": c["subscription_id"]}
    r = await user.post(f"{B}/verify", json={**ours, "session_id": cid})
    assert (r.status_code, code(r)) == (400, "payment_not_verified")  # not paid yet
    sid, iid = fake.pay_stripe(cid)
    assert (await user.post(f"{B}/verify", json={**ours, "session_id": "cs_other"})).status_code == 400

    invoice = {
        "id": iid,
        "parent": {"type": "subscription_details", "subscription_details": {"subscription": sid}},
    }
    r = await client.post(f"{B}/webhooks/stripe", **stripe_event("invoice.paid", invoice))
    assert r.json() == {"status": "processed"}  # arrives before /verify and is matched by our reference
    assert await premium(user)
    r = await user.post(f"{B}/verify", json={**ours, "session_id": cid})
    assert r.json()["premium"] is True
    payment = (await session.scalars(select(Payment))).one()
    assert (payment.provider_payment_id, payment.refund_ref, payment.currency) == (iid, f"pi_{iid}", "USD")

    r = await user.post(f"{B}/cancel")
    assert r.json()["cancel_at_period_end"] is True and fake.subs[sid]["cancel_at_period_end"] is True
    assert await premium(user)
    fake.subs[sid]["status"] = "canceled"
    await client.post(f"{B}/webhooks/stripe", **stripe_event("customer.subscription.deleted", {"id": sid}))
    assert (await user.get(f"{B}/subscription")).json()["subscription"]["status"] == "cancelled"


async def test_stripe_failed_invoice_then_paid(make_client, client, fake, published, session):
    await checkout(await make_client(), "stripe")
    sid, iid = fake.pay_stripe(next(iter(fake.sessions)))
    obj = {"id": iid, "subscription": sid}  # field position in older webhook API versions
    fake.invoices[iid] |= {"status": "open", "amount_due": 15000}
    await client.post(f"{B}/webhooks/stripe", **stripe_event("invoice.payment_failed", obj))
    assert (await session.scalars(select(Payment.status))).all() == ["failed"]
    fake.invoices[iid]["status"] = "paid"
    await client.post(f"{B}/webhooks/stripe", **stripe_event("invoice.paid", obj))
    await session.rollback()
    assert (await session.scalars(select(Payment.status))).all() == ["paid"]


async def test_stripe_signature_rules(client, fake):
    for event in (
        stripe_event("x", {}, secret="wrong"),
        stripe_event("x", {}, at=int(time.time()) - 3600),
        {"content": b"{}", "headers": {}},
        {"content": b"{}", "headers": {"Stripe-Signature": "t=abc,v1=1"}},
    ):
        assert (await client.post(f"{B}/webhooks/stripe", **event)).status_code == 400
    assert (
        await client.post(f"{B}/webhooks/stripe", **stripe_event("customer.created", {}))
    ).status_code == 200


# --- access over time


async def _set(session, ours, **values):
    row = await session.get(Subscription, uuid.UUID(ours), populate_existing=True)
    for k, v in values.items():
        setattr(row, k, v)
    await session.commit()


async def test_access_follows_the_paid_period(make_client, fake, published, session):
    user = await make_client()
    ours, _, _ = await subscribe(user, fake)
    now = datetime.now(UTC)
    day = timedelta(days=1)
    cases = [
        (dict(status="active", current_period_end=now - day), True),  # renewal webhook is late
        (dict(status="active", current_period_end=now - 4 * day), False),
        (dict(status="active", current_period_end=now - day, cancel_at_period_end=True), False),
        (
            dict(
                status="past_due",
                current_period_end=now + 20 * day,
                past_due_since=now - day,
                cancel_at_period_end=False,
            ),
            True,
        ),
        (dict(status="past_due", past_due_since=now - 4 * day), False),
        (dict(status="cancelled", cancel_at_period_end=True), True),  # already paid for
        (dict(status="cancelled", cancel_at_period_end=False), False),
        (dict(status="unpaid"), False),
        (dict(status="paused"), False),
        (dict(status="pending"), False),
    ]
    for values, expected in cases:
        await _set(session, ours, **values)
        assert await service.has_premium(session, user.user.id) is expected, values


async def test_cancel_keeps_paid_time_and_works_once(make_client, fake, published):
    user = await make_client()
    _, sid, _ = await subscribe(user, fake)
    r = await user.post(f"{B}/cancel")
    assert r.json()["cancel_at_period_end"] is True and r.json()["status"] == "active"
    assert fake.calls[-1][2] == {"cancel_at_cycle_end": 1}
    assert await premium(user)
    assert code(await user.post(f"{B}/cancel")) == "already_cancelled"


async def test_deleting_an_account_stops_charges_first(make_client, fake, published, session):
    user = await make_client()
    uid = user.user.id
    _, sid, _ = await subscribe(user, fake)
    fake.fail = httpx.ConnectError("down")
    with pytest.raises(Exception, match="payment provider"):
        await run_user_delete(session, uid)
    fake.fail = None
    await run_user_delete(session, uid)
    await session.commit()
    assert fake.subs[sid]["status"] == "cancelled"
    await session.delete(await session.get(User, uid))
    await session.commit()
    payment = (await session.scalars(select(Payment))).one()
    assert payment.user_id is None  # accounts stay correct, without the person


async def test_reconcile_repairs_missed_webhooks(make_client, fake, published, session):
    user = await make_client()
    sid = (await checkout(user))["checkout"]["subscription_id"]
    fake.pay_razorpay(sid)
    assert await service.reconcile(session) == {"checked": 1, "failed": 0}
    assert await premium(user)
    fake.subs[sid]["status"] = "halted"
    await service.reconcile(session)
    assert not await premium(user)


# --- refunds


async def test_refunds(make_client, client, admin, fake, published, session):
    user = await make_client()
    await subscribe(user, fake)
    payment = (await admin.get("/api/v1/admin/payments")).json()["items"][0]

    async def refund(**extra):
        return await admin.post(
            "/api/v1/admin/refunds", json={"payment_id": payment["id"], "reason": "asked", **extra}
        )

    assert code(await refund(amount_minor=15001)) == "refund_too_large"
    r = await refund(amount_minor=5000)
    assert (r.status_code, r.json()["status"]) == (201, "succeeded")

    fake.fail = httpx.Response(400, json={"error": {"description": "not allowed"}})
    assert (await refund(amount_minor=1000)).json()["status"] == "failed"
    fake.fail = httpx.ReadTimeout("slow")
    unknown = (await refund(amount_minor=6000)).json()
    assert unknown["status"] == "unknown"
    fake.fail = None
    # The unanswered 6000 stays reserved, so it cannot be sent twice.
    assert (await refund(amount_minor=5000)).json()["error"]["details"] == {"refundable_minor": 4000}

    entity = {
        "id": "rfnd_late",
        "amount": 6000,
        "currency": "USD",
        "status": "processed",
        "payment_id": payment["id"],
        "notes": {"nx_refund_id": unknown["id"]},
    }
    r = await client.post(f"{B}/webhooks/razorpay", **razorpay_event("refund.processed", {"refund": entity}))
    assert r.json() == {"status": "processed"}
    row = await session.get(Refund, uuid.UUID(unknown["id"]))
    assert (row.status, row.provider_refund_id) == ("succeeded", "rfnd_late")
    results = await asyncio.gather(refund(), refund())
    assert sorted(r.status_code for r in results) == [201, 409]
    assert (await user.post("/api/v1/admin/refunds", json={})).status_code == 403


async def test_refund_made_in_the_provider_dashboard(make_client, client, fake, published, session):
    _, _, proof = await subscribe(await make_client(), fake)
    entity = {
        "id": "rfnd_x",
        "amount": 15000,
        "currency": "USD",
        "status": "processed",
        "notes": [],
        "payment_id": proof["razorpay_payment_id"],
    }
    for _ in range(2):
        await client.post(f"{B}/webhooks/razorpay", **razorpay_event("refund.processed", {"refund": entity}))
    assert (await session.scalars(select(Refund))).one().amount_minor == 15000


async def test_wrong_plan_and_seat_combinations(make_client, published):
    user = await make_client()
    assert code(await user.post(f"{B}/checkout", json={"seats": 5})) == "invalid_seats"
    assert code(await user.post(f"{B}/checkout", json={"plan_code": "institutional"})) == "wrong_plan_kind"
    assert code(await user.post(f"{B}/checkout", json={"plan_code": "nope"})) == "plan_not_found"
    r = await user.post(
        f"{B}/checkout", json={"plan_code": "institutional", "institution_id": str(uuid.uuid4())}
    )
    assert r.status_code == 404
