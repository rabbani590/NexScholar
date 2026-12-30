"""Request dependencies shared by every module."""

import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, Query, Request
from sqlalchemy import and_, exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_session
from app.errors import AppError, NotConfigured, NotFound
from app.models import Project, ProjectSupervisor, User, UserSession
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


async def get_project_for(user: User, project_id: uuid.UUID, session: AsyncSession,
                          write: bool = False) -> Project:
    """The project, or 404 when ``user`` may not see it.

    Reading is open to the owner and to supervisors the owner has authorised. ``write=True`` is
    for the owner only. Being an administrator gives no access to research content.
    """
    allowed = Project.owner_id == user.id
    if not write:
        allowed = or_(allowed, supervises(user))
    project = await session.scalar(select(Project).where(Project.id == project_id, allowed))
    if project is None:
        raise NotFound("Project")
    return project


class Page:
    def __init__(self, limit: Annotated[int, Query(ge=1, le=100)] = 25,
                 offset: Annotated[int, Query(ge=0)] = 0):
        self.limit, self.offset = limit, offset


PageDep = Annotated[Page, Depends()]
