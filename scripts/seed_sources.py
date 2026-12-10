"""Idempotent CLI helper synchronizing registered source adapters into PostgreSQL."""

from __future__ import annotations

import asyncio

from backend.app.database.seed import seed_sources
from backend.app.database.session import dispose_engine, get_session_factory, init_engine


async def _run() -> None:
    init_engine()
    try:
        async with get_session_factory()() as session:
            synced = await seed_sources(session)
            print(f"Synchronized sources: {', '.join(synced)}")
    finally:
        await dispose_engine()


if __name__ == "__main__":
    asyncio.run(_run())
