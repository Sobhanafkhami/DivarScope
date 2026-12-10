"""Background capped queue manager for polite sequential seller phone lookups on stored Divar listings."""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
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
from backend.app.repositories.listing_repo import ListingRepository
from backend.app.services.divar_auth_service import DivarAuthService

logger = get_logger(__name__)


@dataclass
class ContactQueueConfig:
    """Validated category-agnostic parameters for a single bounded contact lookup queue run."""

    mode: str = "all_unfetched"  # "all_unfetched" | "filtered"
    max_items: int = 10
    delay_sec: float = 15.0
    skip_unavailable: bool = True
    # Optional universal filters (applied when mode == "filtered")
    search: Optional[str] = None
    keyword_id: Optional[int] = None
    category: Optional[str] = None
    city: Optional[str] = None
    location: Optional[str] = None
    min_price: Optional[int] = None
    max_price: Optional[int] = None
    is_valid: Optional[bool] = None
    # Internal flag used in deterministic tests to avoid wall-clock sleep
    respect_sleep: bool = True


@dataclass
class ContactQueueState:
    """In-memory snapshot of the active or most recent contact queue run."""

    queue_id: Optional[str] = None
    mode: str = "all_unfetched"
    status: str = "idle"  # idle | running | paused | stopping | completed | stopped | stopped_restricted | failed
    stop_reason: Optional[str] = None
    delay_sec: float = 15.0
    matched_total: int = 0
    queued_total: int = 0
    processed: int = 0
    fetched: int = 0
    unavailable: int = 0
    errors: int = 0
    current_listing_id: Optional[int] = None
    current_external_id: Optional[str] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    recent_events: list[dict[str, Any]] = field(default_factory=list)


class ContactQueueManager:
    """Processes a strictly capped queue of existing Divar listings one by one with polite spacing."""

    MAX_EVENTS = 100

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        divar_auth_service: Optional[DivarAuthService] = None,
        settings: Optional[Settings] = None,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings or get_settings()
        self._auth_service = divar_auth_service or DivarAuthService(settings=self._settings)
        self._listing_repo = ListingRepository()

        self._task: Optional[asyncio.Task] = None
        self._pause_event = asyncio.Event()
        self._pause_event.set()
        self._stop_requested = False
        self._state = ContactQueueState()

    @property
    def is_running(self) -> bool:
        return self._task is not None and not self._task.done()

    def _validate_config(self, cfg: ContactQueueConfig) -> None:
        if cfg.mode not in {"all_unfetched", "filtered"}:
            raise CompliancePolicyError("Queue mode must be 'all_unfetched' or 'filtered'.")
        max_cap = self._settings.DIVAR_CONTACT_MAX_PER_JOB
        if cfg.max_items < 1 or cfg.max_items > max_cap:
            raise CompliancePolicyError(
                f"max_items must be between 1 and {max_cap} per queue run to protect your Divar account."
            )
        min_delay = self._settings.DIVAR_CONTACT_MIN_DELAY_SEC
        if cfg.delay_sec < min_delay or cfg.delay_sec > 120.0:
            raise CompliancePolicyError(
                f"delay_sec must be between {min_delay:.1f}s and 120.0s."
            )

    def _filter_kwargs(self, cfg: ContactQueueConfig) -> dict[str, Any]:
        if cfg.mode != "filtered":
            return {"skip_unavailable": cfg.skip_unavailable}
        return {
            "search": cfg.search,
            "keyword_id": cfg.keyword_id,
            "category": cfg.category,
            "city": cfg.city,
            "location": cfg.location,
            "min_price": cfg.min_price,
            "max_price": cfg.max_price,
            "is_valid": cfg.is_valid,
            "skip_unavailable": cfg.skip_unavailable,
        }

    def _add_event(
        self,
        level: str,
        event: str,
        message: str,
        *,
        listing_id: Optional[int] = None,
        external_id: Optional[str] = None,
        phone: Optional[str] = None,
    ) -> None:
        entry = {
            "timestamp": datetime.now(timezone.utc),
            "level": level,
            "event": event,
            "message": message,
            "listing_id": listing_id,
            "external_id": external_id,
            "contact_phone": phone,
        }
        self._state.recent_events.insert(0, entry)
        if len(self._state.recent_events) > self.MAX_EVENTS:
            self._state.recent_events = self._state.recent_events[: self.MAX_EVENTS]

    async def preview_queue(self, session: AsyncSession, cfg: ContactQueueConfig) -> dict[str, Any]:
        """Preview matched unfetched Divar listings and effective capped queue size without starting."""
        self._validate_config(cfg)
        auth = await self._auth_service.get_status(session)
        remaining = int(auth["daily_quota_remaining"])
        effective_cap = max(0, min(cfg.max_items, remaining))

        sample_limit = max(effective_cap, min(cfg.max_items, 10))
        rows, matched_total = await self._listing_repo.query_contact_queue_candidates(
            session,
            source_code="divar",
            limit=sample_limit,
            **self._filter_kwargs(cfg),
        )
        effective_count = min(matched_total, effective_cap)
        est_duration_sec = (
            max(0.0, (effective_count - 1) * cfg.delay_sec) if effective_count > 1 else 0.0
        )

        return {
            "mode": cfg.mode,
            "authenticated": bool(auth["authenticated"]),
            "matched_total": matched_total,
            "requested_max_items": cfg.max_items,
            "daily_quota_remaining": remaining,
            "daily_quota_limit": int(auth["daily_quota_limit"]),
            "effective_queue_size": effective_count,
            "delay_sec": cfg.delay_sec,
            "estimated_duration_sec": round(est_duration_sec, 1),
            "sample_listings": [
                {
                    "id": r.id,
                    "external_id": r.external_id,
                    "title": r.title,
                    "category": r.category,
                    "city": r.city,
                    "location": r.location,
                    "price_amount": r.price_amount,
                }
                for r in rows[: min(10, effective_count if effective_count > 0 else len(rows))]
            ],
        }

    async def _cooperative_sleep(self, seconds: float) -> bool:
        """Sleep politely in small slices so pause/stop respond immediately. Returns True if stop requested."""
        remaining = max(0.0, float(seconds))
        while remaining > 0:
            if self._stop_requested:
                return True
            while not self._pause_event.is_set():
                if self._stop_requested:
                    return True
                await asyncio.sleep(0.15)
            step = min(0.25, remaining)
            await asyncio.sleep(step)
            remaining -= step
        return self._stop_requested

    async def _wait_if_paused(self) -> bool:
        while not self._pause_event.is_set():
            if self._stop_requested:
                return True
            await asyncio.sleep(0.15)
        return self._stop_requested

    async def start_queue(self, cfg: ContactQueueConfig) -> dict[str, Any]:
        """Validate safety caps & Divar auth, snapshot candidates, and start sequential background queue."""
        self._validate_config(cfg)
        if self.is_running:
            raise JobConflictError(f"Contact queue '{self._state.queue_id}' is already active.")

        async with self._session_factory() as session:
            auth = await self._auth_service.get_status(session)
            if not auth["authenticated"]:
                raise DomainError(
                    "Divar account login is required before starting the contact lookup queue.",
                    status_code=401,
                )
            remaining = int(auth["daily_quota_remaining"])
            if remaining <= 0:
                raise CompliancePolicyError(
                    f"Daily contact safety quota exhausted ({auth['daily_fetches_used']}/{auth['daily_quota_limit']}). "
                    "Wait until tomorrow (Tehran time) or adjust your daily safety cap."
                )

            effective_cap = min(cfg.max_items, remaining)
            rows, matched_total = await self._listing_repo.query_contact_queue_candidates(
                session,
                source_code="divar",
                limit=effective_cap,
                **self._filter_kwargs(cfg),
            )

        if not rows:
            raise DomainError(
                "No unfetched Divar listings match the selected queue scope/filters.",
                status_code=404,
            )

        candidates = [(r.id, r.external_id) for r in rows]
        queue_id = f"cqueue_{uuid.uuid4().hex[:10]}"

        self._stop_requested = False
        self._pause_event.set()
        self._state = ContactQueueState(
            queue_id=queue_id,
            mode=cfg.mode,
            status="running",
            stop_reason=None,
            delay_sec=cfg.delay_sec,
            matched_total=matched_total,
            queued_total=len(candidates),
            started_at=datetime.now(timezone.utc),
        )
        self._add_event(
            "INFO",
            "queue_started",
            (
                f"Started {cfg.mode} contact queue with {len(candidates)} Divar listing(s) "
                f"(out of {matched_total} unfetched matched) at {cfg.delay_sec:.1f}s delay."
            ),
        )

        async def runner() -> None:
            try:
                for idx, (lid, ext_id) in enumerate(candidates):
                    if await self._wait_if_paused():
                        self._state.status = "stopped"
                        self._state.stop_reason = "Stopped by user request."
                        self._add_event("INFO", "queue_stopped", self._state.stop_reason)
                        break

                    if idx > 0 and cfg.respect_sleep:
                        if await self._cooperative_sleep(cfg.delay_sec):
                            self._state.status = "stopped"
                            self._state.stop_reason = "Stopped by user request."
                            self._add_event("INFO", "queue_stopped", self._state.stop_reason)
                            break

                    self._state.current_listing_id = lid
                    self._state.current_external_id = ext_id
                    try:
                        async with self._session_factory() as session:
                            res = await self._auth_service.fetch_contact_for_listing(
                                session,
                                lid,
                                min_delay_sec=cfg.delay_sec,
                                respect_spacing=False,  # Queue already enforces polite delay_sec
                            )
                        self._state.processed += 1
                        c_status = str(res["contact_status"])
                        if c_status == "fetched" and res.get("contact_phone"):
                            self._state.fetched += 1
                            self._add_event(
                                "INFO",
                                "contact_fetched",
                                f"Fetched phone {res['contact_phone']} for {ext_id} ({res['daily_quota_remaining']}/{res['daily_quota_limit']} daily left).",
                                listing_id=lid,
                                external_id=ext_id,
                                phone=str(res["contact_phone"]),
                            )
                        elif c_status in ("auth_required", "rate_limited", "captcha_required"):
                            self._state.errors += 1
                            self._state.status = "stopped_restricted"
                            self._state.stop_reason = f"Halted immediately ({c_status}): {res['message']}"
                            self._add_event(
                                "WARNING",
                                "queue_halted_restricted",
                                self._state.stop_reason,
                                listing_id=lid,
                                external_id=ext_id,
                            )
                            break
                        else:
                            self._state.unavailable += 1
                            self._add_event(
                                "INFO",
                                "contact_unavailable",
                                f"No direct phone for {ext_id} ({c_status}).",
                                listing_id=lid,
                                external_id=ext_id,
                            )

                        if int(res.get("daily_quota_remaining", 0)) <= 0 and idx + 1 < len(candidates):
                            self._state.status = "completed"
                            self._state.stop_reason = "Reached daily safety quota; stopping queue cleanly."
                            self._add_event("WARNING", "daily_quota_reached", self._state.stop_reason)
                            break

                    except (CompliancePolicyError, DomainError) as exc:
                        self._state.status = "stopped_restricted"
                        self._state.stop_reason = exc.message
                        self._add_event(
                            "WARNING",
                            "queue_halted_policy",
                            exc.message,
                            listing_id=lid,
                            external_id=ext_id,
                        )
                        break
                    except Exception as exc:
                        self._state.errors += 1
                        self._state.processed += 1
                        self._add_event(
                            "ERROR",
                            "contact_lookup_error",
                            f"Error looking up {ext_id}: {exc}",
                            listing_id=lid,
                            external_id=ext_id,
                        )

                if self._state.status in {"running", "paused", "stopping"}:
                    self._state.status = "completed"
                    if not self._state.stop_reason:
                        self._state.stop_reason = (
                            f"Completed queue: {self._state.fetched} phone(s) fetched, "
                            f"{self._state.unavailable} unavailable, {self._state.errors} error(s)."
                        )
                    self._add_event("INFO", "queue_completed", self._state.stop_reason)
            except Exception as exc:
                logger.exception("contact_queue_crashed", queue_id=queue_id, error=str(exc))
                self._state.status = "failed"
                self._state.stop_reason = str(exc)
                self._add_event("ERROR", "queue_failed", str(exc))
            finally:
                self._state.current_listing_id = None
                self._state.current_external_id = None
                self._state.finished_at = datetime.now(timezone.utc)

        self._task = asyncio.create_task(runner(), name=f"contact-queue-{queue_id}")
        async with self._session_factory() as session:
            return await self.get_status(session)

    def pause(self) -> dict[str, Any]:
        if not self.is_running:
            raise JobConflictError("No active contact queue to pause.")
        if not self._pause_event.is_set():
            raise JobConflictError("Contact queue is already paused.")
        self._pause_event.clear()
        self._state.status = "paused"
        self._add_event("INFO", "queue_paused", "Contact queue paused by user.")
        return {
            "queue_id": self._state.queue_id or "",
            "status": "paused",
            "message": f"Paused contact queue {self._state.queue_id}.",
        }

    def resume(self) -> dict[str, Any]:
        if not self.is_running:
            raise JobConflictError("No paused contact queue to resume.")
        if self._pause_event.is_set():
            raise JobConflictError("Contact queue is not paused.")
        self._pause_event.set()
        self._state.status = "running"
        self._add_event("INFO", "queue_resumed", "Contact queue resumed by user.")
        return {
            "queue_id": self._state.queue_id or "",
            "status": "running",
            "message": f"Resumed contact queue {self._state.queue_id}.",
        }

    def stop(self) -> dict[str, Any]:
        if not self.is_running:
            raise ResourceNotFoundError("No active contact queue to stop.")
        self._stop_requested = True
        self._pause_event.set()
        self._state.status = "stopping"
        self._add_event("INFO", "stop_requested", "Stop requested; halting contact queue cleanly.")
        return {
            "queue_id": self._state.queue_id or "",
            "status": "stopping",
            "message": f"Stopping contact queue {self._state.queue_id}.",
        }

    async def get_status(self, session: AsyncSession) -> dict[str, Any]:
        auth = await self._auth_service.get_status(session)
        queued = self._state.queued_total
        progress = round((self._state.processed / queued) * 100.0, 1) if queued > 0 else 0.0
        return {
            "is_running": self.is_running,
            "queue_id": self._state.queue_id,
            "mode": self._state.mode,
            "status": self._state.status,
            "stop_reason": self._state.stop_reason,
            "delay_sec": self._state.delay_sec,
            "matched_total": self._state.matched_total,
            "queued_total": queued,
            "processed": self._state.processed,
            "fetched": self._state.fetched,
            "unavailable": self._state.unavailable,
            "errors": self._state.errors,
            "progress_percent": min(100.0, progress),
            "current_listing_id": self._state.current_listing_id,
            "current_external_id": self._state.current_external_id,
            "started_at": self._state.started_at,
            "finished_at": self._state.finished_at,
            "daily_fetches_used": int(auth["daily_fetches_used"]),
            "daily_quota_limit": int(auth["daily_quota_limit"]),
            "daily_quota_remaining": int(auth["daily_quota_remaining"]),
            "recent_events": list(self._state.recent_events),
        }

    async def wait_for_current(self, timeout: float = 10.0) -> None:
        if self._task is not None:
            await asyncio.wait_for(asyncio.shield(self._task), timeout=timeout)

    async def shutdown(self) -> None:
        if self.is_running:
            self._stop_requested = True
            self._pause_event.set()
            try:
                await self.wait_for_current(timeout=5.0)
            except Exception:
                if self._task is not None:
                    self._task.cancel()
