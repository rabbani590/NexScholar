"""The limit for the whole API counts each session on its own, so one busy person does not lock out a campus."""

import uuid

import pytest

from app import ratelimit
from app.config import settings
from app.errors import AppError
from app.security import SESSION_COOKIE


class Req:
    def __init__(self, ip, token=None):
        self.client = type("C", (), {"host": ip})()
        self.cookies = {SESSION_COOKIE: token} if token else {}


async def test_sessions_behind_one_address_are_counted_apart(monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    check = ratelimit.shared_limit(f"t{uuid.uuid4().hex}", 2, 5)
    ip = uuid.uuid4().hex
    for _ in range(2):
        await check(Req(ip, "a"))
    with pytest.raises(AppError):
        await check(Req(ip, "a"))
    await check(Req(ip, "b"))  # a colleague on the same network
    await check(Req(ip, "c"))
    with pytest.raises(AppError):  # invented cookies do not lift the ceiling of the address
        await check(Req(ip, "d"))
