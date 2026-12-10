"""Non-blocking background worker managing multiple independent multi-source collection jobs."""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.core.config import Settings, get_settings
from backend.app.core.exceptions import (
    CompliancePolicyError,
    DomainError,
    JobConflictError,
    ResourceNotFoundError,
)
from backend.app.core.logging import get_logger
from backend.app.crawler.adapters.registry import SourceRegistry, get_default_source_registry
from backend.app.crawler.engine.crawler_engine import (
    JobExecutionConfig,
    KeywordTarget,
    MultiSourceCrawlerEngine,
)
from backend.app.database.seed import seed_sources
from backend.app.repositories.job_repo import JobRepository
from backend.app.repositories.keyword_repo import KeywordRepository
from backend.app.repositories.source_repo import SourceRepository
from backend.app.services.divar_auth_service import DivarAuthService

logger = get_logger(__name__)


@dataclass
class ActiveJobHandle:
    """Tracks an actively executing background collection job."""

    job_id: str
    engine: MultiSourceCrawlerEngine
    task: asyncio.Task
    keyword_ids: set[int]
    source_codes: list[str]


class CrawlerWorkerManager:
    """Manages multiple concurrent, non-blocking collection jobs without blocking FastAPI."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        registry: Optional[SourceRegistry] = None,
        settings: Optional[Settings] = None,
        divar_auth_service: Optional[DivarAuthService] = None,
        max_concurrent_jobs: int = 4,
    ) -> None:
        self._session_factory = session_factory
        self._registry = registry or get_default_source_registry()
        self._settings = settings or get_settings()
        self._divar_auth_service = divar_auth_service or DivarAuthService(settings=self._settings)
        self._max_concurrent_jobs = max(1, int(max_concurrent_jobs))

        self._job_repo = JobRepository()
        self._keyword_repo = KeywordRepository()
        self._source_repo = SourceRepository()
        self._handles: dict[str, ActiveJobHandle] = {}

    @property
    def registry(self) -> SourceRegistry:
        return self._registry

    def _prune_finished(self) -> None:
        for jid in list(self._handles.keys()):
            if self._handles[jid].task.done():
                self._handles.pop(jid, None)

    @property
    def active_job_ids(self) -> list[str]:
        self._prune_finished()
        return list(self._handles.keys())

    @property
    def is_running(self) -> bool:
        self._prune_finished()
        return bool(self._handles)

    def is_keyword_active(self, keyword_id: int) -> bool:
        self._prune_finished()
        return any(keyword_id in h.keyword_ids for h in self._handles.values())

    def get_worker_state(self) -> str:
        self._prune_finished()
        if not self._handles:
            return "idle"
        if all(h.engine.is_paused for h in self._handles.values()):
            return "paused"
        return "running"

    def get_active_job_states(self) -> dict[str, str]:
        self._prune_finished()
        return {
            jid: ("paused" if h.engine.is_paused else "running")
            for jid, h in self._handles.items()
        }

    def _validate_limits(
        self,
        *,
        max_pages: int,
        limit_per_keyword: int,
        request_delay_sec: float,
        concurrency: int,
        enforce_min_delay: bool = True,
    ) -> None:
        if enforce_min_delay and request_delay_sec < self._settings.CRAWLER_MIN_DELAY_SEC:
            raise CompliancePolicyError(
                f"request_delay_sec ({request_delay_sec}s) violates minimum polite delay "
                f"({self._settings.CRAWLER_MIN_DELAY_SEC}s)."
            )
        if max_pages < 1 or max_pages > self._settings.CRAWLER_MAX_PAGES_HARD_LIMIT:
            raise CompliancePolicyError(
                f"max_pages must be between 1 and {self._settings.CRAWLER_MAX_PAGES_HARD_LIMIT}."
            )
        if limit_per_keyword < 1 or limit_per_keyword > self._settings.CRAWLER_MAX_LIMIT_PER_KEYWORD:
            raise CompliancePolicyError(
                f"limit_per_keyword must be between 1 and {self._settings.CRAWLER_MAX_LIMIT_PER_KEYWORD}."
            )
        if concurrency < 1 or concurrency > self._settings.CRAWLER_MAX_CONCURRENCY:
            raise CompliancePolicyError(
                f"concurrency must be between 1 and {self._settings.CRAWLER_MAX_CONCURRENCY}."
            )

    async def start_job(
        self,
        *,
        keywords: Optional[list[str]] = None,
        keyword_ids: Optional[list[int]] = None,
        source_ids: Optional[list[str]] = None,
        all_enabled_sources: bool = False,
        cities: Optional[list[str]] = None,
        max_pages: Optional[int] = None,
        limit_per_keyword: Optional[int] = None,
        request_delay_sec: Optional[float] = None,
        concurrency: Optional[int] = None,
        match_mode: str = "partial",
        name: Optional[str] = None,
        trigger_type: str = "manual",
        enforce_min_delay: bool = True,
        collect_phone_numbers: bool = False,
        max_contact_fetches: Optional[int] = None,
        contact_delay_sec: Optional[float] = None,
        respect_contact_spacing: Optional[bool] = None,
    ) -> str:
        """Validate inputs, resolve sources & keywords, persist job, and launch async task."""
        self._prune_finished()
        if len(self._handles) >= self._max_concurrent_jobs:
            raise JobConflictError(
                f"Maximum concurrent jobs limit ({self._max_concurrent_jobs}) reached."
            )

        eff_max_pages = max_pages if max_pages is not None else self._settings.CRAWLER_MAX_PAGES_DEFAULT
        eff_limit = (
            limit_per_keyword
            if limit_per_keyword is not None
            else self._settings.CRAWLER_DEFAULT_LIMIT_PER_KEYWORD
        )
        eff_delay = (
            request_delay_sec
            if request_delay_sec is not None
            else self._settings.CRAWLER_DEFAULT_DELAY_SEC
        )
        eff_conc = concurrency if concurrency is not None else self._settings.CRAWLER_DEFAULT_CONCURRENCY

        self._validate_limits(
            max_pages=eff_max_pages,
            limit_per_keyword=eff_limit,
            request_delay_sec=eff_delay,
            concurrency=eff_conc,
            enforce_min_delay=enforce_min_delay,
        )

        eff_max_contacts = (
            max_contact_fetches
            if max_contact_fetches is not None
            else self._settings.DIVAR_CONTACT_DEFAULT_PER_JOB
        )
        eff_contact_delay = (
            contact_delay_sec
            if contact_delay_sec is not None
            else self._settings.DIVAR_CONTACT_DEFAULT_DELAY_SEC
        )
        if collect_phone_numbers:
            if eff_max_contacts < 1 or eff_max_contacts > self._settings.DIVAR_CONTACT_MAX_PER_JOB:
                raise CompliancePolicyError(
                    f"max_contact_fetches must be between 1 and {self._settings.DIVAR_CONTACT_MAX_PER_JOB}."
                )
            if enforce_min_delay and eff_contact_delay < self._settings.DIVAR_CONTACT_MIN_DELAY_SEC:
                raise CompliancePolicyError(
                    f"contact_delay_sec ({eff_contact_delay}s) violates minimum polite contact delay "
                    f"({self._settings.DIVAR_CONTACT_MIN_DELAY_SEC}s)."
                )
            if eff_contact_delay > 120.0:
                raise CompliancePolicyError("contact_delay_sec cannot exceed 120.0s.")

        raw_keywords = [str(k).strip() for k in (keywords or []) if str(k).strip()]
        req_kw_ids = [int(kid) for kid in (keyword_ids or [])]
        if not raw_keywords and not req_kw_ids:
            raise DomainError("At least one keyword or keyword_id is required to start collection.")

        async with self._session_factory() as session:
            await seed_sources(session, registry=self._registry)

            # Resolve target sources
            enabled_sources = await self._source_repo.list_enabled(session)
            enabled_codes = {s.code for s in enabled_sources if self._registry.has_source(s.code)}

            if all_enabled_sources or not source_ids:
                resolved_sources = sorted(enabled_codes)
            else:
                resolved_sources = []
                for sc in source_ids:
                    code = str(sc).strip().lower()
                    if not self._registry.has_source(code):
                        raise ResourceNotFoundError(f"Unknown source '{code}'.")
                    if code not in enabled_codes:
                        raise DomainError(f"Source '{code}' is currently disabled.")
                    if code not in resolved_sources:
                        resolved_sources.append(code)

            if not resolved_sources:
                raise DomainError("No enabled data sources available for collection.")

            if collect_phone_numbers:
                if "divar" not in resolved_sources:
                    raise DomainError(
                        "Seller phone number collection requires the 'divar' source to be selected."
                    )
                auth_status = await self._divar_auth_service.get_status(session)
                if not auth_status["authenticated"]:
                    raise DomainError(
                        "Divar account login is required before enabling seller phone collection.",
                        status_code=401,
                    )
                if int(auth_status["daily_quota_remaining"]) <= 0:
                    raise CompliancePolicyError(
                        f"Daily contact safety quota reached ({auth_status['daily_fetches_used']}/{auth_status['daily_quota_limit']})."
                    )

            # Resolve target keywords (creating Keyword records for inline strings automatically)
            targets_by_id: dict[int, KeywordTarget] = {}
            for kid in req_kw_ids:
                kw_row = await self._keyword_repo.get_by_id(session, kid)
                if kw_row is None:
                    raise ResourceNotFoundError(f"Keyword ID {kid} not found.")
                if not kw_row.is_enabled:
                    raise DomainError(f"Keyword '{kw_row.original_keyword}' is disabled.")
                targets_by_id[kw_row.id] = KeywordTarget(
                    keyword_id=kw_row.id,
                    original_keyword=kw_row.original_keyword,
                    normalized_keyword=kw_row.normalized_keyword,
                    match_mode=kw_row.match_mode,
                    cities=list(kw_row.cities or []),
                    max_pages=kw_row.max_pages or eff_max_pages,
                )

            for raw_kw in raw_keywords:
                kw_row = await self._keyword_repo.get_or_create_by_text(
                    session,
                    raw_kw,
                    match_mode=match_mode,
                    cities=cities or [],
                    max_pages=eff_max_pages,
                )
                targets_by_id[kw_row.id] = KeywordTarget(
                    keyword_id=kw_row.id,
                    original_keyword=kw_row.original_keyword,
                    normalized_keyword=kw_row.normalized_keyword,
                    match_mode=match_mode or kw_row.match_mode,
                    cities=list(cities or kw_row.cities or []),
                    max_pages=eff_max_pages,
                )

            keyword_targets = list(targets_by_id.values())
            job_id = f"job_{uuid.uuid4().hex[:12]}"
            config_json: dict[str, Any] = {
                "sources": resolved_sources,
                "keywords": [k.original_keyword for k in keyword_targets],
                "keyword_ids": [k.keyword_id for k in keyword_targets],
                "cities": list(cities or []),
                "max_pages": eff_max_pages,
                "limit_per_keyword": eff_limit,
                "request_delay_sec": eff_delay,
                "concurrency": eff_conc,
                "match_mode": match_mode,
                "collect_phone_numbers": bool(collect_phone_numbers),
                "max_contact_fetches": eff_max_contacts if collect_phone_numbers else 0,
                "contact_delay_sec": eff_contact_delay if collect_phone_numbers else 0.0,
            }
            await self._job_repo.create_job(
                session,
                job_id=job_id,
                source_ids=resolved_sources,
                keyword_ids=[k.keyword_id for k in keyword_targets],
                config_json=config_json,
                name=name or f"Collection: {', '.join(k.original_keyword for k in keyword_targets[:3])}",
                trigger_type=trigger_type,
            )

        exec_cfg = JobExecutionConfig(
            job_id=job_id,
            source_codes=resolved_sources,
            keywords=keyword_targets,
            cities=list(cities or []),
            max_pages=eff_max_pages,
            limit_per_keyword=eff_limit,
            request_delay_sec=eff_delay,
            concurrency=eff_conc,
            trigger_type=trigger_type,
            collect_phone_numbers=bool(collect_phone_numbers),
            max_contact_fetches=eff_max_contacts,
            contact_delay_sec=eff_contact_delay,
            respect_contact_spacing=(
                respect_contact_spacing if respect_contact_spacing is not None else enforce_min_delay
            ),
        )
        engine = MultiSourceCrawlerEngine(
            session_factory=self._session_factory,
            registry=self._registry,
            config=exec_cfg,
            divar_auth_service=self._divar_auth_service if collect_phone_numbers else None,
        )

        async def _runner() -> None:
            try:
                await engine.run()
            except Exception as exc:
                logger.exception("worker_job_crashed", job_id=job_id, error=str(exc))
                async with self._session_factory() as session:
                    await self._job_repo.set_job_status(
                        session, job_id, "failed", str(exc), finished=True
                    )
            finally:
                self._handles.pop(job_id, None)

        task = asyncio.create_task(_runner(), name=f"crawler-{job_id}")
        self._handles[job_id] = ActiveJobHandle(
            job_id=job_id,
            engine=engine,
            task=task,
            keyword_ids={k.keyword_id for k in keyword_targets},
            source_codes=resolved_sources,
        )
        return job_id

    def _resolve_handle(self, job_id: Optional[str]) -> ActiveJobHandle:
        self._prune_finished()
        if not self._handles:
            raise JobConflictError("No active collection job found.")
        if job_id:
            handle = self._handles.get(job_id)
            if handle is None:
                raise ResourceNotFoundError(f"Collection job '{job_id}' is not currently running.")
            return handle
        # Default to most recently started active job
        last_id = list(self._handles.keys())[-1]
        return self._handles[last_id]

    async def pause_job(self, job_id: Optional[str] = None) -> str:
        handle = self._resolve_handle(job_id)
        if handle.engine.is_paused:
            raise JobConflictError(f"Job '{handle.job_id}' is already paused.")
        handle.engine.pause()
        async with self._session_factory() as session:
            await self._job_repo.set_job_status(session, handle.job_id, "paused")
            await self._job_repo.add_log(
                session,
                job_id=handle.job_id,
                level="INFO",
                event="job_paused",
                message=f"Job '{handle.job_id}' paused by user.",
            )
        return handle.job_id

    async def resume_job(self, job_id: Optional[str] = None) -> str:
        handle = self._resolve_handle(job_id)
        if not handle.engine.is_paused:
            raise JobConflictError(f"Job '{handle.job_id}' is not paused.")
        handle.engine.resume()
        async with self._session_factory() as session:
            await self._job_repo.set_job_status(session, handle.job_id, "running")
            await self._job_repo.add_log(
                session,
                job_id=handle.job_id,
                level="INFO",
                event="job_resumed",
                message=f"Job '{handle.job_id}' resumed by user.",
            )
        return handle.job_id

    async def stop_job(self, job_id: Optional[str] = None) -> str:
        handle = self._resolve_handle(job_id)
        handle.engine.request_stop()
        async with self._session_factory() as session:
            await self._job_repo.add_log(
                session,
                job_id=handle.job_id,
                level="INFO",
                event="stop_requested",
                message=f"Stop requested for job '{handle.job_id}'; finishing current step cleanly.",
            )
        return handle.job_id

    async def wait_for_job(self, job_id: str, timeout: float = 15.0) -> None:
        handle = self._handles.get(job_id)
        if handle is not None:
            await asyncio.wait_for(asyncio.shield(handle.task), timeout=timeout)

    async def wait_for_all(self, timeout: float = 15.0) -> None:
        tasks = [asyncio.shield(h.task) for h in list(self._handles.values()) if not h.task.done()]
        if tasks:
            await asyncio.wait_for(asyncio.gather(*tasks, return_exceptions=True), timeout=timeout)

    async def shutdown(self) -> None:
        """Gracefully signal all active jobs to stop and wait for clean teardown."""
        self._prune_finished()
        for handle in list(self._handles.values()):
            handle.engine.request_stop()
        try:
            await self.wait_for_all(timeout=5.0)
        except asyncio.TimeoutError:
            for handle in list(self._handles.values()):
                if not handle.task.done():
                    handle.task.cancel()
        self._handles.clear()
