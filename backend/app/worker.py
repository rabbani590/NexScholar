"""Entry point for the worker process: celery -A app.worker:celery_app worker"""

from app.celery_app import celery as celery_app

__all__ = ["celery_app"]
