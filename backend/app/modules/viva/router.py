"""Viva Simulator: questions tied to the thesis, feedback on each answer, and a report to practise with."""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from app.answers import says
from app.deps import CurrentUser, PageDep, SessionDep, get_project_for
from app.errors import AppError, NotFound
from app.models import Project, User
from app.modules.ai import gateway
from app.modules.documents.models import Document
from app.modules.documents.router import attachment
from app.modules.documents.sandbox import run_engine
from app.modules.documents.validation import MEDIA
from app.modules.features.service import consume, feature
from app.modules.jobs import service as jobs
from app.modules.skills import catalog
from app.modules.thesis.models import Chapter
from app.ratelimit import rate_limit

from . import answers, service
from .models import VivaQuestion, VivaSession
from .work import FEEDBACK, JUDGE, judge_request

router = APIRouter(tags=["viva simulator"])
Allowed = Annotated[User, Depends(feature("viva"))]
CONSENT = "This sends the chosen chapters and your answers to Anthropic's Claude API. Repeat the request with ai_consent set to true if you agree."


class VivaIn(BaseModel):
    mode: Literal["basic", "advanced", "methodology", "literature", "statistical", "contribution", "external"] = "basic"
    style: Literal["supportive", "neutral", "sceptical"] = "neutral"
    discipline: str = Field(max_length=40)
    count: int = Field(8, ge=3, le=20)
    follow_ups: bool = True
    chapter_ids: list[uuid.UUID] = Field(default=[], max_length=40)
    document_ids: list[uuid.UUID] = Field(default=[], max_length=10)
    ai_consent: bool = False


class AnswerIn(BaseModel):
    answer: str = Field(min_length=1, max_length=20_000)
    spoken: bool = False


class QuestionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    position: int
    follows: bool
    area: str
    question: str
    quote: str
    place: str
    listens_for: list
    answer: str
    spoken: bool
    feedback: dict | None
    attempts: list
    answered_at: datetime | None


def _out(v: VivaSession) -> dict:
    return {k: getattr(v, k) for k in ("id", "project_id", "mode", "style", "discipline", "count", "follow_ups", "sources", "status", "notes", "finished_at", "created_at")}


async def _viva(session, user, viva_id) -> tuple[VivaSession, Project]:
    """Only the candidate sees a practice session, not even their supervisor."""
    v = await session.get(VivaSession, viva_id)
    project = await session.get(Project, v.project_id) if v else None
    if project is None or project.owner_id != user.id:
        raise NotFound("Viva session")
    return v, project


@router.get("/viva-sessions", responses=says(answers.VivaList))
async def list_sessions(user: CurrentUser, session: SessionDep, page: PageDep, project_id: uuid.UUID | None = None):
    n = select(func.count()).where(VivaQuestion.session_id == VivaSession.id)
    q = select(VivaSession, Project.title, n.scalar_subquery(), n.where(VivaQuestion.feedback.is_not(None)).scalar_subquery(), func.count().over()).join(Project, Project.id == VivaSession.project_id).where(Project.owner_id == user.id)
    if project_id:
        q = q.where(VivaSession.project_id == project_id)
    rows = (await session.execute(q.order_by(VivaSession.created_at.desc(), VivaSession.id).limit(page.limit).offset(page.offset))).all()
    return {"items": [{**_out(v), "project_title": t, "questions": a, "answered": b} for v, t, a, b, _ in rows], "total": rows[0][4] if rows else 0,
            "modes": service.MODES, "disciplines": {k: d["name"] for k, d in catalog.disciplines().items()}}


@router.post("/projects/{project_id}/viva-sessions", status_code=202, dependencies=[Depends(rate_limit("viva", 10, 60))], responses=says(answers.VivaStart, 202))
async def start(project_id: uuid.UUID, body: VivaIn, user: Allowed, session: SessionDep, tasks: BackgroundTasks):
    project = await get_project_for(user, project_id, session, write=True)
    if body.discipline not in catalog.disciplines():
        raise AppError(422, "validation_error", "Choose one of the eight fields.")
    chapters = list(await session.scalars(select(Chapter).where(Chapter.project_id == project.id, Chapter.id.in_(body.chapter_ids)).order_by(Chapter.position)))
    documents = list(await session.scalars(select(Document).where(Document.project_id == project.id, Document.id.in_(body.document_ids))))
    if len(chapters) != len(set(body.chapter_ids)) or len(documents) != len(set(body.document_ids)):
        raise NotFound("Chapter or document")
    sources = [{"kind": "chapter", "id": str(c.id), "title": c.title} for c in chapters] + [{"kind": "document", "id": str(d.id), "title": d.title or d.filename} for d in documents]
    await service.material(session, project, sources)  # says at once when there is too little text
    if not body.ai_consent:
        raise AppError(409, "consent_required", CONSENT)
    await gateway.get_client(session)
    v = VivaSession(project_id=project.id, sources=sources, notes=[], **body.model_dump(include={"mode", "style", "discipline", "count", "follow_ups"}))
    session.add(v)
    await consume(session, user, "viva")
    await session.flush()
    job = jobs.as_dict(await jobs.start(session, tasks, user, "viva.prepare", project_id=project.id, subject_id=v.id, params={"viva_id": str(v.id)}, max_cost_usd=10))
    await session.refresh(v)
    return {**_out(v), "job": job}


@router.get("/viva-sessions/{viva_id}", responses=says(answers.VivaDetail))
async def read(viva_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    v, project = await _viva(session, user, viva_id)
    rows = await service.questions_of(session, v.id)
    # What a strong answer contains is shown after the answer, or when the session is over.
    items = [{**QuestionOut.model_validate(q).model_dump(), "listens_for": q.listens_for if q.feedback or v.status == "finished" else []} for q in rows]
    return {**_out(v), "project_title": project.title, "job": await jobs.latest(session, v.id, "viva.prepare"), "note": service.NOTE, "criteria": service.CRITERIA, "questions": items, "summary": service.summary(rows)}


@router.post("/viva-sessions/{viva_id}/questions/{question_id}/answer", dependencies=[Depends(rate_limit("viva-answer", 20, 60))], responses=says(answers.VivaDetail))
async def answer(viva_id: uuid.UUID, question_id: uuid.UUID, body: AnswerIn, user: Allowed, session: SessionDep):
    """Save the answer, then get feedback. Answering again keeps the earlier attempt. The answer stays saved when Claude cannot be reached."""
    v, project = await _viva(session, user, viva_id)
    if v.status == "finished":
        raise AppError(409, "session_finished", "This session is finished. Open it again to go on.")
    q = await session.get(VivaQuestion, question_id, with_for_update=True)
    if q is None or q.session_id != v.id:
        raise NotFound("Question")
    if q.feedback:
        if len(q.attempts) >= 10:
            raise AppError(409, "too_many_attempts", "You answered this question eleven times. Go on with another one.")
        q.attempts = [*q.attempts, {"answer": q.answer, "feedback": q.feedback, "at": q.answered_at.isoformat() if q.answered_at else None}]
    q.answer, q.spoken, q.feedback, q.answered_at = body.answer, body.spoken, None, datetime.now(UTC)
    texts = await service.material(session, project, v.sources)
    request = judge_request(v, q, body.answer, texts)
    await session.commit()  # the answer is safe, and no connection is held while the model reads
    a = await gateway.complete(user_id=user.id, project_id=project.id, system=JUDGE, skill_id="11-viva-preparation", tier="research", purpose="viva_feedback", output_schema=FEEDBACK, messages=[{"role": "user", "content": request}])
    q = await session.get(VivaQuestion, question_id, with_for_update=True, populate_existing=True)
    if q is None or q.answer != body.answer:
        raise AppError(409, "answered_elsewhere", "You answered this question somewhere else meanwhile.")
    q.feedback = service.checked(a.data, body.answer)
    again = a.data["follow_up"].strip()
    if v.follow_ups and again and not q.follows and not await session.scalar(select(VivaQuestion.id).where(VivaQuestion.session_id == v.id, VivaQuestion.position == q.position, VivaQuestion.follows)):
        session.add(VivaQuestion(session_id=v.id, position=q.position, follows=True, area=q.area, question=again[:2000], quote=q.quote, place=q.place, listens_for=[], attempts=[]))
    await session.commit()
    return await read(viva_id, user, session)


class StatusIn(BaseModel):
    status: Literal["active", "finished"]


@router.patch("/viva-sessions/{viva_id}", responses=says(answers.VivaDetail))
async def set_status(viva_id: uuid.UUID, body: StatusIn, user: CurrentUser, session: SessionDep):
    v, _ = await _viva(session, user, viva_id)
    if v.status == "preparing":
        raise AppError(409, "not_ready", "The questions are not ready yet.")
    v.status, v.finished_at = body.status, datetime.now(UTC) if body.status == "finished" else None
    await session.commit()
    return await read(viva_id, user, session)


@router.delete("/viva-sessions/{viva_id}", status_code=204)
async def delete(viva_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    v, _ = await _viva(session, user, viva_id)
    await session.delete(v)
    await session.commit()


@router.get("/viva-sessions/{viva_id}/report", dependencies=[Depends(rate_limit("viva-report", 20, 60))], response_class=Response)
async def report(viva_id: uuid.UUID, user: CurrentUser, session: SessionDep, format: Literal["docx", "pdf", "md"] = "docx"):
    v, project = await _viva(session, user, viva_id)
    rows = await service.questions_of(session, v.id)
    if not any(q.answer for q in rows):
        raise AppError(409, "not_ready", "Answer at least one question first.")
    text = service.report(v, project, rows)
    if format == "md":
        return Response(text, media_type="text/markdown; charset=utf-8", headers=attachment("viva-practice.md"))
    r = await run_engine("document", {"markdown": text, "title": "Viva practice", "formats": [format]})
    if f"report.{format}" not in r.files:
        raise AppError(422, "export_failed", r.result.get("pdf_problem") or "The report could not be written in this format.")
    return Response(r.files[f"report.{format}"], media_type=MEDIA["." + format], headers=attachment(f"viva-practice.{format}"))
