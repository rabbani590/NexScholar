import uuid
from datetime import timedelta

import httpx
import pytest

from app.modules.billing import service
from app.modules.billing.models import Subscription
from tests.billing.fakes import razorpay_event, stripe_event
from tests.billing.test_billing import B, checkout, code, subscribe

A = "/api/v1/admin"


@pytest.fixture
def plan(admin, published):
    async def make(code, amount, **extra):
        body = {"code": code, "name": code, "amount_minor": amount, "ai_budget_usd": "60", **extra}
        made = (await admin.post(f"{A}/plans", json=body)).json()
        for provider in ("razorpay", "stripe"):
            r = await admin.post(f"{A}/plans/{made['id']}/publish", json={"provider": provider})
            assert r.status_code == 200, r.text
        return r.json()

    return make


async def subscribe_stripe(client, fake):
    c = await checkout(client, "stripe")
    cid = list(fake.sessions)[-1]
    sid, _ = fake.pay_stripe(cid)
    r = await client.post(f"{B}/verify", json={"subscription_id": c["subscription_id"], "session_id": cid})
    assert r.json()["premium"] is True, r.text
    return c["subscription_id"], sid


async def state(client):
    return (await client.get(f"{B}/subscription")).json()


async def buy(client, fake, provider):
    if provider == "stripe":
        return await subscribe_stripe(client, fake)
    return (await subscribe(client, fake))[:2]


@pytest.mark.parametrize("provider", ["razorpay", "stripe"])
async def test_upgrade_starts_now(make_client, fake, plan, provider):
    await plan("team", 30000)
    user = await make_client()
    await buy(user, fake, provider)
    before = len(fake.calls)
    p = (await user.post(f"{B}/change-plan/preview", json={"plan_code": "team"})).json()
    assert (p["starts"], p["current_total_minor"], p["new_total_minor"]) == ("now", 15000, 30000)
    assert len(fake.calls) == before  # a preview touches nothing
    r = await user.post(f"{B}/change-plan", json={"plan_code": "team"})
    assert r.status_code == 200, r.text
    assert r.json()["payment_url"] is None and r.json()["subscription"]["pending_change"] is None
    now = await state(user)
    assert now["plan"]["code"] == "team" and now["ai_budget_usd"] == 60
    assert now["subscription"]["unit_amount_minor"] == 30000
    assert code(await user.post(f"{B}/change-plan", json={"plan_code": "team"})) == "same_plan"


@pytest.mark.parametrize("provider", ["razorpay", "stripe"])
async def test_downgrade_waits_for_the_period_end(make_client, client, fake, plan, provider):
    await plan("light", 5000)
    user = await make_client()
    _, sid = await buy(user, fake, provider)
    r = await user.post(f"{B}/change-plan", json={"plan_code": "light"})
    waiting = r.json()["subscription"]["pending_change"]
    assert waiting["plan_code"] == "light" and waiting["effective_at"]

    async def hook():
        event = (
            stripe_event("customer.subscription.updated", {"id": sid})
            if provider == "stripe"
            else razorpay_event("subscription.updated", {"subscription": {"id": sid}})
        )
        assert (await client.post(f"{B}/webhooks/{provider}", **event)).json() == {"status": "processed"}

    await hook()
    assert (await state(user))["plan"]["code"] == "premium_researcher"  # already paid for
    assert code(await user.post(f"{B}/change-plan", json={"plan_code": "light"})) == "change_in_progress"
    fake.renew(sid)
    await hook()
    after = await state(user)
    assert after["plan"]["code"] == "light" and after["subscription"]["pending_change"] is None
    assert after["subscription"]["unit_amount_minor"] == 5000


@pytest.mark.parametrize("provider", ["razorpay", "stripe"])
async def test_undo(make_client, fake, plan, provider):
    await plan("light", 5000)
    user = await make_client()
    _, sid = await buy(user, fake, provider)
    await user.post(f"{B}/change-plan", json={"plan_code": "light"})
    r = await user.post(f"{B}/change-plan/undo")
    assert r.status_code == 200 and r.json()["pending_change"] is None
    fake.renew(sid)
    assert (await state(user))["plan"]["code"] == "premium_researcher"
    assert code(await user.post(f"{B}/change-plan/undo")) == "nothing_to_undo"


async def test_declined_upgrade_keeps_the_old_plan(make_client, client, fake, plan):
    new = await plan("team", 30000)
    user = await make_client()
    _, sid = await subscribe_stripe(user, fake)
    fake.decline = True
    r = await user.post(f"{B}/change-plan", json={"plan_code": "team"})
    assert r.json()["payment_url"] == "https://stripe.test/due"
    now = await state(user)
    assert now["plan"]["code"] == "premium_researcher"
    assert now["subscription"]["pending_change"]["payment_url"]
    # The person pays the invoice; Stripe applies the change.
    fake.subs[sid]["pending_update"] = None
    fake.subs[sid]["items"]["data"][0]["price"] = {"id": new["provider_refs"]["stripe"]}
    event = stripe_event("customer.subscription.pending_update_applied", {"id": sid})
    assert (await client.post(f"{B}/webhooks/stripe", **event)).json() == {"status": "processed"}
    assert (await state(user))["plan"]["code"] == "team"


async def test_refused_and_unanswered_changes(make_client, fake, plan, session, monkeypatch):
    new = await plan("team", 30000)
    user = await make_client()
    ours, sid, _ = await subscribe(user, fake)
    upi = {"error": {"description": "subscriptions cannot be updated when payment mode is UPI"}}
    fake.fail = httpx.Response(400, json=upi)
    r = await user.post(f"{B}/change-plan", json={"plan_code": "team"})
    assert (r.status_code, code(r)) == (409, "change_refused") and "UPI" in r.text
    fake.fail = httpx.ReadTimeout("slow")
    r = await user.post(f"{B}/change-plan", json={"plan_code": "team"})
    assert (r.status_code, code(r)) == (502, "change_unconfirmed")
    fake.fail = None
    assert code(await user.post(f"{B}/change-plan", json={"plan_code": "team"})) == "change_in_progress"
    row = await session.get(Subscription, uuid.UUID(ours), populate_existing=True)
    await service.refresh(session, row.id)
    assert row.pending_change  # still within the day
    real = service.now
    with monkeypatch.context() as m:
        m.setattr(service, "now", lambda: real() + timedelta(days=2))
        await service.refresh(session, row.id)
    assert row.pending_change is None  # it never happened
    # And the other outcome: it did happen, and reconcile finds out.
    fake.fail = httpx.ReadTimeout("slow")
    await user.post(f"{B}/change-plan", json={"plan_code": "team"})
    fake.fail = None
    fake.subs[sid]["plan_id"] = new["provider_refs"]["razorpay"]
    await service.reconcile(session)
    assert (await state(user))["plan"]["code"] == "team"


async def test_changes_that_are_not_offered(make_client, admin, fake, plan, session):
    await plan("yearly", 100000, interval="year")
    await plan("campus", 9000, kind="institution")
    user, other = await make_client(), await make_client()
    ours, sid, _ = await subscribe(user, fake)
    for body, expected in [
        ({"plan_code": "yearly"}, "interval_change"),
        ({"plan_code": "campus"}, "plan_not_found"),
        ({"plan_code": "nope"}, "plan_not_found"),
        ({"plan_code": "premium_researcher", "seats": 2}, "invalid_seats"),
    ]:
        assert code(await user.post(f"{B}/change-plan", json=body)) == expected
    for path in ("change-plan", "change-plan/preview", "change-plan/undo", "payment-method"):
        body = {"plan_code": "yearly", "subscription_id": ours}
        assert (await other.post(f"{B}/{path}", json=body)).status_code == 404, path
    r = await other.post(f"{B}/payment-method/confirm", json={"subscription_id": ours, "session_id": "cs_1"})
    assert r.status_code == 404
    await user.post(f"{B}/cancel")
    assert code(await user.post(f"{B}/change-plan", json={"plan_code": "yearly"})) == "subscription_ending"


async def test_institution_changes_seats(make_client, admin, fake, plan, session):
    from tests.institutions.test_institutions import invite, make_university

    uid, head, _ = await make_university(admin, make_client, seats=0)
    await plan("campus", 9000, kind="institution")
    c = await checkout(head, plan_code="campus", institution_id=uid, seats=3)
    proof = fake.pay_razorpay(c["checkout"]["subscription_id"])
    ours = {"subscription_id": c["subscription_id"]}
    await head.post(f"{B}/verify", json={**ours, **proof})
    r = await head.post(f"{B}/change-plan", json={**ours, "plan_code": "campus", "seats": 4})
    assert r.status_code == 200 and r.json()["subscription"]["seats"] == 4
    for _ in range(2):
        assert (await invite(head, uid, await make_client())).status_code == 201
    r = await head.post(f"{B}/change-plan", json={**ours, "plan_code": "campus", "seats": 1})
    assert code(r) == "seats_in_use"
    r = await head.post(f"{B}/change-plan", json={**ours, "plan_code": "campus", "seats": 2})
    assert r.json()["subscription"]["pending_change"]["seats"] == 2
    assert await service.seat_capacity(session, uuid.UUID(uid)) == 4  # paid until the period ends
    assert code(await invite(head, uid, await make_client())) == "no_free_seats"  # but not given away again


async def test_razorpay_card_update(make_client, fake, published):
    user = await make_client()
    ours, sid, _ = await subscribe(user, fake)
    fake.subs[sid]["status"] = "pending"
    await service_refresh(user, ours, fake)
    r = await user.post(f"{B}/payment-method")
    assert r.json()["checkout"]["subscription_card_change"] is True
    assert r.json()["checkout"]["subscription_id"] == sid
    fake.subs[sid]["status"] = "active"  # Razorpay charged the open invoice on the new card
    r = await user.post(f"{B}/payment-method/confirm", json={"subscription_id": ours})
    assert r.json()["status"] == "active"


async def service_refresh(user, ours, fake):
    r = await user.post(f"{B}/payment-method/confirm", json={"subscription_id": ours})
    assert r.json()["status"] == "past_due"


@pytest.mark.parametrize("through", ["browser", "webhook"])
async def test_stripe_card_update(make_client, client, fake, published, through):
    user, other = await make_client(), await make_client()
    ours, sid = await subscribe_stripe(user, fake)
    theirs, their_sid = await subscribe_stripe(other, fake)
    fake.subs[sid] |= {"status": "past_due", "latest_invoice": "in_open"}
    r = await user.post(f"{B}/payment-method")
    assert r.json()["checkout"]["redirect_url"].startswith("https://")
    cid = list(fake.sessions)[-1]
    confirm = {"subscription_id": ours, "session_id": cid}
    assert code(await user.post(f"{B}/payment-method/confirm", json=confirm)) == "card_not_confirmed"
    fake.sessions[cid]["status"] = "complete"
    # Someone else's finished card page cannot be attached to one's own subscription.
    r = await other.post(f"{B}/payment-method/confirm", json={"subscription_id": theirs, "session_id": cid})
    assert code(r) == "card_not_confirmed"
    assert "default_payment_method" not in fake.subs[their_sid]
    if through == "browser":
        assert (await user.post(f"{B}/payment-method/confirm", json=confirm)).json()["status"] == "active"
    else:
        event = stripe_event("checkout.session.completed", fake.sessions[cid])
        assert (await client.post(f"{B}/webhooks/stripe", **event)).json() == {"status": "processed"}
    assert fake.subs[sid]["default_payment_method"] == "pm_new"
    assert (await state(user))["subscription"]["status"] == "active"  # the open invoice was paid


async def test_free_access_has_no_card_or_plan_change(make_client, admin, published):
    user = await make_client()
    end = (service.now() + timedelta(days=9)).isoformat()
    body = {"user_id": str(user.user.id), "reason": "pilot user", "ends_at": end}
    await admin.post(f"{A}/subscriptions/grant", json=body)
    assert code(await user.post(f"{B}/payment-method")) == "no_online_payment"
