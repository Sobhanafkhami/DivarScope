"""Idempotent CLI helper synchronizing registered source adapters into PostgreSQL."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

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
