# Developer Guide: Integrating a New Classified-Ads Source Adapter

DivarScope Universal Crawler is designed from day one as a **Multi-Source Classified Ads Collection Platform**. You can integrate a new platform (such as **Sheypoor**, **Bama**, **Torob**, or any international classifieds site) **without modifying**:
- `backend/app/crawler/adapters/divar.py`
- `backend/app/crawler/engine/crawler_engine.py`
- `backend/app/crawler/search/engine.py`
- Database models or Alembic migrations
- FastAPI API contracts
- Flet desktop frontend screens

---

## Step 1: Audit Compliance & Public Access First

Before writing any code for a new source:
1. Fetch and inspect `https://<target-host>/robots.txt`.
2. Review the platform's Terms of Service and public endpoints.
3. Verify you do **not** bypass CAPTCHA, Cloudflare/WAF, or login gates, and do **not** call private seller phone endpoints.
4. Enforce conservative minimum delays (`>= 2.5s`) and bounded concurrency (`<= 2`).

---

## Step 2: Implement a `SourceAdapter` Subclass

Create a new file under `backend/app/crawler/adapters/` — for example, `backend/app/crawler/adapters/sheypoor.py`:

```python
"""Example source adapter skeleton for Sheypoor.com (illustrative template)."""

from __future__ import annotations

import time
from typing import Any, Optional
import httpx

from backend.app.crawler.adapters.base import (
    DiscoveredListingRef,
    ListingUnavailableError,
    PaginationCursor,
    RawListingData,
    RobotsDisallowedError,
    SearchPageResult,
    SearchRequest,
    SourceAdapter,
    SourceCapabilities,
    SourceHealthResult,
    SourceMetadata,
)
from backend.app.crawler.policies.compliance import (
    AsyncRateLimiter,
    RobotsComplianceChecker,
    inspect_response_for_restriction,
)


class SheypoorSourceAdapter(SourceAdapter):
    """Independent SourceAdapter for Sheypoor public keyword search."""

    metadata = SourceMetadata(
        source_id="sheypoor",
        display_name="Sheypoor.com",
        base_url="https://www.sheypoor.com",
        capabilities=SourceCapabilities(
            keyword_search=True,
            pagination=True,
            detail_extraction=True,
            city_filtering=True,
            supports_json_api=False,
            supports_html_ssr=True,
        ),
        default_config={
            "request_delay_sec": 3.5,
            "max_concurrency": 1,
            "timeout_sec": 20.0,
            "respect_robots": True,
        },
        is_enabled_default=True,
    )

    def __init__(self, config: Optional[dict[str, Any]] = None) -> None:
        super().__init__(config=config)
        self._client = httpx.AsyncClient(follow_redirects=True, timeout=float(self.config.get("timeout_sec", 20.0)))
        self._limiter = AsyncRateLimiter(
            min_delay_sec=float(self.config.get("request_delay_sec", 3.5)),
            max_concurrency=int(self.config.get("max_concurrency", 1)),
        )
        self._robots = RobotsComplianceChecker(user_agent="DivarScope-UniversalCollector/1.0")

    async def search_keyword(
        self,
        request: SearchRequest,
        cursor: Optional[PaginationCursor] = None,
    ) -> SearchPageResult:
        page_num = cursor.page_number if cursor else 1
        # 1. Verify robots.txt before requesting
        # 2. Acquire rate-limiter slot
        # 3. Call inspect_response_for_restriction(resp.status_code, resp.text, str(resp.url))
        # 4. Parse page into list[DiscoveredListingRef] + next PaginationCursor
        raise NotImplementedError("Implement target platform search parsing here.")

    async def fetch_listing_detail(
        self,
        ref: DiscoveredListingRef,
        request: SearchRequest,
    ) -> RawListingData:
        # 1. Verify robots.txt and rate limit
        # 2. Raise ListingUnavailableError on HTTP 404/410
        # 3. Return RawListingData with dynamic attributes dict & raw_payload
        raise NotImplementedError("Implement target platform detail parsing here.")

    async def healthcheck(self) -> SourceHealthResult:
        start = time.perf_counter()
        resp = await self._client.get(f"{self.metadata.base_url}/robots.txt")
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return SourceHealthResult(
            source_id=self.source_id,
            healthy=(resp.status_code == 200),
            status="healthy" if resp.status_code == 200 else "degraded",
            latency_ms=latency_ms,
            message=f"HTTP {resp.status_code}",
        )

    async def close(self) -> None:
        await self._client.aclose()
```

---

## Step 3: Register the Adapter in `SourceRegistry`

In `backend/app/crawler/adapters/registry.py`, register your new adapter inside `get_default_source_registry()`:

```python
from backend.app.crawler.adapters.divar import DivarSourceAdapter
from backend.app.crawler.adapters.sheypoor import SheypoorSourceAdapter

reg = SourceRegistry()
reg.register(DivarSourceAdapter)
reg.register(SheypoorSourceAdapter)
```

That's it! On next backend startup (or `python scripts/seed_sources.py`):
- The `sources` PostgreSQL table automatically syncs the new source row.
- `GET /api/v1/sources`, `PATCH /api/v1/sources/sheypoor`, and `POST /api/v1/sources/sheypoor/healthcheck` work automatically.
- The **Create Collection Job** and **Source Management** screens in Flet automatically display your new source.
- Source isolation automatically protects Divar and all other sources if the new adapter encounters rate limits or errors.
- Deduplication automatically keys on `(source_id, external_id)` so cross-platform listings never collide.

---

## Step 4: Write Deterministic Offline Tests

Follow `MockClassifiedsAdapter` in `tests/conftest.py` and `tests/integration/test_multi_source_acceptance.py`:
1. Add offline HTML/JSON fixtures under `tests/fixtures/<source_id>/`.
2. Inject an `httpx.MockTransport` client to test search, pagination, detail extraction, restriction detection, and `robots.txt` enforcement with zero live network calls.
3. Verify your adapter runs cleanly alongside `DivarSourceAdapter` in a multi-source `CollectionJob`.
