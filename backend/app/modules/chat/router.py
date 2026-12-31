# ruff: noqa: E501
from __future__ import annotations

import re
import uuid
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import undefer

from app.answers import Answer, says
from app.deps import CurrentUser, PageDep, PremiumUser, SessionDep, get_project_for
from app.errors import AppError, NotFound
from app.modules.ai import demo
from app.ratelimit import rate_limit
from app.security import audit

from . import service
from .models import Conversation, ConversationFile, Message
from .schemas import (
    ConversationCreate,
    ConversationList,
    ConversationOut,
    ConversationUpdate,
    MessageCreate,
    MessageList,
    Saved,
)


class Stopped(Answer):
    stopped: bool


router = APIRouter(prefix="/conversations", tags=["chat"])


@router.get("", response_model=ConversationList)
async def list_conversations(
    user: CurrentUser,
    session: SessionDep,
    page: PageDep,
    q: str | None = Query(None, max_length=200),
    project_id: uuid.UUID | None = None,
):
    """Newest first. `q` looks in titles and messages."""
    items, total = await service.search(session, user, q, project_id, page.limit, page.offset)
    return {"items": items, "total": total}


@router.post("", response_model=ConversationOut, status_code=201)
async def create_conversation(body: ConversationCreate, user: PremiumUser, session: SessionDep):
    await service.check_choice(session, body.skill_ids, body.discipline)
    if body.project_id:
        await get_project_for(user, body.project_id, session)
    c = Conversation(
        id=uuid.uuid4(),
        user_id=user.id,
        last_message_at=service.now(),
        **body.model_dump(exclude={"title"}),
        title=body.title or "New conversation",
    )
    session.add(c)
    await session.commit()
    await session.refresh(c)
    return c


@router.get("/{conversation_id}", response_model=ConversationOut)
async def get_conversation(conversation_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    return await service.owned(session, user, conversation_id)


@router.patch("/{conversation_id}", response_model=ConversationOut)
async def update_conversation(
    conversation_id: uuid.UUID, body: ConversationUpdate, user: CurrentUser, session: SessionDep
):
    """Rename, move to a project (null takes it out), or change the settings for later messages."""
    c = await service.owned(session, user, conversation_id)
    given = body.model_dump(exclude_unset=True)
    await service.check_choice(session, given.get("skill_ids"), given.get("discipline"))
    if given.get("project_id"):
        await get_project_for(user, given["project_id"], session)
    for k, v in given.items():
        if v is None and k in ("title", "external_lookups"):
            continue
        setattr(c, k, [] if v is None and k == "skill_ids" else v)
    await session.commit()
    await session.refresh(c)
    return c


@router.delete("/{conversation_id}", status_code=204)
async def delete_conversation(conversation_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    """Deletes its messages and files too. A running answer is stopped. What it cost stays in the usage record."""
    c = await service.owned(session, user, conversation_id)
    await service.stop(session, c.id)
    await session.delete(c)
    await audit(session, user.id, "conversation.delete", conversation_id)
    await session.commit()


@router.get("/{conversation_id}/messages", response_model=MessageList)
async def list_messages(
    conversation_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    """Oldest first."""
    await service.owned(session, user, conversation_id)
    where = Message.conversation_id == conversation_id
    rows = list(
        await session.scalars(select(Message).where(where).order_by(Message.position).limit(limit).offset(offset))
    )
    return {
        "items": await service.messages_out(session, rows),
        "total": await session.scalar(select(func.count()).select_from(Message).where(where)),
    }


@router.post(
    "/{conversation_id}/messages",
    responses={
        200: {
            "content": {"text/event-stream": {}},
            "description": "Events: start, route, tool, delta, then done or error",
        }
    }, response_class=StreamingResponse,
)
async def send_message(conversation_id: uuid.UUID, body: MessageCreate, user: PremiumUser, session: SessionDep):
    """Ask the assistant. The answer comes as server-sent events and is stored even when the connection is closed.

    What can be refused beforehand (no key, no allowance, a running answer, missing consent) is an ordinary JSON error."""
    question_id, answer_id, turn = await service.begin(session, user, conversation_id, body)
    queue = service.start(user, answer_id, turn)
    return StreamingResponse(
        service.follow(question_id, answer_id, queue),
        media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache, no-transform"},
    )


@router.post("/{conversation_id}/stop", responses=says(Stopped))
async def stop_answer(conversation_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> dict[str, bool]:
    """Stop the running answer. What was written so far is kept, and what it cost so far is counted."""
    await service.owned(session, user, conversation_id)
    return {"stopped": await service.stop(session, conversation_id)}


@router.post("/{conversation_id}/messages/{message_id}/save", response_model=Saved)
async def save_answer(conversation_id: uuid.UUID, message_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    """Save an answer among the findings of the conversation's project."""
    c = await service.owned(session, user, conversation_id)
    m = await session.scalar(
        select(Message).where(Message.id == message_id, Message.conversation_id == c.id, Message.role == "assistant")
    )
    if m is None:
        raise NotFound("Message")
    if m.status not in ("complete", "stopped") or not m.content:
        raise AppError(409, "answer_not_ready", "Only a finished answer can be saved.")
    if m.model == demo.MODEL:
        raise AppError(409, "demo_reply", "A demo reply is not AI output and cannot be saved as a finding.")
    if not c.project_id:
        raise AppError(409, "no_project", "Move this conversation to a project first.")
    finding = await service.save_finding(session, user, m, c.project_id)
    await session.commit()
    return {"finding_id": finding, "project_id": c.project_id}


def _download(data: bytes, name: str, media: str) -> Response:
    plain = re.sub(r"[^\w.\- ]", "_", name, flags=re.ASCII)
    return Response(
        data,
        media_type=media,
        headers={"Content-Disposition": f"attachment; filename=\"{plain}\"; filename*=UTF-8''{quote(name)}"},
    )


@router.get("/{conversation_id}/files/{file_id}", response_class=Response)
async def download_file(
    conversation_id: uuid.UUID, file_id: uuid.UUID, user: CurrentUser, session: SessionDep
) -> Response:
    await service.owned(session, user, conversation_id)
    f = await session.scalar(
        select(ConversationFile)
        .where(ConversationFile.id == file_id, ConversationFile.conversation_id == conversation_id)
        .options(undefer(ConversationFile.data))
    )
    if f is None:
        raise NotFound("File")
    return _download(f.data, f.path.rsplit("/", 1)[-1], "application/octet-stream")


@router.get("/{conversation_id}/export", dependencies=[Depends(rate_limit("export", 20, 60))], response_class=Response)
async def export_conversation(
    conversation_id: uuid.UUID, user: CurrentUser, session: SessionDep, format: Literal["md", "docx", "pdf"] = "md"
) -> Response:
    """The whole conversation, with the state of each reference."""
    c = await service.owned(session, user, conversation_id)
    rows = list(
        await session.scalars(select(Message).where(Message.conversation_id == c.id).order_by(Message.position))
    )
    messages = await service.messages_out(session, rows)
    data = await run_in_threadpool(service.export_file, c, messages, user, format)
    return _download(data, f"{c.title[:80]}.{format}", service.MEDIA[format])
