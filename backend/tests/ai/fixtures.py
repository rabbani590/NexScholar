import pytest

from app.modules.ai import gateway

from .fake_claude import FakeClaude


@pytest.fixture
def claude(monkeypatch):
    fake = FakeClaude()
    monkeypatch.setattr(gateway, "get_client", _giving(fake))
    # Other modules may be present in the integrated build; these tests use this area's own defaults.
    monkeypatch.setattr(gateway, "_admin_models", _no_models)
    monkeypatch.setattr("app.modules.usage.service.budget_for", _default_budget)
    monkeypatch.setattr("app.modules.usage.alerts_mail.send_soon", lambda user_id: None)
    return fake


def _giving(fake):
    async def get_client(session=None):
        return fake.client

    return get_client


async def _no_models(session):
    return {}


async def _default_budget(session, user_id):
    from app.modules.ai.config import ai_settings

    return ai_settings().ai_monthly_budget_usd
