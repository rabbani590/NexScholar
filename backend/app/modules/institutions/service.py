import uuid
from datetime import UTC, datetime

from fastapi import BackgroundTasks
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import email as mailer
from app.config import settings
from app.errors import AppError, NotFound
from app.models import User
from app.modules.billing.models import Subscription
from app.modules.billing.service import entitled, seat_capacity
from app.modules.institutions.models import Department, Institution, Membership
from app.security import audit

OPEN = ("invited", "active")
ROLE_NAMES = {
    "student": "a student",
    "faculty": "a faculty member",
    "supervisor": "a supervisor",
    "department_admin": "a department administrator",
    "admin": "an administrator",
}
ACCOUNT_ROLE = {"admin": "institution_admin", "supervisor": "supervisor"}


async def membership_of(session: AsyncSession, user_id: uuid.UUID, institution_id: uuid.UUID) -> Membership | None:
    return await session.scalar(
        select(Membership).where(
            Membership.user_id == user_id,
            Membership.institution_id == institution_id,
            Membership.status == "active",
        )
    )


async def require_institution_admin(session: AsyncSession, user: User, institution_id: uuid.UUID) -> Institution:
    """The membership row decides, not User.role, so one university's admin has no say in another's."""
    institution = await session.scalar(
        select(Institution)
        .join(Membership, Membership.institution_id == Institution.id)
        .where(
            Institution.id == institution_id,
            Institution.active,
            Membership.user_id == user.id,
            Membership.status == "active",
            Membership.role == "admin",
        )
    )
    if institution is None:
        raise NotFound("Institution")
    return institution


async def require_oversight(session: AsyncSession, user: User, institution_id: uuid.UUID) -> uuid.UUID | None:
    """The department a department administrator may look at, or None for a university administrator, who sees them all."""  # noqa: E501
    member = await membership_of(session, user.id, institution_id)
    if member is None or not (await session.get(Institution, institution_id)).active:
        raise NotFound("Institution")
    if member.role == "admin":
        return None
    if member.role != "department_admin" or member.department_id is None:
        raise NotFound("Institution")
    return member.department_id


async def lock(session: AsyncSession, institution_id: uuid.UUID) -> Institution:
    institution = await session.scalar(select(Institution).where(Institution.id == institution_id).with_for_update())
    if institution is None:
        raise NotFound("Institution")
    return institution


async def seats_used(session: AsyncSession, institution_id: uuid.UUID) -> int:
    """Invited people hold their seat, so accepting an invitation can never fail for lack of one."""
    return int(
        await session.scalar(
            select(func.count(Membership.id)).where(
                Membership.institution_id == institution_id, Membership.status.in_(OPEN), Membership.has_seat
            )
        )
        or 0
    )


async def _check_free_seat(session: AsyncSession, institution_id: uuid.UUID) -> None:
    capacity, used = await seat_capacity(session, institution_id), await seats_used(session, institution_id)
    for subscription in await session.scalars(
        select(Subscription).where(Subscription.institution_id == institution_id, entitled())
    ):
        if subscription.pending_change:  # a reduction that starts later already counts for new members
            capacity -= max(subscription.seats - subscription.pending_change["seats"], 0)
    if used >= capacity:
        raise AppError(
            409,
            "no_free_seats",
            "All seats are in use. Free a seat or add more.",
            {"seats": capacity, "used": used},
        )


async def check_department(session: AsyncSession, institution_id: uuid.UUID, department_id: uuid.UUID | None) -> None:
    if department_id and not await session.scalar(
        select(Department.id).where(Department.id == department_id, Department.institution_id == institution_id)
    ):
        raise NotFound("Department")


async def invite(
    session: AsyncSession,
    actor_id: uuid.UUID,
    institution_id: uuid.UUID,
    *,
    email: str,
    role: str,
    department_id: uuid.UUID | None,
    seat: bool,
) -> Membership:
    await lock(session, institution_id)
    await check_department(session, institution_id, department_id)
    email = email.lower()
    if await session.scalar(
        select(Membership.id).where(
            Membership.institution_id == institution_id,
            Membership.email == email,
            Membership.status.in_(OPEN),
        )
    ):
        raise AppError(409, "already_member", "This person is already a member or has an open invitation")
    if seat:
        await _check_free_seat(session, institution_id)
    member = Membership(
        id=uuid.uuid4(),
        institution_id=institution_id,
        department_id=department_id,
        email=email,
        role=role,
        status="invited",
        has_seat=seat,
    )
    session.add(member)
    await audit(
        session,
        actor_id,
        "institution.member_invited",
        str(institution_id),
        {"member": str(member.id), "role": role, "seat": seat},
    )
    await session.commit()
    return member


async def mail_invitation(session: AsyncSession, tasks: BackgroundTasks, member: Membership) -> bool:
    """Queue the invitation email. False when email is not set up; the invitation still shows after sign-in."""
    if not settings.smtp_configured:
        return False
    institution = await session.get(Institution, member.institution_id)
    name = " ".join(institution.name.split())  # no line breaks in a subject line
    tasks.add_task(
        mailer.send,
        member.email,
        f"{name} invited you to NexScholar",
        f"Hello,\n\n{name} invited you to join its NexScholar account as {ROLE_NAMES[member.role]}.\n\n"
        f"Sign in, or create an account, with this email address ({member.email}). "
        f"The invitation is waiting there for you to accept or decline:\n"
        f"{settings.frontend_url.rstrip('/')}/login\n\n"
        "Your institution sees seat numbers and usage totals, never your research, documents or "
        "conversations. Progress figures of a project are shown only if you choose to share them.\n\nIf you did not expect this, ignore this message.",  # noqa: E501
    )
    return True


async def open_invitation(session: AsyncSession, institution_id: uuid.UUID, member_id: uuid.UUID) -> Membership:
    member = await _member(session, institution_id, member_id)
    if member.status != "invited":
        raise AppError(409, "already_accepted", "This invitation has already been accepted")
    return member


async def _apply_account(session: AsyncSession, member: Membership) -> None:
    """Keep User.role and User.institution_id in step. Platform administrators are never changed here."""
    if member.user_id is None:
        return
    user = await session.get(User, member.user_id)
    if user is None:
        return
    if member.status == "active":
        user.institution_id = member.institution_id
        wanted = ACCOUNT_ROLE.get(member.role)
    else:
        user.institution_id = None
        wanted = None
    if user.role != "admin":
        # A supervisor account that joined as faculty keeps working as a supervisor.
        if wanted:
            user.role = wanted
        elif user.role == "institution_admin":
            user.role = "researcher"


async def answer(session: AsyncSession, user: User, member_id: uuid.UUID, *, accept: bool) -> Membership:
    if not user.email_verified:
        raise AppError(403, "email_not_verified", "Verify your email address first")
    member = await session.scalar(
        select(Membership)
        .join(Institution, Institution.id == Membership.institution_id)
        .where(
            Membership.id == member_id,
            Membership.email == user.email.lower(),
            Membership.status == "invited",
            Institution.active,
        )
        .with_for_update(of=Membership)
    )
    if member is None:
        raise NotFound("Invitation")
    if accept:
        if await session.scalar(
            select(Membership.id).where(Membership.user_id == user.id, Membership.status == "active")
        ):
            raise AppError(409, "already_in_institution", "Leave your current institution first")
        member.user_id, member.status, member.joined_at = user.id, "active", datetime.now(UTC)
        await session.flush()
        await _apply_account(session, member)
    else:
        member.status, member.has_seat = "declined", False
    await audit(
        session,
        user.id,
        f"institution.invitation_{'accepted' if accept else 'declined'}",
        str(member.institution_id),
        {"member": str(member.id)},
    )
    await session.commit()
    return member


async def _member(session: AsyncSession, institution_id: uuid.UUID, member_id: uuid.UUID) -> Membership:
    member = await session.scalar(
        select(Membership)
        .where(
            Membership.id == member_id,
            Membership.institution_id == institution_id,
            Membership.status.in_(OPEN),
        )
        .with_for_update()
    )
    if member is None:
        raise NotFound("Member")
    return member


async def _keep_one_admin(session: AsyncSession, member: Membership) -> None:
    others = await session.scalar(
        select(func.count(Membership.id)).where(
            Membership.institution_id == member.institution_id,
            Membership.status == "active",
            Membership.role == "admin",
            Membership.id != member.id,
        )
    )
    if member.role == "admin" and member.status == "active" and not others:
        raise AppError(409, "last_admin", "An institution needs at least one administrator")


async def update_member(
    session: AsyncSession, actor_id: uuid.UUID, institution_id: uuid.UUID, member_id: uuid.UUID, changes: dict
) -> Membership:
    await lock(session, institution_id)
    member = await _member(session, institution_id, member_id)
    if "department_id" in changes:
        await check_department(session, institution_id, changes["department_id"])
        member.department_id = changes["department_id"]
    if changes.get("role") and changes["role"] != member.role:
        await _keep_one_admin(session, member)
        member.role = changes["role"]
        await _apply_account(session, member)
    if changes.get("has_seat") is not None and changes["has_seat"] != member.has_seat:
        if changes["has_seat"]:
            await _check_free_seat(session, institution_id)
        member.has_seat = changes["has_seat"]
    await audit(
        session,
        actor_id,
        "institution.member_updated",
        str(institution_id),
        {"member": str(member.id), "changes": {k: str(v) for k, v in changes.items()}},
    )
    await session.commit()
    return member


async def remove_member(
    session: AsyncSession, actor_id: uuid.UUID, institution_id: uuid.UUID, member_id: uuid.UUID
) -> None:
    await lock(session, institution_id)
    member = await _member(session, institution_id, member_id)
    await _keep_one_admin(session, member)
    member.status, member.has_seat = "removed", False
    await _apply_account(session, member)
    await audit(session, actor_id, "institution.member_removed", str(institution_id), {"member": str(member.id)})
    await session.commit()


async def report(session: AsyncSession, institution_id: uuid.UUID) -> dict:
    """Totals only. An institution never sees what its members research, write or upload."""
    rows = (
        await session.execute(
            select(Membership.role, Membership.status, func.count(Membership.id))
            .where(Membership.institution_id == institution_id, Membership.status.in_(OPEN))
            .group_by(Membership.role, Membership.status)
        )
    ).all()
    departments = (
        await session.execute(
            select(Department.id, Department.name, func.count(Membership.id))
            .outerjoin(Membership, (Membership.department_id == Department.id) & Membership.status.in_(OPEN))
            .where(Department.institution_id == institution_id)
            .group_by(Department.id, Department.name)
            .order_by(Department.name)
        )
    ).all()
    user_ids = list(
        await session.scalars(
            select(Membership.user_id).where(
                Membership.institution_id == institution_id,
                Membership.status == "active",
                Membership.user_id.is_not(None),
            )
        )
    )
    from app.modules.admin.usage_source import month_start, usage_total

    now = datetime.now(UTC)
    roles: dict[str, int] = {}
    for role, _, count in rows:
        roles[role] = roles.get(role, 0) + count
    return {
        "seats": {
            "total": await seat_capacity(session, institution_id),
            "used": await seats_used(session, institution_id),
        },
        "members": {
            "active": sum(c for _, s, c in rows if s == "active"),
            "invited": sum(c for _, s, c in rows if s == "invited"),
            "by_role": roles,
        },
        "departments": [{"id": i, "name": n, "members": c} for i, n, c in departments],
        "ai_usage_this_month": await usage_total(session, month_start(now), now, user_ids=user_ids),
        "generated_at": now,
    }


def member_search(
    institution_id: uuid.UUID,
    q: str | None,
    status: str | None,
    role: str | None,
    department_id: uuid.UUID | None,
):
    query = (
        select(Membership, User.name)
        .outerjoin(User, User.id == Membership.user_id)
        .where(
            Membership.institution_id == institution_id,
            Membership.status == status if status else Membership.status.in_(OPEN),
        )
    )
    if q:
        query = query.where(
            or_(Membership.email.icontains(q, autoescape=True), User.name.icontains(q, autoescape=True))
        )
    if role:
        query = query.where(Membership.role == role)
    if department_id:
        query = query.where(Membership.department_id == department_id)
    return query
