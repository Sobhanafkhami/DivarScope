"""Repository for managing registered classified-ad data sources and per-source stats."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.security import sanitize_public_config
from backend.app.database.base import utcnow
from backend.app.models.collection_job import CollectionJobKeyword
from backend.app.models.collection_log import CollectionLog
from backend.app.models.listing import Listing
from backend.app.models.source import Source


class SourceRepository:
    """CRUD, sync, health updates, and analytics queries for the sources table."""

    async def list_all(self, session: AsyncSession) -> list[Source]:
        stmt = select(Source).order_by(Source.id.asc())
        result = await session.execute(stmt)
        return list(result.scalars().all())

    async def list_enabled(self, session: AsyncSession) -> list[Source]:
        stmt = select(Source).where(Source.is_enabled.is_(True)).order_by(Source.id.asc())
        result = await session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_code(self, session: AsyncSession, code: str) -> Optional[Source]:
        stmt = select(Source).where(Source.code == code.strip().lower())
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_id(self, session: AsyncSession, source_id: int) -> Optional[Source]:
        stmt = select(Source).where(Source.id == source_id)
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    async def upsert_from_metadata(
        self,
        session: AsyncSession,
        *,
        code: str,
        display_name: str,
        base_url: str,
        capabilities: dict[str, Any],
        default_config: dict[str, Any],
        is_enabled_default: bool = True,
    ) -> Source:
        """Idempotently register/refresh a source without clobbering user overrides."""
        norm_code = code.strip().lower()
        existing = await self.get_by_code(session, norm_code)
        if existing is None:
            source = Source(
                code=norm_code,
                display_name=display_name,
                base_url=base_url,
                is_enabled=is_enabled_default,
                capabilities=dict(capabilities),
                config_json=sanitize_public_config(default_config),
                health_status="unknown",
            )
            session.add(source)
            await session.flush()
            return source

        existing.display_name = display_name
        existing.base_url = base_url
        existing.capabilities = dict(capabilities)
        merged_cfg = dict(sanitize_public_config(default_config))
        merged_cfg.update(existing.config_json or {})
        existing.config_json = merged_cfg
        existing.updated_at = utcnow()
        await session.flush()
        return existing

    async def update_source(
        self,
        session: AsyncSession,
        source: Source,
        *,
        is_enabled: Optional[bool] = None,
        config_updates: Optional[dict[str, Any]] = None,
    ) -> Source:
        if is_enabled is not None:
            source.is_enabled = bool(is_enabled)
        if config_updates is not None:
            safe_updates = sanitize_public_config(config_updates)
            merged = dict(source.config_json or {})
            merged.update(safe_updates)
            source.config_json = merged
        source.updated_at = utcnow()
        await session.commit()
        await session.refresh(source)
        return source

    async def record_health_check(
        self,
        session: AsyncSession,
        source_code: str,
        *,
        health_status: str,
        last_error: Optional[str] = None,
        checked_at: Optional[datetime] = None,
    ) -> Optional[Source]:
        source = await self.get_by_code(session, source_code)
        if source is None:
            return None
        source.health_status = health_status
        source.last_health_check_at = checked_at or utcnow()
        source.last_error = last_error
        source.updated_at = utcnow()
        await session.commit()
        await session.refresh(source)
        return source

    async def get_source_metrics(self, session: AsyncSession, source_code: str) -> dict[str, Any]:
        """Compute listing, job task, and error counters for a single source."""
        listings_count = (
            await session.execute(
                select(func.count(Listing.id)).where(Listing.source_code == source_code)
            )
        ).scalar_one()

        active_listings_count = (
            await session.execute(
                select(func.count(Listing.id)).where(
                    Listing.source_code == source_code,
                    Listing.status == "active",
                )
            )
        ).scalar_one()

        tasks_count = (
            await session.execute(
                select(func.count(CollectionJobKeyword.id)).where(
                    CollectionJobKeyword.source_code == source_code
                )
            )
        ).scalar_one()

        errors_count = (
            await session.execute(
                select(func.count(CollectionLog.id)).where(
                    CollectionLog.source_code == source_code,
                    CollectionLog.level == "ERROR",
                )
            )
        ).scalar_one()

        recent_errors_rows = (
            await session.execute(
                select(CollectionLog)
                .where(
                    CollectionLog.source_code == source_code,
                    CollectionLog.level.in_(["ERROR", "WARNING"]),
                )
                .order_by(CollectionLog.timestamp.desc())
                .limit(10)
            )
        ).scalars().all()

        return {
            "total_listings": int(listings_count or 0),
            "active_listings": int(active_listings_count or 0),
            "total_tasks": int(tasks_count or 0),
            "error_logs_count": int(errors_count or 0),
            "recent_errors": [
                {
                    "timestamp": row.timestamp.isoformat(),
                    "level": row.level,
                    "event": row.event,
                    "message": row.message,
                    "job_id": row.job_id,
                }
                for row in recent_errors_rows
            ],
        }
