"""Central SourceRegistry managing all pluggable classified-ad SourceAdapters."""

from __future__ import annotations

from typing import Any, Callable, Optional, Type

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.exceptions import ResourceNotFoundError
from backend.app.crawler.adapters.base import SourceAdapter, SourceMetadata
from backend.app.repositories.source_repo import SourceRepository

AdapterFactory = Callable[[Optional[dict[str, Any]]], SourceAdapter]


class SourceRegistry:
    """Registers, validates, instantiates, and synchronizes multi-source adapters."""

    def __init__(self) -> None:
        self._metadata: dict[str, SourceMetadata] = {}
        self._factories: dict[str, AdapterFactory] = {}

    def register(
        self,
        adapter_cls: Type[SourceAdapter],
        *,
        factory: Optional[AdapterFactory] = None,
    ) -> None:
        """Register a SourceAdapter subclass (or custom factory) by its unique source_id."""
        meta = adapter_cls.metadata
        code = meta.source_id.strip().lower()
        self._metadata[code] = meta
        self._factories[code] = factory if factory is not None else (lambda cfg: adapter_cls(config=cfg))

    def unregister(self, source_id: str) -> None:
        code = source_id.strip().lower()
        self._metadata.pop(code, None)
        self._factories.pop(code, None)

    def has_source(self, source_id: str) -> bool:
        return source_id.strip().lower() in self._factories

    def get_metadata(self, source_id: str) -> SourceMetadata:
        code = source_id.strip().lower()
        meta = self._metadata.get(code)
        if meta is None:
            raise ResourceNotFoundError(f"Source adapter '{source_id}' is not registered.")
        return meta

    def list_metadata(self) -> list[SourceMetadata]:
        return [self._metadata[k] for k in sorted(self._metadata.keys())]

    def list_source_ids(self) -> list[str]:
        return sorted(self._factories.keys())

    def create(
        self, source_id: str, config: Optional[dict[str, Any]] = None
    ) -> SourceAdapter:
        """Instantiate a configured adapter for the given source_id."""
        code = source_id.strip().lower()
        factory = self._factories.get(code)
        if factory is None:
            raise ResourceNotFoundError(f"Source adapter '{source_id}' is not registered.")
        return factory(config)

    async def sync_to_db(self, session: AsyncSession) -> list[str]:
        """Ensure every registered source adapter has an up-to-date row in the sources table."""
        repo = SourceRepository()
        synced: list[str] = []
        for meta in self.list_metadata():
            await repo.upsert_from_metadata(
                session,
                code=meta.source_id,
                display_name=meta.display_name,
                base_url=meta.base_url,
                capabilities=meta.capabilities.to_dict(),
                default_config=meta.default_config,
                is_enabled_default=meta.is_enabled_default,
            )
            synced.append(meta.source_id)
        await session.commit()
        return synced


_default_registry: Optional[SourceRegistry] = None


def get_default_source_registry() -> SourceRegistry:
    """Return the global SourceRegistry pre-populated with built-in adapters."""
    global _default_registry
    if _default_registry is None:
        from backend.app.crawler.adapters.divar import DivarSourceAdapter

        reg = SourceRegistry()
        reg.register(DivarSourceAdapter)
        _default_registry = reg
    return _default_registry
