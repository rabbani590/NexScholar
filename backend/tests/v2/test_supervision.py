"""Roles, submissions, progress reports, history and what an institution may see."""

import pytest

from app.modules.institutions.models import Department, Institution, Membership

API = "/api/v1"


async def supervise(student, pid, person, role="supervisor"):
    r = await student.post(f"{API}/projects/{pid}/supervisors", json={"email": person.user.email, "role": role})
    assert r.status_code == 201, r.text
    invite = (await person.get(f"{API}/supervisor/invitations")).json()["items"][0]
    assert invite["role"] == role
    assert (await person.post(f"{API}/supervisor/invitations/{invite['id']}/accept")).status_code == 204
    return r.json()["id"]


async def join(owner, pid, person, role="editor"):
    r = await owner.post(f"{API}/projects/{pid}/team", json={"email": person.user.email, "role": role})
    assert r.status_code == 201, r.text
    invite = (await person.get(f"{API}/team/invitations")).json()["items"][0]
    assert (await person.post(f"{API}/team/invitations/{invite['id']}/accept")).status_code == 204
    return r.json()["id"]


@pytest.fixture
async def thesis(make_client):
    student = await make_client()
    pid = (await student.post(f"{API}/projects", json={"title": "Nurse staffing"})).json()["id"]
    chapter = (await student.get(f"{API}/projects/{pid}/chapters")).json()["items"][0]
    return student, pid, f"{API}/chapters/{chapter['id']}", chapter["id"]


async def test_submission_keeps_the_text_that_was_given(thesis, make_client):
    student, pid, url, cid = thesis
    lead, second, mate = await make_client(role="supervisor"), await make_client(role="supervisor"), await make_client()
    await supervise(student, pid, lead)
    await supervise(student, pid, second, "co_supervisor")
    await join(student, pid, mate)
    assert (await student.patch(url, json={"status": "in_review"})).json()["error"]["code"] == "empty_chapter"
    await student.patch(url, json={"content": "First text."})
    r = await student.patch(url, json={"status": "in_review", "submit_note": "Please check the aim."})
    assert r.status_code == 200 and r.json()["status"] == "in_review"
    await student.patch(url, json={"content": "Second text."})
    subs = f"{API}/projects/{pid}/submissions"
    item = (await lead.get(subs)).json()["items"][0]
    assert item["status"] == "submitted" and item["note"] == "Please check the aim."
    assert (await lead.get(f"{subs}/{item['id']}")).json()["content"] == "First text."
    assert (await mate.get(subs)).status_code == 404  # between the student and the supervisors
    # A co-supervisor may ask for changes but not approve.
    approve = f"{API}/supervisor/chapters/{cid}/approve"
    revision = (await lead.get(url)).json()["revision"]
    assert (await second.post(approve, json={"revision": revision})).status_code == 403
    r = await second.post(f"{API}/supervisor/chapters/{cid}/request-revision", json={"body": "State the aim."})
    assert r.status_code == 200
    item = (await student.get(subs)).json()["items"][0]
    assert (item["status"], item["decided_by_name"], item["decision_note"]) == ("changes_requested", second.user.name, "State the aim.")
    await student.patch(url, json={"status": "in_review"})
    revision = (await lead.get(url)).json()["revision"]
    assert (await lead.post(approve, json={"revision": revision})).status_code == 200
    statuses = [x["status"] for x in (await student.get(subs)).json()["items"]]
    assert statuses == ["approved", "changes_requested"]
    # Withdrawing
    await student.patch(url, json={"content": "Third text."})
    await student.patch(url, json={"status": "in_review"})
    await student.patch(url, json={"status": "draft"})
    assert (await student.get(subs)).json()["items"][0]["status"] == "withdrawn"


async def test_progress_report(thesis, make_client):
    student, pid, _, _ = thesis
    lead, mate = await make_client(role="supervisor"), await make_client()
    await supervise(student, pid, lead)
    await join(student, pid, mate)
    url = f"{API}/projects/{pid}/progress-reports"
    body = {"period_start": "2026-10-01", "period_end": "2026-12-31"}
    assert (await student.post(url, json={**body, "period_end": "2026-09-01"})).status_code == 422
    rid = (await student.post(url, json=body)).json()["id"]
    assert (await lead.get(url)).json()["total"] == 0  # a draft is the student's own
    answer = f"{API}/supervisor/projects/{pid}/progress-reports/{rid}/respond"
    assert (await lead.post(answer, json={"body": "x"})).status_code == 404
    assert (await student.post(f"{url}/{rid}/submit")).json()["error"]["code"] == "empty_report"
    await student.patch(f"{url}/{rid}", json={"done": "Twelve interviews."})
    sent = (await student.post(f"{url}/{rid}/submit")).json()
    assert sent["status"] == "submitted" and sent["figures"]["chapters_total"] == 8
    assert (await student.patch(f"{url}/{rid}", json={"done": "Fifty"})).status_code == 409
    assert (await student.delete(f"{url}/{rid}")).status_code == 409
    assert (await lead.post(answer, json={"body": "Good progress."})).status_code == 200
    assert (await student.get(url)).json()["items"][0]["response"] == "Good progress."
    assert (await mate.get(url)).status_code == 404
    assert (await mate.get(f"{API}/projects/{pid}/feedback")).status_code == 404


async def test_history_shows_the_owner_who_looked(thesis, make_client):
    student, pid, url, _ = thesis
    lead = await make_client(role="supervisor")
    grant = await supervise(student, pid, lead)
    for _ in range(3):
        await lead.get(url)
    await lead.get(f"{API}/supervisor/projects/{pid}")
    log = f"{API}/projects/{pid}/activity"
    views = (await student.get(log, params={"kind": "viewed"})).json()
    assert views["total"] == 2 and {v["actor_name"] for v in views["items"]} == {lead.user.name}  # once an hour for each thing
    assert (await lead.get(log, params={"kind": "viewed"})).json()["total"] == 0
    kinds = {x["kind"] for x in (await lead.get(log)).json()["items"]}
    assert {"supervisor.invited", "supervisor.accepted"} <= kinds
    await student.delete(f"{API}/projects/{pid}/supervisors/{grant}")
    assert (await lead.get(log)).status_code == 404
    assert (await student.get(log)).json()["items"][0]["kind"] == "supervisor.revoked"


async def test_an_institution_sees_only_shared_figures(thesis, make_client, session):
    student, pid, url, _ = thesis
    head, dean, other = await make_client(), await make_client(), await make_client()
    uni = Institution(name="U", billing_email="b@example.org")
    session.add(uni)
    await session.flush()
    mine, theirs = Department(institution_id=uni.id, name="Nursing"), Department(institution_id=uni.id, name="Law")
    session.add_all([mine, theirs])
    await session.flush()
    for c, role, dep in ((student, "student", mine), (head, "admin", None), (dean, "department_admin", mine), (other, "department_admin", theirs)):
        session.add(Membership(institution_id=uni.id, user_id=c.user.id, email=c.user.email, role=role, status="active", department_id=dep and dep.id))
    await session.commit()
    path = f"{API}/institutions/{uni.id}/progress"
    assert (await head.get(path)).json()["total"] == 0  # not shared yet
    assert (await student.get(path)).status_code == 404
    await student.patch(f"{API}/projects/{pid}", json={"share_progress": True})
    row = (await dean.get(path)).json()["items"][0]
    assert row["researcher"] == student.user.name and row["department"] == "Nursing" and row["progress"]["chapters_total"] == 8
    assert "abstract" not in row
    assert (await head.get(path)).json()["total"] == 1
    assert (await other.get(path)).json()["total"] == 0
    # Oversight opens nothing else.
    for c in (head, dean):
        assert (await c.get(f"{API}/projects/{pid}")).status_code == 404
        assert (await c.get(url)).status_code == 404
    assert (await dean.get(f"{API}/institutions/{uni.id}/members")).status_code == 404
    seen = (await student.get(f"{API}/projects/{pid}/activity", params={"kind": "viewed"})).json()
    assert {v["actor_name"] for v in seen["items"]} == {head.user.name, dean.user.name}


async def test_only_the_student_shares_progress(thesis, make_client):
    student, pid, _, _ = thesis
    mate = await make_client()
    await join(student, pid, mate)
    assert (await mate.patch(f"{API}/projects/{pid}", json={"share_progress": True})).status_code == 404
