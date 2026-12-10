"""Standardized abstract SourceAdapter contract and domain-agnostic crawler DTOs."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Optional


class CrawlerError(Exception):
    """Base crawler error."""


class AccessRestrictedError(CrawlerError):
    """Raised immediately on HTTP 401/403/429, CAPTCHA, or upstream access restriction."""


class RobotsDisallowedError(CrawlerError):
    """Raised when a URL violates a source's robots.txt policy."""


class ListingUnavailableError(CrawlerError):
    """Raised when a listing has been deleted, expired, or returns HTTP 404/410."""


class EmptyResponseError(CrawlerError):
    """Raised when a source returns an empty SPA shell or blank payload."""


class TransientFetchError(CrawlerError):
    """Raised on temporary network timeouts or 5xx errors eligible for conservative retry."""


@dataclass(frozen=True)
class SourceCapabilities:
    """Declares what operations a SourceAdapter supports."""

    keyword_search: bool = True
    pagination: bool = True
    detail_extraction: bool = True
    city_filtering: bool = True
    supports_json_api: bool = False
    supports_html_ssr: bool = False

    def to_dict(self) -> dict[str, bool]:
        return asdict(self)


@dataclass(frozen=True)
class SourceMetadata:
    """Static descriptor registered in SourceRegistry for each classified-ads source."""

    source_id: str
    display_name: str
    base_url: str
    capabilities: SourceCapabilities = field(default_factory=SourceCapabilities)
    default_config: dict[str, Any] = field(default_factory=dict)
    is_enabled_default: bool = True


@dataclass
class PaginationCursor:
    """Opaque pagination state passed between consecutive search_keyword calls."""

    page_number: int = 1
    cursor_token: Optional[str] = None
    opaque_data: dict[str, Any] = field(default_factory=dict)


@dataclass
class SearchRequest:
    """Category-agnostic keyword search request passed to any SourceAdapter."""

    keyword: str
    normalized_keyword: str
    cities: list[str] = field(default_factory=list)
    max_pages: int = 5
    limit: int = 50
    request_delay_sec: float = 3.5
    concurrency: int = 1
    extra_params: dict[str, Any] = field(default_factory=dict)


@dataclass
class DiscoveredListingRef:
    """Lightweight reference discovered on a source's keyword search result page."""

    external_id: str
    canonical_url: str
    source_code: str
    title: Optional[str] = None
    price_raw: Optional[str] = None
    location: Optional[str] = None
    city: Optional[str] = None
    thumbnail_url: Optional[str] = None
    extra_hints: dict[str, Any] = field(default_factory=dict)


@dataclass
class SearchPageResult:
    """Output of a single paginated keyword search request from a SourceAdapter."""

    page_number: int
    page_url: str
    refs: list[DiscoveredListingRef] = field(default_factory=list)
    has_next_page: bool = False
    next_cursor: Optional[PaginationCursor] = None
    request_status: str = "200 OK"
    is_empty_shell: bool = False


@dataclass
class RawListingData:
    """Universal raw extracted advertisement record prior to pipeline normalization."""

    source_code: str
    external_id: str
    canonical_url: str

    title: Optional[str] = None
    description: Optional[str] = None

    price_raw: Optional[str] = None
    price_numeric_hint: Optional[int] = None
    price_currency_hint: Optional[str] = None
    price_type_hint: Optional[str] = None

    category: Optional[str] = None
    subcategory: Optional[str] = None

    city: Optional[str] = None
    location: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None

    published_at_raw: Optional[str] = None
    published_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    images: list[dict[str, Any]] = field(default_factory=list)
    attributes: dict[str, Any] = field(default_factory=dict)
    seller_type: Optional[str] = None
    status: str = "active"
    raw_payload: dict[str, Any] = field(default_factory=dict)


@dataclass
class SourceHealthResult:
    """Result of an adapter health check."""

    source_id: str
    healthy: bool
    status: str  # healthy | degraded | restricted | error
    latency_ms: float = 0.0
    message: str = ""
    details: dict[str, Any] = field(default_factory=dict)


class SourceAdapter(ABC):
    """Abstract contract implemented independently by every classified-ad platform adapter.

    The core crawler engine interacts exclusively with this interface.
    """

    metadata: SourceMetadata

    def __init__(self, config: Optional[dict[str, Any]] = None) -> None:
        merged = dict(self.metadata.default_config)
        if config:
            merged.update(config)
        self.config: dict[str, Any] = merged

    @property
    def source_id(self) -> str:
        return self.metadata.source_id

    @abstractmethod
    async def search_keyword(
        self,
        request: SearchRequest,
        cursor: Optional[PaginationCursor] = None,
    ) -> SearchPageResult:
        """Execute a paginated public keyword search and return discovered listing refs."""

    @abstractmethod
    async def fetch_listing_detail(
        self,
        ref: DiscoveredListingRef,
        request: SearchRequest,
    ) -> RawListingData:
        """Fetch and extract full publicly accessible fields for a discovered listing."""

    def normalize_listing(self, raw: RawListingData) -> RawListingData:
        """Optional source-specific pre-normalization hook executed before universal pipeline."""
        return raw

    @abstractmethod
    async def healthcheck(self) -> SourceHealthResult:
        """Verify source endpoint reachability and compliance readiness."""

    async def close(self) -> None:
        """Release HTTP clients or resources cleanly."""
        return None
