"""Research Collaboration: who works on a project, what they discuss and share, and who did what."""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select

from app import email
from app.answers import Listed, says
from app.config import settings
from app.crud import apply_changes, paged
from app.deps import CurrentUser, PageDep, SessionDep, access_to, get_project_for, is_member, note_activity
from app.errors import AppError, NotFound
from app.models import Project, ProjectActivity, ProjectMember, User
from app.modules.auth.schemas import Email
from app.modules.auth.service import delivery_state
from app.modules.documents.models import Document
from app.modules.documents.service import get_document
from app.modules.features.service import feature
from app.modules.planner.models import ProjectTask
from app.modules.thesis.models import Chapter, ChapterVersion
from app.ratelimit import rate_limit
from app.security import audit

from . import answers
from .models import Discussion, DiscussionPost, SharedFile, SharedFileVersion

router = APIRouter(tags=["research collaboration"])
Allowed = Annotated[User, Depends(feature("collaboration"))]
Body = Annotated[str, Field(min_length=1, max_length=20_000)]
Role = Literal["editor", "viewer"]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    created_at: datetime


class MemberIn(BaseModel):
    email: Email
    role: Role = "viewer"


class MemberPatch(BaseModel):
    role: Role


class MemberOut(Out):
    invited_email: str
    user_id: uuid.UUID | None
    role: str
    status: str
    joined_at: datetime | None
    name: str | None = None


class DiscussionIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    body: Body
    audience: Literal["team", "all"] = "team"


class DiscussionPatch(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=300)
    closed: bool | None = None


class PostIn(BaseModel):
    body: Body


class DiscussionOut(Out):
    project_id: uuid.UUID
    title: str
    audience: str
    closed: bool
    author_id: uuid.UUID | None
    last_post_at: datetime


class PostOut(Out):
    author_id: uuid.UUID | None
    author_name: str
    body: str
    edited_at: datetime | None


class DiscussionRow(DiscussionOut):
    posts: int


class DiscussionDetail(DiscussionOut):
    items: list[PostOut]


class FileIn(BaseModel):
    document_id: uuid.UUID
    name: str | None = Field(None, min_length=1, max_length=300)
    description: str = Field("", max_length=1000)
    note: str = Field("", max_length=500)


class VersionIn(BaseModel):
    document_id: uuid.UUID
    note: str = Field("", max_length=500)


# --- members


@router.get("/team/invitations", responses=says(Listed[answers.InvitationRow]))
async def my_invitations(user: CurrentUser, session: SessionDep):
    rows = (await session.execute(
        select(ProjectMember, Project.title, User.name).join(Project, Project.id == ProjectMember.project_id).join(User, User.id == Project.owner_id)
        .where(ProjectMember.invited_email == user.email, ProjectMember.status == "invited").order_by(ProjectMember.created_at.desc()))).all()
    return {"items": [{"id": m.id, "project_title": title, "from": name, "role": m.role, "created_at": m.created_at} for m, title, name in rows],
            "total": len(rows)}


async def _answer(member_id, status, user, session) -> None:
    m = await session.scalar(select(ProjectMember).where(
        ProjectMember.id == member_id, ProjectMember.invited_email == user.email, ProjectMember.status == "invited").with_for_update())
    if m is None:
        raise NotFound("Invitation")
    if not user.email_verified:
        raise AppError(403, "email_not_verified", "Verify your email address first.")
    m.user_id, m.status = user.id, status
    if status == "active":
        m.joined_at = datetime.now(UTC)
        await note_activity(session, m.project_id, user, "member.joined", m.role, m.id)
    await audit(session, user.id, f"team.{status}", m.project_id, {"member": str(m.id)})
    await session.commit()


@router.post("/team/invitations/{member_id}/accept", status_code=204)
async def accept(member_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    await _answer(member_id, "active", user, session)


@router.post("/team/invitations/{member_id}/decline", status_code=204)
async def decline(member_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    await _answer(member_id, "declined", user, session)


@router.get("/team/projects", responses=says(Listed[answers.TeamProject]))
async def shared_projects(user: CurrentUser, session: SessionDep, page: PageDep):
    """Projects of others that this person works on, and own projects that others work on."""
    team = select(ProjectMember.project_id).where(ProjectMember.status == "active")
    found = await paged(session, select(Project).where(or_(is_member(user), (Project.owner_id == user.id) & Project.id.in_(team)))
                        .order_by(Project.updated_at.desc(), Project.id), page)
    ids = [p.id for p in found["items"]]
    counts = dict((await session.execute(select(ProjectMember.project_id, func.count()).where(
        ProjectMember.project_id.in_(ids), ProjectMember.status == "active").group_by(ProjectMember.project_id))).tuples().all())
    names = dict((await session.execute(select(User.id, User.name).where(User.id.in_([p.owner_id for p in found["items"]])))).tuples().all())
    return {"items": [{"id": p.id, "title": p.title, "domain": p.domain, "status": p.status, "owner": names[p.owner_id], "mine": p.owner_id == user.id,
                       "members": counts.get(p.id, 0) + 1, "access": await access_to(user, p, session)} for p in found["items"]], "total": found["total"]}


@router.get("/projects/{project_id}/team", responses=says(answers.Team))
async def list_members(project_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    project = await get_project_for(user, project_id, session)
    access = await access_to(user, project, session)
    owner = await session.get(User, project.owner_id)
    q = select(ProjectMember, User.name).outerjoin(User, User.id == ProjectMember.user_id).where(ProjectMember.project_id == project.id)
    q = q.where(ProjectMember.status.in_(("active", "invited") if access == "owner" else ("active",)))
    items = []
    for m, name in (await session.execute(q.order_by(ProjectMember.created_at))).all():
        row = {**MemberOut.model_validate(m).model_dump(), "name": name}
        items.append(row if access == "owner" else {**row, "invited_email": None})
    return {"project": {"id": project.id, "title": project.title}, "access": access, "owner": {"id": owner.id, "name": owner.name},
            "items": items, "total": len(items)}


@router.post("/projects/{project_id}/team", status_code=201, dependencies=[Depends(rate_limit("invite", 20, 3600))], responses=says(answers.Invited, 201))
async def invite(project_id: uuid.UUID, body: MemberIn, user: Allowed, session: SessionDep, tasks: BackgroundTasks):
    project = await get_project_for(user, project_id, session, write=True)
    if body.email == user.email:
        raise AppError(422, "own_address", "This project is yours already.")
    if await session.scalar(select(ProjectMember.id).where(
            ProjectMember.project_id == project.id, ProjectMember.invited_email == body.email, ProjectMember.status.in_(("invited", "active")))):
        raise AppError(409, "already_member", "This person is already invited or takes part.")
    m = ProjectMember(project_id=project.id, invited_email=body.email, role=body.role)
    session.add(m)
    await session.flush()
    await note_activity(session, project.id, user, "member.invited", body.role, m.id)
    await audit(session, user.id, "team.invited", project.id, {"member": str(m.id), "role": body.role})
    await session.commit()
    tasks.add_task(email.send, body.email, "You are invited to a research project on NexScholar",
                   f"Hello,\n\n{user.name} invites you to work on \"{project.title}\" as {'an editor' if body.role == 'editor' else 'a viewer'}.\n\n"
                   f"Sign in or create an account with this email address, then accept: {settings.frontend_url.rstrip('/')}/collaboration\n")
    return {**MemberOut.model_validate(m).model_dump(), "email_delivery": delivery_state()}


async def _member(session, project_id, member_id) -> ProjectMember:
    m = await session.scalar(select(ProjectMember).where(
        ProjectMember.id == member_id, ProjectMember.project_id == project_id, ProjectMember.status.in_(("invited", "active"))))
    if m is None:
        raise NotFound("Member")
    return m


@router.patch("/projects/{project_id}/team/{member_id}", response_model=MemberOut)
async def change_role(project_id: uuid.UUID, member_id: uuid.UUID, body: MemberPatch, user: Allowed, session: SessionDep):
    project = await get_project_for(user, project_id, session, write=True)
    m = await _member(session, project.id, member_id)
    m.role = body.role
    await note_activity(session, project.id, user, "member.role", body.role, m.id)
    await audit(session, user.id, "team.role", project.id, {"member": str(m.id), "role": body.role})
    await session.commit()
    await session.refresh(m)
    return m


@router.delete("/projects/{project_id}/team/{member_id}", status_code=204)
async def remove(project_id: uuid.UUID, member_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    """The owner removes someone, or a member leaves. It takes effect at once; what they wrote stays."""
    project = await get_project_for(user, project_id, session)
    m = await _member(session, project.id, member_id)
    if user.id not in (project.owner_id, m.user_id):
        raise AppError(403, "forbidden", "Only the owner of the project can remove someone else.")
    m.status = "removed"
    await note_activity(session, project.id, user, "member.left" if m.user_id == user.id else "member.removed", m.role, m.id)
    await audit(session, user.id, "team.removed", project.id, {"member": str(m.id)})
    for t in await session.scalars(select(ProjectTask).where(ProjectTask.project_id == project.id, ProjectTask.assignee_id == m.user_id, ProjectTask.status != "done")):
        t.assignee_id = None
    await session.commit()


# --- discussions


async def _talks(user, project_id, session):
    project = await get_project_for(user, project_id, session)
    access = await access_to(user, project, session)
    q = select(Discussion).where(Discussion.project_id == project.id)
    return project, q.where(Discussion.audience == "all") if access in ("supervisor", "co_supervisor") else q


async def _discussion(user, project_id, discussion_id, session):
    project, q = await _talks(user, project_id, session)
    d = await session.scalar(q.where(Discussion.id == discussion_id))
    if d is None:
        raise NotFound("Discussion")
    return project, d


@router.get("/projects/{project_id}/discussions", responses=says(Listed[DiscussionRow]))
async def list_discussions(project_id: uuid.UUID, user: CurrentUser, session: SessionDep, page: PageDep):
    _, q = await _talks(user, project_id, session)
    found = await paged(session, q.order_by(Discussion.last_post_at.desc(), Discussion.id), page)
    counts = dict((await session.execute(select(DiscussionPost.discussion_id, func.count()).where(
        DiscussionPost.discussion_id.in_([d.id for d in found["items"]])).group_by(DiscussionPost.discussion_id))).tuples().all())
    return {"items": [{**DiscussionOut.model_validate(d).model_dump(), "posts": counts.get(d.id, 0)} for d in found["items"]], "total": found["total"]}


@router.post("/projects/{project_id}/discussions", status_code=201, responses=says(DiscussionDetail, 201))
async def open_discussion(project_id: uuid.UUID, body: DiscussionIn, user: CurrentUser, session: SessionDep):
    project = await get_project_for(user, project_id, session)
    supervisor = await access_to(user, project, session) in ("supervisor", "co_supervisor")
    d = Discussion(project_id=project.id, title=body.title, audience="all" if supervisor else body.audience, author_id=user.id, last_post_at=datetime.now(UTC))
    session.add(d)
    await session.flush()
    session.add(DiscussionPost(discussion_id=d.id, author_id=user.id, author_name=user.name, body=body.body))
    # The history is read by supervisors too, so a team discussion is named only without its title.
    await note_activity(session, project.id, user, "discussion.opened", d.title if d.audience == "all" else "", d.id)
    await session.commit()
    return await read_discussion(project.id, d.id, user, session)


@router.get("/projects/{project_id}/discussions/{discussion_id}", responses=says(DiscussionDetail))
async def read_discussion(project_id: uuid.UUID, discussion_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    _, d = await _discussion(user, project_id, discussion_id, session)
    posts = await session.scalars(select(DiscussionPost).where(DiscussionPost.discussion_id == d.id).order_by(DiscussionPost.created_at, DiscussionPost.id).limit(500))
    return {**DiscussionOut.model_validate(d).model_dump(), "items": [PostOut.model_validate(p) for p in posts]}


@router.patch("/projects/{project_id}/discussions/{discussion_id}", response_model=DiscussionOut)
async def change_discussion(project_id: uuid.UUID, discussion_id: uuid.UUID, body: DiscussionPatch, user: CurrentUser, session: SessionDep):
    project, d = await _discussion(user, project_id, discussion_id, session)
    if user.id not in (project.owner_id, d.author_id):
        raise AppError(403, "forbidden", "Only the owner of the project or the person who opened it can change it.")
    apply_changes(d, body)
    await session.commit()
    await session.refresh(d)
    return d


@router.delete("/projects/{project_id}/discussions/{discussion_id}", status_code=204)
async def delete_discussion(project_id: uuid.UUID, discussion_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    project, d = await _discussion(user, project_id, discussion_id, session)
    if user.id != project.owner_id:
        raise AppError(403, "forbidden", "Only the owner of the project can delete a discussion.")
    await session.delete(d)
    await session.commit()


@router.post("/projects/{project_id}/discussions/{discussion_id}/posts", response_model=PostOut, status_code=201,
             dependencies=[Depends(rate_limit("discussion", 60, 60))])
async def reply(project_id: uuid.UUID, discussion_id: uuid.UUID, body: PostIn, user: CurrentUser, session: SessionDep):
    project, d = await _discussion(user, project_id, discussion_id, session)
    if d.closed:
        raise AppError(409, "closed", "This discussion is closed.")
    row = DiscussionPost(discussion_id=d.id, author_id=user.id, author_name=user.name, body=body.body)
    session.add(row)
    d.last_post_at = datetime.now(UTC)
    await note_activity(session, project.id, user, "discussion.reply", d.title if d.audience == "all" else "", d.id)
    await session.commit()
    await session.refresh(row)
    return row


async def _post(user, project_id, discussion_id, post_id, session, owner_too=False) -> DiscussionPost:
    project, d = await _discussion(user, project_id, discussion_id, session)
    p = await session.get(DiscussionPost, post_id)
    if p is None or p.discussion_id != d.id:
        raise NotFound("Post")
    if p.author_id != user.id and not (owner_too and project.owner_id == user.id):
        raise AppError(403, "forbidden", "Only its author can change this.")
    return p


@router.patch("/projects/{project_id}/discussions/{discussion_id}/posts/{post_id}", response_model=PostOut)
async def edit_post(project_id: uuid.UUID, discussion_id: uuid.UUID, post_id: uuid.UUID, body: PostIn, user: CurrentUser, session: SessionDep):
    p = await _post(user, project_id, discussion_id, post_id, session)
    p.body, p.edited_at = body.body, datetime.now(UTC)
    await session.commit()
    await session.refresh(p)
    return p


@router.delete("/projects/{project_id}/discussions/{discussion_id}/posts/{post_id}", status_code=204)
async def delete_post(project_id: uuid.UUID, discussion_id: uuid.UUID, post_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    await session.delete(await _post(user, project_id, discussion_id, post_id, session, owner_too=True))
    await session.commit()


# --- the shared library


async def _version(session, user, project, f: SharedFile, document_id, note: str) -> None:
    doc = await get_document(session, user, document_id)
    if doc.project_id != project.id:
        raise AppError(409, "other_project", "Upload the file to this project first.")
    if await session.scalar(select(SharedFileVersion.id).where(SharedFileVersion.document_id == doc.id)):
        raise AppError(409, "already_shared", "This file is already in the library.")
    last = await session.scalar(select(func.max(SharedFileVersion.number)).where(SharedFileVersion.file_id == f.id)) or 0
    session.add(SharedFileVersion(file_id=f.id, document_id=doc.id, number=last + 1, note=note, author_id=user.id, author_name=user.name))
    await note_activity(session, project.id, user, "file.version" if last else "file.shared", f"{f.name}, version {last + 1}", f.id)


async def _files(session, files: list[SharedFile]) -> list[dict]:
    versions: dict[uuid.UUID, list[dict]] = {}
    for v, d in await session.execute(select(SharedFileVersion, Document).join(Document, Document.id == SharedFileVersion.document_id).where(
            SharedFileVersion.file_id.in_([f.id for f in files])).order_by(SharedFileVersion.number.desc())):
        versions.setdefault(v.file_id, []).append({"id": v.id, "number": v.number, "note": v.note, "author": v.author_name, "document_id": d.id,
                                                   "filename": d.filename, "size_bytes": d.size_bytes, "created_at": v.created_at})
    return [{"id": f.id, "name": f.name, "description": f.description, "versions": versions.get(f.id, [])} for f in files]


@router.get("/projects/{project_id}/library", responses=says(Listed[answers.SharedFileOut]))
async def list_files(project_id: uuid.UUID, user: CurrentUser, session: SessionDep, page: PageDep):
    project = await get_project_for(user, project_id, session)
    found = await paged(session, select(SharedFile).where(SharedFile.project_id == project.id).order_by(SharedFile.name), page)
    return {"items": await _files(session, found["items"]), "total": found["total"]}


@router.post("/projects/{project_id}/library", status_code=201, responses=says(answers.SharedFileOut, 201))
async def share_file(project_id: uuid.UUID, body: FileIn, user: Allowed, session: SessionDep):
    project = await get_project_for(user, project_id, session, write="team")
    name = (body.name or (await get_document(session, user, body.document_id)).filename)[:300]
    if await session.scalar(select(SharedFile.id).where(SharedFile.project_id == project.id, SharedFile.name == name)):
        raise AppError(409, "name_taken", "The library has a file with this name. Add a new version to it.")
    f = SharedFile(project_id=project.id, name=name, description=body.description)
    session.add(f)
    await session.flush()
    await _version(session, user, project, f, body.document_id, body.note)
    await session.commit()
    return (await _files(session, [f]))[0]


async def _file(session, project_id, file_id) -> SharedFile:
    f = await session.get(SharedFile, file_id, with_for_update=True)
    if f is None or f.project_id != project_id:
        raise NotFound("File")
    return f


@router.post("/projects/{project_id}/library/{file_id}/versions", status_code=201, responses=says(answers.SharedFileOut, 201))
async def add_version(project_id: uuid.UUID, file_id: uuid.UUID, body: VersionIn, user: Allowed, session: SessionDep):
    project = await get_project_for(user, project_id, session, write="team")
    f = await _file(session, project.id, file_id)
    await _version(session, user, project, f, body.document_id, body.note)
    await session.commit()
    return (await _files(session, [f]))[0]


@router.delete("/projects/{project_id}/library/{file_id}", status_code=204)
async def unshare_file(project_id: uuid.UUID, file_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    """Takes the entry out of the library. The documents stay."""
    project = await get_project_for(user, project_id, session, write=True)
    f = await _file(session, project.id, file_id)
    await note_activity(session, project.id, user, "file.removed", f.name, f.id)
    await session.delete(f)
    await session.commit()


# --- history and contributions


@router.get("/projects/{project_id}/activity", responses=says(Listed[answers.ActivityRow]))
async def activity(project_id: uuid.UUID, user: CurrentUser, session: SessionDep, page: PageDep, kind: str | None = None):
    """What happened, newest first. The owner also sees who looked at the project."""
    project = await get_project_for(user, project_id, session)
    q = select(ProjectActivity).where(ProjectActivity.project_id == project.id)
    if user.id != project.owner_id:
        q = q.where(ProjectActivity.private.is_(False))
    if kind:
        q = q.where(ProjectActivity.kind == kind if "." in kind or kind == "viewed" else ProjectActivity.kind.startswith(kind + ".", autoescape=True))
    found = await paged(session, q.order_by(ProjectActivity.created_at.desc(), ProjectActivity.id), page)
    return {"items": [{k: getattr(a, k) for k in ("id", "actor_id", "actor_name", "kind", "text", "ref_id", "words", "private", "created_at")} for a in found["items"]],
            "total": found["total"]}


@router.get("/projects/{project_id}/contributions", responses=says(Listed[answers.Contribution]))
async def contributions(project_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    """Counts from the records. They say how much was recorded, not how much a person contributed to the ideas."""
    project = await get_project_for(user, project_id, session)
    out: dict = {}

    def row(i, name):
        return out.setdefault(i, {"id": i, "name": name, "chapter_versions": 0, "tasks_done": 0, "files": 0, "posts": 0, "references": 0, "events": 0})

    for i, name, kind, n in await session.execute(
            select(ProjectActivity.actor_id, func.max(ProjectActivity.actor_name), ProjectActivity.kind, func.count())
            .where(ProjectActivity.project_id == project.id, ProjectActivity.actor_id.is_not(None), ProjectActivity.private.is_(False))
            .group_by(ProjectActivity.actor_id, ProjectActivity.kind)):
        r = row(i, name)
        r["events"] += n
        field = {"task.done": "tasks_done", "file.shared": "files", "file.version": "files", "discussion.reply": "posts", "discussion.opened": "posts",
                 "reference.created": "references"}.get(kind)
        if field:
            r[field] += n
    for i, name, n in await session.execute(
            select(ChapterVersion.author_id, func.max(User.name), func.count()).join(Chapter, Chapter.id == ChapterVersion.chapter_id)
            .join(User, User.id == ChapterVersion.author_id).where(Chapter.project_id == project.id).group_by(ChapterVersion.author_id)):
        row(i, name)["chapter_versions"] = n
    items = sorted(out.values(), key=lambda r: -r["events"])
    return {"items": items, "total": len(items)}
