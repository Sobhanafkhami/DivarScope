"""Pydantic v2 schemas for Divar account authentication, contact lookup, and capped contact queue."""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class DivarAuthStatusOut(BaseModel):
    authenticated: bool
    status: str  # logged_out | otp_pending | authenticated | expired | rate_limited
    auth_method: Optional[str] = None
    phone_masked: Optional[str] = None
    token_preview: Optional[str] = None
    has_device_id: bool = False
    has_pending_otp: bool = False
    has_refresh_token: bool = False
    token_expires_at: Optional[datetime] = None
    is_token_expired: bool = False
    daily_quota_limit: int = 200
    daily_fetches_used: int = 0
    daily_quota_remaining: int = 200
    quota_reset_date: Optional[str] = None
    total_fetches: int = 0
    last_verified_at: Optional[datetime] = None
    last_fetch_at: Optional[datetime] = None
    status_message: Optional[str] = None
    updated_at: datetime


class DivarAuthActionOut(BaseModel):
    ok: bool
    status: str
    message: str
    session: DivarAuthStatusOut


class DivarOtpRequestIn(BaseModel):
    phone: str = Field(..., min_length=10, max_length=20, description="Iranian mobile number (e.g. 09123456789)")
    method: Literal["SMS", "CALL", "BALE"] = Field(default="SMS")


class DivarOtpResendIn(BaseModel):
    method: Literal["SMS", "CALL", "BALE"] = Field(default="SMS")


class DivarOtpConfirmIn(BaseModel):
    phone: str = Field(..., min_length=10, max_length=20)
    code: str = Field(..., min_length=4, max_length=10)
    method: Literal["SMS", "CALL", "BALE"] = Field(default="SMS")


class DivarTokenImportIn(BaseModel):
    token_input: str = Field(
        ...,
        min_length=20,
        max_length=8192,
        description="Divar JWT 'token' cookie value, full browser Cookie header, or cURL snippet.",
    )
    phone_hint: Optional[str] = Field(default=None, max_length=20)


class DivarAuthSettingsIn(BaseModel):
    daily_quota_limit: int = Field(..., ge=1, le=200)


class ListingContactFetchResponse(BaseModel):
    listing_id: int
    external_id: str
    ok: bool
    contact_status: str
    contact_phone: Optional[str] = None
    contact_fetched_at: Optional[datetime] = None
    already_cached: bool = False
    message: str
    daily_fetches_used: int = 0
    daily_quota_limit: int = 200
    daily_quota_remaining: int = 200


class ContactQueueRequest(BaseModel):
    """Universal category-agnostic request payload for previewing or starting a contact lookup queue."""

    mode: Literal["all_unfetched", "filtered"] = Field(default="all_unfetched")
    max_items: int = Field(default=10, ge=1, le=200)
    delay_sec: float = Field(default=15.0, ge=4.0, le=120.0)
    skip_unavailable: bool = Field(default=True)
    # Universal filters (used when mode == "filtered")
    search: Optional[str] = Field(default=None, max_length=120)
    keyword_id: Optional[int] = Field(default=None, ge=1)
    category: Optional[str] = Field(default=None, max_length=120)
    city: Optional[str] = Field(default=None, max_length=100)
    location: Optional[str] = Field(default=None, max_length=120)
    min_price: Optional[int] = Field(default=None, ge=0)
    max_price: Optional[int] = Field(default=None, ge=0)
    is_valid: Optional[bool] = Field(default=None)


class ContactQueueSampleItem(BaseModel):
    id: int
    external_id: str
    title: Optional[str] = None
    category: Optional[str] = None
    city: Optional[str] = None
    location: Optional[str] = None
    price_amount: Optional[int] = None


class ContactQueuePreviewResponse(BaseModel):
    mode: str
    authenticated: bool
    matched_total: int
    requested_max_items: int
    daily_quota_remaining: int
    daily_quota_limit: int
    effective_queue_size: int
    delay_sec: float
    estimated_duration_sec: float
    sample_listings: list[ContactQueueSampleItem] = Field(default_factory=list)


class ContactQueueEventOut(BaseModel):
    timestamp: datetime
    level: str
    event: str
    message: str
    listing_id: Optional[int] = None
    external_id: Optional[str] = None
    contact_phone: Optional[str] = None


class ContactQueueStatusResponse(BaseModel):
    is_running: bool
    queue_id: Optional[str] = None
    mode: str = "all_unfetched"
    status: str = "idle"
    stop_reason: Optional[str] = None
    delay_sec: float = 15.0
    matched_total: int = 0
    queued_total: int = 0
    processed: int = 0
    fetched: int = 0
    unavailable: int = 0
    errors: int = 0
    progress_percent: float = 0.0
    current_listing_id: Optional[int] = None
    current_external_id: Optional[str] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    daily_fetches_used: int = 0
    daily_quota_limit: int = 200
    daily_quota_remaining: int = 200
    recent_events: list[ContactQueueEventOut] = Field(default_factory=list)


class ContactQueueActionResponse(BaseModel):
    queue_id: str
    status: str
    message: str
