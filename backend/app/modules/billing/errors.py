from typing import Any

from app.errors import AppError


def api_error(status: int, code: str, message: str, details: Any = None) -> AppError:
    return AppError(status, code, message, details)
