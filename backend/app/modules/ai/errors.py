"""Failures the caller can show to a user."""

from __future__ import annotations

from typing import Any

from app.errors import AppError


class AIError(AppError):
    http_status = 502
    default_code = "ai_error"

    def __init__(self, message: str, details: Any = None, *, code: str | None = None):
        super().__init__(self.http_status, code or self.default_code, message, details)

    def __str__(self) -> str:
        return f"{self.code}: {self.message}"


class NotConfigured(AIError):
    http_status, default_code = 503, "ai_not_configured"


class BudgetExceeded(AIError):
    http_status, default_code = 402, "ai_budget_exceeded"


class RateLimited(AIError):
    http_status, default_code = 429, "ai_rate_limited"


class Refused(AIError):
    http_status, default_code = 422, "ai_refused"


class ModelNotAllowed(AIError):
    http_status, default_code = 422, "ai_model_not_allowed"
