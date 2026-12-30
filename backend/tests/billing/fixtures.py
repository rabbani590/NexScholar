import httpx
import pytest
import pytest_asyncio

from app.modules.billing.config import billing_settings
from app.modules.billing.providers import PROVIDERS
from tests.billing.fakes import RZP_HOOK, RZP_SECRET, STRIPE_HOOK, FakeProviders


@pytest.fixture
def fake(monkeypatch):
    for key, value in {
        "razorpay_key_id": "rzp_test",
        "razorpay_key_secret": RZP_SECRET,
        "razorpay_webhook_secret": RZP_HOOK,
        "stripe_secret_key": "sk_test",
        "stripe_webhook_secret": STRIPE_HOOK,
    }.items():
        monkeypatch.setattr(billing_settings, key, value)
    providers = FakeProviders()
    for provider in PROVIDERS.values():
        monkeypatch.setattr(provider, "transport", httpx.MockTransport(providers), raising=False)
    return providers


@pytest_asyncio.fixture
async def admin(make_client):
    return await make_client(role="admin")


@pytest_asyncio.fixture
async def published(admin, fake):
    """The Premium plan, published to both providers through the admin API."""
    plan = next(
        p
        for p in (await admin.get("/api/v1/admin/plans")).json()["items"]
        if p["code"] == "premium_researcher"
    )
    for provider in ("razorpay", "stripe"):
        r = await admin.post(f"/api/v1/admin/plans/{plan['id']}/publish", json={"provider": provider})
        assert r.status_code == 200, r.text
    return r.json()
