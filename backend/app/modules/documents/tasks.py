"""Reading documents on a Celery worker. Used when DOCUMENTS_USE_CELERY is true."""

from __future__ import annotations

import asyncio
import uuid

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.celery_app import celery
from app.config import settings

from .service import process


@celery.task(name="documents.process")
def process_document(document_id: str, ocr: str = "auto", language: str = "eng") -> None:
    async def run():
        engine = create_async_engine(
            settings.database_url, poolclass=NullPool
        )  # each task has its own event loop
        try:
            await process(
                uuid.UUID(document_id), ocr, language, async_sessionmaker(engine, expire_on_commit=False)
            )
        finally:
            await engine.dispose()

    asyncio.run(run())
