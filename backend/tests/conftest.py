"""Shared fixtures. Needs PostgreSQL; the database named below must exist and is wiped.

make_client(role=..., premium=..., mfa=...) -> a signed-in httpx client with ``client.user``.
Two calls give two separate tenants.
"""

import os

TEST_DB = os.environ.get("TEST_DATABASE_URL",
                         "postgresql+asyncpg://nexscholar:nexscholar@localhost:5432/nexscholar_test")
os.environ.update(DATABASE_URL=TEST_DB, ENVIRONMENT="test", RATE_LIMIT_ENABLED="false",
                  FRONTEND_URL="http://localhost:3000", SMTP_HOST="", GOOGLE_CLIENT_ID="",
                  ANTHROPIC_API_KEY="", CASHFREE_APP_ID="", RAZORPAY_KEY_ID="",
                  STRIPE_SECRET_KEY="", S3_BUCKET="", SENTRY_DSN="")

import uuid  # noqa: E402
from datetime import UTC, datetime, timedelta  # noqa: E402

import httpx  # noqa: E402
import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from shapes import Checked  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import db  # noqa: E402
from app.deps import CurrentUser, require_premium  # noqa: E402
from app.errors import AppError  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base, User, UserSession  # noqa: E402
from app.security import CSRF_HEADER, SESSION_COOKIE, csrf_for, hash_token, new_token  # noqa: E402

assert "test" in TEST_DB.rsplit("/", 1)[1], "refusing to wipe a database whose name lacks 'test'"


@pytest_asyncio.fixture(scope="session", autouse=True)
async def _schema():
    async with db.engine.begin() as conn:
        await conn.execute(text("drop schema public cascade"))
        await conn.execute(text("create schema public"))
        await conn.run_sync(Base.metadata.create_all)
    yield
    await db.engine.dispose()


@pytest_asyncio.fixture(autouse=True)
async def _clean(_schema):
    yield
    app.dependency_overrides.clear()
    tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    async with db.engine.begin() as conn:
        await conn.execute(text(f"truncate {tables} restart identity cascade"))


@pytest_asyncio.fixture
async def session():
    async with db.SessionLocal() as s:
        yield s


def _new_client(**kw) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=Checked(app)), base_url="https://testserver", **kw)


@pytest_asyncio.fixture
async def client():
    async with _new_client() as c:
        yield c


@pytest.fixture
def premium_ids():
    """User ids treated as subscribed. Billing's own tests use the real check instead."""
    ids: set[uuid.UUID] = set()

    async def fake(user: CurrentUser) -> User:
        if user.id not in ids:
            raise AppError(402, "subscription_required", "This needs an active Premium subscription.")
        return user

    app.dependency_overrides[require_premium] = fake
    return ids


@pytest_asyncio.fixture
async def make_client(session, premium_ids):
    clients = []

    async def make(role: str = "researcher", premium: bool = True, mfa: bool | None = None, **fields):
        mfa = role == "admin" if mfa is None else mfa
        n = uuid.uuid4().hex[:8]
        user = User(**{"email": f"u{n}@example.org", "name": f"User {n}", "role": role,
                       "email_verified": True, "mfa_enabled": mfa, **fields})
        session.add(user)
        await session.flush()
        token, now = new_token(), datetime.now(UTC)
        session.add(UserSession(user_id=user.id, token_hash=hash_token(token), mfa_passed=mfa,
                                expires_at=now + timedelta(days=1), last_seen_at=now))
        await session.commit()
        if premium:
            premium_ids.add(user.id)
        c = _new_client(cookies={SESSION_COOKIE: token}, headers={CSRF_HEADER: csrf_for(token)})
        c.user = user
        clients.append(c)
        return c

    yield make
    for c in clients:
        await c.aclose()
