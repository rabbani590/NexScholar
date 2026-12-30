"""Expected failures of the research modules, in the application's shared error shape."""

from __future__ import annotations

from app.errors import AppError

STATUS = {
    "not_found": 404,
    "file_not_found": 404,
    "no_project": 404,
    "file_too_large": 413,
    "quota_exceeded": 413,
    "unsupported_type": 415,
    "missing_dependency": 503,
    "ocr_unavailable": 503,
    "offline": 503,
    "not_configured": 503,
    "network_error": 502,
    "service_error": 502,
    "auth_failed": 502,
    "rate_limited": 429,
    "engine_timeout": 504,
    "engine_failed": 500,
    "consent_required": 409,
    "not_ready": 409,
    "conflict": 409,
}


class ResearchError(AppError):
    def __init__(self, code: str, message: str, details=None, status: int | None = None):
        super().__init__(status or STATUS.get(code, 422), code, message, details)


def from_engine(error: dict) -> ResearchError:
    hint = error.get("hint")
    return ResearchError(
        error.get("code", "engine_failed"),
        error.get("message", "The research engine could not finish."),
        {"hint": hint} if hint else None,
    )
