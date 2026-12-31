# ruff: noqa: E501
"""Public read-only library of skills and disciplines. The marketing site shows it too, so it needs no sign-in."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.answers import Answer, shown
from app.db import get_session
from app.errors import NotFound
from app.modules.ai.config import engine_root

from . import catalog

router = APIRouter(tags=["skills"])


class SkillOut(BaseModel):
    id: str
    number: int
    name: str
    summary: str
    description: str
    category: str
    category_name: str
    available: bool
    example_prompts: list[str]


class TemplateOut(BaseModel):
    id: str
    name: str


class Start(Answer):
    """The request that opens a chat with this skill."""

    method: str
    path: str
    body: dict[str, list[str]]


class SkillDetail(SkillOut):
    capabilities: list[str]
    inputs: list[str]
    main_output: str
    outputs: str
    limits: list[str]
    templates: list[TemplateOut]
    start: shown(dict[str, Any], Start)


class CategoryOut(BaseModel):
    id: str
    name: str
    skill_ids: list[str]


class SkillList(BaseModel):
    items: list[SkillOut]
    total: int
    categories: list[CategoryOut]


class TemplateContent(TemplateOut):
    content: str


class DisciplineOut(BaseModel):
    id: str
    name: str
    subfields: list[str]
    default_approaches: list[str]


class DisciplineDetail(DisciplineOut):
    methodologies: list[dict[str, Any]]
    terminology: list[dict[str, Any]]


class DisciplineList(BaseModel):
    items: list[DisciplineOut]
    total: int


_NAMES = {c: n for c, n, _ in catalog.CATEGORIES}


def _out(s: catalog.Skill, off: set[str]) -> dict[str, Any]:
    return {
        "id": s.id,
        "number": s.number,
        "name": s.name,
        "summary": s.summary,
        "description": s.description,
        "category": s.category,
        "category_name": _NAMES.get(s.category, "Getting started"),
        "available": s.id not in off,
        "example_prompts": list(s.example_prompts),
    }


def _get(skill_id: str) -> catalog.Skill:
    skill = catalog.all_skills().get(skill_id)
    if not skill:
        raise NotFound("Skill")
    return skill


@router.get("/skills", response_model=SkillList)
async def list_skills(
    q: str | None = Query(None, max_length=200),
    category: Literal["discovery", "design", "analysis", "development", "publication", "additional"] | None = None,
    session: AsyncSession = Depends(get_session),
) -> Any:
    off, found = await catalog.disabled_skills(session), catalog.skills()
    if category:
        found = [s for s in found if s.category == category]
    if q:
        words = q.casefold().split()
        found = [
            s
            for s in found
            if all(w in f"{s.name} {s.summary} {s.description} {_NAMES[s.category]}".casefold() for w in words)
        ]
    by_number = {s.number: s.id for s in catalog.skills()}
    return {
        "items": [_out(s, off) for s in found],
        "total": len(found),
        "categories": [
            {"id": c, "name": n, "skill_ids": [by_number[x] for x in ns]} for c, n, ns in catalog.CATEGORIES
        ],
    }


@router.get("/skills/{skill_id}", response_model=SkillDetail)
async def get_skill(skill_id: str, session: AsyncSession = Depends(get_session)) -> Any:
    s = _get(skill_id)
    return {
        **_out(s, await catalog.disabled_skills(session)),
        "capabilities": list(s.capabilities),
        "inputs": list(s.inputs),
        "main_output": s.main_output,
        "outputs": s.outputs,
        "limits": list(s.limits),
        "templates": list(s.templates),
        "start": {"method": "POST", "path": "/conversations", "body": {"skill_ids": [s.id]}},
    }


@router.get("/skills/{skill_id}/templates/{template_id}", response_model=TemplateContent)
async def get_template(skill_id: str, template_id: str) -> Any:
    found = next(
        (t for t in _get(skill_id).templates if t["id"] == template_id), None
    )  # only listed names, so no path can be passed in
    if not found:
        raise NotFound("Template")
    return {**found, "content": (engine_root() / found["path"]).read_text(encoding="utf-8")}


def _pack(i: str, p: dict) -> dict[str, Any]:
    return {
        "id": i,
        "name": p["name"],
        "subfields": p.get("subfields", []),
        "default_approaches": p.get("default_approaches", []),
    }


@router.get("/disciplines", response_model=DisciplineList)
async def list_disciplines() -> Any:
    items = [_pack(i, p) for i, p in catalog.disciplines().items()]
    return {"items": items, "total": len(items)}


@router.get("/disciplines/{discipline_id}", response_model=DisciplineDetail)
async def get_discipline(discipline_id: str) -> Any:
    p = catalog.disciplines().get(discipline_id)
    if not p:
        raise NotFound("Discipline")
    return {
        **_pack(discipline_id, p),
        "methodologies": p.get("methodologies", []),
        "terminology": p.get("terminology", []),
    }
