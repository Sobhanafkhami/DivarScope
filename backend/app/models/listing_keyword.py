"""Many-to-many association between deduplicated listings and matched user keywords."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import DateTime, Float, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import BIGINT_PK, JSON_TYPE, Base, utcnow

if TYPE_CHECKING:
    from backend.app.models.keyword import Keyword
    from backend.app.models.listing import Listing


class ListingKeyword(Base):
    """Tracks every keyword that matched a listing, along with match type and relevance score."""

    __tablename__ = "listing_keywords"
    __table_args__ = (
        UniqueConstraint("listing_id", "keyword_id", name="uq_listing_keywords_listing_keyword"),
        Index("ix_listing_keywords_keyword_relevance", "keyword_id", "relevance_score"),
    )

    id: Mapped[int] = mapped_column(BIGINT_PK, primary_key=True, autoincrement=True)
    listing_id: Mapped[int] = mapped_column(
        BIGINT_PK,
        ForeignKey("listings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    keyword_id: Mapped[int] = mapped_column(
        BIGINT_PK,
        ForeignKey("keywords.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    job_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("collection_jobs.job_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    match_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default="search_result"
    )  # exact | partial | multi_token | search_result
    matched_in: Mapped[list[str]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    relevance_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)

    first_matched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    last_matched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    listing: Mapped["Listing"] = relationship("Listing", back_populates="keyword_links")
    keyword: Mapped["Keyword"] = relationship("Keyword")
