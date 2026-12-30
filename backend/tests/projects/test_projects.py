import re
import uuid

import pytest

API = "/api/v1"


async def new_project(c, **kw):
    r = await c.post(f"{API}/projects", json={"title": "Predictive maintenance", "domain": "Engineering", **kw})
    assert r.status_code == 201, r.text
    return r.json()


async def test_crud_search_archive(make_client):
    c = await make_client()
    p = await new_project(c, objectives=["O1"], questions=["Q1"], abstract="100% sensors")
    await new_project(c, title="Soil", domain="Agriculture")
    url = f"{API}/projects/{p['id']}"
    get = lambda **q: c.get(f"{API}/projects", params=q)  # noqa: E731
    assert (await get()).json()["total"] == 2
    assert (await get(q="predictive")).json()["total"] == 1
    assert (await get(q="100%")).json()["total"] == 1
    assert (await get(q="%")).json()["total"] == 1  # wildcards are plain text
    assert (await get(domain="agriculture")).json()["total"] == 1
    r = await c.patch(url, json={"status": "archived"})
    assert r.json()["status"] == "archived" and r.json()["objectives"] == ["O1"]
    assert (await get()).json()["total"] == 1
    assert (await get(status="archived")).json()["total"] == 1
    assert (await get(status="all", limit=1)).json()["total"] == 2
    assert (await c.patch(url, json={"title": None})).status_code == 422
    detail = (await c.get(url)).json()
    assert detail["access"] == "owner" and detail["counts"]["chapters"] == 8
    assert (await c.delete(url)).status_code == 204
    assert (await c.get(url)).status_code == 404


async def test_writes_need_premium_reads_do_not(make_client, premium_ids):
    c = await make_client()
    p = await new_project(c)
    premium_ids.clear()
    url = f"{API}/projects/{p['id']}"
    assert (await c.post(f"{API}/projects", json={"title": "x"})).status_code == 402
    assert (await c.patch(url, json={"title": "x"})).status_code == 402
    assert (await c.post(f"{url}/notes", json={"title": "x"})).status_code == 402
    assert (await c.get(url)).status_code == 200
    assert (await c.delete(url)).status_code == 204


ITEMS = [
    ("notes", {"title": "N", "content": "secret"}, {"content": "changed"}),
    ("milestones", {"title": "M", "due_date": "2027-01-31"}, {"status": "done"}),
    ("findings", {"title": "F", "evidence": ["Table 2"]}, {"content": "changed"}),
    ("references", {"title": "R", "authors": [{"family": "Lee"}], "doi": "10.1000/x"}, {"year": 2020}),
]


@pytest.mark.parametrize("path,create,change", ITEMS)
async def test_items(make_client, path, create, change):
    owner, stranger = await make_client(), await make_client()
    p = await new_project(owner)
    many = f"{API}/projects/{p['id']}/{path}"
    r = await owner.post(many, json=create)
    assert r.status_code == 201, r.text
    one = f"{many}/{r.json()['id']}"
    r = await owner.patch(one, json=change)
    assert r.status_code == 200 and change.items() <= r.json().items()
    assert (await owner.get(many, params={"q": create["title"]})).json()["total"] == 1
    for call in (stranger.get(many), stranger.post(many, json=create), stranger.get(one),
                 stranger.patch(one, json=change), stranger.delete(one)):
        assert (await call).status_code == 404
    # an id from one project cannot be reached through another
    q = await new_project(owner)
    assert (await owner.get(one.replace(p["id"], q["id"]))).status_code == 404
    assert (await owner.delete(one)).status_code == 204
    assert (await owner.get(one)).status_code == 404


async def test_milestone_completion_and_reference_verification(make_client, session):
    from app.modules.projects.models import Reference

    c = await make_client()
    base = f"{API}/projects/{(await new_project(c))['id']}"
    m = (await c.post(f"{base}/milestones", json={"title": "M", "status": "done"})).json()
    assert m["completed_at"]
    m = (await c.patch(f"{base}/milestones/{m['id']}", json={"status": "todo"})).json()
    assert m["completed_at"] is None
    r = (await c.post(f"{base}/references", json={"title": "R", "verification_status": "verified"})).json()
    assert r["verification_status"] == "unverified"  # the client cannot claim it
    row = await session.get(Reference, uuid.UUID(r["id"]))
    row.verification_status = "verified"
    await session.commit()
    url = f"{base}/references/{r['id']}"
    assert (await c.patch(url, json={"notes": "n"})).json()["verification_status"] == "verified"
    assert (await c.patch(url, json={"title": "Other"})).json()["verification_status"] == "unverified"
    assert (await c.patch(url, json={"url": "javascript:alert(1)"})).status_code == 422


async def test_nul_byte_is_refused(make_client):
    c = await make_client()
    r = await c.post(f"{API}/projects", json={"title": "a\x00b"})
    assert r.status_code == 422, r.text


async def test_save_result_is_owner_only(make_client, session):
    from app.errors import NotFound
    from app.modules.projects.service import save_result

    a, b = await make_client(), await make_client()
    pid = uuid.UUID((await new_project(a))["id"])
    row = await save_result(session, a.user, pid, "Report", "Body", {"type": "conversation", "id": uuid.uuid4()})
    await session.commit()
    assert row.origin == "ai"
    with pytest.raises(NotFound):
        await save_result(session, b.user, pid, "Report", "Body", "conversation")


async def test_every_route_needs_a_login(client):
    from app.main import app

    public = {"/healthz", "/readyz", f"{API}/health", f"{API}/thesis/chapter-kinds"}
    core = ("/projects", "/chapters", "/supervisor", "/me")
    checked = 0
    for path, methods in app.openapi()["paths"].items():
        if path in public or not path.removeprefix(API).startswith(core):
            continue
        for method in methods:
            url = re.sub(r"\{\w+_id\}", str(uuid.uuid4()), path).replace("{number}", "1")
            r = await client.request(method, url)
            assert r.status_code == 401, (method, path, r.status_code)
            checked += 1
    assert checked > 40
