import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class Proposal(UUIDPk, Timestamps, Base):
    __tablename__ = "proposals"
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(500))
    discipline: Mapped[str] = mapped_column(String(40))
    approach: Mapped[str] = mapped_column(String(20), default="quantitative")
    citation_style: Mapped[str] = mapped_column(String(20), default="apa", server_default="apa")
    currency: Mapped[str] = mapped_column(String(3), default="USD", server_default="USD")
    budget: Mapped[list] = mapped_column(default=list)  # [{item, category, quantity, unit_cost, reason}]; costs are text decimals


class ProposalSection(UUIDPk, Timestamps, Base):
    __tablename__ = "proposal_sections"
    __table_args__ = (UniqueConstraint("proposal_id", "key"), CheckConstraint("status in ('empty','draft','ready')", name="status"))
    proposal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("proposals.id", ondelete="CASCADE"), index=True)
    key: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(200))
    position: Mapped[int]
    included: Mapped[bool] = mapped_column(default=True, server_default="true")
    guidance: Mapped[str] = mapped_column(Text, default="")
    content: Mapped[str] = mapped_column(Text, default="", server_default="")
    status: Mapped[str] = mapped_column(String(8), default="empty", server_default="empty")
    revision: Mapped[int] = mapped_column(default=1, server_default="1")
    ai_assisted: Mapped[bool] = mapped_column(default=False, server_default="false")
    evidence: Mapped[list] = mapped_column(default=list)  # what the text was built from: gaps with passages, references
    suggestion: Mapped[dict | None]  # AI text that waits for the researcher


class ProposalVersion(UUIDPk, Timestamps, Base):
    __tablename__ = "proposal_versions"
    __table_args__ = (UniqueConstraint("proposal_id", "number"),)
    proposal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("proposals.id", ondelete="CASCADE"), index=True)
    number: Mapped[int]
    note: Mapped[str] = mapped_column(String(300), default="")
    author_name: Mapped[str] = mapped_column(String(200), default="")
    title: Mapped[str] = mapped_column(String(500))
    sections: Mapped[dict] = mapped_column(default=dict)  # key: {title, content, included, ai_assisted}
    budget: Mapped[list] = mapped_column(default=list)
    saved_at: Mapped[datetime]
