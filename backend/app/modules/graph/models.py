from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class ResearchGraph(UUIDPk, Timestamps, Base):
    __tablename__ = "research_graphs"

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    collection_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("paper_collections.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    topic: Mapped[str] = mapped_column(String(500), default="", server_default="")
    analysis: Mapped[dict] = mapped_column(default=dict, server_default="{}")
    notes: Mapped[list] = mapped_column(default=list, server_default="[]")
    built_at: Mapped[datetime | None]


class GraphNode(UUIDPk, Base):
    __tablename__ = "research_graph_nodes"
    __table_args__ = (UniqueConstraint("graph_id", "key"),)

    graph_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("research_graphs.id", ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(String(600))
    type: Mapped[str] = mapped_column(String(20))
    label: Mapped[str] = mapped_column(Text)
    year: Mapped[int | None]
    degree: Mapped[int] = mapped_column(default=0)
    x: Mapped[float] = mapped_column(default=0.0)
    y: Mapped[float] = mapped_column(default=0.0)
    data: Mapped[dict] = mapped_column(default=dict)


class GraphRelation(UUIDPk, Base):
    """A link between two nodes. ``evidenced`` ones name where they come from; the rest are marked as inferred."""

    __tablename__ = "research_graph_relations"
    __table_args__ = (
        CheckConstraint("standing in ('evidenced','inferred')", name="standing"),
        CheckConstraint("standing = 'inferred' or source <> ''", name="traceable"),
        Index(None, "graph_id", "type"),
    )

    graph_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("research_graphs.id", ondelete="CASCADE"))
    from_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("research_graph_nodes.id", ondelete="CASCADE"), index=True)
    to_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("research_graph_nodes.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(30))
    standing: Mapped[str] = mapped_column(String(16))
    origin: Mapped[str] = mapped_column(String(16))  # metadata | service | reader | draft | ai | computed
    source: Mapped[str] = mapped_column(String(600), default="")  # DOI, service address or record id
    page: Mapped[str | None] = mapped_column(String(20))
    quote: Mapped[str | None] = mapped_column(Text)
    basis: Mapped[str | None] = mapped_column(Text)  # why it was inferred
