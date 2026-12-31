import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class TeamRun(UUIDPk, Timestamps, Base):
    """One objective given to the research team."""

    __tablename__ = "team_runs"
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    collection_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("paper_collections.id", ondelete="SET NULL"))
    objective: Mapped[str] = mapped_column(Text)
    agents: Mapped[list] = mapped_column(default=list, server_default="[]")  # chosen by hand; empty: the coordinator picks
    options: Mapped[dict] = mapped_column(default=dict, server_default="{}")  # documents, include_thesis, online
    understanding: Mapped[str] = mapped_column(Text, default="", server_default="")
    conflicts: Mapped[list] = mapped_column(default=list, server_default="[]")
    gaps: Mapped[list] = mapped_column(default=list, server_default="[]")  # what the objective asked and nobody answered
    report: Mapped[str] = mapped_column(Text, default="", server_default="")
    report_warnings: Mapped[list] = mapped_column(default=list, server_default="[]")
    model: Mapped[str] = mapped_column(String(100), default="", server_default="")
    finished_at: Mapped[datetime | None]


class TeamTask(UUIDPk, Timestamps, Base):
    """What one agent was asked, what it handed over, and what it cost."""

    __tablename__ = "team_tasks"
    __table_args__ = (
        UniqueConstraint("run_id", "number"),
        CheckConstraint("status in ('waiting','running','done','failed','skipped')", name="status"),
    )
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("team_runs.id", ondelete="CASCADE"), index=True)
    number: Mapped[int]
    agent: Mapped[str] = mapped_column(String(40))
    task: Mapped[str] = mapped_column(Text)
    needs: Mapped[list] = mapped_column(default=list, server_default="[]")  # numbers of earlier tasks
    status: Mapped[str] = mapped_column(String(10), default="waiting", server_default="waiting")
    output: Mapped[str] = mapped_column(Text, default="", server_default="")
    handoff: Mapped[dict | None]
    citations: Mapped[list] = mapped_column(default=list, server_default="[]")
    warnings: Mapped[list] = mapped_column(default=list, server_default="[]")
    tools: Mapped[list] = mapped_column(default=list, server_default="[]")
    sources: Mapped[str] = mapped_column(Text, default="", server_default="", deferred=True)
    error: Mapped[dict | None]
    model: Mapped[str] = mapped_column(String(100), default="", server_default="")
    tokens: Mapped[int] = mapped_column(default=0, server_default="0")
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), default=Decimal(0), server_default="0")
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
