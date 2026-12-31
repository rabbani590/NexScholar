"""The doctoral timeline: a first split of the time, progress, what is due, and reminders."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import email
from app.config import settings
from app.models import Project, ProjectMember, ProjectSupervisor, User
from app.modules.projects.models import Milestone

from .models import JourneyPlan, JourneyStage, Meeting, ProjectTask

# Shares of the whole time. Only a starting point: no institution's rules are in here, and stages overlap in reality.
STAGES = {
    "topic": ("Topic discovery", 6), "proposal": ("Research proposal", 8), "literature": ("Literature review", 14),
    "methodology": ("Methodology", 8), "collection": ("Data collection", 18), "analysis": ("Data analysis", 14),
    "results": ("Results", 6), "writing": ("Thesis writing", 14), "publication": ("Publication", 5),
    "viva": ("Viva preparation", 4), "submission": ("Thesis submission", 3),
}


def split(start: date, end: date, keys: list[str]) -> list[dict]:
    """The time shared out over the stages without gaps, in proportion to their usual size."""
    total, days, done, out = sum(STAGES[k][1] for k in keys), (end - start).days, 0, []
    for n, k in enumerate(keys, 1):
        first = start + timedelta(days=round(days * done / total))
        done += STAGES[k][1]
        last = end if n == len(keys) else max(first, start + timedelta(days=round(days * done / total) - 1))
        out.append({"key": k, "title": STAGES[k][0], "position": n, "start_date": first, "end_date": last})
    return out


async def people(session: AsyncSession, project: Project) -> dict[uuid.UUID, str]:
    """Everyone who takes part in the project, for assigning tasks."""
    q = select(User.id, User.name).where(or_(
        User.id == project.owner_id,
        User.id.in_(select(ProjectMember.user_id).where(ProjectMember.project_id == project.id, ProjectMember.status == "active")),
        User.id.in_(select(ProjectSupervisor.supervisor_id).where(ProjectSupervisor.project_id == project.id, ProjectSupervisor.status == "active"))))
    return dict((await session.execute(q)).tuples().all())


def progress(stages: list[JourneyStage], today: date) -> dict:
    counted = [s for s in stages if s.status != "skipped"]
    done = sum(s.status == "done" for s in counted)
    now = next((s for s in counted if s.status == "in_progress"), None) or next((s for s in counted if s.status != "done"), None)
    return {
        "stages": len(counted), "done": done, "percent": round(100 * done / len(counted)) if counted else 0,
        "current": {"id": now.id, "title": now.title, "end_date": now.end_date} if now else None,
        "late": [{"id": s.id, "title": s.title, "end_date": s.end_date} for s in counted if s.end_date and s.end_date < today and s.status != "done"],
    }


async def due(session: AsyncSession, project_ids: list[uuid.UUID], until: date, assignee: uuid.UUID | None = None,
              meetings: list[uuid.UUID] | None = None) -> list[dict]:
    """Open tasks, milestones, stages and meetings up to a day, the oldest first.

    ``meetings`` names the projects whose meetings this reader may see: the owner's and the supervisors', never a team member's.
    """
    out = []
    tasks = select(ProjectTask).where(ProjectTask.project_id.in_(project_ids), ProjectTask.status != "done", ProjectTask.due_date <= until)
    if assignee:
        tasks = tasks.where(or_(ProjectTask.assignee_id == assignee, ProjectTask.assignee_id.is_(None)))
    for t in await session.scalars(tasks):
        out.append({"kind": "task", "id": t.id, "project_id": t.project_id, "title": t.title, "date": t.due_date})
    for m in await session.scalars(select(Milestone).where(Milestone.project_id.in_(project_ids), Milestone.status != "done", Milestone.due_date <= until)):
        out.append({"kind": "milestone", "id": m.id, "project_id": m.project_id, "title": m.title, "date": m.due_date})
    for s in await session.scalars(select(JourneyStage).where(JourneyStage.project_id.in_(project_ids), JourneyStage.status.in_(("not_started", "in_progress")), JourneyStage.end_date <= until)):
        out.append({"kind": "stage", "id": s.id, "project_id": s.project_id, "title": s.title, "date": s.end_date})
    now = datetime.now(UTC)
    for x in await session.scalars(select(Meeting).where(Meeting.project_id.in_(meetings or []), Meeting.held_at >= now, Meeting.held_at < datetime.combine(until + timedelta(days=1), datetime.min.time(), UTC))):
        out.append({"kind": "meeting", "id": x.id, "project_id": x.project_id, "title": x.title, "date": x.held_at.date()})
    return sorted(out, key=lambda x: (x["date"], x["title"]))


async def remind(session: AsyncSession, today: date | None = None) -> int:
    """One email a day for each plan that has something on a reminder day. A failed email is tried again on the next run."""
    today, sent = today or datetime.now(UTC).date(), 0
    if not settings.smtp_configured:
        return 0
    ids = list(await session.scalars(select(JourneyPlan.id).join(Project, Project.id == JourneyPlan.project_id).where(
        JourneyPlan.reminders, Project.status != "archived", or_(JourneyPlan.reminded_on.is_(None), JourneyPlan.reminded_on < today))))
    for plan_id in ids:
        plan = await session.scalar(select(JourneyPlan).where(
            JourneyPlan.id == plan_id, or_(JourneyPlan.reminded_on.is_(None), JourneyPlan.reminded_on < today)).with_for_update(skip_locked=True))
        if plan is None:
            continue
        days = {today + timedelta(days=int(d)) for d in plan.remind_days} | {today}
        project = await session.get(Project, plan.project_id)
        user = await session.get(User, project.owner_id)
        rows = [x for x in await due(session, [project.id], max(days), meetings=[project.id]) if x["date"] in days]
        before, plan.reminded_on = plan.reminded_on, today
        await session.commit()  # claimed before sending, so that two workers never send twice
        if not rows or not user.is_active:
            continue
        lines = "\n".join(f"- {x['date']:%d %B %Y}: {x['title']} ({x['kind']})" for x in rows)
        state = await email.send(user.email, f"Coming up in \"{project.title[:80]}\"",
                                 f"Hello {user.name},\n\nThese dates from your plan are close:\n\n{lines}\n\n"
                                 f"Open the plan: {settings.frontend_url.rstrip('/')}/planner/{project.id}\n"
                                 "You can turn these reminders off there.\n")
        if state == "sent":
            sent += 1
        else:
            plan.reminded_on = before
            await session.commit()
    return sent
