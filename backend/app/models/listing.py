"""Generic category-agnostic ORM model for classified advertisements across any source."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any, Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import BIGINT_PK, JSON_TYPE, Base, utcnow

if TYPE_CHECKING:
    from backend.app.models.listing_keyword import ListingKeyword
    from backend.app.models.listing_snapshot import ListingSnapshot


class Listing(Base):
    """Stores normalized common fields, dynamic JSONB attributes, and raw payloads for any ad."""

    __tablename__ = "listings"
    __table_args__ = (
        UniqueConstraint("source_id", "external_id", name="uq_listings_source_external_id"),
        Index("ix_listings_source_code_status", "source_code", "status"),
        Index("ix_listings_category_subcategory", "category", "subcategory"),
        Index("ix_listings_city_location", "city", "location"),
        Index("ix_listings_price_status", "price_amount", "status"),
        Index("ix_listings_seen_timestamps", "first_seen_at", "last_seen_at"),
        Index("ix_listings_valid_quality", "is_valid", "quality_score"),
        Index("ix_listings_attributes_gin", "attributes", postgresql_using="gin"),
    )

    id: Mapped[int] = mapped_column(BIGINT_PK, primary_key=True, autoincrement=True)

    # Source-aware identity
    source_id: Mapped[int] = mapped_column(
        BIGINT_PK,
        ForeignKey("sources.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    source_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    external_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    canonical_url: Mapped[str] = mapped_column(String(1024), nullable=False)

    # Generic textual fields
    title: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    normalized_title: Mapped[Optional[str]] = mapped_column(String(512), nullable=True, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    normalized_description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Generic categorization (nullable, dynamically discovered)
    category: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    subcategory: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)

    # Universal location fields
    city: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    location: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Pricing (raw and normalized strictly separate; never fabricated)
    price_amount: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True, index=True)
    price_raw: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    price_currency: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    price_type: Mapped[Optional[str]] = mapped_column(String(32), nullable=True, index=True)

    # Public metadata & dynamic JSONB payload
    seller_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    attributes: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    images: Mapped[list[dict[str, Any]]] = mapped_column(JSON_TYPE, nullable=False, default=list)

    # Authenticated Seller Contact (opt-in, strictly rate-limited & count-capped)
    contact_phone: Mapped[Optional[str]] = mapped_column(String(32), nullable=True, index=True)
    contact_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    contact_fetched_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Lifecycle timestamps
    published_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )
    last_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )

    # Status, change detection, quality & preserved raw source payload
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active", index=True)
    raw_payload: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    quality_score: Mapped[float] = mapped_column(Float, nullable=False, default=1.0, index=True)
    quality_flags: Mapped[list[str]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    is_valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    observation_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    last_job_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("collection_jobs.job_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )

    snapshots: Mapped[list["ListingSnapshot"]] = relationship(
        "ListingSnapshot",
        back_populates="listing",
        cascade="all, delete-orphan",
        order_by="ListingSnapshot.observed_at.desc()",
    )
    keyword_links: Mapped[list["ListingKeyword"]] = relationship(
        "ListingKeyword",
        back_populates="listing",
        cascade="all, delete-orphan",
    )
