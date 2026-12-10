"""Schemas for domain-independent dataset export preview and generation."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

ExportFormat = Literal["csv", "json", "parquet"]
ExportTier = Literal["raw", "cleaned", "complete"]


class ExportRequest(BaseModel):
    format: ExportFormat = "csv"
    tier: ExportTier = "cleaned"
    keyword_ids: list[int] = Field(default_factory=list)
    job_id: Optional[str] = None
    source_codes: list[str] = Field(default_factory=list)
    category: Optional[str] = None
    city: Optional[str] = None
    location: Optional[str] = None
    status: Optional[str] = None
    min_price: Optional[int] = Field(default=None, ge=0)
    max_price: Optional[int] = Field(default=None, ge=0)
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    include_history: bool = False
    flatten_attributes: bool = False
    include_contacts: bool = False


class ColumnMissingStat(BaseModel):
    column: str
    missing_count: int
    missing_percent: float


class ExportPreviewOut(BaseModel):
    format: str
    tier: str
    row_count: int
    columns: list[str] = Field(default_factory=list)
    missing_value_stats: list[ColumnMissingStat] = Field(default_factory=list)
    estimated_file_size_bytes: int = 0
    sample_rows: list[dict[str, Any]] = Field(default_factory=list)
