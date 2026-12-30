# ruff: noqa: E501
import asyncio
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.modules.usage import alerts_mail, service
from app.modules.usage.models import UsageAlert
from app.modules.usage.pricing import Tokens


@pytest.fixture
def outbox(monkeypatch):
    mails, state = [], {"result": "sent"}

    async def send(to, subject, body):
        if state["result"] == "sent":
            mails.append((to, subject, body))
        return state["result"]

    monkeypatch.setattr(alerts_mail.email, "send", send)
    mails_state = type("Outbox", (), {"mails": mails, "state": state})
    return mails_state


async def spend(session, user, usd):
    await service.record(session, user_id=user.id, model="claude-opus-5-6", tokens=Tokens(), cost_usd=Decimal(usd))


async def states(session):
    rows = await session.scalars(
        select(UsageAlert).order_by(UsageAlert.threshold).execution_options(populate_existing=True)
    )
    return {a.threshold: a.email_status for a in rows}


async def test_one_email_about_the_highest_threshold(claude, make_client, session, outbox):
    user = (await make_client()).user
    await spend(session, user, "25")
    assert await alerts_mail.deliver(session) == 1 and await alerts_mail.deliver(session) == 0
    [(to, subject, body)] = outbox.mails
    assert to == user.email and "80%" in subject and "USD 25.00 of USD 30.00" in body
    assert await states(session) == {50: "superseded", 80: "sent"}
    await spend(session, user, "5")
    await alerts_mail.deliver(session)
    assert "used up" in outbox.mails[1][1]


async def test_failed_email_is_tried_again_but_not_for_ever(claude, make_client, session, outbox):
    await spend(session, (await make_client()).user, "16")
    outbox.state["result"] = "failed"
    for _ in range(alerts_mail.MAX_ATTEMPTS + 2):
        await alerts_mail.deliver(session)
    assert await states(session) == {50: "failed"}
    outbox.state["result"] = "sent"
    assert await alerts_mail.deliver(session) == 0
    await spend(session, (await make_client()).user, "16")
    outbox.state["result"] = "failed"
    await alerts_mail.deliver(session)
    outbox.state["result"] = "sent"
    assert await alerts_mail.deliver(session) == 1


async def test_switched_off_by_the_user(claude, make_client, session, outbox):
    await spend(session, (await make_client(preferences={"ai_budget_emails": False})).user, "16")
    await alerts_mail.deliver(session)
    assert outbox.mails == [] and await states(session) == {50: "off"}


async def test_without_a_mail_server(claude, make_client, session):
    await spend(session, (await make_client()).user, "16")
    await alerts_mail.deliver(session)
    assert await states(session) == {50: "not_configured"}


async def test_sent_at_once_by_the_running_server(make_client, session, outbox):
    await spend(session, (await make_client()).user, "1000")
    await asyncio.gather(*alerts_mail._tasks)
    assert len(outbox.mails) == 1


def test_next_month_in_december():
    a = UsageAlert(month="2026-12", threshold=100, spent_usd=Decimal(30), budget_usd=Decimal(30))
    assert "01 January 2027" in alerts_mail.wording(type("U", (), {"name": "A"}), a)[1]


async def test_hourly_job(claude, make_client, session, outbox):
    from app.modules.usage.tasks import budget_emails

    await spend(session, (await make_client()).user, "16")
    assert await asyncio.to_thread(budget_emails) == 1
