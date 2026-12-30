# ruff: noqa: E501
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import CurrentUser

from .config import ai_settings, model_info
from .gateway import choose_model

router = APIRouter(prefix="/ai", tags=["ai"])


class ModelOut(BaseModel):
    id: str
    name: str


class AIStatus(BaseModel):
    configured: bool
    message: str
    research_model: ModelOut
    standard_model: ModelOut


@router.get("/status", response_model=AIStatus)
async def status(user: CurrentUser, session: AsyncSession = Depends(get_session)):
    """Whether the assistant can be used, and which models answer. The key itself is never shown or tested here."""
    on = ai_settings().configured

    def name(model: str) -> dict[str, str]:
        return {"id": model, "name": model_info(model).name}

    return {
        "configured": on,
        "message": "The AI service is configured."
        if on
        else "The AI service is not configured yet. An administrator has to add a Claude API key.",
        "research_model": name(await choose_model(session, "research")),
        "standard_model": name(await choose_model(session, "standard")),
    }
