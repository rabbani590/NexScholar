"""The features of an account with what is left of each, and the administrator's switches."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.answers import Listed, says
from app.deps import AdminUser, CurrentUser, SessionDep
from app.errors import AppError, NotFound
from app.modules.admin.service import get_setting, set_setting

from . import answers, service

router = APIRouter(tags=["features"])


class FeatureRule(BaseModel):
    enabled: bool = True
    monthly_limit: int | None = Field(None, ge=0, le=1_000_000, description="Per person and month. Null: no limit.")
    plans: list[str] | None = Field(None, max_length=50, description="Plan codes. Null: every plan.")


def _row(key: str, rule: dict) -> dict:
    f = service.FEATURES[key]
    return {"id": key, "label": f.label, "unit": f.unit, **rule}


@router.get("/features", responses=says(Listed[answers.FeatureUse]))
async def list_features(user: CurrentUser, session: SessionDep):
    spent = await service.used(session, user.id)
    items = [
        {**{k: v for k, v in _row(key, rule).items() if k != "plans"}, "used": spent.get(key, 0)}
        for key, rule in (await service.settings_of(session)).items()
    ]
    return {"items": items, "total": len(items)}


@router.get("/admin/features", responses=says(Listed[answers.FeatureTotals]))
async def admin_features(user: AdminUser, session: SessionDep):
    totals = await service.totals(session)
    items = [
        {**_row(k, r), "used": 0, "people": 0, **totals.get(k, {})}
        for k, r in (await service.settings_of(session)).items()
    ]
    return {"items": items, "total": len(items)}


@router.put("/admin/features/{key}", responses=says(answers.FeatureRuleOut))
async def set_feature(key: str, body: FeatureRule, user: AdminUser, session: SessionDep):
    if key not in service.FEATURES:
        raise NotFound("Feature")
    if body.plans == []:
        raise AppError(422, "validation_error", "Name at least one plan, or switch the feature off.")
    saved = dict(await get_setting(session, service.SETTING) or {})
    saved[key] = body.model_dump()
    await set_setting(session, user.id, service.SETTING, saved)
    await session.commit()
    return _row(key, saved[key])
