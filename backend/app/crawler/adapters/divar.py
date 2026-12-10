"""Polite, robots.txt-compliant, category-agnostic Divar.ir SourceAdapter."""

from __future__ import annotations

import asyncio
import time
import urllib.parse
from typing import Any, Optional

import httpx

from backend.app.core.config import Settings, get_settings
from backend.app.core.logging import get_logger
from backend.app.crawler.adapters.base import (
    AccessRestrictedError,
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
    TransientFetchError,
)
from backend.app.crawler.parsers.divar_parser import DivarParser
from backend.app.crawler.policies.compliance import (
    AsyncRateLimiter,
    RobotsComplianceChecker,
    encode_safe_url,
    inspect_response_for_restriction,
)
from backend.app.utils.persian_text import normalize_for_matching

logger = get_logger(__name__)

# Curated public Divar city IDs (from Divar's public places-web.json)
DIVAR_CITY_IDS: dict[str, str] = {
    "tehran": "1",
    "تهران": "1",
    "karaj": "2",
    "کرج": "2",
    "mashhad": "3",
    "مشهد": "3",
    "isfahan": "4",
    "اصفهان": "4",
    "tabriz": "5",
    "تبریز": "5",
    "shiraz": "6",
    "شیراز": "6",
    "ahvaz": "7",
    "اهواز": "7",
    "qom": "8",
    "قم": "8",
    "kermanshah": "9",
    "کرمانشاه": "9",
    "urmia": "10",
    "ارومیه": "10",
    "rasht": "11",
    "رشت": "11",
    "zahedan": "12",
    "زاهدان": "12",
    "hamadan": "13",
    "همدان": "13",
    "kerman": "14",
    "کرمان": "14",
    "yazd": "15",
    "یزد": "15",
    "ardabil": "16",
    "اردبیل": "16",
    "bandar-abbas": "17",
    "بندرعباس": "17",
    "arak": "18",
    "اراک": "18",
    "zanjan": "20",
    "زنجان": "20",
    "sari": "22",
    "ساری": "22",
    "qazvin": "23",
    "قزوین": "23",
}

MAJOR_IRAN_CITY_IDS: list[str] = ["1", "2", "3", "4", "5", "6", "7", "8", "11", "15"]

_DIVAR_WEB_DISALLOWED_PREFIXES = ("/my-divar", "/new", "/adminbot")


class DivarSourceAdapter(SourceAdapter):
    """Universal keyword-first SourceAdapter for Divar.ir (public JSON API + SSR HTML support)."""

    API_BASE_URL = "https://api.divar.ir"
    WEB_BASE_URL = "https://divar.ir"

    metadata = SourceMetadata(
        source_id="divar",
        display_name="Divar.ir",
        base_url="https://divar.ir",
        capabilities=SourceCapabilities(
            keyword_search=True,
            pagination=True,
            detail_extraction=True,
            city_filtering=True,
            supports_json_api=True,
            supports_html_ssr=True,
        ),
        default_config={
            "search_mode": "api",  # "api" (api.divar.ir public search) or "ssr" (divar.ir HTML)
            "default_cities": ["tehran"],
            "request_delay_sec": 3.5,
            "max_concurrency": 1,
            "timeout_sec": 20.0,
            "max_retries": 2,
            "respect_robots": True,
        },
        is_enabled_default=True,
    )

    def __init__(
        self,
        config: Optional[dict[str, Any]] = None,
        *,
        settings: Optional[Settings] = None,
        client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        super().__init__(config=config)
        self.settings = settings or get_settings()
        timeout = float(self.config.get("timeout_sec", self.settings.CRAWLER_REQUEST_TIMEOUT_SEC))
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            follow_redirects=True,
            timeout=timeout,
            headers={
                "User-Agent": self.settings.CRAWLER_USER_AGENT,
                "Accept": "application/json, text/html;q=0.9, */*;q=0.8",
                "Accept-Language": "fa-IR,fa;q=0.9,en;q=0.8",
            },
        )
        self._parser = DivarParser()
        self._min_delay = max(
            float(self.settings.CRAWLER_MIN_DELAY_SEC),
            float(self.config.get("min_delay_sec", 0.0)),
        )
        # Allow explicit zero delay only when caller explicitly passes an injected test client
        self._skip_sleep_in_mock = bool(client is not None and (config or {}).get("_mock_zero_delay"))
        if client is not None and "min_delay_sec" in (config or {}):
            self._min_delay = max(0.0, float(config["min_delay_sec"]))

        self._rate_limiter = AsyncRateLimiter(
            min_delay_sec=self._min_delay,
            max_concurrency=int(self.config.get("max_concurrency", 1)),
        )
        self._robots_by_origin: dict[str, RobotsComplianceChecker] = {}

    @staticmethod
    def resolve_city_ids(cities: list[str]) -> list[str]:
        """Resolve city names/slugs/IDs into Divar numeric city_ids cleanly."""
        if not cities:
            return ["1"]
        resolved: list[str] = []
        for raw in cities:
            token = normalize_for_matching(str(raw))
            if not token:
                continue
            if token in {"all", "iran", "ایران", "همه"}:
                return list(MAJOR_IRAN_CITY_IDS)
            if token.isdigit():
                resolved.append(token)
            elif token in DIVAR_CITY_IDS:
                resolved.append(DIVAR_CITY_IDS[token])
        return list(dict.fromkeys(resolved)) or ["1"]

    def build_api_search_payload(
        self,
        request: SearchRequest,
        cursor: Optional[PaginationCursor] = None,
    ) -> dict[str, Any]:
        """Construct Divar's category-agnostic public keyword search JSON payload."""
        cities = request.cities or list(self.config.get("default_cities") or ["tehran"])
        city_ids = self.resolve_city_ids(cities)
        payload: dict[str, Any] = {
            "city_ids": city_ids,
            "source_view": "SEARCH",
            "disable_recommendation": False,
            "map_state": {"camera_info": {"bbox": {}}},
            "search_data": {
                "form_data": {
                    "data": {
                        "category": {"str": {"value": "ROOT"}},
                    }
                },
                "query": request.keyword,
            },
        }
        if cursor and cursor.opaque_data.get("pagination_data"):
            payload["pagination_data"] = cursor.opaque_data["pagination_data"]
        return payload

    def build_ssr_search_url(
        self,
        request: SearchRequest,
        page_number: int = 1,
    ) -> str:
        """Build a robots.txt-compliant Divar city keyword search URL (never /s/<city>/<cat>?q=)."""
        cities = request.cities or list(self.config.get("default_cities") or ["tehran"])
        city_slug = "iran"
        for raw in cities:
            c = str(raw).strip().lower()
            if c in {"tehran", "تهران", "1"}:
                city_slug = "tehran"
                break
            if c and c.isascii() and c not in {"all", "iran"}:
                city_slug = c
                break
        params: dict[str, str] = {"q": request.keyword}
        if page_number > 1:
            params["page"] = str(page_number - 1)
        return f"{self.WEB_BASE_URL}/s/{city_slug}?{urllib.parse.urlencode(params)}"

    async def _ensure_robots(self, origin: str) -> RobotsComplianceChecker:
        checker = self._robots_by_origin.get(origin)
        if checker is not None and checker.is_loaded:
            return checker

        prefixes = _DIVAR_WEB_DISALLOWED_PREFIXES if "divar.ir" in origin and "api." not in origin else ()
        checker = RobotsComplianceChecker(
            user_agent=self.settings.CRAWLER_USER_AGENT,
            explicit_disallow_prefixes=prefixes,
        )
        robots_url = f"{origin}/robots.txt"
        try:
            resp = await self._client.get(robots_url)
        except httpx.RequestError as exc:
            raise TransientFetchError(f"Failed fetching robots.txt from {robots_url}: {exc}") from exc

        if resp.status_code in (401, 403, 429):
            raise AccessRestrictedError(
                f"Access restricted fetching robots.txt (HTTP {resp.status_code}) at {robots_url}."
            )
        if resp.status_code >= 400:
            raise AccessRestrictedError(
                f"Unable to verify robots.txt (HTTP {resp.status_code}) at {robots_url}; stopping safely."
            )
        checker.load_from_text(resp.text)
        self._robots_by_origin[origin] = checker
        return checker

    async def _check_robots_allowed(self, url: str) -> None:
        respect = bool(self.config.get("respect_robots", self.settings.CRAWLER_RESPECT_ROBOTS))
        if not respect:
            return
        parsed = urllib.parse.urlsplit(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        checker = await self._ensure_robots(origin)
        # Explicitly guard Divar's `Disallow: /s/*/*?*q=*`
        if parsed.netloc == "divar.ir" and parsed.query:
            q_params = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
            path_segments = [seg for seg in parsed.path.split("/") if seg]
            if "q" in q_params and len(path_segments) >= 3 and path_segments[0] == "s":
                raise RobotsDisallowedError(
                    f"Category-scoped keyword URL blocked by Divar robots.txt: {url}"
                )
        if not checker.is_allowed(url):
            raise RobotsDisallowedError(f"URL disallowed by robots.txt: {url}")

    async def _request(
        self,
        method: str,
        url: str,
        *,
        delay_sec: float,
        json_body: Optional[dict[str, Any]] = None,
    ) -> httpx.Response:
        safe_url = encode_safe_url(url)
        await self._check_robots_allowed(safe_url)

        retries = int(self.config.get("max_retries", self.settings.CRAWLER_MAX_RETRIES))
        attempts = max(1, retries + 1)

        async with self._rate_limiter.semaphore:
            for attempt in range(1, attempts + 1):
                if not self._skip_sleep_in_mock:
                    await self._rate_limiter.acquire_slot(delay_sec=delay_sec)
                try:
                    resp = await self._client.request(method, safe_url, json=json_body)
                    inspect_response_for_restriction(resp.status_code, resp.text, str(resp.url))
                    if resp.status_code in (404, 410):
                        raise ListingUnavailableError(
                            f"Divar listing/resource unavailable (HTTP {resp.status_code}): {safe_url}"
                        )
                    if resp.status_code >= 500:
                        raise TransientFetchError(
                            f"Divar upstream server error HTTP {resp.status_code} at {safe_url}"
                        )
                    if resp.status_code >= 400:
                        raise AccessRestrictedError(
                            f"Unexpected client error HTTP {resp.status_code} at {safe_url}"
                        )
                    return resp
                except (AccessRestrictedError, RobotsDisallowedError, ListingUnavailableError):
                    raise
                except (httpx.TimeoutException, httpx.TransportError, TransientFetchError) as exc:
                    if attempt >= attempts:
                        raise TransientFetchError(
                            f"Divar request failed after {attempts} attempts ({safe_url}): {exc}"
                        ) from exc
                    backoff = min(8.0, 1.5 * attempt)
                    logger.warning(
                        "divar_transient_retry",
                        url=safe_url,
                        attempt=attempt,
                        backoff_sec=backoff,
                        error=str(exc),
                    )
                    await asyncio.sleep(backoff)

        raise TransientFetchError(f"Unreachable request state for {safe_url}")

    async def search_keyword(
        self,
        request: SearchRequest,
        cursor: Optional[PaginationCursor] = None,
    ) -> SearchPageResult:
        mode = str(self.config.get("search_mode", "api")).strip().lower()
        page_num = cursor.page_number if cursor else 1

        if mode == "ssr":
            url = self.build_ssr_search_url(request, page_number=page_num)
            resp = await self._request("GET", url, delay_sec=request.request_delay_sec)
            return self._parser.parse_ssr_search_html(
                resp.text, page_number=page_num, page_url=str(resp.url)
            )

        url = f"{self.API_BASE_URL}/v8/postlist/w/search"
        payload = self.build_api_search_payload(request, cursor=cursor)
        resp = await self._request(
            "POST", url, delay_sec=request.request_delay_sec, json_body=payload
        )
        return self._parser.parse_search_api_response(
            resp.json(), page_number=page_num, page_url=url
        )

    async def fetch_listing_detail(
        self,
        ref: DiscoveredListingRef,
        request: SearchRequest,
    ) -> RawListingData:
        mode = str(self.config.get("search_mode", "api")).strip().lower()
        if mode == "ssr":
            resp = await self._request("GET", ref.canonical_url, delay_sec=request.request_delay_sec)
            return self._parser.parse_ssr_detail_html(
                resp.text, source_url=str(resp.url), fallback_ref=ref
            )

        url = f"{self.API_BASE_URL}/v8/posts-v2/web/{ref.external_id}"
        resp = await self._request("GET", url, delay_sec=request.request_delay_sec)
        return self._parser.parse_detail_api_response(resp.json(), fallback_ref=ref)

    async def healthcheck(self) -> SourceHealthResult:
        start = time.perf_counter()
        url = f"{self.API_BASE_URL}/robots.txt"
        try:
            resp = await self._client.get(url)
            latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
            if resp.status_code in (401, 403, 429):
                return SourceHealthResult(
                    source_id=self.source_id,
                    healthy=False,
                    status="restricted",
                    latency_ms=latency_ms,
                    message=f"Divar returned HTTP {resp.status_code} on robots.txt.",
                )
            if resp.status_code == 200:
                return SourceHealthResult(
                    source_id=self.source_id,
                    healthy=True,
                    status="healthy",
                    latency_ms=latency_ms,
                    message="Divar public API robots.txt reachable (HTTP 200).",
                )
            return SourceHealthResult(
                source_id=self.source_id,
                healthy=False,
                status="degraded",
                latency_ms=latency_ms,
                message=f"Divar returned HTTP {resp.status_code}.",
            )
        except Exception as exc:
            latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
            return SourceHealthResult(
                source_id=self.source_id,
                healthy=False,
                status="error",
                latency_ms=latency_ms,
                message=f"Healthcheck failed: {exc}",
            )

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()
