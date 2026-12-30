import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from app.models import User
from app.modules.billing import service as billing

I = "/api/v1/institutions"  # noqa: E741
A = "/api/v1/admin"


async def make_university(admin, make_client, name="Test University", seats=2):
    head = await make_client()
    r = await admin.post(
        f"{A}/institutions",
        json={"name": name, "billing_email": "pay@example.org", "admin_email": head.user.email.upper()},
    )
    assert r.status_code == 201, r.text
    uid = r.json()["id"]
    await accept(head)
    now = datetime.now(UTC)
    contract = None
    if seats:
        r = await admin.post(
            f"{A}/institutions/{uid}/contracts",
            json={
                "seats": seats,
                "amount_minor": 1200000,
                "starts_at": (now - timedelta(days=1)).isoformat(),
                "ends_at": (now + timedelta(days=364)).isoformat(),
                "reference": f"C-{name}",
            },
        )
        assert r.status_code == 201, r.text
        contract = r.json()["id"]
    return uid, head, contract


async def accept(client):
    invitation = (await client.get(f"{I}/invitations")).json()["items"][0]
    r = await client.post(f"{I}/invitations/{invitation['id']}/accept")
    assert r.status_code == 200, r.text
    return r.json()


async def invite(head, uid, person, **extra):
    return await head.post(f"{I}/{uid}/members", json={"email": person.user.email, **extra})


def code(response):
    return response.json()["error"]["code"]


async def test_seat_gives_premium_only_after_acceptance(admin, make_client, session):
    uid, head, _ = await make_university(admin, make_client)
    student = await make_client()
    member = (await invite(head, uid, student)).json()
    assert not await billing.has_premium(session, student.user.id)
    await accept(student)
    state = (await student.get("/api/v1/billing/subscription")).json()
    assert state["premium"] is True and state["source"] == "institution"
    assert not await billing.has_premium(session, head.user.id)  # the administrator holds no seat

    r = await head.patch(f"{I}/{uid}/members/{member['id']}", json={"has_seat": False})
    assert r.status_code == 200
    assert not await billing.has_premium(session, student.user.id)
    await head.patch(f"{I}/{uid}/members/{member['id']}", json={"has_seat": True})
    assert await billing.has_premium(session, student.user.id)
    assert (await head.delete(f"{I}/{uid}/members/{member['id']}")).status_code == 204
    assert not await billing.has_premium(session, student.user.id)


async def test_seats_cannot_be_oversold(admin, make_client):
    uid, head, contract = await make_university(admin, make_client, seats=2)
    people = [await make_client() for _ in range(4)]
    results = await asyncio.gather(*(invite(head, uid, p) for p in people))
    assert sorted(r.status_code for r in results) == [201, 201, 409, 409]
    assert (await head.get(f"{I}/{uid}/seats")).json()["free"] == 0
    r = await admin.patch(f"{A}/institutions/{uid}/contracts/{contract}", json={"seats": 1})
    assert code(r) == "seats_in_use"
    r = await admin.patch(f"{A}/institutions/{uid}/contracts/{contract}", json={"seats": 3})
    assert r.json()["seats"] == 3


async def test_institutions_are_isolated(admin, make_client):
    one, head1, _ = await make_university(admin, make_client, "One")
    two, head2, _ = await make_university(admin, make_client, "Two")
    student = await make_client()
    member = (await invite(head1, one, student)).json()["id"]
    department = (await head1.post(f"{I}/{one}/departments", json={"name": "Physics"})).json()["id"]
    outsider = await make_client()
    calls = [
        ("GET", "", None),
        ("PATCH", "", {"country": "x"}),
        ("GET", "/departments", None),
        ("POST", "/departments", {"name": "x"}),
        ("PATCH", f"/departments/{department}", {"name": "x"}),
        ("DELETE", f"/departments/{department}", None),
        ("GET", "/seats", None),
        ("GET", "/members", None),
        ("POST", "/members", {"email": "a@example.org"}),
        ("PATCH", f"/members/{member}", {"role": "admin"}),
        ("DELETE", f"/members/{member}", None),
        ("GET", "/report", None),
        ("POST", "/leave", None),
    ]
    for who in (head2, outsider):
        for method, path, body in calls:
            r = await who.request(method, f"{I}/{one}{path}", json=body)
            assert r.status_code == 404, (method, path, r.text)
    # A foreign member or department id inside one's own institution does not work either.
    assert (await head2.patch(f"{I}/{two}/members/{member}", json={"role": "admin"})).status_code == 404
    assert (await head2.delete(f"{I}/{two}/departments/{department}")).status_code == 404
    r = await head2.post(f"{I}/{two}/members", json={"email": "b@example.org", "department_id": department})
    assert r.status_code == 404
    r = await head2.post(
        "/api/v1/billing/checkout", json={"plan_code": "institutional", "institution_id": one}
    )
    assert r.status_code in (404, 503)


async def test_ordinary_members_cannot_manage(admin, make_client):
    uid, head, _ = await make_university(admin, make_client)
    student = await make_client()
    await invite(head, uid, student)
    await accept(student)
    assert (await student.get(f"{I}/{uid}")).status_code == 200
    for path in ("members", "seats", "report"):
        assert (await student.get(f"{I}/{uid}/{path}")).status_code == 404
    assert (await student.post(f"{I}/{uid}/members", json={"email": "x@example.org"})).status_code == 404


async def test_invitation_belongs_to_the_verified_email(admin, make_client, session):
    uid, head, _ = await make_university(admin, make_client)
    invited, thief = await make_client(), await make_client()
    member = (await invite(head, uid, invited)).json()["id"]
    assert (await thief.post(f"{I}/invitations/{member}/accept")).status_code == 404
    unverified = await make_client(email_verified=False)
    await head.post(f"{I}/{uid}/members", json={"email": unverified.user.email})
    assert (await unverified.get(f"{I}/invitations")).json()["total"] == 0
    assert (await invited.post(f"{I}/invitations/{member}/decline")).json()["status"] == "declined"


async def test_roles_follow_membership(admin, make_client, session):
    uid, head, _ = await make_university(admin, make_client)

    async def role(client):
        user = await session.get(User, client.user.id, populate_existing=True)
        return user.role, str(user.institution_id) if user.institution_id else None

    assert await role(head) == ("institution_admin", uid)
    assert code(await head.post(f"{I}/{uid}/leave")) == "last_admin"
    second = await make_client()
    await invite(head, uid, second, role="admin", has_seat=False)
    await accept(second)
    assert (await head.post(f"{I}/{uid}/leave")).status_code == 204
    assert await role(head) == ("researcher", None)
    # A platform administrator never loses that role by joining a university.
    await second.post(f"{I}/{uid}/members", json={"email": admin.user.email, "has_seat": False})
    await accept(admin)
    assert (await role(admin))[0] == "admin"


async def test_one_institution_at_a_time(admin, make_client):
    one, head1, _ = await make_university(admin, make_client, "One")
    two, head2, _ = await make_university(admin, make_client, "Two")
    person = await make_client()
    await invite(head1, one, person)
    await accept(person)
    await invite(head2, two, person)
    waiting = (await person.get(f"{I}/invitations")).json()["items"][0]["id"]
    assert code(await person.post(f"{I}/invitations/{waiting}/accept")) == "already_in_institution"


async def test_expired_contract_or_deactivation_ends_access(admin, make_client, session):
    uid, head, contract = await make_university(admin, make_client)
    student = await make_client()
    await invite(head, uid, student)
    await accept(student)
    await admin.patch(f"{A}/institutions/{uid}", json={"active": False})
    assert not await billing.has_premium(session, student.user.id)
    await admin.patch(f"{A}/institutions/{uid}", json={"active": True})
    assert await billing.has_premium(session, student.user.id)
    await admin.post(f"{A}/subscriptions/{contract}/cancel", json={"at_period_end": False})
    assert not await billing.has_premium(session, student.user.id)


async def test_report_and_departments(admin, make_client):
    uid, head, _ = await make_university(admin, make_client)
    department = (await head.post(f"{I}/{uid}/departments", json={"name": "Physics"})).json()["id"]
    assert code(await head.post(f"{I}/{uid}/departments", json={"name": "Physics"})) == "department_exists"
    student = await make_client()
    await invite(head, uid, student, department_id=department)
    report = (await head.get(f"{I}/{uid}/report")).json()
    assert report["seats"] == {"total": 2, "used": 1}
    assert report["members"] == {"active": 1, "invited": 1, "by_role": {"admin": 1, "student": 1}}
    assert report["departments"][0]["members"] == 1
    found = (await head.get(f"{I}/{uid}/members", params={"department_id": department})).json()
    assert found["total"] == 1
    assert (await admin.get(f"{A}/institutions/{uid}/report")).json()["seats"]["used"] == 1


@pytest.mark.parametrize("overlap,status", [(10, 409), (400, 201)])
async def test_contract_periods_do_not_overlap(admin, make_client, overlap, status):
    uid, _, _ = await make_university(admin, make_client)
    now = datetime.now(UTC)
    r = await admin.post(
        f"{A}/institutions/{uid}/contracts",
        json={
            "seats": 5,
            "amount_minor": 100,
            "starts_at": (now + timedelta(days=overlap)).isoformat(),
            "ends_at": (now + timedelta(days=800)).isoformat(),
            "reference": "next year",
        },
    )
    assert r.status_code == status
    assert (await admin.get(f"{A}/institutions")).json()["items"][0][
        "seats"
    ] == 2  # a future term adds no seats yet


async def test_online_institution_checkout(admin, make_client, fake, session):
    uid, head, _ = await make_university(admin, make_client, seats=0)
    plan = (
        await admin.post(
            f"{A}/plans",
            json={
                "code": "department_online",
                "name": "Department",
                "kind": "institution",
                "amount_minor": 10000,
            },
        )
    ).json()
    await admin.post(f"{A}/plans/{plan['id']}/publish", json={"provider": "razorpay"})
    r = await head.post(
        "/api/v1/billing/checkout", json={"plan_code": "department_online", "institution_id": uid, "seats": 3}
    )
    assert r.status_code == 201, r.text
    proof = fake.pay_razorpay(r.json()["checkout"]["subscription_id"])
    await head.post("/api/v1/billing/verify", json={"subscription_id": r.json()["subscription_id"], **proof})
    assert await billing.seat_capacity(session, uid) == 3
    assert not await billing.has_premium(session, head.user.id)  # paying for seats is not holding one
    ours = r.json()["subscription_id"]
    stranger = await make_client()
    assert (await stranger.post("/api/v1/billing/cancel", json={"subscription_id": ours})).status_code == 404
    assert (await head.post("/api/v1/billing/cancel", json={"subscription_id": ours})).status_code == 200


async def test_staff_can_replace_a_lost_administrator(admin, make_client):
    uid, head, _ = await make_university(admin, make_client)
    r = await head.request("DELETE", "/api/v1/me", json={"confirm": "DELETE"})
    if r.status_code != 200:  # accounts module asks for a password or is absent
        await admin.patch(f"{A}/users/{head.user.id}", json={"is_active": False})
    successor = await make_client()
    r = await admin.post(f"{A}/institutions/{uid}/admins", json={"email": successor.user.email})
    assert r.status_code == 201, r.text
    await accept(successor)
    assert (await successor.get(f"{I}/{uid}/members")).status_code == 200
