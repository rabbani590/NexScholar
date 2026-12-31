"""Running long work outside the request, with progress, cancelling and a ceiling on AI cost.

A module registers its work with ``@handler("graph.build")`` in its ``work.py``. The function gets a JobContext and
returns a small result. It runs on the Celery worker when DOCUMENTS_USE_CELERY is on, else in the API process.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from fastapi import BackgroundTasks
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app import db
from app.errors import AppError, NotFound
from app.models import User
from app.modules.registry import MODULES, load

from .models import Job

log = logging.getLogger("nexscholar.jobs")
STALE = timedelta(minutes=60)
MAX_ACTIVE = 3  # per person
Handler = Callable[["JobContext"], Awaitable[dict[str, Any] | None]]
_handlers: dict[str, Handler] = {}


class Cancelled(Exception):
    pass


class CostLimit(AppError):
    def __init__(self, limit: Decimal):
        super().__init__(402, "job_cost_limit", f"The work reached its cost limit of ${limit}. What was finished is kept.")


def handler(kind: str) -> Callable[[Handler], Handler]:
    def add(fn: Handler) -> Handler:
        _handlers[kind] = fn
        return fn

    return add


class JobContext:
    def __init__(self, job: Job):
        self.id, self.user_id, self.project_id = job.id, job.owner_id, job.project_id
        self.subject_id, self.params, self.max_cost = job.subject_id, job.params, job.max_cost_usd
        self.cost, self._held = Decimal(0), Decimal(0)

    def session(self) -> AsyncSession:
        return db.SessionLocal()

    async def user(self, session: AsyncSession) -> User:
        return await session.get(User, self.user_id)

    async def progress(self, done: int, total: int, step: str = "") -> None:
        """Show where the work is. Raises Cancelled when the user stopped it."""
        async with self.session() as s:
            stop = await s.scalar(
                update(Job)
                .where(Job.id == self.id)
                .values(done=done, total=total, step=step[:300], cost_usd=self.cost)
                .returning(Job.cancel_requested)
            )
            await s.commit()
        if stop is None or stop:
            raise Cancelled

    async def ask(self, **request: Any):
        """One request to Claude, inside this job's cost limit as well as the account's monthly allowance."""
        from app.modules.ai import gateway
        from app.modules.ai.config import ai_settings, model_info

        hold = Decimal(0)
        if self.max_cost is not None:
            async with self.session() as s:
                info = model_info(await gateway.choose_model(s, request.get("tier", "research"), request.get("skill_id")))
            size = gateway._size([request.get("system"), request.get("messages")])
            into, out, _ = info.rates(size)
            limit = request.setdefault("max_tokens", min(8000, ai_settings().ai_max_output_tokens))
            hold = (size * into * Decimal("1.25") + limit * out) / 1_000_000
            if self.cost + self._held + hold > self.max_cost:
                raise CostLimit(self.max_cost)
        self._held += hold
        try:
            answer = await gateway.complete(user_id=self.user_id, project_id=self.project_id, **request)
            self.cost += answer.cost_usd
            return answer
        finally:
            self._held -= hold


async def each(items: list, work: Callable[[Any], Awaitable[Any]], parallel: int = 2) -> list[Any]:
    """Run ``work`` on every item, a few at a time. The first failure stops the rest and is raised as it is."""
    gate = asyncio.Semaphore(parallel)

    async def one(item):
        async with gate:
            return await work(item)

    running = [asyncio.ensure_future(one(i)) for i in items]
    try:
        return await asyncio.gather(*running)
    finally:
        for t in running:
            t.cancel()
        await asyncio.gather(*running, return_exceptions=True)


def as_dict(job: Job) -> dict[str, Any]:
    stale = job.status == "running" and datetime.now(UTC) - job.updated_at > STALE
    return {
        **{k: getattr(job, k) for k in ("id", "kind", "project_id", "subject_id", "step", "done", "total", "result",
                                        "created_at", "started_at", "finished_at")},
        "status": "failed" if stale else job.status,
        "error": {"code": "interrupted", "message": "The work was interrupted. Start it again."} if stale else job.error,
        "cost_usd": float(job.cost_usd),
        "max_cost_usd": float(job.max_cost_usd) if job.max_cost_usd is not None else None,
    }


async def start(
    session: AsyncSession,
    tasks: BackgroundTasks,
    user: User,
    kind: str,
    *,
    project_id: uuid.UUID | None = None,
    subject_id: uuid.UUID | None = None,
    params: dict | None = None,
    max_cost_usd: Decimal | float | None = None,
) -> Job:
    """Write the job and hand it over. Commits, so call it last."""
    alive = datetime.now(UTC) - STALE
    active = select(func.count()).select_from(Job).where(
        Job.owner_id == user.id, Job.status.in_(("queued", "running")), Job.updated_at > alive)
    await session.execute(select(User.id).where(User.id == user.id).with_for_update())
    if subject_id and await session.scalar(active.where(Job.subject_id == subject_id, Job.kind == kind)):
        raise AppError(409, "already_running", "This is already being worked on.")
    if (await session.scalar(active)) >= MAX_ACTIVE:
        raise AppError(429, "too_many_jobs", f"{MAX_ACTIVE} pieces of work are running already. Wait for one to finish.")
    job = Job(owner_id=user.id, project_id=project_id, subject_id=subject_id, kind=kind, params=params or {},
              max_cost_usd=max_cost_usd if max_cost_usd is None else Decimal(str(max_cost_usd)))
    session.add(job)
    await session.commit()
    from app.modules.documents.config import research_settings

    if research_settings().documents_use_celery:
        from .tasks import run_job

        run_job.delay(str(job.id))
    else:
        tasks.add_task(run, job.id)
    return job


async def run(job_id: uuid.UUID) -> None:
    async with db.SessionLocal() as s:
        job = await s.scalar(select(Job).where(Job.id == job_id).with_for_update())
        if job is None or job.status not in ("queued", "running"):
            return
        if job.status == "running":  # handed out again after its worker died: starting over could pay twice
            job.status, job.finished_at = "failed", datetime.now(UTC)
            job.error = {"code": "interrupted", "message": "The work was interrupted. Start it again."}
            await s.commit()
            return
        if job.cancel_requested:
            job.status, job.finished_at = "cancelled", datetime.now(UTC)
            await s.commit()
            return
        job.status, job.started_at = "running", datetime.now(UTC)
        await s.commit()
        ctx = JobContext(job)
        kind = job.kind
    for module in MODULES:
        load(module, "work")
    status, result, error = "done", None, None
    try:
        result = await _handlers[kind](ctx) or {}
    except Cancelled:
        status = "cancelled"
    except AppError as exc:
        status, error = "failed", {"code": exc.code, "message": exc.message, "details": exc.details}
    except asyncio.CancelledError:
        await _finish(job_id, ctx, "failed", None, {"code": "interrupted", "message": "The server stopped. Start it again."})
        raise
    except Exception:
        log.exception("job %s (%s) failed", job_id, kind)
        status, error = "failed", {"code": "internal_error", "message": "Something went wrong on our side."}
    await _finish(job_id, ctx, status, result, error)


async def _finish(job_id, ctx, status, result, error) -> None:
    async with db.SessionLocal() as s:
        await s.execute(update(Job).where(Job.id == job_id).values(
            status=status, result=result, error=error, cost_usd=ctx.cost, finished_at=datetime.now(UTC)))
        await s.commit()


async def get(session: AsyncSession, user: User, job_id: uuid.UUID) -> Job:
    job = await session.scalar(select(Job).where(Job.id == job_id, Job.owner_id == user.id))
    if job is None:
        raise NotFound("Job")
    return job


async def latest(session: AsyncSession, subject_id: uuid.UUID, kind: str | None = None) -> dict | None:
    q = select(Job).where(Job.subject_id == subject_id)
    job = await session.scalar((q.where(Job.kind == kind) if kind else q).order_by(Job.created_at.desc()).limit(1))
    return as_dict(job) if job else None
