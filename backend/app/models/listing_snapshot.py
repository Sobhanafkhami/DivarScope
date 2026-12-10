"""Append-only historical snapshots tracking meaningful changes to listings."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any, Optional

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import BIGINT_PK, JSON_TYPE, Base, utcnow

if TYPE_CHECKING:
    from backend.app.models.listing import Listing


class ListingSnapshot(Base):
    """Stores an immutable historical snapshot whenever a listing is first seen or meaningfully changes."""

    __tablename__ = "listing_snapshots"
    __table_args__ = (
        Index("ix_snapshots_listing_observed", "listing_id", "observed_at"),
        Index("ix_snapshots_listing_version", "listing_id", "snapshot_version"),
    )

    id: Mapped[int] = mapped_column(BIGINT_PK, primary_key=True, autoincrement=True)
    listing_id: Mapped[int] = mapped_column(
        BIGINT_PK,
        ForeignKey("listings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    job_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("collection_jobs.job_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    snapshot_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    title: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    price_amount: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    price_raw: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    price_currency: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    attributes: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)

    changed_fields: Mapped[list[str]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    change_summary: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )

    listing: Mapped["Listing"] = relationship("Listing", back_populates="snapshots")
