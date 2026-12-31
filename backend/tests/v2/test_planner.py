"""The timeline, tasks, meetings and reminders."""

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select

from app import email
from app.config import settings
from app.modules.planner import service
from app.modules.planner.models import JourneyPlan

from .test_supervision import join, supervise

API = "/api/v1"
TODAY = datetime.now(UTC).date()


def day(n: int) -> str:
    return (TODAY + timedelta(days=n)).isoformat()


def test_split_fills_the_time_without_gaps():
    for days in (28, 200, 1461):
        end = date(2026, 1, 1) + timedelta(days=days)
        rows = service.split(date(2026, 1, 1), end, list(service.STAGES))
        assert rows[0]["start_date"] == date(2026, 1, 1) and rows[-1]["end_date"] == end and len(rows) == 11
        for a, b in zip(rows, rows[1:], strict=False):
            assert a["start_date"] <= a["end_date"] and b["start_date"] >= a["start_date"]
            assert (b["start_date"] - a["end_date"]).days <= 1


@pytest.fixture
async def plan(make_client):
    student = await make_client()
    pid = (await student.post(f"{API}/projects", json={"title": "Thesis"})).json()["id"]
    return student, pid, f"{API}/projects/{pid}"


async def test_timeline(plan, make_client):
    student, pid, url = plan
    empty = (await student.get(f"{url}/plan")).json()
    assert empty["plan"] is None and empty["stages"] == []  # no dates are assumed
    assert (await student.put(f"{url}/plan", json={"start_date": day(0), "end_date": day(3)})).status_code == 422
    made = (await student.put(f"{url}/plan", json={"start_date": day(-100), "end_date": day(1000)})).json()
    assert [s["key"] for s in made["stages"]] == list(service.STAGES) and made["progress"]["percent"] == 0
    first = made["stages"][0]
    one = f"{url}/plan/stages/{first['id']}"
    assert made["progress"]["late"][0]["id"] == first["id"]
    assert (await student.patch(one, json={"end_date": day(-300)})).status_code == 422
    assert (await student.patch(one, json={"status": "done", "note": "Agreed"})).status_code == 200
    own = (await student.post(f"{url}/plan/stages", json={"title": "Field visit", "start_date": day(5), "end_date": day(9), "position": 3})).json()
    # Sharing the time out again keeps what was done, and leaves own stages alone.
    again = (await student.put(f"{url}/plan", json={"start_date": day(0), "end_date": day(500), "stages": ["topic", "proposal", "viva"]})).json()
    stages = {s["key"]: s for s in again["stages"]}
    assert set(stages) == {"topic", "proposal", "viva", "custom"} and stages["topic"]["status"] == "done" and stages["topic"]["note"] == "Agreed"
    assert stages["custom"]["id"] == own["id"] and stages["custom"]["end_date"] == day(9)
    assert again["progress"]["percent"] == 25
    lead = await make_client(role="supervisor")
    await supervise(student, pid, lead)
    assert (await lead.get(f"{url}/plan")).json()["access"] == "supervisor"
    assert (await lead.patch(one, json={"status": "skipped"})).status_code == 404
    assert (await (await make_client()).get(f"{url}/plan")).status_code == 404


async def test_tasks(plan, make_client):
    student, pid, url = plan
    editor, viewer, lead, stranger = await make_client(), await make_client(), await make_client(role="supervisor"), await make_client()
    await join(student, pid, editor)
    await join(student, pid, viewer, "viewer")
    await supervise(student, pid, lead)
    tasks = f"{url}/tasks"
    assert (await student.post(tasks, json={"title": "x", "assignee_id": str(stranger.user.id)})).json()["error"]["code"] == "not_in_project"
    other = (await stranger.post(f"{API}/projects", json={"title": "O"})).json()["id"]
    foreign = (await stranger.put(f"{API}/projects/{other}/plan", json={"start_date": day(0), "end_date": day(400)})).json()["stages"][0]["id"]
    assert (await student.post(tasks, json={"title": "x", "stage_id": foreign})).status_code == 404
    t = (await lead.post(tasks, json={"title": "Read Aiken", "assignee_id": str(viewer.user.id), "due_date": day(2)})).json()
    assert t["assignee"] == viewer.user.name
    one = f"{tasks}/{t['id']}"
    assert (await viewer.post(tasks, json={"title": "x"})).status_code == 403
    assert (await viewer.patch(one, json={"title": "x"})).status_code == 403
    up = (await viewer.get(f"{API}/planner/upcoming")).json()
    assert [x["title"] for x in up["items"]] == ["Read Aiken"]
    assert (await editor.get(f"{API}/planner/upcoming")).json()["total"] == 0
    done = (await viewer.patch(one, json={"status": "done"})).json()
    assert done["completed_at"]
    assert (await student.get(tasks, params={"status": "open"})).json()["total"] == 0
    assert (await editor.delete(one)).status_code == 403
    assert (await student.delete(one)).status_code == 204


async def test_meetings_are_between_student_and_supervisors(plan, make_client):
    student, pid, url = plan
    lead, mate = await make_client(role="supervisor"), await make_client()
    await supervise(student, pid, lead)
    await join(student, pid, mate)
    at = (datetime.now(UTC) + timedelta(days=3)).isoformat()
    m = (await lead.post(f"{url}/meetings", json={"title": "Monthly", "held_at": at, "agenda": "Methods"})).json()
    assert (await mate.get(f"{url}/meetings")).status_code == 404
    assert (await mate.post(f"{url}/meetings", json={"title": "x", "held_at": at})).status_code == 404
    r = await student.patch(f"{url}/meetings/{m['id']}", json={"notes": "Use a cluster design.", "decisions": "n = 40"})
    assert r.json()["agenda"] == "Methods" and r.json()["decisions"] == "n = 40"
    assert "Monthly" not in str((await mate.get(f"{url}/activity")).json())
    # A meeting must not leak through the plan or the list of what is due.
    assert "Monthly" not in str((await mate.get(f"{url}/plan")).json())
    assert "Monthly" not in str((await mate.get(f"{API}/planner/upcoming")).json())
    assert "Monthly" in str((await lead.get(f"{API}/planner/upcoming")).json())


async def test_reminders_once_a_day(plan, session, monkeypatch):
    student, pid, url = plan
    await student.put(f"{url}/plan", json={"start_date": day(0), "end_date": day(1000)})
    await student.post(f"{url}/tasks", json={"title": "Ethics form", "due_date": day(7)})
    await student.post(f"{url}/tasks", json={"title": "Later", "due_date": day(20)})
    assert await service.remind(session) == 0  # email is not set up
    sent = []

    async def send(to, subject, body):
        sent.append((to, body))
        return state

    state = "failed"
    monkeypatch.setattr(type(settings), "smtp_configured", property(lambda _: True))
    monkeypatch.setattr(email, "send", send)
    assert await service.remind(session) == 0 and len(sent) == 1
    state = "sent"
    assert await service.remind(session) == 1  # the failed one is tried again
    assert await service.remind(session) == 0 and len(sent) == 2
    assert sent[1][0] == student.user.email and "Ethics form" in sent[1][1] and "Later" not in sent[1][1]
    await student.patch(f"{url}/plan", json={"reminders": False})
    assert await service.remind(session, TODAY + timedelta(days=6)) == 0
    assert (await session.scalar(select(JourneyPlan.reminders))) is False
