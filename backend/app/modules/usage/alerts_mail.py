# ruff: noqa: E501
"""Emails about the monthly AI allowance. Sent at once; an hourly job repeats what failed or was cut off."""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
import uuid

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app import email
from app.config import settings
from app.models import User

from .models import UsageAlert

log = logging.getLogger("nexscholar.usage")
MAX_ATTEMPTS = 5
KEEP_TRYING = dt.timedelta(days=2)
CUT_OFF = dt.timedelta(minutes=10)
PREFERENCE = "ai_budget_emails"  # User.preferences[...] = false turns these emails off
_tasks: set[asyncio.Task] = set()


def wording(user: User, alert: UsageAlert) -> tuple[str, str]:
    year, month = map(int, alert.month.split("-"))
    first = dt.date(year + month // 12, month % 12 + 1, 1)
    if alert.threshold >= 100:
        subject = "Your NexScholar AI allowance for this month is used up"
        what = "You have used all of this month's AI allowance, so the assistant cannot answer new requests for now."
    else:
        subject = f"You have used {alert.threshold}% of this month's NexScholar AI allowance"
        what = "The assistant keeps working until the allowance is used up."
    return subject, (
        f"Hello {user.name},\n\n{what}\n\n"
        f"Used when this message was written: USD {alert.spent_usd:.2f} of USD {alert.budget_usd:.2f}.\n"
        f"The allowance starts again on {first:%d %B %Y} (UTC). Your projects, documents and conversations stay available.\n\n"
        f"Open NexScholar: {settings.frontend_url.rstrip('/')}\n"
    )


async def deliver(session: AsyncSession, user_id: uuid.UUID | None = None) -> int:
    """Send what is waiting, for one user or for all. One email for each user and month, about the highest threshold."""
    now = dt.datetime.now(dt.UTC)
    waiting = UsageAlert.email_status.in_(("pending", "failed")) | (
        (UsageAlert.email_status == "sending") & (UsageAlert.updated_at < now - CUT_OFF)
    )
    q = select(UsageAlert).where(
        waiting, UsageAlert.email_attempts < MAX_ATTEMPTS, UsageAlert.created_at > now - KEEP_TRYING
    )
    if user_id:
        q = q.where(UsageAlert.user_id == user_id)
    rows = list(
        await session.scalars(q.order_by(UsageAlert.threshold.desc()).limit(500).with_for_update(skip_locked=True))
    )
    best: dict[tuple[uuid.UUID, str], UsageAlert] = {}
    for a in rows:
        top = best.setdefault((a.user_id, a.month), a)
        a.email_status = "sending" if a is top else "superseded"
        a.email_attempts += a is top
    await session.commit()  # claimed: no other process sends these, and no lock is held while the mail server answers
    sent = 0
    for a in best.values():
        user = await session.get(User, a.user_id)
        if user is None:
            continue
        if not user.is_active or (user.preferences or {}).get(PREFERENCE) is False:
            state = "off"
        else:
            subject, body = wording(user, a)
            await session.commit()
            state = await email.send(user.email, subject, body)
        await session.execute(update(UsageAlert).where(UsageAlert.id == a.id).values(email_status=state))
        await session.commit()
        sent += state == "sent"
    return sent


async def _deliver_now(user_id: uuid.UUID) -> None:
    from app.modules.ai.db import session_scope

    try:
        async with session_scope() as session:
            await deliver(session, user_id)
    except Exception:
        log.exception("budget email not sent; the hourly job tries again")


def send_soon(user_id: uuid.UUID) -> None:
    """Send without making the running answer wait for the mail server."""
    task = asyncio.create_task(_deliver_now(user_id))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
