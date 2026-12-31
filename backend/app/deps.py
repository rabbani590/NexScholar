"""Request dependencies shared by every module."""

import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import Depends, Query, Request
from sqlalchemy import and_, exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_session
from app.errors import AppError, NotConfigured, NotFound
from app.models import Project, ProjectActivity, ProjectMember, ProjectSupervisor, User, UserSession
from app.modules.registry import load
from app.security import SESSION_COOKIE, hash_token

SessionDep = Annotated[AsyncSession, Depends(get_session)]


async def session_record(request: Request, session: SessionDep) -> UserSession:
    """The signed-in session, which may still be waiting for its second step."""
    token = request.cookies.get(SESSION_COOKIE)
    record = None
    if token:
        record = await session.scalar(select(UserSession).where(UserSession.token_hash == hash_token(token)))
    now = datetime.now(UTC)
    if record is None or record.expires_at <= now or (
            record.last_seen_at <= now - timedelta(hours=settings.session_idle_hours)):
        raise AppError(401, "not_authenticated", "Please sign in.")
    if record.last_seen_at < now - timedelta(minutes=5):
        record.last_seen_at = now
        await session.commit()
    return record


SessionRecordDep = Annotated[UserSession, Depends(session_record)]


async def current_user(request: Request, record: SessionRecordDep, session: SessionDep) -> User:
    user = await session.get(User, record.user_id)
    if user is None or not user.is_active:
        raise AppError(401, "not_authenticated", "Please sign in.")
    if user.mfa_enabled and not record.mfa_passed:
        raise AppError(401, "mfa_required", "Enter the code from your authenticator app.")
    request.state.user_id = user.id
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def require_role(*roles: str) -> Callable[..., Awaitable[User]]:
    async def check(user: CurrentUser) -> User:
        if user.role not in roles:
            raise AppError(403, "forbidden", "Your account does not have access to this.")
        return user

    return check


async def require_admin(user: CurrentUser, record: SessionRecordDep) -> User:
    if user.role != "admin":
        raise AppError(403, "forbidden", "Your account does not have access to this.")
    if not (user.mfa_enabled and record.mfa_passed):
        raise AppError(403, "mfa_setup_required", "Administrators must turn on two-step sign-in first.")
    if record.created_at <= datetime.now(UTC) - timedelta(hours=settings.admin_session_hours):
        raise AppError(401, "not_authenticated", "Your administrator session has ended. Sign in again.")
    return user


async def require_super_admin(user: Annotated[User, Depends(require_admin)]) -> User:
    if not user.is_super_admin:
        raise AppError(403, "super_admin_required", "Only a super administrator can do this.")
    return user


async def require_premium(user: CurrentUser, session: SessionDep) -> User:
    billing = load("billing", "service")
    if billing is None:
        raise NotConfigured("Billing")
    if not await billing.has_premium(session, user.id):
        raise AppError(402, "subscription_required", "This needs an active Premium subscription.")
    return user


AdminUser = Annotated[User, Depends(require_admin)]
SuperAdminUser = Annotated[User, Depends(require_super_admin)]
PremiumUser = Annotated[User, Depends(require_premium)]


def supervises(user: User):
    """SQL condition: ``user`` holds an active authorisation on the Project in the query."""
    return exists().where(and_(ProjectSupervisor.project_id == Project.id,
                               ProjectSupervisor.supervisor_id == user.id,
                               ProjectSupervisor.status == "active"))


def is_member(user: User, *roles: str):
    """SQL condition: ``user`` works with the owner of the Project in the query, in one of the roles."""
    return exists().where(and_(ProjectMember.project_id == Project.id, ProjectMember.user_id == user.id,
                               ProjectMember.status == "active", ProjectMember.role.in_(roles or ("editor", "viewer"))))


async def get_project_for(user: User, project_id: uuid.UUID, session: AsyncSession,
                          write: bool | Literal["team"] = False) -> Project:
    """The project, or 404 when ``user`` may not see it.

    Reading is open to the owner, to supervisors the owner has authorised, and to team members.
    ``write="team"`` is for the owner and team members who may edit, ``write=True`` for the owner only.
    Being an administrator gives no access to research content.
    """
    allowed = Project.owner_id == user.id
    if write == "team":
        allowed = or_(allowed, is_member(user, "editor"))
    elif not write:
        allowed = or_(allowed, supervises(user), is_member(user))
    project = await session.scalar(select(Project).where(Project.id == project_id, allowed))
    if project is None:
        raise NotFound("Project")
    return project


async def access_to(user: User, project: Project, session: AsyncSession) -> str:
    """owner, supervisor, co_supervisor, editor, viewer or none."""
    if project.owner_id == user.id:
        return "owner"
    role = await session.scalar(select(ProjectSupervisor.role).where(
        ProjectSupervisor.project_id == project.id, ProjectSupervisor.supervisor_id == user.id,
        ProjectSupervisor.status == "active").order_by(ProjectSupervisor.role.desc()).limit(1))
    return role or await session.scalar(select(ProjectMember.role).where(
        ProjectMember.project_id == project.id, ProjectMember.user_id == user.id,
        ProjectMember.status == "active").limit(1)) or "none"


async def note_activity(session: AsyncSession, project_id: uuid.UUID, user: User | None, kind: str, text: str = "",
                        ref: uuid.UUID | None = None, *, words: int = 0, private: bool = False) -> None:
    """Add to the project's history. The caller commits. Never put the text of private notes or files in here."""
    session.add(ProjectActivity(project_id=project_id, actor_id=user.id if user else None,
                                actor_name=user.name if user else "NexScholar", kind=kind, text=text[:500], ref_id=ref,
                                words=words, private=private))


async def note_visit(session: AsyncSession, project: Project, user: User, what: str, ref: uuid.UUID | None = None) -> None:  # noqa: E501
    """Tell the owner who looked at the project, at most once in an hour for the same thing. Commits."""
    if project.owner_id == user.id:
        return
    recent = select(ProjectActivity.id).where(
        ProjectActivity.project_id == project.id, ProjectActivity.actor_id == user.id, ProjectActivity.kind == "viewed",
        ProjectActivity.ref_id == (ref or project.id), ProjectActivity.created_at > datetime.now(UTC) - timedelta(hours=1))  # noqa: E501
    if not await session.scalar(recent.limit(1)):
        await note_activity(session, project.id, user, "viewed", what, ref or project.id, private=True)
        await session.commit()


class Page:
    def __init__(self, limit: Annotated[int, Query(ge=1, le=100)] = 25,
                 offset: Annotated[int, Query(ge=0)] = 0):
        self.limit, self.offset = limit, offset


PageDep = Annotated[Page, Depends()]
