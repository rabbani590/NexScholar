"""Fixed-window rate limits in Redis.

``Depends(rate_limit("login", 10, 60))`` limits by user when signed in on a guarded route, else by
IP address. ``shared_limit`` is for the whole API, where the user is not known yet: people behind one campus
address each get their own allowance, under a higher ceiling for the address.
When Redis is down, each process counts on its own, so limits stay on.
"""

import logging
import time

from fastapi import Request
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.config import settings
from app.errors import AppError
from app.security import SESSION_COOKIE, hash_token

log = logging.getLogger("nexscholar.ratelimit")
_redis: Redis | None = None
_local: dict[str, tuple[int, float]] = {}


def redis_client() -> Redis:
    global _redis
    if _redis is None:
        _redis = Redis.from_url(settings.redis_url, socket_timeout=1, socket_connect_timeout=1)
    return _redis


def _count_locally(key: str, window: int) -> int:
    now = time.time()
    if len(_local) > 10_000:
        for k in [k for k, (_, end) in _local.items() if end <= now]:
            del _local[k]
    count, end = _local.get(key, (0, 0.0))
    if end <= now:
        count, end = 0, now + window
    _local[key] = (count + 1, end)
    return count + 1


async def hit(name: str, who: str, limit: int, window: int) -> None:
    """Count one attempt and raise 429 when ``who`` is over ``limit`` in ``window`` seconds."""
    if not settings.rate_limit_enabled:
        return
    key = f"rl:{name}:{who}:{int(time.time() // window)}"
    try:
        async with redis_client().pipeline(transaction=True) as pipe:
            count, _ = await pipe.incr(key).expire(key, window).execute()
    except (RedisError, OSError):
        log.warning("Redis is unavailable; rate limits are counted per process")
        count = _count_locally(key, window)
    if count > limit:
        raise AppError(429, "rate_limited", "Too many attempts. Please wait and try again.",
                       headers={"Retry-After": str(window)})


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def rate_limit(name: str, limit: int, window: int = 60):
    async def check(request: Request) -> None:
        user_id = getattr(request.state, "user_id", None)
        await hit(name, str(user_id or client_ip(request)), limit, window)

    return check


def shared_limit(name: str, each: int, address: int, window: int = 60):
    async def check(request: Request) -> None:
        token = request.cookies.get(SESSION_COOKIE)
        ip = client_ip(request)
        # A made-up cookie gives a fresh key, so the address itself is counted as well.
        await hit(f"{name}-ip", ip, address if token else each, window)
        if token:
            await hit(name, hash_token(token), each, window)

    return check
