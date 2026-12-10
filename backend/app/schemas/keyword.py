"""Schemas for universal keyword CRUD, matching modes, and recurring scheduling."""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

MatchMode = Literal["exact", "partial", "multi_token"]


class KeywordCreateRequest(BaseModel):
    original_keyword: str = Field(..., min_length=1, max_length=255)
    match_mode: MatchMode = "partial"
    is_enabled: bool = True
    schedule_enabled: bool = False
    schedule_interval_minutes: Optional[int] = Field(default=None, ge=5, le=10080)
    preferred_sources: list[str] = Field(default_factory=list)
    cities: list[str] = Field(default_factory=list)
    max_pages: int = Field(default=5, ge=1, le=25)

    @field_validator("original_keyword")
    @classmethod
    def strip_keyword(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Keyword cannot be empty.")
        return cleaned


class KeywordUpdateRequest(BaseModel):
    original_keyword: Optional[str] = Field(default=None, min_length=1, max_length=255)
    match_mode: Optional[MatchMode] = None
    is_enabled: Optional[bool] = None
    schedule_enabled: Optional[bool] = None
    schedule_interval_minutes: Optional[int] = Field(default=None, ge=5, le=10080)
    preferred_sources: Optional[list[str]] = None
    cities: Optional[list[str]] = None
    max_pages: Optional[int] = Field(default=None, ge=1, le=25)


class KeywordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    original_keyword: str
    normalized_keyword: str
    match_mode: str
    is_enabled: bool
    schedule_enabled: bool
    schedule_interval_minutes: Optional[int] = None
    next_run_at: Optional[datetime] = None
    last_run_at: Optional[datetime] = None
    last_success_at: Optional[datetime] = None
    last_status: Optional[str] = None
    last_error: Optional[str] = None
    discovered_count: int = 0
    saved_count: int = 0
    linked_listings_count: int = 0
    preferred_sources: list[str] = Field(default_factory=list)
    cities: list[str] = Field(default_factory=list)
    max_pages: int = 5
    created_at: datetime
    updated_at: datetime
