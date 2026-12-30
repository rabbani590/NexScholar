"""Database engine and session.

Transactions are explicit: a handler that changes data calls ``await session.commit()``.
Anything left uncommitted is rolled back when the request ends.
"""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings

engine = create_async_engine(settings.database_url, pool_size=settings.db_pool_size, pool_pre_ping=True)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session


def run_in_task[T](work: Callable[[AsyncSession], Awaitable[T]]) -> T:
    """Run async database work from a Celery task, which has no event loop of its own."""

    async def main() -> T:
        task_engine = create_async_engine(settings.database_url, poolclass=NullPool)
        try:
            async with AsyncSession(task_engine, expire_on_commit=False) as session:
                return await work(session)
        finally:
            await task_engine.dispose()

    return asyncio.run(main())
