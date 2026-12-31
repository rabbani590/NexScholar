"""Hourly: reminders of dates in doctoral plans, at most one email a day for each plan."""

from app.celery_app import celery
from app.db import run_in_task

from .service import remind


@celery.task(name="planner.reminders")
def reminders() -> int:
    return run_in_task(remind)


celery.conf.beat_schedule = {
    **(celery.conf.beat_schedule or {}),
    "planner-reminders": {"task": "planner.reminders", "schedule": 3600.0},
}
