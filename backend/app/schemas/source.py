"""Schemas for multi-source registry, configuration, and health monitoring."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class SourceUpdateRequest(BaseModel):
    is_enabled: Optional[bool] = None
    config: Optional[dict[str, Any]] = None


class SourceRecentErrorOut(BaseModel):
    timestamp: str
    level: str
    event: str
    message: str
    job_id: Optional[str] = None


class SourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    display_name: str
    base_url: str
    is_enabled: bool
    capabilities: dict[str, Any] = Field(default_factory=dict)
    config: dict[str, Any] = Field(default_factory=dict)
    health_status: str = "unknown"
    last_health_check_at: Optional[datetime] = None
    last_error: Optional[str] = None
    total_listings: int = 0
    active_listings: int = 0
    total_tasks: int = 0
    error_logs_count: int = 0
    recent_errors: list[SourceRecentErrorOut] = Field(default_factory=list)


class SourceHealthOut(BaseModel):
    source_id: str
    healthy: bool
    status: str
    latency_ms: float
    message: str
    checked_at: datetime
