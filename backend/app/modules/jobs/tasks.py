"""Jobs on the Celery worker."""

import asyncio
import uuid

from app import db
from app.celery_app import celery

from .service import run


@celery.task(name="jobs.run", time_limit=3500, soft_time_limit=3400)
def run_job(job_id: str) -> None:
    async def main():
        try:
            await run(uuid.UUID(job_id))
        finally:
            await db.engine.dispose()  # pooled connections belong to this task's event loop

    asyncio.run(main())
