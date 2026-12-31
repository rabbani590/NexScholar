"""Projects and what belongs to them. Changing content needs Premium; reading and deleting your own does not."""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy import delete, func, or_, select

from app import email, lifecycle
from app.config import settings
from app.crud import apply_changes, paged
from app.deps import (
    CurrentUser,
    PageDep,
    PremiumUser,
    SessionDep,
    access_to,
    get_project_for,
    note_activity,
    note_visit,
)
from app.errors import AppError, NotFound
from app.models import Project, ProjectSupervisor, User
from app.modules.auth.service import delivery_state
from app.modules.projects import schemas as s
from app.modules.projects.models import Finding, Milestone, Note, Reference
from app.modules.thesis.models import Chapter, default_chapters
from app.ratelimit import rate_limit
from app.security import audit

router = APIRouter(tags=["projects"])


@router.get("/projects", response_model=s.Listed[s.ProjectOut])
async def list_projects(user: CurrentUser, session: SessionDep, page: PageDep,
                        q: Annotated[str | None, Query(max_length=200)] = None,
                        status: s.Status | Literal["all"] | None = None,
                        domain: Annotated[str | None, Query(max_length=200)] = None):
    """Your own projects. Archived ones appear with status=archived or status=all."""
    query = select(Project).where(Project.owner_id == user.id)
    if status is None:
        query = query.where(Project.status != "archived")
    elif status != "all":
        query = query.where(Project.status == status)
    if domain:
        query = query.where(func.lower(Project.domain) == domain.lower())
    if q:
        query = query.where(or_(*(c.icontains(q, autoescape=True)
                                  for c in (Project.title, Project.abstract, Project.domain))))
    return await paged(session, query.order_by(Project.updated_at.desc(), Project.id), page)


@router.post("/projects", response_model=s.ProjectOut, status_code=201)
async def create_project(data: s.ProjectCreate, user: PremiumUser, session: SessionDep):
    project = Project(owner_id=user.id, **data.model_dump())
    session.add(project)
    await session.flush()
    session.add_all(default_chapters(project.id))
    await audit(session, user.id, "project.created", project.id)
    await session.commit()
    return project


@router.get("/projects/{project_id}", response_model=s.ProjectDetail)
async def get_project(project_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    project = await get_project_for(user, project_id, session)
    access = await access_to(user, project, session)
    counts = {}
    for name, model in (("notes", Note), ("milestones", Milestone), ("findings", Finding),
                        ("references", Reference), ("chapters", Chapter)):
        query = select(func.count()).select_from(model).where(model.project_id == project.id)
        if model is Note:
            query = _visible_notes(query, access)
        counts[name] = await session.scalar(query)
    detail = {**{c.key: getattr(project, c.key) for c in Project.__table__.columns}, "access": access, "counts": counts}
    await note_visit(session, project, user, project.title)
    return detail


@router.patch("/projects/{project_id}", response_model=s.ProjectOut)
async def update_project(project_id: uuid.UUID, data: s.ProjectUpdate, user: PremiumUser, session: SessionDep):
    project = await get_project_for(user, project_id, session, write=True)
    changed = apply_changes(project, data)
    if "status" in changed:
        await audit(session, user.id, "project.status", project.id, {"status": project.status})
    await session.commit()
    await session.refresh(project)
    return project


@router.delete("/projects/{project_id}", status_code=204)
async def delete_project(project_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    """Permanent. To keep a project out of the way instead, set its status to archived."""
    project = await get_project_for(user, project_id, session, write=True)
    await lifecycle.run_project_delete(session, project.id)
    await audit(session, user.id, "project.deleted", project.id)
    await session.execute(delete(Project).where(Project.id == project.id))
    await session.commit()


# --- notes, milestones, findings, references --------------------------------

def _visible_notes(query, access: str):
    """Notes are private until their author shares them with the supervisors or with the team."""
    if access == "owner":
        return query
    return query.where(Note.shared_with_supervisors if access in ("supervisor", "co_supervisor") else Note.shared_with_team)  # noqa: E501


BIBLIOGRAPHIC = {"ref_type", "title", "authors", "editors", "year", "venue", "volume", "issue", "pages",
                 "publisher", "doi"}


async def _own_stage(session, project_id, values: dict) -> None:
    if values.get("stage_id"):
        from app.modules.planner.models import JourneyStage

        if await session.scalar(select(JourneyStage.project_id).where(JourneyStage.id == values["stage_id"])) != project_id:  # noqa: E501
            raise NotFound("Stage")


def _after_change(row, changed: set[str]) -> None:
    if isinstance(row, Milestone) and "status" in changed:
        row.completed_at = datetime.now(UTC) if row.status == "done" else None
    if isinstance(row, Reference) and changed & BIBLIOGRAPHIC:
        row.verification_status, row.verified_at = "unverified", None


def _collection(path: str, model, create, update, out, order, search=()) -> None:
    one = f"/projects/{{project_id}}/{path}/{{item_id}}"
    many = f"/projects/{{project_id}}/{path}"
    label = path[:-1]

    async def log(session, project_id, user, kind, row):
        if model is Note and not row.shared_with_team:
            return  # the history is read by others, a private note is not
        await note_activity(session, project_id, user, kind, row.title, row.id)

    async def find(user, project_id, item_id, session, write=True):
        project = await get_project_for(user, project_id, session, write=write and "team")
        query = select(model).where(model.id == item_id, model.project_id == project.id)
        if model is Note:
            query = _visible_notes(query, await access_to(user, project, session))
        row = await session.scalar(query)
        if row is None:
            raise NotFound(label.capitalize())
        return row

    @router.get(many, response_model=s.Listed[out], name=f"list_{path}")
    async def list_items(project_id: uuid.UUID, user: CurrentUser, session: SessionDep, page: PageDep,
                         q: Annotated[str | None, Query(max_length=200)] = None):
        project = await get_project_for(user, project_id, session)
        query = select(model).where(model.project_id == project.id)
        if model is Note:
            query = _visible_notes(query, await access_to(user, project, session))
        if q:
            query = query.where(or_(*(c.icontains(q, autoescape=True) for c in search)))
        return await paged(session, query.order_by(*order, model.id), page)

    @router.post(many, response_model=out, status_code=201, name=f"create_{label}")
    async def create_item(project_id: uuid.UUID, data: create, user: PremiumUser, session: SessionDep):
        project = await get_project_for(user, project_id, session, write="team")
        values = {k: v for k, v in data.model_dump().items() if v is not None}
        await _own_stage(session, project.id, values)
        if model is Note and project.owner_id != user.id:
            values |= {"shared_with_team": True, "author_id": user.id}  # else its author could not find it again
        row = model(project_id=project.id, **values)
        _after_change(row, set(values))
        session.add(row)
        await session.flush()
        await log(session, project_id, user, f"{label}.created", row)
        await session.commit()
        await session.refresh(row)
        return row

    @router.get(one, response_model=out, name=f"get_{label}")
    async def get_item(project_id: uuid.UUID, item_id: uuid.UUID, user: CurrentUser, session: SessionDep):
        return await find(user, project_id, item_id, session, write=False)

    @router.patch(one, response_model=out, name=f"update_{label}")
    async def update_item(project_id: uuid.UUID, item_id: uuid.UUID, data: update, user: PremiumUser,
                          session: SessionDep):
        row = await find(user, project_id, item_id, session)
        if data.model_fields_set & {"shared_with_team", "shared_with_supervisors"}:
            await get_project_for(user, project_id, session, write=True)  # who may read it is the owner's decision
        await _own_stage(session, project_id, data.model_dump(exclude_unset=True))
        changed = apply_changes(row, data)
        _after_change(row, changed)
        done = isinstance(row, Milestone) and "status" in changed and row.status == "done"
        await log(session, project_id, user, f"{label}.{'done' if done else 'updated'}", row)
        await session.commit()
        await session.refresh(row)
        return row

    @router.delete(one, status_code=204, name=f"delete_{label}")
    async def delete_item(project_id: uuid.UUID, item_id: uuid.UUID, user: CurrentUser, session: SessionDep):
        await get_project_for(user, project_id, session, write=True)
        row = await find(user, project_id, item_id, session)
        await log(session, project_id, user, f"{label}.deleted", row)
        await session.delete(row)
        await session.commit()


_collection("notes", Note, s.NoteCreate, s.NoteUpdate, s.NoteOut, (Note.updated_at.desc(),),
            (Note.title, Note.content))
_collection("milestones", Milestone, s.MilestoneCreate, s.MilestoneUpdate, s.MilestoneOut,
            (Milestone.due_date.asc().nulls_last(), Milestone.created_at), (Milestone.title,))
_collection("findings", Finding, s.FindingCreate, s.FindingUpdate, s.FindingOut, (Finding.created_at.desc(),),
            (Finding.title, Finding.content))
_collection("references", Reference, s.ReferenceCreate, s.ReferenceUpdate, s.ReferenceOut,
            (Reference.created_at,), (Reference.title, Reference.venue, Reference.doi))


# --- supervisor access: the student decides ---------------------------------

@router.get("/projects/{project_id}/supervisors", response_model=s.Listed[s.GrantOut])
async def list_supervisors(project_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    project = await get_project_for(user, project_id, session, write=True)
    rows = (await session.execute(
        select(ProjectSupervisor, User.name).outerjoin(User, User.id == ProjectSupervisor.supervisor_id)
        .where(ProjectSupervisor.project_id == project.id).order_by(ProjectSupervisor.created_at))).all()
    items = [{**s.GrantOut.model_validate(g).model_dump(), "supervisor_name": name} for g, name in rows]
    return {"items": items, "total": len(items)}


@router.post("/projects/{project_id}/supervisors", response_model=s.InviteResult, status_code=201,
             dependencies=[Depends(rate_limit("invite", 20, 3600))])
async def authorise_supervisor(project_id: uuid.UUID, data: s.SupervisorInvite, user: CurrentUser,
                               session: SessionDep, tasks: BackgroundTasks):
    """Authorise one person, by email, to read this project and comment on it once they accept."""
    project = await get_project_for(user, project_id, session, write=True)
    if data.email == user.email:
        raise AppError(422, "own_address", "You cannot be your own supervisor.")
    if await session.scalar(select(ProjectSupervisor.id).where(
            ProjectSupervisor.project_id == project.id, ProjectSupervisor.invited_email == data.email,
            ProjectSupervisor.status.in_(("invited", "active")))):
        raise AppError(409, "already_authorised", "This person is already invited or has access.")
    grant = ProjectSupervisor(project_id=project.id, invited_email=data.email, role=data.role, status="invited")
    session.add(grant)
    await session.flush()
    await note_activity(session, project.id, user, "supervisor.invited", data.role.replace("_", "-"), grant.id)
    await audit(session, user.id, "supervisor.invited", project.id, {"grant": str(grant.id)})
    await session.commit()
    tasks.add_task(email.send, data.email, "You are invited to supervise a project on NexScholar",
                   f"Hello,\n\n{user.name} invites you to {"co-" if data.role == "co_supervisor" else ""}supervise the research project "  # noqa: E501
                   f"\"{project.title}\".\n\nSign in or create an account with this email address, "
                   f"then accept: {settings.frontend_url.rstrip('/')}/supervisor\n")
    return {**s.GrantOut.model_validate(grant).model_dump(), "email_delivery": delivery_state()}


@router.delete("/projects/{project_id}/supervisors/{grant_id}", status_code=204)
async def revoke_supervisor(project_id: uuid.UUID, grant_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    """Takes effect at once. Earlier comments stay with the project."""
    project = await get_project_for(user, project_id, session, write=True)
    grant = await session.scalar(select(ProjectSupervisor).where(
        ProjectSupervisor.id == grant_id, ProjectSupervisor.project_id == project.id,
        ProjectSupervisor.status.in_(("invited", "active"))))
    if grant is None:
        raise NotFound("Supervisor access")
    grant.status, grant.revoked_at = "revoked", datetime.now(UTC)
    await note_activity(session, project.id, user, "supervisor.revoked", grant.role.replace("_", "-"), grant.id)
    await audit(session, user.id, "supervisor.revoked", project.id, {"grant": str(grant.id)})
    await session.commit()
