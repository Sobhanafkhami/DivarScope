"""Schemas for dashboard overview, keyword analytics, category distribution, and data quality."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class TrendPointOut(BaseModel):
    date: str
    count: int


class TopKeywordPointOut(BaseModel):
    keyword_id: int
    keyword: str
    listings_count: int
    avg_relevance: float = 0.0
    last_status: Optional[str] = None


class CategoryDistributionOut(BaseModel):
    category: str
    count: int
    avg_price: Optional[float] = None


class SourceDistributionOut(BaseModel):
    source_code: str
    display_name: str
    listings_count: int
    health_status: str
    is_enabled: bool


class RecentActivityOut(BaseModel):
    job_id: str
    name: Optional[str] = None
    status: str
    source_ids: list[str] = Field(default_factory=list)
    listings_discovered: int = 0
    listings_saved: int = 0
    started_at: datetime
    finished_at: Optional[datetime] = None


class DashboardStatsOut(BaseModel):
    total_listings: int = 0
    valid_listings: int = 0
    listings_today: int = 0
    total_keywords: int = 0
    active_keywords: int = 0
    running_jobs: int = 0
    completed_jobs: int = 0
    failed_jobs: int = 0
    total_jobs: int = 0
    total_snapshots: int = 0
    changed_listings_count: int = 0
    worker_state: str = "idle"
    collection_trends: list[TrendPointOut] = Field(default_factory=list)
    top_keywords: list[TopKeywordPointOut] = Field(default_factory=list)
    category_distribution: list[CategoryDistributionOut] = Field(default_factory=list)
    source_distribution: list[SourceDistributionOut] = Field(default_factory=list)
    recent_activity: list[RecentActivityOut] = Field(default_factory=list)


class KeywordStatOut(BaseModel):
    keyword_id: int
    original_keyword: str
    normalized_keyword: str
    is_enabled: bool
    schedule_enabled: bool
    listings_count: int
    discovered_count: int
    saved_count: int
    avg_price: Optional[float] = None
    avg_relevance: float = 0.0
    last_status: Optional[str] = None
    last_success_at: Optional[datetime] = None


class CategoryStatOut(BaseModel):
    category: str
    subcategories_count: int
    listings_count: int
    avg_price: Optional[float] = None
    min_price: Optional[int] = None
    max_price: Optional[int] = None


class QualityReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: Optional[str] = None
    source_code: Optional[str] = None
    total_records: int
    valid_records: int
    flagged_records: int
    missing_title_count: int
    missing_price_count: int
    missing_location_count: int
    missing_category_count: int
    missing_attributes_count: int
    ambiguous_currency_count: int
    duplicate_associations_count: int
    average_quality_score: float
    flag_breakdown: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class DataQualityOverviewOut(BaseModel):
    live_summary: dict[str, Any]
    recent_reports: list[QualityReportOut] = Field(default_factory=list)
    flagged_listings: list[dict[str, Any]] = Field(default_factory=list)
    flagged_total: int = 0
