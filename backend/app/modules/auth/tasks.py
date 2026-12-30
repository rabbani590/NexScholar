"""Data retention for sign-in records."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, or_

from app.celery_app import celery
from app.db import run_in_task
from app.models import AuthToken, UserSession

RETENTION = timedelta(days=30)


@celery.task(name="auth.purge_expired")
def purge_expired() -> None:
    async def work(session):
        now = datetime.now(UTC)
        await session.execute(delete(UserSession).where(UserSession.expires_at < now))
        await session.execute(delete(AuthToken).where(
            or_(AuthToken.expires_at < now - RETENTION, AuthToken.used_at < now - RETENTION)))
        await session.commit()

    run_in_task(work)


celery.conf.beat_schedule = {**(celery.conf.beat_schedule or {}),
                             "auth-purge-expired": {"task": "auth.purge_expired", "schedule": 6 * 3600}}
