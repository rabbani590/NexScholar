import uuid

from fastapi import APIRouter, BackgroundTasks, Response
from sqlalchemy import func, select

from app.answers import Answer, Listed, says
from app.crud import paged
from app.deps import CurrentUser, PageDep, SessionDep, note_visit
from app.errors import AppError, NotFound
from app.models import Project, ProjectSupervisor, User
from app.modules.billing.models import Subscription
from app.modules.billing.service import seat_capacity
from app.modules.institutions import service
from app.modules.institutions.models import Department, Institution, Membership
from app.modules.institutions.schemas import (
    ContractOut,
    DepartmentIn,
    DepartmentList,
    DepartmentOut,
    InstitutionList,
    InstitutionOut,
    InstitutionPatch,
    InstitutionRow,
    InvitationList,
    InvitedOut,
    InviteIn,
    MemberList,
    MemberOut,
    MemberPatch,
    ReportOut,
    Role,
    SeatsOut,
)
from app.modules.supervisor.answers import Progress
from app.ratelimit import hit
from app.security import audit


class ProgressRow(Answer):
    id: uuid.UUID
    title: str
    researcher: str
    department: str | None
    status: str
    supervisors: int
    progress: Progress


router = APIRouter(prefix="/institutions", tags=["institutions"])


@router.get("", response_model=InstitutionList)
async def mine(user: CurrentUser, session: SessionDep):
    """Institutions the signed-in person belongs to. New ones are created by NexScholar staff under /admin."""
    rows = (
        await session.execute(
            select(Institution, Membership.role)
            .join(Membership, Membership.institution_id == Institution.id)
            .where(Membership.user_id == user.id, Membership.status == "active", Institution.active)
        )
    ).all()
    items = [InstitutionRow(**InstitutionOut.model_validate(i).model_dump(), my_role=role) for i, role in rows]
    return {"items": items, "total": len(items)}


@router.get("/invitations", response_model=InvitationList)
async def invitations(user: CurrentUser, session: SessionDep):
    if not user.email_verified:
        return {"items": [], "total": 0}
    rows = (
        await session.execute(
            select(Membership, Institution.name)
            .join(Institution, Institution.id == Membership.institution_id)
            .where(Membership.email == user.email.lower(), Membership.status == "invited", Institution.active)
        )
    ).all()
    items = [
        {
            "id": m.id,
            "institution_id": m.institution_id,
            "institution_name": name,
            "role": m.role,
            "has_seat": m.has_seat,
            "created_at": m.created_at,
        }
        for m, name in rows
    ]
    return {"items": items, "total": len(items)}


@router.post("/invitations/{invitation_id}/accept", response_model=MemberOut)
async def accept(invitation_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    return await service.answer(session, user, invitation_id, accept=True)


@router.post("/invitations/{invitation_id}/decline", response_model=MemberOut)
async def decline(invitation_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    return await service.answer(session, user, invitation_id, accept=False)


@router.get("/{institution_id}", response_model=InstitutionOut)
async def detail(institution_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    institution = await session.get(Institution, institution_id)
    if not institution or not institution.active or not await service.membership_of(session, user.id, institution_id):
        raise NotFound("Institution")
    return institution


@router.patch("/{institution_id}", response_model=InstitutionOut)
async def update(institution_id: uuid.UUID, data: InstitutionPatch, user: CurrentUser, session: SessionDep):
    institution = await service.require_institution_admin(session, user, institution_id)
    changes = data.model_dump(exclude_none=True)
    for key, value in changes.items():
        setattr(institution, key, value)
    await audit(session, user.id, "institution.updated", str(institution_id), changes)
    await session.commit()
    await session.refresh(institution)
    return institution


@router.post("/{institution_id}/leave", status_code=204)
async def leave(institution_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    member = await service.membership_of(session, user.id, institution_id)
    if member is None:
        raise NotFound("Institution")
    await service.remove_member(session, user.id, institution_id, member.id)
    return Response(status_code=204)


@router.get("/{institution_id}/departments", response_model=DepartmentList)
async def departments(institution_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    if not await service.membership_of(session, user.id, institution_id):
        raise NotFound("Institution")
    items = list(
        await session.scalars(
            select(Department).where(Department.institution_id == institution_id).order_by(Department.name)
        )
    )
    return {"items": items, "total": len(items)}


@router.post("/{institution_id}/departments", response_model=DepartmentOut, status_code=201)
async def add_department(institution_id: uuid.UUID, data: DepartmentIn, user: CurrentUser, session: SessionDep):
    await service.require_institution_admin(session, user, institution_id)
    name = data.name.strip()
    if await session.scalar(
        select(Department.id).where(Department.institution_id == institution_id, Department.name == name)
    ):
        raise AppError(409, "department_exists", "A department with this name already exists")
    department = Department(institution_id=institution_id, name=name)
    session.add(department)
    await session.commit()
    return department


@router.patch("/{institution_id}/departments/{department_id}", response_model=DepartmentOut)
async def rename_department(
    institution_id: uuid.UUID,
    department_id: uuid.UUID,
    data: DepartmentIn,
    user: CurrentUser,
    session: SessionDep,
):
    await service.require_institution_admin(session, user, institution_id)
    await service.check_department(session, institution_id, department_id)
    department = await session.get(Department, department_id)
    department.name = data.name.strip()
    await session.commit()
    return department


@router.delete("/{institution_id}/departments/{department_id}", status_code=204)
async def delete_department(
    institution_id: uuid.UUID, department_id: uuid.UUID, user: CurrentUser, session: SessionDep
):
    await service.require_institution_admin(session, user, institution_id)
    await service.check_department(session, institution_id, department_id)
    await session.delete(await session.get(Department, department_id))
    await session.commit()
    return Response(status_code=204)


@router.get("/{institution_id}/seats", response_model=SeatsOut)
async def seats(institution_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    await service.require_institution_admin(session, user, institution_id)
    total, used = (
        await seat_capacity(session, institution_id),
        await service.seats_used(session, institution_id),
    )
    rows = await session.scalars(
        select(Subscription)
        .where(Subscription.institution_id == institution_id)
        .order_by(Subscription.created_at.desc())
    )
    return {
        "total": total,
        "used": used,
        "free": max(total - used, 0),
        "subscriptions": [ContractOut.model_validate(r) for r in rows],
    }


@router.get("/{institution_id}/members", response_model=MemberList)
async def members(
    institution_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
    page: PageDep,
    q: str | None = None,
    role: Role | None = None,
    department_id: uuid.UUID | None = None,
):
    await service.require_institution_admin(session, user, institution_id)
    query = service.member_search(institution_id, q, None, role, department_id)
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    rows = (await session.execute(query.order_by(Membership.email).limit(page.limit).offset(page.offset))).all()
    items = [MemberOut.model_validate(m).model_copy(update={"name": name}) for m, name in rows]
    return {"items": items, "total": total}


@router.post("/{institution_id}/members", response_model=InvitedOut, status_code=201)
async def invite(
    institution_id: uuid.UUID,
    data: InviteIn,
    user: CurrentUser,
    session: SessionDep,
    tasks: BackgroundTasks,
):
    """Creates an invitation and emails it. The person accepts after signing in with that address."""
    await service.require_institution_admin(session, user, institution_id)
    await hit("institution-invite", str(institution_id), 500, 3600)
    member = await service.invite(
        session,
        user.id,
        institution_id,
        email=data.email,
        role=data.role,
        department_id=data.department_id,
        seat=data.has_seat,
    )
    queued = await service.mail_invitation(session, tasks, member)
    return InvitedOut(**MemberOut.model_validate(member).model_dump(), email_queued=queued)


@router.post("/{institution_id}/members/{member_id}/resend", response_model=InvitedOut)
async def resend(
    institution_id: uuid.UUID,
    member_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
    tasks: BackgroundTasks,
):
    await service.require_institution_admin(session, user, institution_id)
    member = await service.open_invitation(session, institution_id, member_id)
    await hit("institution-resend", str(member_id), 3, 86400)
    queued = await service.mail_invitation(session, tasks, member)
    return InvitedOut(**MemberOut.model_validate(member).model_dump(), email_queued=queued)


@router.patch("/{institution_id}/members/{member_id}", response_model=MemberOut)
async def update_member(
    institution_id: uuid.UUID, member_id: uuid.UUID, data: MemberPatch, user: CurrentUser, session: SessionDep
):
    await service.require_institution_admin(session, user, institution_id)
    return await service.update_member(session, user.id, institution_id, member_id, data.model_dump(exclude_unset=True))


@router.delete("/{institution_id}/members/{member_id}", status_code=204)
async def remove_member(institution_id: uuid.UUID, member_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    await service.require_institution_admin(session, user, institution_id)
    await service.remove_member(session, user.id, institution_id, member_id)
    return Response(status_code=204)


@router.get("/{institution_id}/report", response_model=ReportOut)
async def report(institution_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    await service.require_institution_admin(session, user, institution_id)
    return await service.report(session, institution_id)


@router.get("/{institution_id}/progress", responses=says(Listed[ProgressRow]))
async def progress(institution_id: uuid.UUID, user: CurrentUser, session: SessionDep, page: PageDep):
    """Projects whose owner chose to share progress. Figures only: no text, no files, no conversations.

    A department administrator sees the members of their own department. Each look is in the project's history.
    """
    from app.modules.supervisor.router import progress_of

    department = await service.require_oversight(session, user, institution_id)
    query = (
        select(Project)
        .join(Membership, Membership.user_id == Project.owner_id)
        .where(
            Membership.institution_id == institution_id,
            Membership.status == "active",
            Project.share_progress,
            Project.status != "archived",
        )
    )
    if department:
        query = query.where(Membership.department_id == department)
    found = await paged(session, query.order_by(Project.title, Project.id), page)
    projects, ids = found["items"], [p.id for p in found["items"]]
    figures = await progress_of(session, ids)
    owners = {
        i: (name, dep)
        for i, name, dep in await session.execute(
            select(User.id, User.name, Department.name)
            .join(Membership, (Membership.user_id == User.id) & (Membership.status == "active"))
            .outerjoin(Department, Department.id == Membership.department_id)
            .where(User.id.in_([p.owner_id for p in projects]))
        )
    }
    supervisors = dict(
        (
            await session.execute(
                select(ProjectSupervisor.project_id, func.count())
                .where(ProjectSupervisor.project_id.in_(ids), ProjectSupervisor.status == "active")
                .group_by(ProjectSupervisor.project_id)
            )
        )
        .tuples()
        .all()
    )
    items = [
        {
            "id": p.id,
            "title": p.title,
            "researcher": owners[p.owner_id][0],
            "department": owners[p.owner_id][1],
            "status": p.status,
            "supervisors": supervisors.get(p.id, 0),
            "progress": figures[p.id],
        }
        for p in projects
    ]
    for p in projects:
        await note_visit(session, p, user, "Progress figures")
    return {"items": items, "total": found["total"]}
