"""Project functions for other modules."""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import get_project_for
from app.models import User
from app.modules.projects.models import Finding, Reference


async def save_result(session: AsyncSession, user: User, project_id: uuid.UUID, title: str, body: str,
                      source: str | dict[str, Any] | None = None, *, kind: str = "report",
                      origin: str = "ai", evidence: list | None = None) -> Finding:
    """Add a result to a project the user owns (404 otherwise). The caller commits.

    ``source`` is a type name such as "conversation", or {"type": ..., "id": ...}.
    ``origin`` is "ai" or "computation", so that it is never mistaken for the researcher's own finding.
    """
    project = await get_project_for(user, project_id, session, write=True)
    ref = source if isinstance(source, dict) else {"type": source}
    source_id = ref.get("id")
    row = Finding(project_id=project.id, title=title[:300], content=body, kind=kind, origin=origin,
                  source_type=(ref.get("type") or None) and str(ref["type"])[:40],
                  source_id=uuid.UUID(str(source_id)) if source_id else None, evidence=evidence or [])
    session.add(row)
    await session.flush()
    return row


def to_record(ref: Reference) -> dict:
    """The engine's reference record (engine/schemas/reference.schema.json)."""
    return {
        "id": str(ref.id), "type": ref.ref_type, "title": ref.title, "authors": ref.authors,
        "editors": ref.editors, "year": ref.year, "container": ref.venue or None,
        "volume": ref.volume or None, "issue": ref.issue or None, "pages": ref.pages or None,
        "publisher": ref.publisher or None, "place": ref.place or None,
        "institution": ref.institution or None, "edition": ref.edition or None, "isbn": ref.isbn or None,
        "doi": ref.doi or None, "url": ref.url or None,
        "accessed": ref.retrieved_at.date().isoformat() if ref.retrieved_at else None,
    }


async def reference_records(session: AsyncSession, project_id: uuid.UUID) -> list[dict]:
    rows = await session.scalars(select(Reference).where(Reference.project_id == project_id)
                                 .order_by(Reference.created_at, Reference.id))
    return [to_record(r) for r in rows]
