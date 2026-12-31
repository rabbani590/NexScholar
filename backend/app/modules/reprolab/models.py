import uuid

from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class ReproRecord(UUIDPk, Timestamps, Base):
    """One entry of a project's reproducibility record. `origin` says how far it can be trusted: measured here, stated by a person,
    or imported from the record that the plugin keeps on the researcher's computer."""

    __tablename__ = "repro_records"
    __table_args__ = (
        UniqueConstraint("project_id", "label"),
        CheckConstraint("kind in ('dataset','environment','experiment','repeat','scan')", name="kind"),
        CheckConstraint("origin in ('measured','stated','imported')", name="origin"),
    )
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(12))
    label: Mapped[str] = mapped_column(String(12))  # D1, E2, X3, C4, S5
    title: Mapped[str] = mapped_column(String(300))
    note: Mapped[str] = mapped_column(String(2000), default="", server_default="")
    origin: Mapped[str] = mapped_column(String(10))
    data: Mapped[dict] = mapped_column(default=dict)
    author_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    author_name: Mapped[str] = mapped_column(String(200))
