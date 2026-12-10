"""Source-agnostic Keyword Search Engine driving pagination and listing discovery."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Awaitable, Callable, Optional

from backend.app.crawler.adapters.base import (
    AccessRestrictedError,
    DiscoveredListingRef,
    EmptyResponseError,
    ListingUnavailableError,
    PaginationCursor,
    RawListingData,
    RobotsDisallowedError,
    SearchRequest,
    SourceAdapter,
)
from backend.app.crawler.search.normalizer import normalize_keyword
from backend.app.database.base import utcnow

WaitControlFn = Callable[[], Awaitable[bool]]  # returns True if stop requested
LogCallback = Callable[[str, str, str, Optional[dict[str, Any]]], Awaitable[None]]
RawRecordCallback = Callable[[RawListingData, DiscoveredListingRef], Awaitable[str]]
UnavailableCallback = Callable[[DiscoveredListingRef], Awaitable[None]]
PageProgressCallback = Callable[[int, int, str, datetime], Awaitable[None]]


@dataclass
class KeywordSearchStats:
    """Verified per-(keyword, source) execution statistics."""

    keyword: str
    source_code: str
    status: str = "completed"
    stop_reason: Optional[str] = None
    pages_processed: int = 0
    listings_discovered: int = 0
    listings_saved: int = 0
    listings_updated: int = 0
    duplicates_count: int = 0
    error_count: int = 0
    last_request_status: Optional[str] = None
    last_successful_request_at: Optional[datetime] = None


class KeywordSearchEngine:
    """Executes paginated keyword search and detail extraction against ANY SourceAdapter.

    Contains zero source-specific or category-specific assumptions.
    """

    def build_search_request(
        self,
        keyword: str,
        *,
        cities: Optional[list[str]] = None,
        max_pages: int = 5,
        limit: int = 50,
        request_delay_sec: float = 3.5,
        concurrency: int = 1,
        extra_params: Optional[dict[str, Any]] = None,
    ) -> SearchRequest:
        nk = normalize_keyword(keyword)
        return SearchRequest(
            keyword=nk.original,
            normalized_keyword=nk.normalized,
            cities=list(cities or []),
            max_pages=max(1, int(max_pages)),
            limit=max(1, int(limit)),
            request_delay_sec=float(request_delay_sec),
            concurrency=max(1, int(concurrency)),
            extra_params=dict(extra_params or {}),
        )

    async def execute_search(
        self,
        *,
        adapter: SourceAdapter,
        request: SearchRequest,
        on_record: RawRecordCallback,
        on_unavailable: Optional[UnavailableCallback] = None,
        on_log: Optional[LogCallback] = None,
        on_page_progress: Optional[PageProgressCallback] = None,
        wait_if_paused_or_stopped: Optional[WaitControlFn] = None,
    ) -> KeywordSearchStats:
        """Run paginated keyword discovery + detail extraction for one (keyword, source) slice."""
        stats = KeywordSearchStats(
            keyword=request.keyword,
            source_code=adapter.source_id,
            status="running",
        )
        seen_external_ids: set[str] = set()
        cursor: Optional[PaginationCursor] = PaginationCursor(page_number=1)
        processed_count = 0

        async def _log(
            level: str, event: str, message: str, details: Optional[dict[str, Any]] = None
        ) -> None:
            if on_log is not None:
                await on_log(level, event, message, details)

        async def _check_stopped() -> bool:
            if wait_if_paused_or_stopped is not None:
                return await wait_if_paused_or_stopped()
            return False

        await _log(
            "INFO",
            "keyword_search_started",
            f"Searching '{request.keyword}' on source '{adapter.source_id}' (max_pages={request.max_pages}, limit={request.limit})",
            {"keyword": request.keyword, "cities": request.cities},
        )

        try:
            for page_idx in range(1, request.max_pages + 1):
                if await _check_stopped():
                    stats.status = "stopped"
                    stats.stop_reason = "Stopped by user request."
                    break

                if processed_count >= request.limit:
                    break

                page_result = await adapter.search_keyword(request, cursor=cursor)
                now = utcnow()
                stats.pages_processed += 1
                stats.last_request_status = page_result.request_status
                stats.last_successful_request_at = now

                if page_result.is_empty_shell:
                    await _log(
                        "WARNING",
                        "empty_search_response",
                        f"Page {page_idx} returned an empty response shell on '{adapter.source_id}'; ending pagination.",
                        {"page_url": page_result.page_url},
                    )
                    stats.stop_reason = f"Empty response shell encountered at page {page_idx}."
                    break

                if not page_result.refs:
                    await _log(
                        "INFO",
                        "search_no_more_results",
                        f"No listings returned on page {page_idx} for '{request.keyword}'.",
                        {"page_url": page_result.page_url},
                    )
                    break

                stats.listings_discovered += len(page_result.refs)
                await _log(
                    "INFO",
                    "search_page_discovered",
                    f"Page {page_idx}: discovered {len(page_result.refs)} listings for '{request.keyword}'.",
                    {"page_url": page_result.page_url, "count": len(page_result.refs)},
                )
                if on_page_progress is not None:
                    await on_page_progress(
                        stats.pages_processed,
                        stats.listings_discovered,
                        page_result.request_status,
                        now,
                    )

                for ref in page_result.refs:
                    if await _check_stopped():
                        stats.status = "stopped"
                        stats.stop_reason = "Stopped by user request."
                        break

                    if processed_count >= request.limit:
                        break

                    if ref.external_id in seen_external_ids:
                        stats.duplicates_count += 1
                        continue
                    seen_external_ids.add(ref.external_id)

                    try:
                        raw = await adapter.fetch_listing_detail(ref, request)
                        raw = adapter.normalize_listing(raw)
                        stats.last_request_status = "200 OK"
                        stats.last_successful_request_at = utcnow()

                        outcome = await on_record(raw, ref)
                        processed_count += 1
                        if outcome == "saved":
                            stats.listings_saved += 1
                        elif outcome == "updated":
                            stats.listings_updated += 1
                        elif outcome == "duplicate":
                            stats.duplicates_count += 1
                    except ListingUnavailableError as exc:
                        await _log(
                            "INFO",
                            "listing_unavailable",
                            f"Listing {ref.external_id} is no longer available: {exc}",
                            {"external_id": ref.external_id, "url": ref.canonical_url},
                        )
                        if on_unavailable is not None:
                            await on_unavailable(ref)
                    except (AccessRestrictedError, RobotsDisallowedError):
                        raise
                    except EmptyResponseError as exc:
                        stats.error_count += 1
                        await _log(
                            "WARNING",
                            "empty_detail_response",
                            f"Empty detail shell for {ref.external_id}: {exc}",
                            {"external_id": ref.external_id},
                        )
                    except Exception as exc:
                        stats.error_count += 1
                        await _log(
                            "ERROR",
                            "listing_extraction_error",
                            f"Failed extracting listing {ref.external_id}: {exc}",
                            {"external_id": ref.external_id, "url": ref.canonical_url},
                        )

                if stats.status == "stopped" or not page_result.has_next_page:
                    break
                cursor = page_result.next_cursor or PaginationCursor(page_number=page_idx + 1)

            if stats.status == "running":
                stats.status = "completed"

        except (AccessRestrictedError, RobotsDisallowedError) as exc:
            stats.status = "stopped_restricted"
            stats.stop_reason = str(exc)
            stats.last_request_status = "RESTRICTED"
            stats.error_count += 1
            await _log("WARNING", "source_access_restricted", str(exc))
        except asyncio.CancelledError:
            stats.status = "stopped"
            stats.stop_reason = "Task cancelled."
            raise
        except Exception as exc:
            stats.status = "failed"
            stats.stop_reason = str(exc)
            stats.last_request_status = "ERROR"
            stats.error_count += 1
            await _log("ERROR", "keyword_search_failed", str(exc))

        await _log(
            "INFO",
            "keyword_search_finished",
            f"Finished '{request.keyword}' on '{adapter.source_id}' with status={stats.status}",
            {
                "pages": stats.pages_processed,
                "discovered": stats.listings_discovered,
                "saved": stats.listings_saved,
                "updated": stats.listings_updated,
                "duplicates": stats.duplicates_count,
                "errors": stats.error_count,
            },
        )
        return stats
