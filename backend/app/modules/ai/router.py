# ruff: noqa: E501
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import CurrentUser

from .config import ai_settings, model_info
from .errors import NotConfigured
from .gateway import api_key, choose_model, demo_mode

ai_settings()  # a forbidden combination of settings stops the application at the start

router = APIRouter(prefix="/ai", tags=["ai"])


class ModelOut(BaseModel):
    id: str
    name: str


class AIStatus(BaseModel):
    configured: bool
    demo: bool = Field(description="No key yet: the assistant gives labelled demo replies, which are not AI output.")
    message: str
    research_model: ModelOut
    standard_model: ModelOut


@router.get("/status", response_model=AIStatus)
async def status(user: CurrentUser, session: AsyncSession = Depends(get_session)):
    """Whether the assistant can be used, and which models answer. The key itself is never shown or tested here."""
    try:
        on, demo = bool(await api_key(session)), await demo_mode(session)
    except NotConfigured:
        on = demo = False

    def name(model: str) -> dict[str, str]:
        return {"id": model, "name": model_info(model).name}

    return {
        "configured": on,
        "demo": demo,
        "message": "The AI service is configured."
        if on
        else "Demo mode: replies are examples and not AI output, until an administrator adds a Claude API key."
        if demo
        else "The AI service is not configured yet. An administrator has to add a Claude API key.",
        "research_model": name(await choose_model(session, "research")),
        "standard_model": name(await choose_model(session, "standard")),
    }
