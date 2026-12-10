"""Multi-source asynchronous CrawlerEngine with source isolation and cooperative pause/resume/stop."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.core.exceptions import CompliancePolicyError, DomainError
from backend.app.core.logging import get_logger
from backend.app.crawler.adapters.base import DiscoveredListingRef, RawListingData
from backend.app.crawler.adapters.registry import SourceRegistry
from backend.app.crawler.pipelines.processor import UniversalListingProcessor
from backend.app.crawler.search.engine import KeywordSearchEngine, KeywordSearchStats
from backend.app.database.base import utcnow
from backend.app.repositories.job_repo import JobRepository
from backend.app.repositories.keyword_repo import KeywordRepository
from backend.app.repositories.listing_repo import ListingRepository
from backend.app.repositories.quality_repo import QualityRepository
from backend.app.repositories.source_repo import SourceRepository
from backend.app.services.divar_auth_service import DivarAuthService

logger = get_logger(__name__)


@dataclass
class KeywordTarget:
    """Resolved keyword descriptor executed inside a collection job."""

    keyword_id: int
    original_keyword: str
    normalized_keyword: str
    match_mode: str = "partial"
    cities: list[str] = field(default_factory=list)
    max_pages: int = 5


@dataclass
class JobExecutionConfig:
    """Runtime execution parameters for a single multi-source collection job."""

    job_id: str
    source_codes: list[str]
    keywords: list[KeywordTarget]
    cities: list[str] = field(default_factory=list)
    max_pages: int = 5
    limit_per_keyword: int = 50
    request_delay_sec: float = 3.5
    concurrency: int = 1
    trigger_type: str = "manual"
    collect_phone_numbers: bool = False
    max_contact_fetches: int = 10
    contact_delay_sec: float = 5.0
    respect_contact_spacing: bool = True


@dataclass
class JobRunSummary:
    """Aggregated outcome across all isolated source/keyword tasks in a parent job."""

    job_id: str
    status: str = "completed"
    stop_reason: Optional[str] = None
    pages_processed: int = 0
    listings_discovered: int = 0
    listings_saved: int = 0
    listings_updated: int = 0
    duplicates_count: int = 0
    error_count: int = 0
    contacts_fetched: int = 0
    source_statuses: dict[str, str] = field(default_factory=dict)


class MultiSourceCrawlerEngine:
    """Coordinates independent per-source tasks for one parent CollectionJob.

    Strictly source-agnostic: interacts ONLY with SourceAdapter via SourceRegistry.
    Source Isolation guarantee: failure or access restriction on one source never terminates
    execution on other enabled sources in the same job.
    """

    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        registry: SourceRegistry,
        config: JobExecutionConfig,
        divar_auth_service: Optional[DivarAuthService] = None,
    ) -> None:
        self._session_factory = session_factory
        self._registry = registry
        self.config = config
        self._divar_auth_service = divar_auth_service

        self._search_engine = KeywordSearchEngine()
        self._processor = UniversalListingProcessor()
        self._job_repo = JobRepository()
        self._keyword_repo = KeywordRepository()
        self._listing_repo = ListingRepository()
        self._source_repo = SourceRepository()
        self._quality_repo = QualityRepository()

        self._pause_event = asyncio.Event()
        self._pause_event.set()
        self._stop_requested = False

        # Shared mutable aggregate counters guarded by lock for concurrent sources
        self._stats_lock = asyncio.Lock()
        self._pages_processed = 0
        self._listings_discovered = 0
        self._listings_saved = 0
        self._listings_updated = 0
        self._duplicates_count = 0
        self._error_count = 0
        self._contacts_fetched = 0
        self._completed_slices = 0
        self._total_slices = max(1, len(config.source_codes) * len(config.keywords))
        self._active_source: Optional[str] = None
        self._active_keyword: Optional[str] = None
        self._last_request_status: Optional[str] = None
        self._last_successful_request_at: Optional[datetime] = None

    @property
    def is_paused(self) -> bool:
        return not self._pause_event.is_set()

    def pause(self) -> None:
        self._pause_event.clear()

    def resume(self) -> None:
        self._pause_event.set()

    def request_stop(self) -> None:
        self._stop_requested = True
        self._pause_event.set()

    async def _wait_if_paused_or_stopped(self) -> bool:
        while not self._pause_event.is_set():
            if self._stop_requested:
                return True
            await asyncio.sleep(0.1)
        return self._stop_requested

    async def _sync_parent_job_progress(self, *, status_override: Optional[str] = None) -> None:
        async with self._stats_lock:
            pct = (self._completed_slices / self._total_slices) * 100.0
            snapshot = dict(
                pages_processed=self._pages_processed,
                listings_discovered=self._listings_discovered,
                listings_saved=self._listings_saved,
                listings_updated=self._listings_updated,
                duplicates_count=self._duplicates_count,
                error_count=self._error_count,
                progress_percent=min(99.0, pct) if status_override is None else pct,
                active_source=self._active_source,
                active_keyword=self._active_keyword,
                last_request_status=self._last_request_status,
                last_successful_request_at=self._last_successful_request_at,
            )
        async with self._session_factory() as session:
            await self._job_repo.update_job_progress(
                session,
                self.config.job_id,
                status=status_override,
                **snapshot,
            )

    async def _run_single_source(self, source_code: str) -> tuple[str, str, Optional[str]]:
        """Execute all keywords for a single source in complete isolation from other sources."""
        async with self._session_factory() as session:
            source_row = await self._source_repo.get_by_code(session, source_code)
            if source_row is None:
                msg = f"Source '{source_code}' not found in database."
                await self._job_repo.add_log(
                    session,
                    job_id=self.config.job_id,
                    source_code=source_code,
                    level="ERROR",
                    event="source_missing",
                    message=msg,
                )
                return source_code, "failed", msg
            source_id = source_row.id
            source_cfg = dict(source_row.config_json or {})

        adapter = self._registry.create(source_code, config=source_cfg)
        source_status = "completed"
        source_stop_reason: Optional[str] = None
        contacts_attempted = 0
        contacts_halted = False

        try:
            for kw in self.config.keywords:
                if await self._wait_if_paused_or_stopped():
                    source_status = "stopped"
                    source_stop_reason = "Stopped by user request."
                    async with self._session_factory() as session:
                        await self._job_repo.update_task_progress(
                            session,
                            job_id=self.config.job_id,
                            keyword_id=kw.keyword_id,
                            source_code=source_code,
                            status="stopped",
                            stop_reason=source_stop_reason,
                            finished=True,
                        )
                    continue

                async with self._stats_lock:
                    self._active_source = source_code
                    self._active_keyword = kw.original_keyword

                async with self._session_factory() as session:
                    await self._job_repo.update_task_progress(
                        session,
                        job_id=self.config.job_id,
                        keyword_id=kw.keyword_id,
                        source_code=source_code,
                        status="running",
                        started=True,
                    )
                await self._sync_parent_job_progress()

                effective_cities = self.config.cities or kw.cities
                effective_max_pages = min(self.config.max_pages, kw.max_pages) if kw.max_pages else self.config.max_pages
                req = self._search_engine.build_search_request(
                    kw.original_keyword,
                    cities=effective_cities,
                    max_pages=effective_max_pages,
                    limit=self.config.limit_per_keyword,
                    request_delay_sec=self.config.request_delay_sec,
                    concurrency=self.config.concurrency,
                )

                kw_discovered_delta = 0
                kw_saved_delta = 0

                async def on_record(
                    raw: RawListingData, _ref: DiscoveredListingRef, kw_target: KeywordTarget = kw
                ) -> str:
                    nonlocal kw_saved_delta, contacts_attempted, contacts_halted
                    processed = self._processor.process(
                        raw,
                        keyword_original=kw_target.original_keyword,
                        match_mode=kw_target.match_mode,
                    )
                    km = processed.keyword_match
                    async with self._session_factory() as session:
                        listing, outcome = await self._listing_repo.upsert_listing(
                            session,
                            source_id=source_id,
                            source_code=source_code,
                            payload=processed.listing_payload,
                            keyword_id=kw_target.keyword_id,
                            match_type=km.match_type if km else "search_result",
                            matched_in=km.matched_in if km else ["search_result"],
                            relevance_score=km.relevance_score if km else 0.5,
                            job_id=self.config.job_id,
                        )

                        # Opt-in, rate-limited, count-capped seller phone lookup (Divar only)
                        if (
                            source_code == "divar"
                            and self.config.collect_phone_numbers
                            and self._divar_auth_service is not None
                            and not contacts_halted
                            and contacts_attempted < self.config.max_contact_fetches
                            and not listing.contact_phone
                        ):
                            contacts_attempted += 1
                            try:
                                c_res = await self._divar_auth_service.fetch_contact_for_listing(
                                    session,
                                    listing.id,
                                    min_delay_sec=self.config.contact_delay_sec,
                                    respect_spacing=self.config.respect_contact_spacing,
                                )
                                c_status = str(c_res.get("contact_status") or "")
                                if c_status == "fetched" and c_res.get("contact_phone"):
                                    async with self._stats_lock:
                                        self._contacts_fetched += 1
                                    await self._job_repo.add_log(
                                        session,
                                        job_id=self.config.job_id,
                                        source_code=source_code,
                                        keyword_id=kw_target.keyword_id,
                                        level="INFO",
                                        event="contact_fetched",
                                        message=(
                                            f"Fetched seller phone for {listing.external_id} "
                                            f"({contacts_attempted}/{self.config.max_contact_fetches} job cap)."
                                        ),
                                    )
                                elif c_status in ("auth_required", "rate_limited", "captcha_required"):
                                    contacts_halted = True
                                    await self._job_repo.add_log(
                                        session,
                                        job_id=self.config.job_id,
                                        source_code=source_code,
                                        keyword_id=kw_target.keyword_id,
                                        level="WARNING",
                                        event="contacts_halted_restricted",
                                        message=f"Stopped job phone lookups ({c_status}): {c_res.get('message')}",
                                    )
                                if int(c_res.get("daily_quota_remaining", 0)) <= 0:
                                    contacts_halted = True
                                    await self._job_repo.add_log(
                                        session,
                                        job_id=self.config.job_id,
                                        source_code=source_code,
                                        keyword_id=kw_target.keyword_id,
                                        level="WARNING",
                                        event="contacts_quota_reached",
                                        message="Daily contact safety quota reached; continuing listing crawl without phone lookups.",
                                    )
                            except (CompliancePolicyError, DomainError) as exc:
                                contacts_halted = True
                                await self._job_repo.add_log(
                                    session,
                                    job_id=self.config.job_id,
                                    source_code=source_code,
                                    keyword_id=kw_target.keyword_id,
                                    level="WARNING",
                                    event="contacts_halted_policy",
                                    message=f"Halted phone lookups: {exc.message}",
                                )

                    async with self._stats_lock:
                        if outcome == "saved":
                            self._listings_saved += 1
                            kw_saved_delta += 1
                        elif outcome == "updated":
                            self._listings_updated += 1
                        elif outcome == "duplicate":
                            self._duplicates_count += 1
                        self._last_request_status = "200 OK"
                        self._last_successful_request_at = utcnow()
                    return outcome

                async def on_unavailable(ref: DiscoveredListingRef) -> None:
                    async with self._session_factory() as session:
                        await self._listing_repo.mark_unavailable(
                            session,
                            source_id=source_id,
                            external_id=ref.external_id,
                            job_id=self.config.job_id,
                        )

                async def on_log(
                    level: str,
                    event: str,
                    message: str,
                    details: Optional[dict[str, Any]],
                    kw_id: int = kw.keyword_id,
                ) -> None:
                    async with self._session_factory() as session:
                        await self._job_repo.add_log(
                            session,
                            job_id=self.config.job_id,
                            source_code=source_code,
                            keyword_id=kw_id,
                            level=level,
                            event=event,
                            message=message,
                            details=details,
                        )

                async def on_page_progress(
                    pages: int, discovered: int, req_status: str, ts: datetime
                ) -> None:
                    nonlocal kw_discovered_delta
                    async with self._stats_lock:
                        self._pages_processed += 1
                        added = max(0, discovered - kw_discovered_delta)
                        kw_discovered_delta = discovered
                        self._listings_discovered += added
                        self._last_request_status = req_status
                        self._last_successful_request_at = ts
                    await self._sync_parent_job_progress()

                kw_stats: KeywordSearchStats = await self._search_engine.execute_search(
                    adapter=adapter,
                    request=req,
                    on_record=on_record,
                    on_unavailable=on_unavailable,
                    on_log=on_log,
                    on_page_progress=on_page_progress,
                    wait_if_paused_or_stopped=self._wait_if_paused_or_stopped,
                )

                async with self._stats_lock:
                    self._error_count += kw_stats.error_count
                    self._completed_slices += 1

                async with self._session_factory() as session:
                    await self._job_repo.update_task_progress(
                        session,
                        job_id=self.config.job_id,
                        keyword_id=kw.keyword_id,
                        source_code=source_code,
                        status=kw_stats.status,
                        stop_reason=kw_stats.stop_reason,
                        pages_processed=kw_stats.pages_processed,
                        listings_discovered=kw_stats.listings_discovered,
                        listings_saved=kw_stats.listings_saved,
                        listings_updated=kw_stats.listings_updated,
                        duplicates_count=kw_stats.duplicates_count,
                        error_count=kw_stats.error_count,
                        finished=True,
                    )
                    await self._keyword_repo.record_run_outcome(
                        session,
                        kw.keyword_id,
                        status=kw_stats.status,
                        discovered_delta=kw_stats.listings_discovered,
                        saved_delta=kw_stats.listings_saved,
                        error_message=kw_stats.stop_reason if kw_stats.status in {"failed", "stopped_restricted"} else None,
                    )

                await self._sync_parent_job_progress()

                if kw_stats.status == "stopped_restricted":
                    # Halt remaining keywords ONLY for this restricted source!
                    source_status = "stopped_restricted"
                    source_stop_reason = kw_stats.stop_reason
                    async with self._session_factory() as session:
                        await self._source_repo.record_health_check(
                            session,
                            source_code,
                            health_status="restricted",
                            last_error=source_stop_reason,
                        )
                    break
                if kw_stats.status == "stopped":
                    source_status = "stopped"
                    source_stop_reason = kw_stats.stop_reason
                    break
                if kw_stats.status == "failed":
                    source_status = "failed"
                    source_stop_reason = kw_stats.stop_reason

        except Exception as exc:
            logger.exception("source_runner_crashed", source=source_code, error=str(exc))
            source_status = "failed"
            source_stop_reason = str(exc)
            async with self._stats_lock:
                self._error_count += 1
            async with self._session_factory() as session:
                await self._job_repo.add_log(
                    session,
                    job_id=self.config.job_id,
                    source_code=source_code,
                    level="ERROR",
                    event="source_execution_failed",
                    message=f"Source '{source_code}' failed unexpectedly: {exc}",
                )
        finally:
            await adapter.close()

        return source_code, source_status, source_stop_reason

    async def run(self) -> JobRunSummary:
        """Execute all selected sources concurrently in isolation and finalize job status."""
        async with self._session_factory() as session:
            await self._job_repo.add_log(
                session,
                job_id=self.config.job_id,
                level="INFO",
                event="job_started",
                message=(
                    f"Started job '{self.config.job_id}' for {len(self.config.keywords)} keyword(s) "
                    f"across {len(self.config.source_codes)} source(s): {', '.join(self.config.source_codes)}"
                ),
                details={
                    "sources": self.config.source_codes,
                    "keywords": [k.original_keyword for k in self.config.keywords],
                },
            )

        # Run every source independently so one source failure NEVER aborts another source
        results = await asyncio.gather(
            *(self._run_single_source(code) for code in self.config.source_codes),
            return_exceptions=False,
        )

        source_statuses: dict[str, str] = {}
        reasons: list[str] = []
        for src_code, st, reason in results:
            source_statuses[src_code] = st
            if reason:
                reasons.append(f"[{src_code}] {reason}")

        statuses = set(source_statuses.values())
        if self._stop_requested and statuses <= {"stopped", "completed"}:
            final_status = "stopped"
        elif statuses == {"completed"}:
            final_status = "completed"
        elif "completed" in statuses:
            final_status = "partial_success"
        elif statuses == {"stopped_restricted"}:
            final_status = "stopped_restricted"
        elif "stopped" in statuses:
            final_status = "stopped"
        else:
            final_status = "failed"

        stop_reason = "; ".join(reasons) if reasons else None

        async with self._session_factory() as session:
            await self._job_repo.update_job_progress(
                session,
                self.config.job_id,
                status=final_status,
                stop_reason=stop_reason,
                pages_processed=self._pages_processed,
                listings_discovered=self._listings_discovered,
                listings_saved=self._listings_saved,
                listings_updated=self._listings_updated,
                duplicates_count=self._duplicates_count,
                error_count=self._error_count,
                progress_percent=100.0 if final_status in {"completed", "partial_success"} else round(
                    (self._completed_slices / self._total_slices) * 100.0, 2
                ),
                last_request_status=self._last_request_status,
                last_successful_request_at=self._last_successful_request_at,
                finished=True,
            )
            await self._quality_repo.save_report(session, job_id=self.config.job_id)
            await self._job_repo.add_log(
                session,
                job_id=self.config.job_id,
                level="INFO" if final_status in {"completed", "partial_success"} else "WARNING",
                event="job_finished",
                message=f"Job '{self.config.job_id}' finished with status={final_status}",
                details={
                    "source_statuses": source_statuses,
                    "discovered": self._listings_discovered,
                    "saved": self._listings_saved,
                    "updated": self._listings_updated,
                    "duplicates": self._duplicates_count,
                    "errors": self._error_count,
                    "contacts_fetched": self._contacts_fetched,
                },
            )

        return JobRunSummary(
            job_id=self.config.job_id,
            status=final_status,
            stop_reason=stop_reason,
            pages_processed=self._pages_processed,
            listings_discovered=self._listings_discovered,
            listings_saved=self._listings_saved,
            listings_updated=self._listings_updated,
            duplicates_count=self._duplicates_count,
            error_count=self._error_count,
            contacts_fetched=self._contacts_fetched,
            source_statuses=source_statuses,
        )
