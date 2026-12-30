from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import current_user

from . import service

router = APIRouter(prefix="/usage", tags=["usage"])


class UsageGroup(BaseModel):
    key: str | None
    requests: int
    failed: int
    input_tokens: int
    output_tokens: int
    cached_tokens: int
    cache_write_tokens: int
    cost_usd: float


class UsageAlertOut(BaseModel):
    threshold: int
    at: str | None


class UsageSummary(BaseModel):
    month: str
    resets_at: str
    budget_usd: float
    spent_usd: float
    held_usd: float
    remaining_usd: float
    percent_used: float
    requests: int
    failed: int
    input_tokens: int
    output_tokens: int
    cached_tokens: int
    by_model: list[UsageGroup]
    by_skill: list[UsageGroup]
    by_project: list[UsageGroup]
    alerts: list[UsageAlertOut]


@router.get("/me", response_model=UsageSummary)
async def my_usage(user=Depends(current_user), session: AsyncSession = Depends(get_session)) -> Any:
    """This month's AI use of the signed-in user, against their allowance."""
    return await service.month_summary(session, user.id)
