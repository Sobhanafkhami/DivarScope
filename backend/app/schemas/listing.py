"""Schemas for universal listings, dynamic attributes, matched keywords, and historical snapshots."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class MatchedKeywordOut(BaseModel):
    keyword_id: int
    original_keyword: str
    normalized_keyword: str
    match_type: str
    matched_in: list[str] = Field(default_factory=list)
    relevance_score: float


class ListingSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source_id: int
    source_code: str
    external_id: str
    canonical_url: str
    title: Optional[str] = None
    category: Optional[str] = None
    subcategory: Optional[str] = None
    city: Optional[str] = None
    location: Optional[str] = None
    price_amount: Optional[int] = None
    price_raw: Optional[str] = None
    price_currency: Optional[str] = None
    price_type: Optional[str] = None
    seller_type: Optional[str] = None
    contact_phone: Optional[str] = None
    contact_status: Optional[str] = None
    contact_fetched_at: Optional[datetime] = None
    status: str = "active"
    quality_score: float = 1.0
    quality_flags: list[str] = Field(default_factory=list)
    is_valid: bool = True
    observation_count: int = 1
    attributes_count: int = 0
    images_count: int = 0
    published_at: Optional[datetime] = None
    first_seen_at: datetime
    last_seen_at: datetime
    last_updated_at: datetime
    matched_keywords: list[MatchedKeywordOut] = Field(default_factory=list)


class ListingDetailOut(ListingSummaryOut):
    description: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    attributes: dict[str, Any] = Field(default_factory=dict)
    images: list[dict[str, Any]] = Field(default_factory=list)
    raw_payload: dict[str, Any] = Field(default_factory=dict)
    content_hash: str
    updated_at: Optional[datetime] = None
    snapshots_count: int = 1


class ListingSnapshotOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    listing_id: int
    job_id: Optional[str] = None
    snapshot_version: int
    title: Optional[str] = None
    description: Optional[str] = None
    price_amount: Optional[int] = None
    price_raw: Optional[str] = None
    price_currency: Optional[str] = None
    status: str
    attributes: dict[str, Any] = Field(default_factory=dict)
    content_hash: str
    changed_fields: list[str] = Field(default_factory=list)
    change_summary: dict[str, Any] = Field(default_factory=dict)
    observed_at: datetime


class RecentChangeOut(BaseModel):
    snapshot_id: int
    listing_id: int
    source_code: str
    external_id: str
    title: Optional[str] = None
    canonical_url: str
    snapshot_version: int
    price_amount: Optional[int] = None
    status: str
    changed_fields: list[str] = Field(default_factory=list)
    change_summary: dict[str, Any] = Field(default_factory=dict)
    observed_at: datetime


class PaginatedListingsOut(BaseModel):
    total: int
    page: int
    page_size: int
    total_pages: int
    items: list[ListingSummaryOut] = Field(default_factory=list)
