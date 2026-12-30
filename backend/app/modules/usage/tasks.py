"""Hourly: budget emails that could not be sent at once."""

from app.celery_app import celery
from app.db import run_in_task

from .alerts_mail import deliver


@celery.task(name="usage.budget_emails")
def budget_emails() -> int:
    return run_in_task(deliver)


celery.conf.beat_schedule = {
    **(celery.conf.beat_schedule or {}),
    "usage-budget-emails": {"task": "usage.budget_emails", "schedule": 3600.0},
}
