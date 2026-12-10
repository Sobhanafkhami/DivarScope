"""Full FastAPI REST API, pause/resume/stop lifecycle, historical snapshots, scheduler & exports tests."""

from __future__ import annotations

import asyncio
import io
import json
from datetime import timedelta

import pandas as pd
import pyarrow.parquet as pq
import pytest
from sqlalchemy import select

from backend.app.core.config import Settings
from backend.app.crawler.scheduler.auto_scheduler import KeywordAutoScheduler
from backend.app.crawler.scheduler.worker import CrawlerWorkerManager
from backend.app.database.base import utcnow
from backend.app.database.seed import seed_sources
from backend.app.models.keyword import Keyword
from backend.app.models.listing import Listing
from backend.app.models.listing_snapshot import ListingSnapshot
from backend.app.repositories.job_repo import JobRepository
from tests.conftest import build_test_registry


@pytest.mark.asyncio
async def test_full_rest_api_keywords_sources_crawl_listings_stats_and_exports(
    api_client,
) -> None:
    client, worker, _registry = api_client

    # 1. Health check
    h = await client.get("/health")
    assert h.status_code == 200
    h_data = h.json()
    assert h_data["status"] == "ok"
    assert h_data["database"] == "connected"
    assert "divar" in h_data["registered_sources"]
    assert "mock_market" in h_data["registered_sources"]

    # 2. Sources list, healthcheck & safe config update (sensitive keys stripped!)
    s_resp = await client.get("/api/v1/sources")
    assert s_resp.status_code == 200
    assert len(s_resp.json()) == 2

    hc_resp = await client.post("/api/v1/sources/divar/healthcheck")
    assert hc_resp.status_code == 200
    assert hc_resp.json()["healthy"] is True

    upd_src = await client.patch(
        "/api/v1/sources/divar",
        json={"config": {"request_delay_sec": 4.0, "api_secret_token": "should_be_stripped"}},
    )
    assert upd_src.status_code == 200
    assert upd_src.json()["config"]["request_delay_sec"] == 4.0
    assert "api_secret_token" not in upd_src.json()["config"]

    # 3. Keyword CRUD
    k_create = await client.post(
        "/api/v1/keywords",
        json={"original_keyword": "آیفون ۱۵ پرو", "match_mode": "partial", "cities": ["tehran"]},
    )
    assert k_create.status_code == 201
    kw_id = k_create.json()["id"]
    assert k_create.json()["normalized_keyword"] == "ایفون 15 پرو"

    k_patch = await client.patch(
        f"/api/v1/keywords/{kw_id}",
        json={"schedule_enabled": True, "schedule_interval_minutes": 30},
    )
    assert k_patch.status_code == 200
    assert k_patch.json()["schedule_enabled"] is True

    # 4. Compliance policy rejects delay below minimum floor (2.0s in test settings)
    bad_start = await client.post(
        "/api/v1/crawler/start",
        json={"keywords": ["test"], "request_delay_sec": 0.5},
    )
    assert bad_start.status_code == 422

    # 5. Start non-blocking multi-source job via REST API
    start_resp = await client.post(
        "/api/v1/crawler/start",
        json={
            "keyword_ids": [kw_id],
            "keywords": ["پراید ۱۳۱"],
            "all_enabled_sources": True,
            "max_pages": 2,
            "limit_per_keyword": 10,
            "request_delay_sec": 2.0,
        },
    )
    assert start_resp.status_code == 202
    job_id = start_resp.json()["job_id"]
    await worker.wait_for_job(job_id, timeout=15.0)

    # 6. Inspect Jobs & Logs endpoints
    job_resp = await client.get(f"/api/v1/jobs/{job_id}")
    assert job_resp.status_code == 200
    assert job_resp.json()["status"] == "completed"
    assert len(job_resp.json()["tasks"]) == 4

    logs_resp = await client.get(f"/api/v1/jobs/{job_id}/logs")
    assert logs_resp.status_code == 200
    assert len(logs_resp.json()) >= 4

    # 7. Listings explorer, filtering, dynamic detail & history endpoints
    listings_resp = await client.get("/api/v1/listings", params={"source_code": "divar"})
    assert listings_resp.status_code == 200
    assert listings_resp.json()["total"] == 6

    first_id = listings_resp.json()["items"][0]["id"]
    detail_resp = await client.get(f"/api/v1/listings/{first_id}")
    assert detail_resp.status_code == 200
    assert isinstance(detail_resp.json()["attributes"], dict)
    assert len(detail_resp.json()["matched_keywords"]) == 2

    hist_resp = await client.get(f"/api/v1/listings/{first_id}/history")
    assert hist_resp.status_code == 200
    assert len(hist_resp.json()) == 1
    assert hist_resp.json()[0]["snapshot_version"] == 1

    # 8. Statistics & Quality endpoints
    stats_resp = await client.get("/api/v1/statistics")
    assert stats_resp.status_code == 200
    assert stats_resp.json()["total_listings"] == 9
    assert stats_resp.json()["completed_jobs"] >= 1

    assert (await client.get("/api/v1/statistics/keywords")).status_code == 200
    assert (await client.get("/api/v1/statistics/categories")).status_code == 200
    assert (await client.get("/api/v1/quality")).status_code == 200

    # 9. Export Preview & Downloads (CSV, JSON, Parquet across Raw, Cleaned, Complete+History!)
    prev_resp = await client.get(
        "/api/v1/export/preview",
        params={"format": "csv", "tier": "complete", "include_history": "true", "flatten_attributes": "true"},
    )
    assert prev_resp.status_code == 200
    prev = prev_resp.json()
    assert prev["row_count"] == 9
    assert "history" in prev["columns"]
    assert prev["estimated_file_size_bytes"] > 0
    assert len(prev["missing_value_stats"]) == len(prev["columns"])

    # CSV export
    csv_resp = await client.post("/api/v1/export", json={"format": "csv", "tier": "cleaned"})
    assert csv_resp.status_code == 200
    df_csv = pd.read_csv(io.BytesIO(csv_resp.content))
    assert len(df_csv) == 9

    # JSON export (Complete with history)
    json_resp = await client.post(
        "/api/v1/export",
        json={"format": "json", "tier": "complete", "include_history": True},
    )
    assert json_resp.status_code == 200
    json_rows = json.loads(json_resp.content.decode("utf-8"))
    assert len(json_rows) == 9
    assert isinstance(json_rows[0]["history"], list)
    assert len(json_rows[0]["history"]) == 1

    # Parquet export (Raw tier)
    pq_resp = await client.post(
        "/api/v1/export",
        json={"format": "parquet", "tier": "raw", "source_codes": ["divar"]},
    )
    assert pq_resp.status_code == 200
    tbl = pq.read_table(io.BytesIO(pq_resp.content))
    assert tbl.num_rows == 6


@pytest.mark.asyncio
async def test_historical_snapshot_change_detection_on_recrawl(test_db_factory) -> None:
    """Re-crawling unchanged data writes NO extra snapshot; price change appends snapshot v2 with delta."""
    # Pass 1: Initial crawl
    reg1 = build_test_registry(include_mock_market=False)
    async with test_db_factory() as session:
        await seed_sources(session, registry=reg1)

    w1 = CrawlerWorkerManager(test_db_factory, registry=reg1)
    j1 = await w1.start_job(keywords=["iPhone 15"], source_ids=["divar"], max_pages=1, request_delay_sec=0.0, enforce_min_delay=False)
    await w1.wait_for_job(j1)

    # Pass 2: Re-crawl identical data -> observation_count increments, snapshot count stays 1!
    j2 = await w1.start_job(keywords=["iPhone 15"], source_ids=["divar"], max_pages=1, request_delay_sec=0.0, enforce_min_delay=False)
    await w1.wait_for_job(j2)

    async with test_db_factory() as session:
        iphone = (await session.execute(select(Listing).where(Listing.external_id == "elec0001"))).scalar_one()
        assert iphone.observation_count == 2
        snaps = list((await session.execute(select(ListingSnapshot).where(ListingSnapshot.listing_id == iphone.id))).scalars().all())
        assert len(snaps) == 1

    # Pass 3: Price drops from 89,500,000 -> 84,000,000 -> snapshot v2 appended with exact price delta!
    reg2 = build_test_registry(
        include_mock_market=False,
        divar_price_override={"elec0001": "۸۴,۰۰۰,۰۰۰ تومان"},
    )
    w2 = CrawlerWorkerManager(test_db_factory, registry=reg2)
    j3 = await w2.start_job(keywords=["iPhone 15"], source_ids=["divar"], max_pages=1, request_delay_sec=0.0, enforce_min_delay=False)
    await w2.wait_for_job(j3)

    async with test_db_factory() as session:
        iphone = (await session.execute(select(Listing).where(Listing.external_id == "elec0001"))).scalar_one()
        assert iphone.price_amount == 84_000_000
        assert iphone.observation_count == 3
        snaps = list(
            (
                await session.execute(
                    select(ListingSnapshot)
                    .where(ListingSnapshot.listing_id == iphone.id)
                    .order_by(ListingSnapshot.snapshot_version.asc())
                )
            )
            .scalars()
            .all()
        )
        assert len(snaps) == 2
        assert snaps[0].price_amount == 89_500_000
        assert snaps[1].price_amount == 84_000_000
        assert "price_amount" in snaps[1].changed_fields
        assert snaps[1].change_summary["price_amount"]["delta"] == -5_500_000


@pytest.mark.asyncio
async def test_job_pause_resume_stop_lifecycle_and_scheduler_tick(test_db_factory) -> None:
    """Verify pause -> resume -> stop on a live job AND recurring KeywordAutoScheduler tick."""
    reg = build_test_registry(include_mock_market=False, divar_delay_sec=0.15)
    async with test_db_factory() as session:
        await seed_sources(session, registry=reg)

    worker = CrawlerWorkerManager(test_db_factory, registry=reg)
    job_id = await worker.start_job(
        keywords=["iPhone 15"],
        source_ids=["divar"],
        max_pages=2,
        limit_per_keyword=10,
        request_delay_sec=0.0,
        enforce_min_delay=False,
    )
    await asyncio.sleep(0.08)
    await worker.pause_job(job_id)
    assert worker.get_worker_state() == "paused"

    await worker.resume_job(job_id)
    assert worker.get_worker_state() == "running"

    await worker.stop_job(job_id)
    await worker.wait_for_job(job_id, timeout=10.0)

    async with test_db_factory() as session:
        job = await JobRepository().get_job(session, job_id)
        assert job is not None
        assert job.status == "stopped"

        # Seed a due scheduled keyword and verify KeywordAutoScheduler launches it!
        kw = Keyword(
            original_keyword="دوربین کانن",
            normalized_keyword="دوربین کانن",
            is_enabled=True,
            schedule_enabled=True,
            schedule_interval_minutes=30,
            next_run_at=utcnow() - timedelta(minutes=5),
            preferred_sources=["divar"],
            cities=["tehran"],
            max_pages=1,
        )
        session.add(kw)
        await session.commit()

    scheduler = KeywordAutoScheduler(test_db_factory, worker, tick_interval_sec=60.0)
    launched = await scheduler.tick(enforce_min_delay=False, request_delay_sec=0.0)
    assert len(launched) == 1
    await worker.wait_for_job(launched[0], timeout=10.0)

    async with test_db_factory() as session:
        sched_job = await JobRepository().get_job(session, launched[0])
        assert sched_job is not None
        assert sched_job.trigger_type == "scheduled"
        assert sched_job.status == "completed"
