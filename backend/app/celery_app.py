"""Background jobs. Run with: celery -A app.celery_app worker

Tasks live in app/modules/<name>/tasks.py and use ``@celery.task``.
"""

from celery import Celery

from app.config import settings
from app.modules.registry import MODULES, import_all_models, load

celery = Celery("nexscholar", broker=settings.redis_url, backend=settings.redis_url)
celery.conf.update(task_track_started=True, task_acks_late=True, result_expires=86400,
                   task_time_limit=900, task_soft_time_limit=840, timezone="UTC")


@celery.on_after_finalize.connect
def _load_tasks(sender, **_):
    import_all_models()
    for module in MODULES:
        load(module, "tasks")
