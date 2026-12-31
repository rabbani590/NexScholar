"""FastAPI application. Every module in app/modules with a router.py is mounted under /api/v1."""

import logging

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from starlette.datastructures import MutableHeaders
from starlette.requests import Request
from starlette.responses import JSONResponse

from app import errors
from app.answers import Answer, says
from app.config import settings
from app.db import SessionLocal
from app.modules.registry import MODULES, import_all_models, load
from app.ratelimit import redis_client, shared_limit
from app.security import CSRF_HEADER, SESSION_COOKIE, csrf_ok

logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")

SAFE = {"GET", "HEAD", "OPTIONS"}
# Reached without a session; an old cookie must not block them. The Origin check still applies.
NO_CSRF = {f"{settings.api_prefix}/auth/{p}" for p in (
    "register", "login", "verify-email", "resend-verification", "forgot-password", "reset-password",
    "confirm-email-change")}
WEBHOOKS = f"{settings.api_prefix}/billing/webhooks/"


class GuardMiddleware:
    """Origin and CSRF checks plus security headers. Pure ASGI, so streamed answers are not buffered."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.setdefault("X-Content-Type-Options", "nosniff")
                headers.setdefault("X-Frame-Options", "DENY")
                headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
                headers.setdefault("Cache-Control", "no-store")
                if settings.is_production:
                    headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
            await send(message)

        request = Request(scope)
        problem = self._problem(request)
        if problem:
            return await JSONResponse(errors.error_body(*problem), 403)(scope, receive, send_with_headers)
        await self.app(scope, receive, send_with_headers)

    @staticmethod
    def _problem(request: Request) -> tuple[str, str] | None:
        path = request.url.path
        if request.method in SAFE or path.startswith(WEBHOOKS):  # webhooks are signed instead
            return None
        origin = request.headers.get("origin")
        if origin and origin.rstrip("/") not in settings.allowed_origins:
            return "bad_origin", "This request came from a site that is not allowed."
        token = request.cookies.get(SESSION_COOKIE)
        if token and path not in NO_CSRF and not csrf_ok(token, request.headers.get(CSRF_HEADER)):
            return "csrf_failed", "Your session check failed. Reload the page and try again."
        return None


class Ready(Answer):
    status: str
    checks: dict[str, str]
    modules: list[str]


def create_app() -> FastAPI:
    if settings.sentry_dsn:
        import sentry_sdk

        sentry_sdk.init(dsn=settings.sentry_dsn, environment=settings.environment,
                        send_default_pii=False, max_request_body_size="never", include_local_variables=False)

    app = FastAPI(title="NexScholar API", version="0.1.0",
                  docs_url=None if settings.is_production else "/docs",
                  redoc_url=None, openapi_url=None if settings.is_production else "/openapi.json")
    errors.install(app)
    app.add_middleware(GuardMiddleware)
    app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins, allow_credentials=True,
                       allow_methods=["*"], allow_headers=["Content-Type", "X-CSRF-Token"],
                       expose_headers=["Content-Disposition", "Retry-After"])

    import_all_models()
    app.state.modules = []
    for name in MODULES:
        module = load(name, "router")
        if module is not None:
            app.include_router(module.router, prefix=settings.api_prefix,
                               dependencies=[Depends(shared_limit("api", 600, 12_000))])
            app.state.modules.append(name)

    @app.get("/healthz", tags=["health"], responses=says(dict[str, str]))
    async def healthz():
        return {"status": "ok"}

    @app.get("/readyz", tags=["health"], responses=says(Ready))
    @app.get(f"{settings.api_prefix}/health", tags=["health"], responses=says(Ready))
    async def readyz():
        checks = {}
        try:
            async with SessionLocal() as session:
                await session.execute(text("select 1"))
            checks["database"] = "ok"
        except Exception:
            checks["database"] = "unavailable"
        try:
            await redis_client().ping()
            checks["redis"] = "ok"
        except Exception:
            checks["redis"] = "unavailable"
        ready = checks["database"] == "ok"
        return JSONResponse({"status": "ok" if ready else "unavailable", "checks": checks,
                             "modules": app.state.modules}, 200 if ready else 503)

    return app


app = create_app()
