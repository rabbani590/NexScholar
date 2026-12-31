"""Research Health: separate advisory scores with the counts behind them."""

import uuid
from datetime import UTC, date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response
from sqlalchemy.dialects.postgresql import insert

from app.answers import says
from app.deps import CurrentUser, SessionDep, access_to, get_project_for
from app.models import User
from app.modules.documents.router import attachment
from app.modules.documents.sandbox import run_engine
from app.modules.documents.validation import MEDIA
from app.modules.features.service import feature

from . import answers, service
from .models import HealthSnapshot

router = APIRouter(prefix="/projects/{project_id}/health", tags=["research health"])
Allowed = Annotated[User, Depends(feature("research_health"))]


@router.get("", responses=says(answers.HealthOut))
async def read(project_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    p = await get_project_for(user, project_id, session)
    areas, rows = await service.assess(session, p), await service.snapshot_rows(session, p.id)
    return {"access": await access_to(user, p, session), "project_title": p.title, "as_of": datetime.now(UTC), "areas": areas, "note": service.NOTE,
            "history": [{"taken_on": r.taken_on, "scores": r.scores} for r in rows]}


@router.post("/snapshots", status_code=201, responses=says(answers.HealthDay, 201))
async def keep(project_id: uuid.UUID, user: Allowed, session: SessionDep):
    """Keep today's scores. A second time on the same day replaces the first."""
    p = await get_project_for(user, project_id, session, write="team")
    today, scores = datetime.now(UTC).date(), {a["key"]: a["score"] for a in await service.assess(session, p)}
    await session.execute(insert(HealthSnapshot).values(id=uuid.uuid4(), project_id=p.id, taken_on=today, scores=scores).on_conflict_do_update(index_elements=["project_id", "taken_on"], set_={"scores": scores}))
    await session.commit()
    return {"taken_on": today, "scores": scores}


@router.get("/report", response_class=Response)
async def report(project_id: uuid.UUID, user: CurrentUser, session: SessionDep, format: Literal["docx", "pdf", "md"] = "docx"):
    p = await get_project_for(user, project_id, session)
    text, name = service.report(p, await service.assess(session, p), date.today()), f"research-health.{format}"
    if format == "md":
        return Response(text.encode(), media_type="text/markdown; charset=utf-8", headers=attachment(name))
    r = await run_engine("document", {"markdown": text, "title": f"Research health of {p.title}"[:200], "formats": [format]})
    return Response(r.files[f"report.{format}"], media_type=MEDIA[f".{format}"], headers=attachment(name))
