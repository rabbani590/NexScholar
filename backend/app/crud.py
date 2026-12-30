"""Small helpers shared by list and edit endpoints."""

from pydantic import BaseModel
from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import Page
from app.errors import AppError


async def paged(session: AsyncSession, query: Select, page: Page) -> dict:
    total = await session.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    rows = await session.scalars(query.limit(page.limit).offset(page.offset))
    return {"items": list(rows), "total": total or 0}


def apply_changes(row, data: BaseModel) -> set[str]:
    """Copy the fields the client sent; returns the names that really changed."""
    changed = set()
    for key, value in data.model_dump(exclude_unset=True).items():
        if value is None and not row.__table__.columns[key].nullable:
            raise AppError(422, "validation_error", "Some fields are not valid.",
                           [{"field": key, "message": "This field cannot be empty."}])
        if getattr(row, key) != value:
            setattr(row, key, value)
            changed.add(key)
    return changed
