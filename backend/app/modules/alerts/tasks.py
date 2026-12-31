"""Hourly: the research alerts that are due."""

from app.celery_app import celery
from app.db import run_in_task

from .service import run_due


@celery.task(name="alerts.check", time_limit=3000)
def check() -> int:
    return run_in_task(run_due)


celery.conf.beat_schedule = {
    **(celery.conf.beat_schedule or {}),
    "research-alerts": {"task": "alerts.check", "schedule": 3600.0},
}
