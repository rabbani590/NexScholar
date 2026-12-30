"""One error shape for the whole API: {"error": {"code", "message", "details"}}."""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError, IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("nexscholar")

CODES = {
    400: "bad_request", 401: "not_authenticated", 402: "subscription_required", 403: "forbidden",
    404: "not_found", 405: "method_not_allowed", 409: "conflict", 413: "too_large",
    422: "validation_error", 429: "rate_limited", 503: "unavailable",
}


class AppError(Exception):
    def __init__(self, status: int, code: str, message: str, details: Any = None,
                 headers: dict[str, str] | None = None):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message
        self.details, self.headers = details, headers


class NotFound(AppError):
    def __init__(self, what: str = "Item"):
        super().__init__(404, "not_found", f"{what} not found.")


class NotConfigured(AppError):
    """A feature whose key or service is missing. It never pretends to have worked."""

    def __init__(self, feature: str):
        super().__init__(503, "not_configured", f"{feature} is not configured on this server.")


def error_body(code: str, message: str, details: Any = None) -> dict:
    return {"error": {"code": code, "message": message, "details": details}}


def install(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app(_: Request, exc: AppError):
        return JSONResponse(jsonable_encoder(error_body(exc.code, exc.message, exc.details)),
                            exc.status, headers=exc.headers)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException):
        if isinstance(exc.detail, dict) and "code" in exc.detail:
            body = error_body(exc.detail["code"], exc.detail.get("message", "Request failed."),
                              exc.detail.get("details"))
        elif isinstance(exc.detail, str):
            body = error_body(CODES.get(exc.status_code, "error"), exc.detail)
        else:
            body = error_body(CODES.get(exc.status_code, "error"), "Request failed.", exc.detail)
        return JSONResponse(jsonable_encoder(body), exc.status_code, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        # The rejected input is left out: it may hold a password.
        details = [{"field": ".".join(str(p) for p in e["loc"] if p != "body"), "message": e["msg"]}
                   for e in exc.errors()]
        return JSONResponse(error_body("validation_error", "Some fields are not valid.", details), 422)

    @app.exception_handler(IntegrityError)
    async def _integrity(_: Request, exc: IntegrityError):
        log.warning("integrity error: %s", type(exc.orig).__name__)
        return JSONResponse(error_body("conflict", "This conflicts with existing data."), 409)

    @app.exception_handler(DBAPIError)
    async def _database(request: Request, exc: DBAPIError):
        if "CharacterNotInRepertoire" in type(exc.orig.__cause__ or exc.orig).__name__:  # a NUL byte
            return JSONResponse(error_body("validation_error", "The text holds a character we cannot store."), 422)
        return await _unhandled(request, exc)

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception):
        log.exception("unhandled error", exc_info=exc)
        return JSONResponse(error_body("internal_error", "Something went wrong on our side."), 500)
