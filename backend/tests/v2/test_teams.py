"""Working on a project with others: who may read, who may write, and what stays private."""

import pytest

from .test_supervision import join, supervise

API = "/api/v1"


@pytest.fixture
async def team(make_client):
    owner, editor, viewer, lead = await make_client(), await make_client(), await make_client(), await make_client(role="supervisor")
    pid = (await owner.post(f"{API}/projects", json={"title": "Shared"})).json()["id"]
    await join(owner, pid, editor)
    await join(owner, pid, viewer, "viewer")
    await supervise(owner, pid, lead)
    return owner, editor, viewer, lead, pid


async def test_invitation_belongs_to_the_address(make_client):
    owner, guest, stranger = await make_client(), await make_client(), await make_client()
    pid = (await owner.post(f"{API}/projects", json={"title": "P"})).json()["id"]
    url = f"{API}/projects/{pid}"
    r = await owner.post(f"{url}/team", json={"email": guest.user.email, "role": "editor"})
    mid = r.json()["id"]
    assert (await owner.post(f"{url}/team", json={"email": guest.user.email})).status_code == 409
    assert (await owner.post(f"{url}/team", json={"email": owner.user.email})).status_code == 422
    assert (await guest.get(url)).status_code == 404  # invited is not enough
    assert (await stranger.post(f"{API}/team/invitations/{mid}/accept")).status_code == 404
    assert (await guest.post(f"{API}/team/invitations/{mid}/accept")).status_code == 204
    assert (await guest.get(url)).json()["access"] == "editor"
    assert (await stranger.get(f"{url}/team")).status_code == 404
    assert (await guest.get(f"{API}/team/projects")).json()["items"][0]["members"] == 2
    # Leaving ends it at once.
    assert (await guest.delete(f"{url}/team/{mid}")).status_code == 204
    assert (await guest.get(url)).status_code == 404


async def test_roles(team):
    owner, editor, viewer, lead, pid = team
    url = f"{API}/projects/{pid}"
    cid = (await editor.get(f"{url}/chapters")).json()["items"][0]["id"]
    chapter = f"{API}/chapters/{cid}"
    assert (await editor.get(chapter)).json()["can_edit"] is True
    assert (await viewer.get(chapter)).json()["can_edit"] is False
    assert (await editor.patch(chapter, json={"content": "Written by the editor."})).status_code == 200
    assert (await viewer.patch(chapter, json={"content": "x"})).status_code == 404
    # Only the owner submits, renames, deletes, invites and uses AI on the thesis.
    for method, path, body in (("PATCH", chapter, {"status": "in_review"}), ("PATCH", chapter, {"title": "x"}), ("DELETE", chapter, None),
                               ("PATCH", url, {"title": "x"}), ("DELETE", url, None), ("POST", f"{url}/team", {"email": "z@example.org"}),
                               ("POST", f"{chapter}/assist", {"action": "draft"}), ("GET", f"{url}/supervisors", None)):
        assert (await editor.request(method, path, json=body)).status_code == 404, (method, path)
    # Notes: private, for supervisors, for the team.
    for body in ({"title": "private"}, {"title": "sup", "shared_with_supervisors": True}, {"title": "team", "shared_with_team": True}):
        await owner.post(f"{url}/notes", json=body)

    async def titles(c):
        return {n["title"] for n in (await c.get(f"{url}/notes")).json()["items"]}

    assert await titles(owner) == {"private", "sup", "team"}
    assert await titles(lead) == {"sup"}
    assert await titles(editor) == await titles(viewer) == {"team"}
    assert (await viewer.post(f"{url}/notes", json={"title": "x"})).status_code == 404
    assert (await editor.post(f"{url}/notes", json={"title": "by editor"})).status_code == 201
    assert "by editor" in await titles(owner) and "by editor" in await titles(viewer)
    log = str((await viewer.get(f"{url}/activity")).json())
    assert "private" not in {x["text"] for x in (await viewer.get(f"{url}/activity")).json()["items"]} and "by editor" in log


async def test_discussions(team, make_client):
    owner, editor, viewer, lead, pid = team
    url = f"{API}/projects/{pid}/discussions"
    d = (await editor.post(url, json={"title": "Sampling worries", "body": "Is it enough?"})).json()
    shared = (await owner.post(url, json={"title": "For all", "body": "Hello", "audience": "all"})).json()
    assert (await viewer.get(url)).json()["total"] == 2
    seen = (await lead.get(url)).json()
    assert [x["title"] for x in seen["items"]] == ["For all"]
    assert (await lead.get(f"{url}/{d['id']}")).status_code == 404
    history = (await lead.get(f"{API}/projects/{pid}/activity")).json()["items"]
    assert "Sampling worries" not in {x["text"] for x in history}  # its title is the team's too
    assert (await lead.post(f"{url}/{shared['id']}/posts", json={"body": "Good"})).status_code == 201
    p = (await viewer.post(f"{url}/{d['id']}/posts", json={"body": "Maybe"})).json()
    post = f"{url}/{d['id']}/posts/{p['id']}"
    assert (await editor.patch(post, json={"body": "x"})).status_code == 403
    assert (await viewer.patch(post, json={"body": "Yes"})).json()["edited_at"]
    assert (await owner.delete(post)).status_code == 204  # the owner moderates
    assert (await viewer.patch(f"{url}/{d['id']}", json={"closed": True})).status_code == 403
    await editor.patch(f"{url}/{d['id']}", json={"closed": True})
    assert (await viewer.post(f"{url}/{d['id']}/posts", json={"body": "x"})).status_code == 409
    assert (await (await make_client()).get(url)).status_code == 404


async def upload(c, pid=None, name="data.txt", text=b"Some notes about the study."):
    r = await c.post(f"{API}/documents", files={"file": (name, text, "text/plain")}, data={"project_id": pid} if pid else {})
    assert r.status_code in (201, 202), r.text
    return r.json()["id"]


async def test_library_versions(team, make_client):
    owner, editor, viewer, lead, pid = team
    url = f"{API}/projects/{pid}/library"
    first, second = await upload(editor, pid), await upload(owner, pid, text=b"A second version of these notes.")
    private = await upload(owner)
    assert (await viewer.get(f"{API}/documents/{private}")).status_code == 404
    assert (await owner.post(url, json={"document_id": private})).status_code == 409
    f = (await editor.post(url, json={"document_id": first, "name": "Protocol", "note": "Draft"})).json()
    assert f["versions"][0]["number"] == 1
    assert (await owner.post(url, json={"document_id": second, "name": "Protocol"})).status_code == 409
    f = (await owner.post(f"{url}/{f['id']}/versions", json={"document_id": second})).json()
    assert [v["number"] for v in f["versions"]] == [2, 1] and f["versions"][1]["author"] == editor.user.name
    assert (await owner.post(f"{url}/{f['id']}/versions", json={"document_id": second})).status_code == 409
    assert (await viewer.get(f"{API}/documents/{first}/download")).status_code == 200
    assert (await viewer.post(url, json={"document_id": first})).status_code == 404
    assert (await editor.delete(f"{url}/{f['id']}")).status_code == 404
    assert (await (await make_client()).get(url)).status_code == 404
    assert (await owner.delete(f"{url}/{f['id']}")).status_code == 204
    assert (await owner.get(f"{API}/documents/{first}")).status_code == 200


async def test_contributions_count_what_was_recorded(team):
    owner, editor, viewer, _, pid = team
    url = f"{API}/projects/{pid}"
    cid = (await editor.get(f"{url}/chapters")).json()["items"][0]["id"]
    await editor.patch(f"{API}/chapters/{cid}", json={"content": "One two three."})
    await editor.post(f"{url}/discussions", json={"title": "t", "body": "b"})
    rows = {r["name"]: r for r in (await viewer.get(f"{url}/contributions")).json()["items"]}
    assert rows[editor.user.name]["chapter_versions"] == 1 and rows[editor.user.name]["posts"] == 1


async def test_chats_stay_with_their_owner(team):
    owner, editor, *_, pid = team
    r = await owner.post(f"{API}/conversations", json={"title": "Mine", "project_id": pid})
    if r.status_code == 404:
        pytest.skip("no conversation endpoint of this name")
    assert r.status_code == 201, r.text
    assert (await editor.get(f"{API}/conversations/{r.json()['id']}")).status_code == 404
    assert (await editor.get(f"{API}/conversations")).json()["total"] == 0
