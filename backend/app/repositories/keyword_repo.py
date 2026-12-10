"""Repository for user-defined keywords, matching configs, recurring schedules, and stats."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.exceptions import DuplicateResourceError
from backend.app.database.base import utcnow
from backend.app.models.keyword import Keyword
from backend.app.models.listing_keyword import ListingKeyword
from backend.app.utils.persian_text import normalize_for_matching


class KeywordRepository:
    """Manages CRUD, schedule evaluation, and keyword-level statistics."""

    async def list_all(
        self,
        session: AsyncSession,
        *,
        enabled_only: bool = False,
        search: Optional[str] = None,
    ) -> list[Keyword]:
        stmt = select(Keyword)
        if enabled_only:
            stmt = stmt.where(Keyword.is_enabled.is_(True))
        if search and search.strip():
            norm = normalize_for_matching(search)
            like_pat = f"%{norm}%"
            stmt = stmt.where(
                Keyword.normalized_keyword.ilike(like_pat)
                | Keyword.original_keyword.ilike(f"%{search.strip()}%")
            )
        stmt = stmt.order_by(Keyword.created_at.desc(), Keyword.id.desc())
        result = await session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_id(self, session: AsyncSession, keyword_id: int) -> Optional[Keyword]:
        stmt = select(Keyword).where(Keyword.id == keyword_id)
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_normalized(
        self, session: AsyncSession, normalized_keyword: str
    ) -> Optional[Keyword]:
        stmt = select(Keyword).where(Keyword.normalized_keyword == normalized_keyword)
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    async def create(
        self,
        session: AsyncSession,
        *,
        original_keyword: str,
        match_mode: str = "partial",
        is_enabled: bool = True,
        schedule_enabled: bool = False,
        schedule_interval_minutes: Optional[int] = None,
        preferred_sources: Optional[list[str]] = None,
        cities: Optional[list[str]] = None,
        max_pages: int = 5,
    ) -> Keyword:
        cleaned_original = original_keyword.strip()
        normalized = normalize_for_matching(cleaned_original)
        if not normalized:
            raise ValueError("Keyword cannot be empty after normalization.")

        existing = await self.get_by_normalized(session, normalized)
        if existing is not None:
            raise DuplicateResourceError(
                f"Keyword '{cleaned_original}' already exists (normalized: '{normalized}')."
            )

        now = utcnow()
        next_run = None
        if schedule_enabled and schedule_interval_minutes:
            next_run = now + timedelta(minutes=int(schedule_interval_minutes))

        kw = Keyword(
            original_keyword=cleaned_original,
            normalized_keyword=normalized,
            match_mode=match_mode,
            is_enabled=is_enabled,
            schedule_enabled=schedule_enabled,
            schedule_interval_minutes=schedule_interval_minutes,
            next_run_at=next_run,
            preferred_sources=list(preferred_sources or []),
            cities=list(cities or []),
            max_pages=max_pages,
        )
        session.add(kw)
        await session.commit()
        await session.refresh(kw)
        return kw

    async def get_or_create_by_text(
        self,
        session: AsyncSession,
        original_keyword: str,
        *,
        match_mode: str = "partial",
        cities: Optional[list[str]] = None,
        max_pages: int = 5,
    ) -> Keyword:
        """Resolve an inline keyword string to an existing or newly created Keyword record."""
        cleaned_original = original_keyword.strip()
        normalized = normalize_for_matching(cleaned_original)
        if not normalized:
            raise ValueError("Keyword cannot be empty.")

        existing = await self.get_by_normalized(session, normalized)
        if existing is not None:
            return existing

        kw = Keyword(
            original_keyword=cleaned_original,
            normalized_keyword=normalized,
            match_mode=match_mode,
            is_enabled=True,
            schedule_enabled=False,
            preferred_sources=[],
            cities=list(cities or []),
            max_pages=max_pages,
        )
        session.add(kw)
        await session.flush()
        return kw

    async def update(
        self,
        session: AsyncSession,
        kw: Keyword,
        **updates: Any,
    ) -> Keyword:
        if "original_keyword" in updates and updates["original_keyword"] is not None:
            cleaned = str(updates["original_keyword"]).strip()
            normalized = normalize_for_matching(cleaned)
            if not normalized:
                raise ValueError("Keyword cannot be empty.")
            conflict = await self.get_by_normalized(session, normalized)
            if conflict is not None and conflict.id != kw.id:
                raise DuplicateResourceError(
                    f"Another keyword already uses normalized value '{normalized}'."
                )
            kw.original_keyword = cleaned
            kw.normalized_keyword = normalized

        for field_name in (
            "match_mode",
            "is_enabled",
            "schedule_enabled",
            "schedule_interval_minutes",
            "preferred_sources",
            "cities",
            "max_pages",
        ):
            if field_name in updates and updates[field_name] is not None:
                setattr(kw, field_name, updates[field_name])

        if kw.schedule_enabled and kw.schedule_interval_minutes:
            if kw.next_run_at is None or "schedule_interval_minutes" in updates or "schedule_enabled" in updates:
                kw.next_run_at = utcnow() + timedelta(minutes=int(kw.schedule_interval_minutes))
        elif not kw.schedule_enabled:
            kw.next_run_at = None

        kw.updated_at = utcnow()
        await session.commit()
        await session.refresh(kw)
        return kw

    async def delete(self, session: AsyncSession, kw: Keyword) -> None:
        await session.delete(kw)
        await session.commit()

    async def record_run_outcome(
        self,
        session: AsyncSession,
        keyword_id: int,
        *,
        status: str,
        discovered_delta: int = 0,
        saved_delta: int = 0,
        error_message: Optional[str] = None,
        run_time: Optional[datetime] = None,
    ) -> None:
        kw = await self.get_by_id(session, keyword_id)
        if kw is None:
            return
        ts = run_time or utcnow()
        kw.last_run_at = ts
        kw.last_status = status
        kw.last_error = error_message
        if status in {"completed", "partial_success"}:
            kw.last_success_at = ts
        kw.discovered_count = int(kw.discovered_count or 0) + max(0, discovered_delta)
        kw.saved_count = int(kw.saved_count or 0) + max(0, saved_delta)
        if kw.schedule_enabled and kw.schedule_interval_minutes:
            kw.next_run_at = ts + timedelta(minutes=int(kw.schedule_interval_minutes))
        kw.updated_at = ts
        await session.commit()

    async def list_due_scheduled(
        self, session: AsyncSession, now: Optional[datetime] = None
    ) -> list[Keyword]:
        """Return enabled scheduled keywords whose next_run_at has arrived."""
        ref_now = now or utcnow()
        stmt = (
            select(Keyword)
            .where(
                Keyword.is_enabled.is_(True),
                Keyword.schedule_enabled.is_(True),
                Keyword.schedule_interval_minutes.is_not(None),
                (Keyword.next_run_at.is_(None)) | (Keyword.next_run_at <= ref_now),
            )
            .order_by(Keyword.next_run_at.asc())
        )
        result = await session.execute(stmt)
        return list(result.scalars().all())

    async def get_linked_listing_counts(self, session: AsyncSession) -> dict[int, int]:
        """Return mapping {keyword_id: distinct_listing_count} from listing_keywords."""
        stmt = select(
            ListingKeyword.keyword_id,
            func.count(ListingKeyword.listing_id),
        ).group_by(ListingKeyword.keyword_id)
        rows = (await session.execute(stmt)).all()
        return {int(k): int(cnt) for k, cnt in rows}
