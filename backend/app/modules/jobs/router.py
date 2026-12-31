"""Progress of long work."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select, update

from app.answers import Listed, says
from app.crud import paged
from app.deps import CurrentUser, PageDep, SessionDep

from . import answers, service
from .models import Job

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("", responses=says(Listed[answers.JobOut]))
async def list_jobs(user: CurrentUser, session: SessionDep, page: PageDep, project_id: uuid.UUID | None = None,
                    kind: Annotated[str | None, Query(max_length=40)] = None):
    q = select(Job).where(Job.owner_id == user.id)
    if project_id:
        q = q.where(Job.project_id == project_id)
    if kind:
        q = q.where(Job.kind == kind)
    found = await paged(session, q.order_by(Job.created_at.desc(), Job.id), page)
    return {"items": [service.as_dict(j) for j in found["items"]], "total": found["total"]}


@router.get("/{job_id}", responses=says(answers.JobOut))
async def get_job(job_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    return service.as_dict(await service.get(session, user, job_id))


@router.post("/{job_id}/cancel", responses=says(answers.JobOut))
async def cancel_job(job_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    """Stops after the step that is running now. Finished parts are kept."""
    job = await service.get(session, user, job_id)
    await session.execute(update(Job).where(Job.id == job.id, Job.status.in_(("queued", "running")))
                          .values(cancel_requested=True))
    await session.commit()
    await session.refresh(job)
    return service.as_dict(job)
