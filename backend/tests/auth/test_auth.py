import re
import time
from datetime import UTC, datetime

import jwt
import pyotp
import pytest
from cryptography.fernet import InvalidToken
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import func, select

from app import cli, email, ratelimit, security
from app.config import Settings, settings
from app.deps import require_admin, require_super_admin
from app.errors import AppError
from app.models import AuditLog, Project, User, UserSession
from app.modules.auth import oidc

API = "/api/v1"
PW = "a long enough password"


@pytest.fixture
def outbox(monkeypatch):
    sent = []

    async def fake(to, subject, body):
        sent.append((to, subject, body))
        return "sent"

    monkeypatch.setattr(email, "send", fake)
    return sent


def token_in(message) -> str:
    return re.search(r"token=(\S+)", message[2])[1]


async def sign_up(client, outbox, address="ada@example.org"):
    r = await client.post(f"{API}/auth/register", json={"email": address, "password": PW, "name": "Ada"})
    assert r.status_code == 201, r.text
    r = await client.post(f"{API}/auth/verify-email", json={"token": token_in(outbox[-1])})
    assert r.status_code == 200
    return await client.post(f"{API}/auth/login", json={"email": address, "password": PW})


async def test_register_verify_login_logout(client, outbox):
    r = await client.post(f"{API}/auth/register", json={"email": "Ada@Example.org", "password": PW, "name": "Ada"})
    assert r.status_code == 201 and r.json()["email_delivery"] == "not_configured"
    login = {"email": "ada@example.org", "password": PW}
    r = await client.post(f"{API}/auth/login", json=login)
    assert r.status_code == 403 and r.json()["error"]["code"] == "email_not_verified"
    token = token_in(outbox[0])
    assert (await client.post(f"{API}/auth/verify-email", json={"token": token})).status_code == 200
    assert (await client.post(f"{API}/auth/verify-email", json={"token": token})).status_code == 400  # once only
    r = await client.post(f"{API}/auth/login", json=login)
    assert r.json()["status"] == "ok"
    cookie = next(c for c in r.headers.get_list("set-cookie") if c.startswith("nx_session"))
    assert "HttpOnly" in cookie and "Secure" in cookie and "SameSite=lax" in cookie
    me = (await client.get(f"{API}/me")).json()
    assert me["email"] == "ada@example.org" and me["premium"] is False and "password_hash" not in me
    r = await client.post(f"{API}/auth/logout", headers={"X-CSRF-Token": client.cookies["nx_csrf"]})
    assert r.status_code == 200
    assert (await client.get(f"{API}/me")).status_code == 401


async def test_register_hides_existing_accounts(client, outbox, session):
    await sign_up(client, outbox)
    client.cookies.clear()
    r = await client.post(f"{API}/auth/register",
                          json={"email": "ada@example.org", "password": "another password 1", "name": "Eve"})
    assert r.status_code == 201
    assert "already have" in outbox[-1][1]
    r = await client.post(f"{API}/auth/login", json={"email": "ada@example.org", "password": "another password 1"})
    assert r.status_code == 401
    assert await session.scalar(select(func.count()).select_from(User)) == 1


async def test_register_input_rules(client):
    r = await client.post(f"{API}/auth/register", json={"email": "x@example.org", "password": "short", "name": "X"})
    assert r.status_code == 422 and "short" not in r.text
    r = await client.post(f"{API}/auth/register",
                          json={"email": "x@example.org", "password": PW, "name": "X", "role": "admin"})
    assert r.status_code == 422


async def test_password_reset_ends_sessions(client, outbox):
    await sign_up(client, outbox)
    await client.post(f"{API}/auth/forgot-password", json={"email": "ada@example.org"})
    token = token_in(outbox[-1])
    r = await client.post(f"{API}/auth/reset-password", json={"token": token, "password": "brand new password"})
    assert r.status_code == 200
    assert (await client.get(f"{API}/me")).status_code == 401
    r = await client.post(f"{API}/auth/login", json={"email": "ada@example.org", "password": PW})
    assert r.status_code == 401
    r = await client.post(f"{API}/auth/login", json={"email": "ada@example.org", "password": "brand new password"})
    assert r.status_code == 200
    before = len(outbox)
    r = await client.post(f"{API}/auth/forgot-password", json={"email": "nobody@example.org"})
    assert r.status_code == 200 and len(outbox) == before


async def test_csrf_and_origin(make_client):
    a, b = await make_client(), await make_client()
    good = a.headers["x-csrf-token"]
    a.headers["x-csrf-token"] = b.headers["x-csrf-token"]
    r = await a.patch(f"{API}/me", json={"name": "New"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "csrf_failed"
    a.headers["x-csrf-token"] = good
    assert (await a.patch(f"{API}/me", json={"name": "New"})).json()["name"] == "New"
    r = await a.patch(f"{API}/me", json={"name": "X"}, headers={"Origin": "https://evil.example"})
    assert r.json()["error"]["code"] == "bad_origin"


async def test_mfa_setup_login_replay_and_recovery(client, outbox):
    await sign_up(client, outbox)
    csrf = lambda: {"X-CSRF-Token": client.cookies["nx_csrf"]}  # noqa: E731
    setup = (await client.post(f"{API}/auth/mfa/setup", headers=csrf())).json()
    totp, now = pyotp.TOTP(setup["secret"]), int(time.time())
    code = totp.at(now)
    r = await client.post(f"{API}/auth/mfa/verify", json={"code": code}, headers=csrf())
    assert r.status_code == 200 and len(r.json()["recovery_codes"]) == 10
    recovery = r.json()["recovery_codes"][0]

    login = {"email": "ada@example.org", "password": PW}
    r = await client.post(f"{API}/auth/login", json=login)
    assert r.json()["status"] == "mfa_required" and r.json()["user"] is None
    r = await client.get(f"{API}/me")
    assert r.status_code == 401 and r.json()["error"]["code"] == "mfa_required"
    # turning it off or setting it up again is not a way round
    assert (await client.post(f"{API}/auth/mfa/setup", headers=csrf())).status_code == 401
    r = await client.post(f"{API}/auth/mfa/verify", json={"code": code}, headers=csrf())
    assert r.status_code == 400  # a code works once
    r = await client.post(f"{API}/auth/mfa/verify", json={"code": totp.at(now + 30)}, headers=csrf())
    assert r.status_code == 200 and "recovery_codes" not in r.json()
    assert (await client.get(f"{API}/me")).status_code == 200

    for expected in (200, 400):
        await client.post(f"{API}/auth/login", json=login)
        r = await client.post(f"{API}/auth/mfa/verify", json={"code": recovery}, headers=csrf())
        assert r.status_code == expected


async def test_suspended_account_is_locked_out(make_client, session):
    c = await make_client()
    user = await session.get(User, c.user.id)
    user.is_active = False
    await session.commit()
    assert (await c.get(f"{API}/me")).status_code == 401


async def test_admin_guard(make_client):
    S = UserSession
    now = datetime.now(UTC)
    ok = S(mfa_passed=True, created_at=now)
    assert await require_admin(User(role="admin", mfa_enabled=True), ok)
    for user, record in ((User(role="researcher", mfa_enabled=True), ok), (User(role="admin", mfa_enabled=False), ok),
                         (User(role="admin", mfa_enabled=True), S(mfa_passed=False, created_at=now))):
        with pytest.raises(AppError):
            await require_admin(user, record)


async def test_sessions_are_private(make_client, session):
    a, b = await make_client(), await make_client()
    other = await session.scalar(select(UserSession.id).where(UserSession.user_id == b.user.id))
    assert (await a.delete(f"{API}/auth/sessions/{other}")).status_code == 404
    assert len((await a.get(f"{API}/auth/sessions")).json()) == 1


async def test_delete_account(client, outbox, session, make_client):
    other = await make_client()
    await other.post(f"{API}/projects", json={"title": "Stays"})
    await sign_up(client, outbox)
    user_id = await session.scalar(select(User.id).where(User.email == "ada@example.org"))
    session.add(Project(owner_id=user_id, title="Goes"))
    await session.commit()
    h = {"X-CSRF-Token": client.cookies["nx_csrf"]}
    r = await client.request("DELETE", f"{API}/me", json={"password": "wrong", "confirm": "DELETE"}, headers=h)
    assert r.status_code == 403
    r = await client.request("DELETE", f"{API}/me", json={"password": PW, "confirm": "DELETE"}, headers=h)
    assert r.status_code == 200
    assert list(await session.scalars(select(Project.title))) == ["Stays"]
    assert await session.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "account.deleted"))


async def test_email_change(client, outbox, make_client):
    taken = (await make_client()).user.email
    await sign_up(client, outbox)
    h = {"X-CSRF-Token": client.cookies["nx_csrf"]}
    url = f"{API}/auth/change-email"
    r = await client.post(url, json={"new_email": "new@example.org", "password": "wrong"}, headers=h)
    assert r.status_code == 403
    same = await client.post(url, json={"new_email": taken, "password": PW}, headers=h)
    assert not any("token=" in m[2] for m in outbox if m[0] == taken)
    r = await client.post(url, json={"new_email": "New@example.org", "password": PW}, headers=h)
    assert r.json() == same.json()  # does not reveal that an address is taken
    assert (await client.get(f"{API}/me")).json()["email"] == "ada@example.org"
    assert {m[0] for m in outbox[-2:]} == {"new@example.org", "ada@example.org"}  # the old address is warned
    link = token_in(next(m for m in outbox if m[0] == "new@example.org"))
    assert (await client.post(f"{API}/auth/verify-email", json={"token": link})).status_code == 400  # other purpose
    assert (await client.post(f"{API}/auth/confirm-email-change", json={"token": link})).status_code == 200
    assert (await client.get(f"{API}/me")).status_code == 401
    r = await client.post(f"{API}/auth/login", json={"email": "ada@example.org", "password": PW})
    assert r.status_code == 401
    r = await client.post(f"{API}/auth/login", json={"email": "new@example.org", "password": PW})
    assert r.status_code == 200


async def test_admin_resets_lost_mfa(make_client, session, outbox):
    admin, person, other = await make_client(role="admin"), await make_client(mfa=True), await make_client()
    url = f"{API}/admin/users/{person.user.id}/reset-mfa"
    body = {"reason": "Lost phone, identity checked by video call"}
    assert (await other.post(url, json=body)).status_code == 403
    no_mfa = await make_client(role="admin", mfa=False)
    assert (await no_mfa.post(url, json=body)).json()["error"]["code"] == "mfa_setup_required"
    assert (await admin.post(url, json={"reason": ""})).status_code == 422
    assert (await admin.post(url.replace(str(person.user.id), str(admin.user.id)), json=body)).status_code == 422
    assert (await admin.post(url, json=body)).status_code == 200
    assert (await person.get(f"{API}/me")).status_code == 401 and outbox[-1][0] == person.user.email
    entry = await session.scalar(select(AuditLog).where(AuditLog.action == "mfa.reset_by_admin"))
    assert entry.actor_id == admin.user.id and entry.meta == body and entry.target == str(person.user.id)
    assert (await admin.post(url, json=body)).status_code == 409


async def test_rate_limit(client, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "redis_url", "redis://localhost:1/0")  # Redis down: still limited
    monkeypatch.setattr(ratelimit, "_redis", None)
    monkeypatch.setattr(ratelimit, "_local", {})
    codes = [(await client.post(f"{API}/auth/login", json={"email": "a@example.org", "password": "x"})).status_code
             for _ in range(12)]
    ratelimit._redis = None
    assert codes[0] == 401 and codes[-1] == 429


def test_production_needs_its_secrets():
    a, b = "a" * 40, "b" * 40
    for bad in ({}, {"secret_key": a}, {"secret_key": a, "master_key": a}, {"master_key": b}):
        with pytest.raises(ValueError):
            Settings(environment="production", _env_file=None, **bad)
    assert Settings(environment="production", _env_file=None, secret_key=a, master_key=b)


def test_master_key_can_be_added_and_replaced(monkeypatch):
    old = security.encrypt("value")
    monkeypatch.setattr(settings, "master_key", "first" * 8)
    assert security.decrypt(old) == "value"
    first = security.encrypt("value")
    monkeypatch.setattr(settings, "master_key", "second" * 8)
    with pytest.raises(InvalidToken):
        security.decrypt(first)
    monkeypatch.setattr(settings, "master_key_previous", "first" * 8)
    assert security.decrypt(first) == "value"


async def test_super_admin_level(make_client, session):
    ordinary = await make_client(role="admin")
    chief = await make_client(role="admin", is_super_admin=True)
    record = UserSession(mfa_passed=True, created_at=datetime.now(UTC))
    assert await require_super_admin(await require_admin(chief.user, record))
    with pytest.raises(AppError) as refused:
        await require_super_admin(ordinary.user)
    assert refused.value.code == "super_admin_required"
    assert (await chief.get(f"{API}/me")).json()["is_super_admin"] is True
    # nobody can give it to themselves
    r = await ordinary.patch(f"{API}/me", json={"is_super_admin": True, "role": "admin", "name": "X"})
    assert r.json()["is_super_admin"] is False
    # an ordinary administrator cannot weaken another administrator
    body = {"reason": "Lost phone, checked by video call"}
    url = f"{API}/admin/users/{chief.user.id}/reset-mfa"
    assert (await ordinary.post(url, json=body)).json()["error"]["code"] == "super_admin_required"
    assert (await chief.post(url.replace(str(chief.user.id), str(ordinary.user.id)), json=body)).status_code == 200
    r = await chief.request("DELETE", f"{API}/me", json={"confirm": "DELETE"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "last_super_admin"


async def test_create_admin_command(session, monkeypatch):
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    monkeypatch.setattr(cli.getpass, "getpass", lambda _: "")
    with pytest.raises(SystemExit):  # no default password
        await cli.create_admin("root@example.org", "Root", super_admin=True)
    monkeypatch.setenv("ADMIN_PASSWORD", PW)
    with pytest.raises(SystemExit):  # the first one must be a super administrator
        await cli.create_admin("root@example.org", "Root")
    assert "super" in await cli.create_admin("root@example.org", "Root", super_admin=True)
    await cli.create_admin("two@example.org", "Two")
    monkeypatch.setenv("ADMIN_PASSWORD", "another password")
    await cli.create_admin("two@example.org", "Two", super_admin=True)  # promotion keeps the password
    user = await session.scalar(select(User).where(User.email == "two@example.org"))
    assert user.is_super_admin and await security.verify_password(PW, user.password_hash)


# --- Google ---

async def test_google_not_configured(client):
    r = await client.get(f"{API}/auth/google/start")
    assert r.status_code == 503 and r.json()["error"]["code"] == "not_configured"
    assert (await client.get(f"{API}/auth/providers")).json()["google"] is False


@pytest.fixture
def google(monkeypatch):
    """A stand-in for Google's token and key endpoints that signs real ID tokens."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(settings, "google_client_id", "client-id")
    monkeypatch.setattr(settings, "google_client_secret", "client-secret")
    state = {"claims": {}}

    async def signing_key(http, p, kid):
        return type("K", (), {"key": key.public_key()})

    class FakeHttp:
        def __init__(self, **_): ...
        async def __aenter__(self): return self
        async def __aexit__(self, *_): ...

        async def post(self, url, data):
            state["posted"] = data
            now = int(time.time())
            token = jwt.encode({"iss": "https://accounts.google.com", "aud": "client-id", "iat": now,
                                "exp": now + 60, "sub": "g-1", **state["claims"]}, key, "RS256")
            return type("R", (), {"raise_for_status": lambda s: None, "json": lambda s: {"id_token": token}})()

    monkeypatch.setattr(oidc, "_signing_key", signing_key)
    monkeypatch.setattr(oidc.httpx, "AsyncClient", FakeHttp)
    return state


async def google_round(client, google, **claims):
    r = await client.get(f"{API}/auth/google/start")
    query = dict(p.split("=") for p in r.headers["location"].split("?")[1].split("&"))
    google["claims"] = {"nonce": query["nonce"], "email": "ada@example.org", "email_verified": True, **claims}
    return await client.get(f"{API}/auth/google/callback", params={"code": "c", "state": query["state"]})


async def test_google_sign_in(client, google):
    r = await google_round(client, google)
    assert r.headers["location"].endswith("/dashboard"), r.headers
    assert (await client.get(f"{API}/me")).json()["email_verified"] is True


@pytest.mark.parametrize("claims", [{"nonce": "x"}, {"aud": "other"}, {"iss": "https://evil.example"},
                                    {"email_verified": False}, {"exp": 1}])
async def test_google_rejects_bad_tokens(client, google, claims):
    r = await google_round(client, google, **claims)
    assert "/login?error=" in r.headers["location"]
    assert (await client.get(f"{API}/me")).status_code == 401


async def test_google_needs_matching_state(client, google):
    await client.get(f"{API}/auth/google/start")
    r = await client.get(f"{API}/auth/google/callback", params={"code": "c", "state": "forged"})
    assert "/login?error=" in r.headers["location"]


async def test_google_drops_password_set_by_a_stranger(client, google, outbox):
    """Someone registers a victim's address first; the victim then arrives through Google."""
    await client.post(f"{API}/auth/register", json={"email": "ada@example.org", "password": PW, "name": "Eve"})
    await google_round(client, google)
    assert (await client.get(f"{API}/me")).json()["has_password"] is False
    client.cookies.clear()
    r = await client.post(f"{API}/auth/login", json={"email": "ada@example.org", "password": PW})
    assert r.status_code == 401
