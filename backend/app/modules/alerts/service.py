"""Keeping watch: which checks are due, what is new, and who is told."""

from __future__ import annotations

import logging
import uuid
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app import email
from app.config import settings
from app.deps import get_project_for, require_premium
from app.errors import AppError
from app.models import User
from app.modules.features.service import check as feature_check
from app.modules.literature.models import SavedPaper
from app.modules.projects.models import Reference

from . import checks
from .models import Alert, Watch

log = logging.getLogger("nexscholar.alerts")
EVERY = {"daily": timedelta(days=1), "weekly": timedelta(days=7), "monthly": timedelta(days=30)}
WANTS = {"topic": ("paper", "dataset", "emerging"), "paper": ("citation", "notice"), "references": ("notice",)}
LABELS = {"paper": "New paper", "citation": "New citation", "dataset": "New dataset", "correction": "Correction", "retraction": "Retraction", "emerging": "Emerging topic"}
MOST_DOIS = 1000


async def _library(session: AsyncSession, w: Watch) -> dict[str, str]:
    """DOI -> title of what the project holds, or for a watch without a project, of the owner's own papers."""
    papers = SavedPaper.project_id == w.project_id if w.project_id else SavedPaper.owner_id == w.owner_id
    rows = (await session.execute(select(SavedPaper.doi, SavedPaper.title).where(papers, SavedPaper.doi.is_not(None)))).all()
    if w.project_id:
        rows += (await session.execute(select(Reference.doi, Reference.title).where(Reference.project_id == w.project_id, Reference.doi.is_not(None)))).all()
    return {d.lower(): t for d, t in rows}


async def _mark_retracted(session: AsyncSession, w: Watch, dois: set[str]) -> None:
    """The library shows it too, and so does every claim that rests on such a source."""
    at = checks.now()
    if w.project_id:
        await session.execute(update(Reference).where(Reference.project_id == w.project_id, func.lower(Reference.doi).in_(dois)).values(verification_status="retracted", verified_at=at))
    where = SavedPaper.project_id == w.project_id if w.project_id else SavedPaper.owner_id == w.owner_id
    await session.execute(update(SavedPaper).where(where, func.lower(SavedPaper.doi).in_(dois)).values(doi_status="retracted", doi_checked_at=at))


async def look(session: AsyncSession, w: Watch) -> int:
    """Check one watch and keep what is new. Returns how much is new. A failure is kept on the watch and raised."""
    today, first = checks.now().date(), w.checked_at is None
    since: date = (checks.now() if first else w.checked_at).date() - timedelta(days=checks.OVERLAP)
    watch_id, kind, query, doi, name, wants, state = w.id, w.kind, w.query, w.doi, w.name, list(w.wants), dict(w.state)
    held = await _library(session, w)
    await session.commit()  # no transaction stays open while the services answer
    try:
        if kind == "topic":
            on = state.get("emerging_on")
            found, more = await checks.topic(query, wants, since, today, not on or date.fromisoformat(on) <= today - timedelta(days=28))
            found = [x for x in found if not (x["paper"] and x["paper"]["doi"] in held)]
        elif kind == "paper":
            found, more = await checks.paper(doi, name, wants, since)
        else:
            chosen = dict(sorted(held.items())[:MOST_DOIS])
            found, more = await checks.notices(chosen) if chosen else ([], {"dois": 0, "found": 0})
            more["left_out"] = len(held) - len(chosen)
    except (AppError, KeyError, TypeError, ValueError, AttributeError) as exc:
        if not isinstance(exc, AppError):
            log.warning("alert check: unexpected reply (%s)", type(exc).__name__)
        w = await session.get(Watch, watch_id, with_for_update=True, populate_existing=True)
        if w is not None:
            w.failures += 1
            w.problem = (exc.message if isinstance(exc, AppError) else "The service sent an answer that could not be read.")[:500]
            w.next_check_at = checks.now() + min(timedelta(hours=6 * 2 ** min(w.failures - 1, 4)), EVERY["weekly"])
            await session.commit()
        if isinstance(exc, AppError):
            raise
        raise AppError(502, "service_error", "The service sent an answer that could not be read.") from exc
    w = await session.get(Watch, watch_id, with_for_update=True, populate_existing=True)
    if w is None:
        return 0
    at, new = checks.now(), 0
    if found:
        rows = {x["key"]: {"id": uuid.uuid4(), "owner_id": w.owner_id, "watch_id": w.id, "retrieved_at": at, **{k: v for k, v in x.items() if k != "doi"}} for x in found}
        new = len((await session.execute(insert(Alert).values(list(rows.values())).on_conflict_do_nothing(index_elements=["watch_id", "key"]).returning(Alert.id))).all())
    if gone := {x["doi"] for x in found if x["kind"] == "retraction"}:
        await _mark_retracted(session, w, gone)
    title = more.pop("title", None)
    if w.name == w.doi and title:
        w.name = title[:300]
    w.checked_at, w.next_check_at, w.failures, w.problem, w.state = at, at + EVERY[w.frequency], 0, "", {**w.state, **more, "new": new}
    await session.commit()
    return new


async def _may(session: AsyncSession, w: Watch) -> str | None:
    """Why this watch must not run now, or nothing."""
    user = await session.get(User, w.owner_id)
    if not user.is_active:
        return "The account is not active."
    try:
        await feature_check(session, await require_premium(user, session), "alerts")
        if w.project_id:
            await get_project_for(user, w.project_id, session)
    except AppError as exc:
        return "You no longer have access to this project." if exc.status == 404 else exc.message
    return None


async def run_due(session: AsyncSession) -> int:
    """The hourly run: the watches that wait longest, up to the limit for the platform. Then one email for each person."""
    done = 0
    for _ in range(settings.alert_checks_per_hour):
        w = await session.scalar(select(Watch).where(Watch.active, Watch.next_check_at <= checks.now()).order_by(Watch.next_check_at).limit(1).with_for_update(skip_locked=True))
        if w is None:
            break
        w.next_check_at = checks.now() + timedelta(hours=6)  # claimed, so that no second worker takes it
        if why := await _may(session, w):
            w.problem, w.next_check_at = why, checks.now() + EVERY["daily"]
            await session.commit()
            continue
        await session.commit()
        try:
            await look(session, w)
            done += 1
        except AppError as exc:
            if exc.code == "rate_limited":
                break  # the service wants a pause, and the others would get the same answer
    await session.execute(delete(Alert).where(Alert.kind.in_(("paper", "citation", "dataset")), Alert.read_at.is_not(None), Alert.created_at < checks.now() - timedelta(days=365)))
    await session.commit()
    await tell(session)
    return done


async def tell(session: AsyncSession) -> int:
    """One email for each person with everything that is new. A failed email is tried again on the next run."""
    if not settings.smtp_configured:
        return 0
    rows = (await session.execute(select(Alert, Watch).join(Watch, Watch.id == Alert.watch_id).where(
        Alert.emailed_at.is_(None), Alert.read_at.is_(None), Watch.email, Watch.active, Alert.created_at > checks.now() - timedelta(days=7)).order_by(Alert.created_at).limit(2000).with_for_update(of=Alert, skip_locked=True))).all()
    mine: dict[uuid.UUID, list] = defaultdict(list)
    for a, w in rows:
        mine[a.owner_id].append((a, w))
        a.emailed_at = checks.now()
    await session.commit()
    sent = 0
    for owner, xs in mine.items():
        user = await session.get(User, owner)
        if not user.is_active:
            continue
        order = sorted(xs, key=lambda x: (x[0].kind not in ("retraction", "correction"), x[1].name))
        lines = "\n\n".join(f"{LABELS[a.kind]}: {' '.join(a.title.split())[:200]}\n{' '.join(a.detail.split())[:300]}\n{a.source_url}\n(watching: {w.name[:100]}; read in {a.source_name} on {a.retrieved_at:%d %B %Y})" for a, w in order[:20])
        more = f"\n\nand {len(xs) - 20} more." if len(xs) > 20 else ""
        base = settings.frontend_url.rstrip("/")
        n = len(xs)
        if await email.send(user.email, f"{n} new research {'alert' if n == 1 else 'alerts'}", f"Hello {user.name},\n\n{lines}{more}\n\nAll alerts: {base}/alerts\nYou can change or stop these emails there.\n") == "sent":
            sent += 1
        else:
            await session.execute(update(Alert).where(Alert.id.in_([a.id for a, _ in xs])).values(emailed_at=None))
            await session.commit()
    return sent
