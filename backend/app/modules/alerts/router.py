"""Research Alerts: news about topics, papers and references, with its source and the date it was read."""

import uuid
from datetime import datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, select, text, update

from app.answers import Answer, says, shown
from app.config import settings
from app.deps import CurrentUser, PageDep, SessionDep, get_project_for
from app.errors import AppError, NotFound
from app.models import User
from app.modules.documents.engine_bridge import call, load_engine
from app.modules.features.service import feature
from app.modules.literature.answers import PaperRecord
from app.ratelimit import rate_limit

from . import checks, service
from .models import Alert, Watch

router = APIRouter(prefix="/alerts", tags=["research alerts"])
Allowed = Annotated[User, Depends(feature("alerts"))]
Kind = Literal["paper", "citation", "dataset", "correction", "retraction", "emerging"]
Want = Literal["paper", "dataset", "emerging", "citation", "notice"]


class WatchIn(BaseModel):
    kind: Literal["topic", "paper", "references"]
    query: str = Field("", max_length=300)
    doi: str | None = Field(None, max_length=300)
    name: str = Field("", max_length=300)
    project_id: uuid.UUID | None = None
    wants: list[Want] = Field(default=[], max_length=5)
    frequency: Literal["daily", "weekly", "monthly"] = "weekly"
    email: bool = True

    @model_validator(mode="after")
    def fits(self):
        self.query, self.name = " ".join(self.query.split()), " ".join(self.name.split())
        if self.kind == "topic" and len(self.query) < 3:
            raise ValueError("Give the words of the topic.")
        if self.kind == "paper" and not self.doi:
            raise ValueError("Give the DOI of the paper.")
        if set(self.wants) - set(service.WANTS[self.kind]):
            raise ValueError("This kind of alert cannot report that.")
        return self


class WatchPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=300)
    wants: list[Want] | None = Field(None, min_length=1, max_length=5)
    frequency: Literal["daily", "weekly", "monthly"] | None = None
    email: bool | None = None
    active: bool | None = None


class WatchState(Answer):
    """What the last check covered. Each kind of watch fills its own fields."""

    new: int | None = None
    paper_matches: int | None = None
    paper_shown: int | None = None
    dataset_matches: int | None = None
    dataset_shown: int | None = None
    citation_matches: int | None = None
    citation_shown: int | None = None
    cited_by: int | None = None
    title: str | None = None
    emerging_on: str | None = None
    dois: int | None = None
    found: int | None = None
    left_out: int | None = None


class WatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID | None
    kind: str
    name: str
    query: str
    doi: str | None
    wants: shown(list, list[Want])
    frequency: str
    email: bool
    active: bool
    next_check_at: datetime
    checked_at: datetime | None
    problem: str
    state: shown(dict, WatchState)
    created_at: datetime


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    watch_id: uuid.UUID
    watch_name: str = ""
    kind: str
    title: str
    detail: str
    source_name: str
    source_url: str
    retrieved_at: datetime
    paper: shown(dict | None, PaperRecord | None)
    read_at: datetime | None
    created_at: datetime


class AlertList(BaseModel):
    items: list[AlertOut]
    total: int
    unread: dict[str, int]
    unread_total: int
    labels: dict[str, str]


class WatchList(BaseModel):
    items: list[WatchOut]
    total: int
    most: int
    email_ready: bool


class Marked(BaseModel):
    marked: int


class CheckedNow(BaseModel):
    new: int
    watch: WatchOut


class ReadIn(BaseModel):
    ids: list[uuid.UUID] = Field(default=[], max_length=500)
    all: bool = False


async def _mine(session, user, watch_id) -> Watch:
    w = await session.get(Watch, watch_id)
    if w is None or w.owner_id != user.id:
        raise NotFound("Alert")
    return w


@router.get("", responses=says(AlertList))
async def list_alerts(user: CurrentUser, session: SessionDep, page: PageDep, kind: Kind | None = None, watch_id: uuid.UUID | None = None, unread: bool = False):
    where = [Alert.owner_id == user.id, *([Alert.kind == kind] if kind else []), *([Alert.watch_id == watch_id] if watch_id else []), *([Alert.read_at.is_(None)] if unread else [])]
    total = await session.scalar(select(func.count()).select_from(Alert).where(*where))
    rows = await session.execute(select(Alert, Watch.name).join(Watch, Watch.id == Alert.watch_id).where(*where).order_by(Alert.created_at.desc(), Alert.id).limit(page.limit).offset(page.offset))
    left = dict((await session.execute(select(Alert.kind, func.count()).where(Alert.owner_id == user.id, Alert.read_at.is_(None)).group_by(Alert.kind))).all())
    return {"items": [AlertOut.model_validate(a).model_copy(update={"watch_name": n}) for a, n in rows], "total": total, "unread": left, "unread_total": sum(left.values()), "labels": service.LABELS}


@router.post("/read", responses=says(Marked))
async def mark_read(body: ReadIn, user: CurrentUser, session: SessionDep):
    q = update(Alert).where(Alert.owner_id == user.id, Alert.read_at.is_(None)).values(read_at=checks.now())
    r = await session.execute(q if body.all else q.where(Alert.id.in_(body.ids)))
    await session.commit()
    return {"marked": r.rowcount}


@router.get("/watches", responses=says(WatchList))
async def list_watches(user: CurrentUser, session: SessionDep):
    rows = list(await session.scalars(select(Watch).where(Watch.owner_id == user.id).order_by(Watch.created_at.desc())))
    return {"items": [WatchOut.model_validate(w) for w in rows], "total": len(rows), "most": settings.alert_max_watches, "email_ready": settings.smtp_configured}


@router.post("/watches", response_model=WatchOut, status_code=201)
async def create_watch(body: WatchIn, user: Allowed, session: SessionDep):
    if body.project_id:
        await get_project_for(user, body.project_id, session)
    doi = None
    if body.kind == "paper":
        load_engine()
        from phdri.citations import normalise_doi
        doi = call(normalise_doi, body.doi)
        if not doi:
            raise AppError(422, "invalid_doi", "This is not a DOI. It looks like 10.1000/abc.")
        doi = doi.lower()
    await session.execute(text("select pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": f"alerts:{user.id}"})
    have = list(await session.scalars(select(Watch).where(Watch.owner_id == user.id)))
    if len(have) >= settings.alert_max_watches:
        raise AppError(409, "too_many_alerts", f"You can have {settings.alert_max_watches} alerts. Delete one first.")
    if any((w.kind, w.query.lower(), w.doi, w.project_id) == (body.kind, body.query.lower() if body.kind == "topic" else "", doi, body.project_id) for w in have):
        raise AppError(409, "already_watching", "You already have this alert.")
    name = body.name or {"topic": body.query, "paper": doi, "references": "References of the project" if body.project_id else "My saved papers"}[body.kind]
    w = Watch(owner_id=user.id, project_id=body.project_id, kind=body.kind, name=name, query=body.query if body.kind == "topic" else "", doi=doi, wants=body.wants or list(service.WANTS[body.kind]), frequency=body.frequency, email=body.email, next_check_at=checks.now())
    session.add(w)
    await session.commit()
    await session.refresh(w)
    return w


@router.patch("/watches/{watch_id}", response_model=WatchOut)
async def change_watch(watch_id: uuid.UUID, body: WatchPatch, user: Allowed, session: SessionDep):
    w = await _mine(session, user, watch_id)
    if body.wants and set(body.wants) - set(service.WANTS[w.kind]):
        raise AppError(422, "invalid_wants", "This kind of alert cannot report that.")
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(w, k, v)
    if body.frequency and w.checked_at and not w.problem:
        w.next_check_at = w.checked_at + service.EVERY[body.frequency]
    await session.commit()
    await session.refresh(w)
    return w


@router.delete("/watches/{watch_id}", status_code=204)
async def delete_watch(watch_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    await session.delete(await _mine(session, user, watch_id))
    await session.commit()


@router.post("/watches/{watch_id}/check", dependencies=[Depends(rate_limit("alert-check", 10, 3600))], responses=says(CheckedNow))
async def check_now(watch_id: uuid.UUID, user: Allowed, session: SessionDep):
    """Look now instead of waiting. Once an hour for each alert, because the services share their budget among all users."""
    w = await _mine(session, user, watch_id)
    if w.project_id:
        await get_project_for(user, w.project_id, session)
    if w.checked_at and w.checked_at > checks.now() - timedelta(hours=1):
        raise AppError(429, "checked_recently", "This was checked within the last hour.")
    new = await service.look(session, w)
    w = await session.get(Watch, watch_id, populate_existing=True)
    if w is None:
        raise NotFound("Alert")
    return {"new": new, "watch": WatchOut.model_validate(w)}
