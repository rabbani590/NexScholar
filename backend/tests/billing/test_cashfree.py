import httpx
import pytest
import pytest_asyncio
from sqlalchemy import select

from app.modules.billing.config import billing_settings
from app.modules.billing.models import Payment, Refund
from app.modules.billing.providers import PROVIDERS
from tests.billing.fake_cashfree import APP_ID, SECRET, FakeCashfree, event

A, B, HOOK = "/api/v1/admin", "/api/v1/billing", "/api/v1/billing/webhooks/cashfree"
PHONE = "+919900000000"


@pytest.fixture
def cash(monkeypatch):
    monkeypatch.setattr(billing_settings, "cashfree_app_id", APP_ID)
    monkeypatch.setattr(billing_settings, "cashfree_secret_key", SECRET)
    fake = FakeCashfree()
    monkeypatch.setattr(PROVIDERS["cashfree"], "transport", httpx.MockTransport(fake), raising=False)
    return fake


@pytest.fixture
def publish(admin, cash):
    async def make(code, amount, currency="INR", **extra):
        body = {"code": code, "name": code, "amount_minor": amount, "currency": currency, **extra}
        plan = (await admin.post(f"{A}/plans", json=body)).json()
        return await admin.post(f"{A}/plans/{plan['id']}/publish", json={"provider": "cashfree"})

    return make


@pytest_asyncio.fixture
async def india(publish):
    r = await publish("premium_india", 1271100)
    assert r.status_code == 200, r.text
    return r.json()


async def start(client, **extra):
    body = {"provider": "cashfree", "plan_code": "premium_india", "phone": PHONE, **extra}
    return await client.post(f"{B}/checkout", json=body)


async def buy(client, cash, charge=True):
    r = await start(client)
    assert r.status_code == 201, r.text
    sid = r.json()["subscription_id"]
    cash.approve(sid)
    if charge:
        cash.charge(sid)
    r = await client.post(f"{B}/verify", json={"subscription_id": sid})
    assert r.status_code == 200, r.text
    return sid, r.json()


async def state(client):
    return (await client.get(f"{B}/subscription")).json()


def code(r):
    return r.json()["error"]["code"]


async def test_purchase_from_checkout_to_first_charge(make_client, client, cash, india):
    user = await make_client()
    r = await start(user)
    assert r.status_code == 201, r.text
    sid, pay = r.json()["subscription_id"], r.json()["checkout"]
    assert pay == {"cashfree_session_id": f"sub_session_{sid}", "mode": "sandbox"}
    sent = cash.calls[-1][2]
    assert sent["authorization_details"] == {
        "authorization_amount": 1,
        "authorization_amount_refund": True,
        "payment_methods": ["card", "upi"],
    }
    assert sent["customer_details"]["customer_phone"] == PHONE
    assert sent["subscription_meta"]["return_url"].endswith(f"/billing/return?subscription_id={sid}")
    # The browser comes back without having approved anything.
    r = await user.post(f"{B}/verify", json={"subscription_id": sid})
    assert r.status_code == 200 and r.json()["premium"] is False
    cash.approve(sid)
    r = await user.post(f"{B}/verify", json={"subscription_id": sid})
    assert r.json()["premium"] is True
    assert (await user.get(f"{B}/payments")).json()["total"] == 0  # the refunded approval is no payment
    paid = cash.charge(sid, on=1) | {"payment_currency": "INR"}
    r = await client.post(HOOK, **event("SUBSCRIPTION_PAYMENT_SUCCESS", paid))
    assert r.json() == {"status": "processed"}
    row = (await user.get(f"{B}/payments")).json()["items"][0]
    assert (row["amount_minor"], row["currency"], row["status"]) == (1271100, "INR", "paid")


async def test_dollar_plan_takes_cards_only_and_other_currencies_are_refused(make_client, cash, publish):
    assert (await publish("premium_world", 15000, "USD")).status_code == 200
    assert (await start(await make_client(), plan_code="premium_world")).status_code == 201
    assert cash.calls[-1][2]["authorization_details"]["payment_methods"] == ["card"]
    plan = cash.calls[0][2]
    assert (plan["plan_currency"], plan["plan_recurring_amount"], plan["plan_max_amount"]) == ("USD", 150, 150)
    r = await publish("premium_japan", 15000, "JPY")
    assert (r.status_code, code(r)) == (409, "not_supported")


async def test_phone_number_is_needed_and_checked(make_client, cash, india):
    user = await make_client()
    r = await start(user, phone=None)
    assert (r.status_code, code(r)) == (409, "not_supported") and "phone" in r.json()["error"]["message"]
    assert (await start(user, phone="call me")).status_code == 422


async def test_one_person_cannot_verify_anothers(make_client, cash, india):
    sid, _ = await buy(await make_client(), cash)
    other = await make_client()
    assert (await other.post(f"{B}/verify", json={"subscription_id": sid})).status_code == 404
    assert (await state(other))["premium"] is False


@pytest.mark.parametrize("change", ["secret", "body", "time", "missing"])
async def test_forged_webhooks_are_refused(client, cash, change):
    sent = event("SUBSCRIPTION_STATUS_CHANGED", {}, "wrong" if change == "secret" else SECRET)
    if change == "body":
        sent["content"] += b" "
    if change == "time":
        sent["headers"]["x-webhook-timestamp"] = "1"
    if change == "missing":
        del sent["headers"]["x-webhook-signature"]
    r = await client.post(HOOK, **sent)
    assert (r.status_code, code(r)) == (400, "invalid_signature")


async def test_webhook_alone_activates_and_a_repeat_counts_once(make_client, client, cash, india, session):
    user = await make_client()
    sid = (await start(user)).json()["subscription_id"]
    cash.approve(sid)
    details = {"subscription_details": {"subscription_id": sid, "subscription_status": "ACTIVE"}}
    assert (await client.post(HOOK, **event("SUBSCRIPTION_STATUS_CHANGED", details))).json()["status"] == "processed"
    assert (await state(user))["premium"] is True
    sent = event("SUBSCRIPTION_PAYMENT_SUCCESS", cash.charge(sid) | {"payment_currency": "INR"})
    assert (await client.post(HOOK, **sent)).json() == {"status": "processed"}
    assert (await client.post(HOOK, **sent)).json() == {"status": "duplicate"}
    assert len((await session.scalars(select(Payment))).all()) == 1


async def test_a_message_that_claims_a_payment_cannot_turn_premium_on(make_client, client, cash, india):
    user = await make_client()
    sid = (await start(user)).json()["subscription_id"]
    details = {"subscription_details": {"subscription_id": sid, "subscription_status": "ACTIVE"}}
    await client.post(HOOK, **event("SUBSCRIPTION_STATUS_CHANGED", details))
    assert (await state(user))["premium"] is False


@pytest.mark.parametrize("status", ["ACTIVE", "ON_HOLD"])
async def test_failed_renewal_has_grace_but_a_failed_first_charge_has_none(make_client, client, cash, india, status):
    old, new = await make_client(), await make_client()
    first, _ = await buy(old, cash)
    second, _ = await buy(new, cash, charge=False)
    for sid in (first, second):
        failed = cash.charge(sid, "FAILED", on=1) | {"payment_currency": "INR"}
        cash.subs[sid]["subscription_status"] = status
        assert (await client.post(HOOK, **event("SUBSCRIPTION_PAYMENT_FAILED", failed))).status_code == 200
    renewal, start_ = await state(old), await state(new)
    assert (renewal["premium"], renewal["subscription"]["status"]) == (True, "past_due")
    assert (start_["premium"], start_["subscription"]["status"]) == (False, "unpaid")


async def test_cancelled_here_or_at_the_bank_keeps_the_paid_time(make_client, client, cash, india):
    here, bank, card = [await make_client() for _ in range(3)]
    sid, _ = await buy(here, cash)
    r = await here.post(f"{B}/cancel")
    assert r.status_code == 200 and cash.subs[sid]["subscription_status"] == "CANCELLED"
    for user, status in ((here, None), (bank, "CUSTOMER_CANCELLED"), (card, "CARD_EXPIRED")):
        if status:
            sid, _ = await buy(user, cash)
            cash.subs[sid] |= {"subscription_status": status, "next_schedule_date": None}
        details = {"subscription_details": {"subscription_id": sid}}
        await client.post(HOOK, **event("SUBSCRIPTION_STATUS_CHANGED", details))
        now = await state(user)
        assert (now["premium"], now["subscription"]["status"]) == (True, "cancelled")
        assert now["subscription"]["current_period_end"]


async def test_cheaper_plan_waits_and_a_dearer_one_needs_a_new_approval(make_client, client, cash, india, publish):
    await publish("light", 500000)
    await publish("team", 1400000)
    user = await make_client()
    sid, _ = await buy(user, cash)
    r = await user.post(f"{B}/change-plan", json={"plan_code": "team"})
    assert (r.status_code, code(r)) == (409, "change_refused")
    assert (await state(user))["subscription"]["pending_change"] is None
    r = await user.post(f"{B}/change-plan", json={"plan_code": "light"})
    assert r.json()["subscription"]["pending_change"]["plan_code"] == "light"
    assert (await state(user))["plan"]["code"] == "premium_india"  # already paid for
    r = await user.post(f"{B}/change-plan/undo")
    assert r.status_code == 200 and r.json()["pending_change"] is None
    await user.post(f"{B}/change-plan", json={"plan_code": "light"})
    paid = cash.charge(sid, on=30) | {"payment_currency": "INR"}
    await client.post(HOOK, **event("SUBSCRIPTION_PAYMENT_SUCCESS", paid))
    assert (await state(user))["plan"]["code"] == "light"
    r = await user.post(f"{B}/payment-method")
    assert (r.status_code, code(r)) == (409, "not_supported")


async def test_refund_and_its_confirmation(make_client, client, admin, cash, india, session):
    user = await make_client()
    sid, _ = await buy(user, cash)
    payment = (await user.get(f"{B}/payments")).json()["items"][0]
    r = await admin.post(f"{A}/refunds", json={"payment_id": payment["id"], "reason": "asked for it"})
    assert r.status_code < 300, r.text
    row = (await session.scalars(select(Refund))).one()
    assert (row.status, row.amount_minor, row.currency) == ("processing", 1271100, "INR")
    sent = cash.calls[-1][2]
    assert (sent["refund_amount"], sent["refund_id"], sent["payment_id"]) == (12711, str(row.id), "ab-1001")
    done = {
        "cf_refund_id": "9001",
        "refund_id": sent["refund_id"],
        "refund_amount": 12711.0,
        "refund_status": "SUCCESS",
    }
    await client.post(HOOK, **event("SUBSCRIPTION_REFUND_STATUS", done))
    # Another one, issued in Cashfree's own dashboard.
    other = done | {"cf_refund_id": "9002", "refund_id": "by-hand", "cf_payment_id": "1001", "refund_amount": 5}
    assert (await client.post(HOOK, **event("SUBSCRIPTION_REFUND_STATUS", other))).json() == {"status": "processed"}
    await session.rollback()
    rows = (await session.execute(select(Refund.status, Refund.currency, Refund.amount_minor))).all()
    assert sorted(map(tuple, rows)) == [("succeeded", "INR", 500), ("succeeded", "INR", 1271100)]


async def test_cashfree_errors_are_not_shown_as_success(make_client, cash, india):
    user = await make_client()
    cash.fail = httpx.Response(400, json={"message": "customer_phone is invalid", "code": "x", "type": "y"})
    r = await start(user)
    assert (r.status_code, code(r)) == (502, "payment_provider_error")
    assert (await state(user))["subscription"] is None
