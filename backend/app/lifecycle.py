"""Clean-up hooks for data the database cannot cascade, such as stored files or a paid subscription.

A module registers an async function at import time:

    @on_project_delete
    async def _purge(session, project_id): ...

Hooks run before the rows are deleted, inside the same transaction. If one raises, nothing is deleted.
"""

import uuid
from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

Hook = Callable[[AsyncSession, uuid.UUID], Awaitable[None]]
_user: list[Hook] = []
_project: list[Hook] = []


def on_user_delete(fn: Hook) -> Hook:
    _user.append(fn)
    return fn


def on_project_delete(fn: Hook) -> Hook:
    _project.append(fn)
    return fn


async def run_user_delete(session: AsyncSession, user_id: uuid.UUID) -> None:
    for fn in _user:
        await fn(session, user_id)


async def run_project_delete(session: AsyncSession, project_id: uuid.UUID) -> None:
    for fn in _project:
        await fn(session, project_id)
