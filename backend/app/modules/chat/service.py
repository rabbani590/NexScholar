# ruff: noqa: E501
"""Conversations, and the background run of one assistant turn."""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import aclosing
from typing import Any

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import undefer

from app.deps import get_project_for
from app.errors import AppError, NotConfigured, NotFound
from app.models import User
from app.modules.ai import demo, gateway, orchestrator
from app.modules.ai.config import ai_settings
from app.modules.ai.db import session_scope
from app.modules.ai.errors import BudgetExceeded
from app.modules.ai.routing import Route
from app.modules.registry import load
from app.modules.skills import catalog
from app.modules.usage import service as usage

from .models import Conversation, ConversationFile, Message
from .schemas import FileOut, MessageCreate, MessageOut

log = logging.getLogger("nexscholar.chat")
STALE = dt.timedelta(
    seconds=60
)  # a running turn signs every two seconds; one that stopped doing so was cut off by a restart
_tasks: dict[uuid.UUID, asyncio.Task] = {}  # by assistant message; also keeps the tasks alive


def now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


async def owned(session: AsyncSession, user: User, conversation_id: uuid.UUID, lock: bool = False) -> Conversation:
    q = select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user.id)
    c = await session.scalar(q.with_for_update() if lock else q)
    if c is None:
        raise NotFound("Conversation")
    return c


async def check_choice(session: AsyncSession, skill_ids: list[str] | None, discipline: str | None) -> set[str]:
    """Refuse unknown or switched-off skills and unknown fields. Returns the skills that are switched off."""
    off = await catalog.disabled_skills(session)
    known = {s.id for s in catalog.skills()}
    if bad := [s for s in skill_ids or [] if s not in known]:
        raise AppError(422, "unknown_skill", f"There is no skill '{bad[0]}'.")
    if bad := [s for s in skill_ids or [] if s in off]:
        raise AppError(
            409,
            "skill_unavailable",
            f"The skill '{catalog.all_skills()[bad[0]].name}' is switched off at the moment.",
        )
    if discipline and discipline not in catalog.disciplines():
        raise AppError(422, "unknown_discipline", f"There is no discipline '{discipline}'.")
    return off


async def search(
    session: AsyncSession, user: User, q: str | None, project_id: uuid.UUID | None, limit: int, offset: int
) -> tuple[list[Conversation], int]:
    where = [Conversation.user_id == user.id]
    if project_id:
        where.append(Conversation.project_id == project_id)
    if q and q.strip():
        q = q.strip()
        hit = (
            select(Message.id)
            .where(Message.conversation_id == Conversation.id, Message.content.icontains(q, autoescape=True))
            .exists()
        )
        where.append(or_(Conversation.title.icontains(q, autoescape=True), hit))
    total = await session.scalar(select(func.count()).select_from(Conversation).where(*where))
    rows = await session.scalars(
        select(Conversation)
        .where(*where)
        .order_by(Conversation.last_message_at.desc(), Conversation.id)
        .limit(limit)
        .offset(offset)
    )
    return list(rows), total


async def messages_out(session: AsyncSession, messages: list[Message]) -> list[MessageOut]:
    files: dict[uuid.UUID, list[FileOut]] = {}
    for f in await session.scalars(
        select(ConversationFile)
        .where(ConversationFile.message_id.in_([m.id for m in messages]))
        .order_by(ConversationFile.path)
    ):
        files.setdefault(f.message_id, []).append(FileOut.model_validate(f))
    out = []
    for m in messages:
        o = MessageOut.model_validate(
            {
                **{k: getattr(m, k) for k in MessageOut.model_fields if k not in ("files", "demo")},
                "demo": m.model == demo.MODEL,
                "files": files.get(m.id, []),
            }
        )
        if m.status in ("running", "stopping") and m.updated_at < now() - STALE:
            o.status, o.error = (
                "failed",
                {
                    "code": "interrupted",
                    "message": "This answer was interrupted. Please send the message again.",
                },
            )
        out.append(o)
    return out


# ---- starting a turn


def _running():
    return Message.status.in_(("running", "stopping")) & (Message.updated_at > now() - STALE)


async def _documents(
    session: AsyncSession, user: User, wanted: list[tuple[uuid.UUID, bool]]
) -> tuple[list[orchestrator.Attachment], list[dict]]:
    """Attachments for the assistant. The documents module checks that the user may read each one."""
    if not wanted:
        return [], []
    docs = load("documents", "service")
    if docs is None:
        raise NotConfigured("Document processing")
    out, refs = [], []
    for doc_id, new in wanted:
        try:
            name, data = (
                await docs.get_file(session, user, doc_id)
                if hasattr(docs, "get_file")
                else (f"document-{str(doc_id)[:8]}", None)
            )
            text = await docs.get_text(session, user, doc_id) if new or data is None else None
        except AppError:
            if new:
                raise
            continue  # deleted since the earlier message
        out.append(orchestrator.Attachment(name=name, data=data, text=text, new=new))
        if new:
            refs.append({"document_id": str(doc_id), "name": name})
    return out, refs


def _history(messages: list[Message]) -> list[dict]:
    """Finished exchanges as plain text, the newest that fit."""
    out, left = [], ai_settings().chat_history_chars
    demos = {p for m in messages if m.model == demo.MODEL for p in (m.position - 1, m.position)}
    for m in reversed(messages):
        if m.position in demos:
            continue  # Claude must not take a demo reply for its own work
        if m.status not in ("complete", "stopped") or not m.content.strip():
            continue
        left -= len(m.content)
        if left < 0:
            break
        out.append({"role": m.role, "content": m.content})
    out.reverse()
    while out and out[0]["role"] != "user":
        out.pop(0)
    return out


async def begin(
    session: AsyncSession, user: User, conversation_id: uuid.UUID, body: MessageCreate
) -> tuple[uuid.UUID, uuid.UUID, orchestrator.Turn]:
    """Check everything that can be refused with a plain error, store the message, and describe the turn."""
    demo_mode = await gateway.demo_mode(session)
    if not demo_mode:
        await gateway.get_client(session)  # says "not configured" before anything is stored
    c = await owned(session, user, conversation_id, lock=True)
    skill_ids = body.skill_ids if body.skill_ids is not None else c.skill_ids
    discipline = body.discipline or c.discipline
    off = await check_choice(session, skill_ids, discipline)
    if body.model:
        await gateway.choose_model(session, requested=body.model)
    left = await usage.month_summary(session, user.id)
    if left["remaining_usd"] <= 0 and not demo_mode:
        raise BudgetExceeded(
            "This month's AI allowance is used up.",
            {
                "budget_usd": left["budget_usd"],
                "spent_usd": left["spent_usd"],
                "resets_at": left["resets_at"],
            },
        )
    if await session.scalar(select(Message.id).where(Message.conversation_id == c.id, _running()).limit(1)):
        raise AppError(
            409,
            "answer_running",
            "The assistant is still answering in this conversation. Wait for it, or stop it.",
        )
    if (
        await session.scalar(
            select(func.count())
            .select_from(Message)
            .join(Conversation)
            .where(Conversation.user_id == user.id, _running())
        )
        >= ai_settings().ai_concurrent_turns
    ):
        raise AppError(
            429,
            "too_many_answers",
            "Several answers are being written at the moment. Wait for one to finish.",
        )

    project = None
    if c.project_id:
        p = await get_project_for(user, c.project_id, session)
        project = {
            k: v
            for k in (
                "title",
                "domain",
                "abstract",
                "objectives",
                "questions",
                "hypotheses",
                "methodology",
                "status",
            )
            if (v := getattr(p, k))
        }

    past = list(
        await session.scalars(
            select(Message)
            .where(Message.conversation_id == c.id)
            .order_by(Message.position)
            .options(undefer(Message.sources))
        )
    )
    if body.document_ids and not c.documents_consent_at:
        if not body.document_consent:
            raise AppError(
                409,
                "document_consent_required",
                "Attached files are sent to Anthropic's Claude API to be read. Confirm this once for the conversation, then send again.",
                {"field": "document_consent", "provider": "Anthropic"},
            )
        c.documents_consent_at = now()
    wanted = {uuid.UUID(a["document_id"]): False for m in past for a in m.attachments} | dict.fromkeys(
        body.document_ids, True
    )
    attachments, refs = await _documents(session, user, list(wanted.items()))

    made: dict[str, bytes] = {}
    for f in await session.scalars(
        select(ConversationFile)
        .where(ConversationFile.conversation_id == c.id)
        .order_by(ConversationFile.created_at)
        .options(undefer(ConversationFile.data))
    ):
        made[f.path] = f.data

    answers = [m for m in past if m.role == "assistant" and m.model != demo.MODEL]
    last = next((m.route for m in reversed(answers) if m.route), None)
    at = past[-1].position + 1 if past else 0
    if not past and c.title == "New conversation":
        c.title = (
            (" ".join(body.content.split())[:77] + "…") if len(body.content) > 78 else " ".join(body.content.split())
        )
    c.last_message_at = now()
    question = Message(
        id=uuid.uuid4(),
        conversation_id=c.id,
        position=at,
        role="user",
        content=body.content,
        attachments=refs,
    )
    answer = Message(
        id=uuid.uuid4(), conversation_id=c.id, position=at + 1, role="assistant", content="", status="running"
    )
    if demo_mode:
        answer.model = demo.MODEL
    session.add_all([question, answer])
    turn = orchestrator.Turn(
        user_id=user.id,
        text=body.content,
        history=_history(past),
        project_id=c.project_id,
        project=project,
        skill_ids=skill_ids or None,
        discipline=discipline,
        disabled=off,
        previous=Route(skills=[s["id"] for s in last["skills"]], disciplines=[d["id"] for d in last["disciplines"]])
        if last
        else None,
        attachments=attachments,
        files=list(made.items()),
        earlier_sources="\n".join(m.sources for m in answers[-5:]),
        model=body.model,
        online=c.external_lookups if body.external_lookups is None else body.external_lookups,
        demo=demo_mode,
    )
    await session.commit()
    return question.id, answer.id, turn


# ---- running it


def sse(kind: str, data: Any) -> str:
    return f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


def start(user: User, answer_id: uuid.UUID, turn: orchestrator.Turn) -> asyncio.Queue:
    """Run the turn in a task of its own: closing the browser does not lose the answer."""
    queue: asyncio.Queue = asyncio.Queue()
    task = asyncio.create_task(_run(user, answer_id, turn, queue), name=f"turn-{answer_id}")
    _tasks[answer_id] = task
    task.add_done_callback(lambda _: _tasks.pop(answer_id, None))
    return queue


async def _watch(answer_id: uuid.UUID, task: asyncio.Task) -> None:
    """Show that the turn is alive. Stop it when any server process was asked to, or when its conversation is deleted."""
    while True:
        await asyncio.sleep(2)
        async with session_scope() as session:
            status = await session.scalar(
                update(Message).where(Message.id == answer_id).values(updated_at=func.now()).returning(Message.status)
            )
            await session.commit()
        if status != "running":
            task.cancel()
            return


async def _run(user: User, answer_id: uuid.UUID, turn: orchestrator.Turn, queue: asyncio.Queue) -> None:
    text, route, tools, result = "", None, [], None
    values: dict[str, Any]
    watcher = asyncio.create_task(_watch(answer_id, asyncio.current_task()))
    try:
        async with aclosing(demo.run(turn) if turn.demo else orchestrator.run(turn)) as events:
            async for e in events:
                if e.kind == "result":
                    result = e.data
                    continue
                if e.kind == "delta":
                    text += e.data["text"]
                elif e.kind == "route":
                    route = e.data
                elif e.data["status"] != "started":
                    tools.append(e.data)
                queue.put_nowait((e.kind, e.data))
        values = {"status": "complete", "content": result.text}
    except asyncio.CancelledError:
        values = {"status": "stopped", "content": text}
    except AppError as exc:
        # After a refusal the text written so far is not to be shown.
        values = {
            "status": "failed",
            "content": "" if exc.code == "ai_refused" else text,
            "error": {"code": exc.code, "message": exc.message, "details": exc.details},
        }
    except Exception:
        log.exception("assistant turn failed: message=%s", answer_id)
        values = {
            "status": "failed",
            "content": text,
            "error": {
                "code": "internal_error",
                "message": "Something went wrong while answering. Please try again.",
                "details": None,
            },
        }
    finally:
        watcher.cancel()
    try:
        final = await asyncio.shield(_store(user, answer_id, turn, values, route, tools, result))
        queue.put_nowait(
            ("error", {**values["error"], "message_id": str(answer_id)})
            if values["status"] == "failed"
            else ("done", final)
        )
    except Exception:
        log.exception("the answer could not be stored: message=%s", answer_id)
        queue.put_nowait(
            (
                "error",
                {
                    "code": "internal_error",
                    "message": "The answer could not be saved.",
                    "details": None,
                    "message_id": str(answer_id),
                },
            )
        )
    finally:
        queue.put_nowait(None)


async def _store(
    user: User,
    answer_id: uuid.UUID,
    turn: orchestrator.Turn,
    values: dict,
    route: dict | None,
    tools: list[dict],
    result: orchestrator.Result | None,
) -> dict | None:
    async with session_scope() as session:
        m = await session.get(Message, answer_id, with_for_update=True)
        if m is None:  # the conversation was deleted meanwhile
            return None
        for k, v in values.items():
            setattr(m, k, v)
        m.route, m.tools = route, tools
        if result:
            m.citations, m.model, m.sources = (
                result.citations,
                result.model,
                result.sources[-300_000:].replace("\x00", ""),
            )
            m.usage = (
                None
                if turn.demo
                else {
                    "cost_usd": float(result.cost_usd),
                    "input_tokens": result.input_tokens,
                    "cached_tokens": result.cached_tokens,
                    "output_tokens": result.output_tokens,
                }
            )
            warnings, room = list(result.warnings), ai_settings().chat_artifact_max_mb * 1024**2
            for path, data in result.files:
                room -= len(data)
                if room < 0 or len(path) > 300:
                    warnings.append(f"The file {path[:100]} was too large to keep.")
                    continue
                session.add(
                    ConversationFile(
                        conversation_id=m.conversation_id,
                        message_id=m.id,
                        path=path,
                        size=len(data),
                        data=data,
                    )
                )
            m.warnings = warnings
        await session.flush()
        if (
            values["status"] == "complete"
            and turn.project_id
            and not turn.demo
            and route
            and (len(route["skills"]) > 1 or route.get("literature"))
        ):
            try:
                await save_finding(session, user, m, turn.project_id)
            except NotFound:
                pass  # a supervisor may ask about a student's project, but not write into it
        await session.commit()
        await session.refresh(m)
        return (await messages_out(session, [m]))[0].model_dump(mode="json")


async def follow(question_id: uuid.UUID, answer_id: uuid.UUID, queue: asyncio.Queue) -> AsyncIterator[str]:
    """The events of a running turn, with a comment now and then so that proxies keep the connection open."""
    yield sse("start", {"user_message_id": str(question_id), "message_id": str(answer_id)})
    while True:
        try:
            item = await asyncio.wait_for(queue.get(), 15)
        except TimeoutError:
            yield ": still working\n\n"
            continue
        if item is None:
            return
        yield sse(*item)


async def stop(session: AsyncSession, conversation_id: uuid.UUID) -> bool:
    ids = list(
        await session.scalars(
            update(Message)
            .where(Message.conversation_id == conversation_id, Message.status == "running")
            .values(status="stopping")
            .returning(Message.id)
        )
    )
    await session.commit()
    for i in ids:
        if task := _tasks.get(i):
            task.cancel()
    return bool(ids)


async def save_finding(session: AsyncSession, user: User, message: Message, project_id: uuid.UUID) -> uuid.UUID:
    """Keep an answer among the project's findings, marked as written by the AI. The caller commits."""
    projects = load("projects", "models")
    if projects is None:
        raise NotConfigured("Projects")
    await get_project_for(user, project_id, session, write=True)
    if message.finding_id and await session.scalar(
        select(projects.Finding.id).where(
            projects.Finding.id == message.finding_id, projects.Finding.project_id == project_id
        )
    ):
        return message.finding_id
    title = next(
        (ln.lstrip("# ").strip() for ln in message.content.splitlines() if ln.startswith("#")), None
    ) or await session.scalar(select(Conversation.title).where(Conversation.id == message.conversation_id))
    f = projects.Finding(
        id=uuid.uuid4(),
        project_id=project_id,
        title=title[:300],
        content=message.content,
        kind="report",
        origin="ai",
        source_type="conversation",
        source_id=message.conversation_id,
        evidence=message.citations,
    )
    session.add(f)
    message.finding_id = f.id
    await session.flush()
    return f.id


MEDIA = {
    "md": "text/markdown; charset=utf-8",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
}


def export_file(c: Conversation, messages: list[MessageOut], author: User, kind: str) -> bytes:
    """Markdown, or Word and PDF through the renderer that the thesis export uses."""
    markdown = export_markdown(c, messages)
    if kind == "md":
        return markdown.encode()
    render = load("thesis", "export")
    if render is None:
        raise NotConfigured("Word and PDF export")
    body = markdown.split("\n", 2)[2]  # the title has a page of its own
    paper = render.Thesis(
        c.title, author.name, author.affiliation or "", "", [render.Section("Conversation", render.parse(body))]
    )
    if kind == "docx":
        return render.to_docx(paper)
    try:
        return render.to_pdf(paper)
    except AppError as exc:
        if exc.code == "pdf_characters_unsupported":
            exc.message = "The PDF font lacks some characters in this conversation. Export to Word instead, and save as PDF from there."
        raise


def export_markdown(c: Conversation, messages: list[MessageOut]) -> str:
    out = [
        f"# {c.title}",
        "",
        f"Exported from NexScholar on {now():%d %B %Y}. Answers were written by an AI assistant: check them against their sources, and follow your institution's rules on declaring AI use.",
    ]
    for m in messages:
        if not m.content:
            continue
        out += [
            "",
            "---",
            "",
            f"**{'Researcher' if m.role == 'user' else ('NexScholar demo reply (not AI output)' if m.demo else 'NexScholar (AI)')}**, {m.created_at:%Y-%m-%d %H:%M} UTC",
            "",
            m.content,
        ]
        if m.citations:
            out += [
                "",
                "References checked:",
                *(f"- https://doi.org/{x['doi']} ({x['status'].replace('_', ' ')})" for x in m.citations),
            ]
        if m.warnings:
            out += ["", "To check:", *(f"- {w}" for w in m.warnings)]
    return "\n".join(out) + "\n"
