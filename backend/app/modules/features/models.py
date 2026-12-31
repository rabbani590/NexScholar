import uuid

from sqlalchemy import ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class FeatureUse(UUIDPk, Timestamps, Base):
    """One counted use of a research feature. The monthly quotas are sums over these rows."""

    __tablename__ = "feature_uses"
    __table_args__ = (Index(None, "user_id", "feature", "created_at"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    feature: Mapped[str] = mapped_column(String(40))
    units: Mapped[int] = mapped_column(default=1)
