"""Research reports: built from analyses, papers and sourced claims, or from a finished text, and downloaded as Word or PDF."""  # noqa: E501

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from app.answers import Listed, says, shown
from app.deps import CurrentUser, PageDep, PremiumUser, SessionDep, get_project_for
from app.modules.documents.errors import ResearchError
from app.modules.documents.router import attachment
from app.modules.documents.storage import storage
from app.modules.documents.validation import MEDIA, safe_name
from app.ratelimit import rate_limit

from . import service
from .models import Report

router = APIRouter(prefix="/reports", tags=["reports"])
Line = Annotated[str, Field(max_length=20_000)]


class SourceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doi: str | None = None
    document: str | None = None
    url: str | None = None
    archive: str | None = None
    dataset_sha256: str | None = None
    test: str | None = None
    page: int | str | None = None
    section: str | None = None


class ClaimIn(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    type: Literal["evidence", "interpretation", "assumption", "suggestion"]
    text: Line
    source: SourceIn | None = Field(None, description="Needed for evidence")
    based_on: list[str] = Field(default=[], description="For an interpretation: the ids of its evidence")


class TableIn(BaseModel):
    caption: str | None = Field(None, max_length=1000)
    columns: list[Annotated[str, Field(max_length=300)]] = Field(min_length=1, max_length=20)
    rows: list[list[str | int | float | None]] = Field(max_length=1000)


class SectionIn(BaseModel):
    heading: str = Field(min_length=1, max_length=300)
    paragraphs: list[Line] = Field(default=[], max_length=300)
    claims: list[str] = Field(default=[], description="Ids of claims to print here")
    table: TableIn | None = None


class ReportIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    project_id: uuid.UUID | None = None
    author: str | None = Field(None, max_length=300)
    markdown: str | None = Field(
        None,
        max_length=1_000_000,
        description="A finished text, exported as it is. Use the other fields for a report whose numbers are checked for a source.",  # noqa: E501
    )
    origin: Literal["researcher", "ai"] = Field(
        "researcher", description="Who wrote the markdown. AI text is labelled as an unverified draft."
    )
    sections: list[SectionIn] = Field(default=[], max_length=100)
    claims: list[ClaimIn] = Field(default=[], max_length=1000)
    run_ids: list[uuid.UUID] = Field(default=[], max_length=30, description="Statistical analyses to include")
    document_ids: list[uuid.UUID] = Field(default=[], max_length=50, description="Papers to list in a draft matrix")
    paper_ids: list[uuid.UUID] = Field(default=[], max_length=500, description="Saved papers for the reference list")
    reference_style: Literal["apa", "ieee", "harvard", "mla", "chicago", "vancouver"] = "apa"


class ReportSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID | None
    title: str
    kind: str
    origin: str
    created_at: datetime


class ReportOut(ReportSummary):
    markdown: str
    sources: shown(dict[str, Any], dict[str, list[uuid.UUID]])
    warnings: shown(list, list[str])
    formats: list[str]
    pdf_problem: str | None


def _out(r: Report) -> ReportOut:
    return ReportOut(**{k: getattr(r, k) for k in ReportOut.model_fields if k != "formats"}, formats=sorted(r.files))


@router.post("", status_code=201, response_model=ReportOut, dependencies=[Depends(rate_limit("reports", 20, 60))])
async def create(body: ReportIn, user: PremiumUser, session: SessionDep):
    """A numeric result in a paragraph without a source is refused. Put it into claims with its source."""
    if len({c.id for c in body.claims}) < len(body.claims):
        raise ResearchError("invalid_input", "Every claim needs its own id.")
    row = await service.create(
        session,
        user,
        title=body.title,
        project_id=body.project_id,
        author=body.author,
        markdown=body.markdown,
        origin=body.origin,
        sections=[s.model_dump(exclude_none=True) for s in body.sections],
        claims=[c.model_dump(exclude_none=True) for c in body.claims],
        run_ids=body.run_ids,
        document_ids=body.document_ids,
        paper_ids=body.paper_ids,
        style=body.reference_style,
    )
    await session.commit()
    await session.refresh(row)
    return _out(row)


@router.get("", responses=says(Listed[ReportSummary]))
async def list_reports(user: CurrentUser, session: SessionDep, page: PageDep, project_id: uuid.UUID | None = None):
    if project_id:
        await get_project_for(user, project_id, session)
    where = Report.project_id == project_id if project_id else Report.owner_id == user.id
    rows = await session.scalars(
        select(Report).where(where).order_by(Report.created_at.desc(), Report.id).limit(page.limit).offset(page.offset)
    )
    return {
        "items": [ReportSummary.model_validate(r) for r in rows],
        "total": await session.scalar(select(func.count()).select_from(Report).where(where)),
    }


@router.get("/{report_id}", response_model=ReportOut)
async def get_report(report_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    return _out(await service.get_report(session, user, report_id))


@router.get("/{report_id}/download", response_class=Response)
async def download(
    report_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
    format: Literal["docx", "pdf", "md"] = "docx",
):
    r = await service.get_report(session, user, report_id)
    if format == "pdf" and "pdf" not in r.files:
        raise ResearchError("pdf_not_possible", r.pdf_problem or "This report has no PDF version.")
    data = r.markdown.encode() if format == "md" else await storage().get(r.files[format])
    return Response(
        data,
        media_type=MEDIA["." + format],
        headers=attachment(f"{safe_name(r.title.replace('/', '-'))[:120]}.{format}"),
    )


@router.delete("/{report_id}", status_code=204)
async def delete_report(report_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    await service.delete_report(session, await service.get_report(session, user, report_id, write=True))
    await session.commit()
