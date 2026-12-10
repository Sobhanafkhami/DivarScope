"""Service layer managing multi-source discovery, safe configuration, and healthchecks."""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.exceptions import ResourceNotFoundError
from backend.app.core.security import sanitize_public_config
from backend.app.crawler.adapters.registry import SourceRegistry, get_default_source_registry
from backend.app.database.base import utcnow
from backend.app.database.seed import seed_sources
from backend.app.repositories.source_repo import SourceRepository


class SourceService:
    """Bridges SourceRegistry adapters with persistent source state and metrics."""

    def __init__(self, registry: Optional[SourceRegistry] = None) -> None:
        self._registry = registry or get_default_source_registry()
        self._repo = SourceRepository()

    async def _serialize_source(self, session: AsyncSession, source: Any) -> dict[str, Any]:
        metrics = await self._repo.get_source_metrics(session, source.code)
        return {
            "id": source.id,
            "code": source.code,
            "display_name": source.display_name,
            "base_url": source.base_url,
            "is_enabled": source.is_enabled,
            "capabilities": dict(source.capabilities or {}),
            "config": sanitize_public_config(source.config_json),
            "health_status": source.health_status,
            "last_health_check_at": source.last_health_check_at,
            "last_error": source.last_error,
            **metrics,
        }

    async def list_sources(self, session: AsyncSession) -> list[dict[str, Any]]:
        await seed_sources(session, registry=self._registry)
        rows = await self._repo.list_all(session)
        return [await self._serialize_source(session, row) for row in rows]

    async def get_source(self, session: AsyncSession, source_code: str) -> dict[str, Any]:
        await seed_sources(session, registry=self._registry)
        row = await self._repo.get_by_code(session, source_code)
        if row is None:
            raise ResourceNotFoundError(f"Source '{source_code}' not found.")
        return await self._serialize_source(session, row)

    async def update_source(
        self,
        session: AsyncSession,
        source_code: str,
        *,
        is_enabled: Optional[bool] = None,
        config_updates: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        await seed_sources(session, registry=self._registry)
        row = await self._repo.get_by_code(session, source_code)
        if row is None:
            raise ResourceNotFoundError(f"Source '{source_code}' not found.")
        updated = await self._repo.update_source(
            session, row, is_enabled=is_enabled, config_updates=config_updates
        )
        return await self._serialize_source(session, updated)

    async def run_healthcheck(self, session: AsyncSession, source_code: str) -> dict[str, Any]:
        await seed_sources(session, registry=self._registry)
        row = await self._repo.get_by_code(session, source_code)
        if row is None or not self._registry.has_source(source_code):
            raise ResourceNotFoundError(f"Source '{source_code}' is not registered.")

        adapter = self._registry.create(source_code, config=dict(row.config_json or {}))
        checked_at = utcnow()
        try:
            result = await adapter.healthcheck()
        finally:
            await adapter.close()

        await self._repo.record_health_check(
            session,
            source_code,
            health_status=result.status,
            last_error=None if result.healthy else result.message,
            checked_at=checked_at,
        )
        return {
            "source_id": result.source_id,
            "healthy": result.healthy,
            "status": result.status,
            "latency_ms": result.latency_ms,
            "message": result.message,
            "checked_at": checked_at,
        }
