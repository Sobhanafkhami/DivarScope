"""Schemas for crawler job control, per-source/keyword task progress, and logs."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class CrawlerStartRequest(BaseModel):
    keywords: list[str] = Field(default_factory=list)
    keyword_ids: list[int] = Field(default_factory=list)
    source_ids: list[str] = Field(default_factory=list)
    all_enabled_sources: bool = False
    cities: list[str] = Field(default_factory=list)
    max_pages: int = Field(default=5, ge=1, le=25)
    limit_per_keyword: int = Field(default=50, ge=1, le=500)
    request_delay_sec: float = Field(default=3.5, ge=0.0, le=120.0)
    concurrency: int = Field(default=1, ge=1, le=4)
    match_mode: Literal["exact", "partial", "multi_token"] = "partial"
    name: Optional[str] = Field(default=None, max_length=255)
    collect_phone_numbers: bool = False
    max_contact_fetches: int = Field(default=10, ge=1, le=200)
    contact_delay_sec: float = Field(default=5.0, ge=4.0, le=120.0)


class CrawlerActionRequest(BaseModel):
    job_id: Optional[str] = None


class JobTaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: str
    keyword_id: int
    keyword_text: Optional[str] = None
    source_code: str
    status: str
    stop_reason: Optional[str] = None
    pages_processed: int = 0
    listings_discovered: int = 0
    listings_saved: int = 0
    listings_updated: int = 0
    duplicates_count: int = 0
    error_count: int = 0
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    job_id: str
    name: Optional[str] = None
    trigger_type: str
    status: str
    stop_reason: Optional[str] = None
    source_ids: list[str] = Field(default_factory=list)
    config_json: dict[str, Any] = Field(default_factory=dict)
    pages_processed: int = 0
    listings_discovered: int = 0
    listings_saved: int = 0
    listings_updated: int = 0
    duplicates_count: int = 0
    error_count: int = 0
    progress_percent: float = 0.0
    active_source: Optional[str] = None
    active_keyword: Optional[str] = None
    last_request_status: Optional[str] = None
    last_successful_request_at: Optional[datetime] = None
    started_at: datetime
    finished_at: Optional[datetime] = None
    tasks: list[JobTaskOut] = Field(default_factory=list)


class CollectionLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: Optional[str] = None
    source_code: Optional[str] = None
    keyword_id: Optional[int] = None
    level: str
    event: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime


class SchedulerStatusOut(BaseModel):
    is_running: bool
    last_tick_at: Optional[datetime] = None
    scheduled_keywords_count: int = 0


class CrawlerStatusOut(BaseModel):
    is_running: bool
    worker_state: str
    active_job_ids: list[str] = Field(default_factory=list)
    active_jobs: list[JobOut] = Field(default_factory=list)
    latest_job: Optional[JobOut] = None
    scheduler: SchedulerStatusOut
    recent_logs: list[CollectionLogOut] = Field(default_factory=list)
