"""End-to-end tests covering Alembic migrations and independent Flet ApiClient <-> FastAPI communication."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

from frontend.services.api_client import ApiClient

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_alembic_upgrade_downgrade_roundtrip(tmp_path: Path) -> None:
    """Verify Alembic revision IDs fit PostgreSQL VARCHAR(32) and roundtrip cleanly."""
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    script_dir = ScriptDirectory.from_config(Config(str(PROJECT_ROOT / "alembic.ini")))
    for rev in script_dir.walk_revisions():
        assert len(rev.revision) <= 32, f"Alembic revision '{rev.revision}' exceeds 32 chars for VARCHAR(32)"

    db_file = tmp_path / "alembic_e2e.sqlite"
    env = os.environ.copy()
    env["DATABASE_URL_SYNC"] = f"sqlite:///{db_file.as_posix()}"

    alembic_cmd = [sys.executable, "-m", "alembic"]
    up1 = subprocess.run([*alembic_cmd, "upgrade", "head"], cwd=PROJECT_ROOT, env=env, capture_output=True, text=True)
    assert up1.returncode == 0, up1.stderr

    down = subprocess.run([*alembic_cmd, "downgrade", "base"], cwd=PROJECT_ROOT, env=env, capture_output=True, text=True)
    assert down.returncode == 0, down.stderr

    up2 = subprocess.run([*alembic_cmd, "upgrade", "head"], cwd=PROJECT_ROOT, env=env, capture_output=True, text=True)
    assert up2.returncode == 0, up2.stderr


@pytest.mark.asyncio
async def test_flet_api_client_communicates_end_to_end_with_fastapi(api_client) -> None:
    """Verify the independent frontend ApiClient talks cleanly to FastAPI across all core screens."""
    asgi_client, worker, _registry = api_client

    fe_api = ApiClient(base_url="http://testserver", transport=asgi_client._transport)

    health = await fe_api.health()
    assert health["status"] == "ok"

    sources = await fe_api.list_sources()
    assert len(sources) == 2

    kw = await fe_api.create_keyword({"original_keyword": "لپ تاپ ایسوس", "match_mode": "partial"})
    assert kw["normalized_keyword"] == "لپ تاپ ایسوس"

    started = await fe_api.start_crawler(
        {"keyword_ids": [kw["id"]], "all_enabled_sources": True, "max_pages": 1, "request_delay_sec": 2.0}
    )
    await worker.wait_for_job(started["job_id"], timeout=15.0)

    status_data = await fe_api.get_crawler_status()
    assert status_data["latest_job"]["status"] == "completed"

    listings = await fe_api.list_listings(keyword_id=kw["id"])
    assert listings["total"] == 5  # 3 from Divar page 1 + 2 from MockMarket page 1

    detail = await fe_api.get_listing_detail(listings["items"][0]["id"])
    assert detail["canonical_url"]

    stats = await fe_api.get_statistics()
    assert stats["total_listings"] == 5

    preview = await fe_api.preview_export(format="json", tier="complete")
    assert preview["row_count"] == 5

    exported_bytes, _headers = await fe_api.download_export({"format": "json", "tier": "cleaned"})
    assert len(exported_bytes) > 50
