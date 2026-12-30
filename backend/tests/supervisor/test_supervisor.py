import pytest

API = "/api/v1"


@pytest.fixture
async def pair(make_client):
    student, supervisor = await make_client(), await make_client(role="supervisor", premium=False)
    pid = (await student.post(f"{API}/projects", json={"title": "T"})).json()["id"]
    r = await student.post(f"{API}/projects/{pid}/supervisors", json={"email": supervisor.user.email.upper()})
    assert r.status_code == 201 and r.json()["email_delivery"] == "not_configured", r.text
    return student, supervisor, pid, r.json()["id"]


async def accept(supervisor):
    invites = (await supervisor.get(f"{API}/supervisor/invitations")).json()["items"]
    r = await supervisor.post(f"{API}/supervisor/invitations/{invites[0]['id']}/accept")
    assert r.status_code == 204


async def test_access_starts_and_ends_with_the_student(pair, make_client):
    student, supervisor, pid, grant = pair
    url, stranger = f"{API}/projects/{pid}", await make_client(role="supervisor")
    assert (await supervisor.get(url)).status_code == 404  # invited is not enough
    assert (await stranger.post(f"{API}/supervisor/invitations/{grant}/accept")).status_code == 404
    assert (await student.post(f"{url}/supervisors", json={"email": supervisor.user.email})).status_code == 409
    await accept(supervisor)
    r = await supervisor.get(url)
    assert r.json()["access"] == "supervisor"
    me = (await supervisor.get(f"{API}/me")).json()
    assert me["supervised_projects"] == 1 and me["pending_supervisor_invitations"] == 0
    assert (await supervisor.get(f"{API}/supervisor/projects")).json()["items"][0]["student_name"] == student.user.name
    assert (await stranger.get(f"{API}/supervisor/projects")).json() == {"items": [], "total": 0}
    assert (await student.delete(f"{url}/supervisors/{grant}")).status_code == 204
    assert (await supervisor.get(url)).status_code == 404
    assert (await supervisor.get(f"{API}/supervisor/projects/{pid}")).status_code == 404


async def test_supervisor_reads_but_does_not_edit(pair, premium_ids):
    student, supervisor, pid, _ = pair
    await accept(supervisor)
    premium_ids.add(supervisor.user.id)
    url = f"{API}/projects/{pid}"
    await student.post(f"{url}/notes", json={"title": "private"})
    await student.post(f"{url}/notes", json={"title": "shared", "shared_with_supervisors": True})
    notes = (await supervisor.get(f"{url}/notes")).json()
    assert [n["title"] for n in notes["items"]] == ["shared"] and notes["total"] == 1
    chapter = (await supervisor.get(f"{url}/chapters")).json()["items"][0]["id"]
    for method, path, body in (("PATCH", url, {"title": "x"}), ("DELETE", url, None),
                               ("PATCH", f"{API}/chapters/{chapter}", {"content": "x"}),
                               ("DELETE", f"{API}/chapters/{chapter}", None),
                               ("POST", f"{API}/chapters/{chapter}/assist", {"action": "draft"}),
                               ("GET", f"{API}/chapters/{chapter}/suggestions", None),
                               ("POST", f"{url}/notes", {"title": "x"}), ("GET", f"{url}/supervisors", None),
                               ("POST", f"{url}/supervisors", {"email": "z@example.org"})):
        assert (await supervisor.request(method, path, json=body)).status_code == 404, (method, path)


async def test_review_cycle(pair):
    student, supervisor, pid, _ = pair
    await accept(supervisor)
    cid = (await student.get(f"{API}/projects/{pid}/chapters")).json()["items"][0]["id"]
    chapter, review = f"{API}/chapters/{cid}", f"{API}/supervisor/chapters/{cid}"
    await student.patch(chapter, json={"content": "v1", "status": "in_review"})
    assert (await student.post(f"{review}/approve", json={"revision": 2})).status_code == 403  # not one's own
    r = await supervisor.post(f"{review}/request-revision", json={"body": "Clarify the aim."})
    assert r.json()["chapter"]["status"] == "revision_requested"
    comments = (await student.get(f"{chapter}/comments")).json()["items"]
    assert comments[0]["kind"] == "revision_request"
    path = f"{chapter}/comments/{comments[0]['id']}"
    assert (await student.patch(path, json={"body": "edited"})).status_code == 403
    assert (await student.delete(path)).status_code == 403
    assert (await student.patch(path, json={"resolved": True})).json()["resolved"] is True
    await student.patch(chapter, json={"content": "v2"})
    assert (await supervisor.post(f"{review}/approve", json={"revision": 2})).status_code == 409  # text moved on
    assert (await supervisor.post(f"{review}/approve", json={"revision": 3})).json()["chapter"]["status"] == "approved"
    assert (await student.patch(chapter, json={"content": "v3"})).json()["status"] == "draft"


async def test_feedback_progress_and_leaving(pair):
    student, supervisor, pid, _ = pair
    await accept(supervisor)
    await student.post(f"{API}/projects/{pid}/milestones", json={"title": "Late", "due_date": "2020-01-01"})
    base = f"{API}/supervisor/projects/{pid}"
    r = await supervisor.post(f"{base}/feedback", json={"area": "methodology", "body": "Justify n."})
    assert r.status_code == 201
    detail = (await supervisor.get(base)).json()
    assert detail["progress"]["milestones_overdue"] == 1 and len(detail["chapters"]) == 8
    assert detail["feedback"][0]["body"] == "Justify n."
    fid = (await student.get(f"{API}/projects/{pid}/feedback")).json()["items"][0]["id"]
    r = await student.patch(f"{API}/projects/{pid}/feedback/{fid}", json={"resolved": True})
    assert r.json()["resolved"] is True
    assert (await supervisor.delete(base)).status_code == 204
    assert (await supervisor.get(base)).status_code == 404
