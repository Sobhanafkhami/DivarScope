"""Unit tests verifying Flet 1.1.4 12-screen UI, Wrap safety, and strict zero-backend-import isolation."""

from __future__ import annotations

import ast
from pathlib import Path

from frontend.app.main import build_shell
from frontend.pages.crawler_monitor import CrawlerMonitorPage
from frontend.pages.create_job import CreateJobPage
from frontend.pages.dashboard import DashboardPage
from frontend.pages.data_quality import DataQualityPage
from frontend.pages.divar_account import DivarAccountPage
from frontend.pages.export_center import ExportCenterPage
from frontend.pages.historical_changes import HistoricalChangesPage
from frontend.pages.keyword_manager import KeywordManagerPage
from frontend.pages.listing_details import ListingDetailsPage
from frontend.pages.listings_explorer import ListingsExplorerPage
from frontend.pages.settings import SettingsPage
from frontend.pages.source_management import SourceManagementPage
from frontend.pages.statistics_analytics import StatisticsAnalyticsPage
from frontend.services.api_client import ApiClient
from frontend.services.client_config import save_frontend_settings

FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"


def test_frontend_has_zero_backend_or_crawler_imports() -> None:
    """Enforce mandatory architectural boundary: Flet app never imports backend or scraping code."""
    py_files = list(FRONTEND_DIR.rglob("*.py"))
    assert len(py_files) >= 15
    for py_file in py_files:
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("backend"), f"Illegal import in {py_file}: {alias.name}"
                    assert alias.name != "bs4", f"Illegal scraper import in {py_file}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith("backend"), f"Illegal import in {py_file}: {node.module}"
                assert not node.module.startswith("bs4"), f"Illegal scraper import in {py_file}"


def test_all_thirteen_screens_instantiate_and_render_mock_data() -> None:
    api = ApiClient(base_url="http://127.0.0.1:8000")
    layout, pages = build_shell(page=None, api=api)
    assert layout is not None
    assert len(pages) == 13

    # 1. Dashboard
    dash: DashboardPage = pages[0]
    dash.apply_statistics(
        {
            "total_listings": 42,
            "listings_today": 10,
            "active_keywords": 4,
            "total_keywords": 5,
            "running_jobs": 1,
            "completed_jobs": 6,
            "failed_jobs": 0,
            "worker_state": "running",
            "collection_trends": [{"date": "2026-12-10", "count": 10}],
            "top_keywords": [{"keyword_id": 1, "keyword": "iPhone 15", "listings_count": 15}],
            "category_distribution": [{"category": "کالای دیجیتال", "count": 20}],
            "source_distribution": [{"source_code": "divar", "display_name": "Divar.ir", "listings_count": 42}],
            "recent_activity": [{"job_id": "job_01", "name": "Sweep", "source_ids": ["divar"], "status": "completed", "listings_discovered": 10, "listings_saved": 8, "started_at": "2026-12-10T10:00:00Z"}],
        }
    )

    # 2. Statistics & Analytics
    analytics: StatisticsAnalyticsPage = pages[1]
    analytics.apply_analytics(
        [{"keyword_id": 1, "original_keyword": "iPhone 15", "listings_count": 12, "discovered_count": 15, "avg_relevance": 0.91, "avg_price": 89_500_000, "last_status": "completed"}],
        [{"category": "کالای دیجیتال", "subcategories_count": 2, "listings_count": 20, "avg_price": 85_000_000, "min_price": 40_000_000, "max_price": 120_000_000}],
    )
    assert len(analytics.kw_table.rows) == 1
    assert len(analytics.cat_table.rows) == 1

    # 3. Keyword Manager
    kw_page: KeywordManagerPage = pages[2]
    kw_page.kw_input.value = "دستگاه CNC"
    kw_page.interval_input.value = "60"
    assert kw_page.validate_create_form() is True
    assert kw_page.build_create_payload()["schedule_enabled"] is True
    kw_page.apply_keywords(
        [{"id": 1, "original_keyword": "دستگاه CNC", "normalized_keyword": "دستگاه cnc", "match_mode": "partial", "is_enabled": True, "schedule_enabled": True, "schedule_interval_minutes": 60, "linked_listings_count": 5, "last_status": "completed"}]
    )
    assert len(kw_page.table.rows) == 1

    # 4. Create Collection Job (category NOT mandatory!)
    create_page: CreateJobPage = pages[3]
    create_page.apply_options(
        sources=[{"code": "divar", "display_name": "Divar.ir", "is_enabled": True}],
        keywords=[{"id": 1, "original_keyword": "iPhone 15", "is_enabled": True}],
    )
    create_page.keywords_field.value = "iPhone 15 Pro Max\nپراید ۱۳۱"
    assert create_page.validate_form() is True
    payload = create_page.build_start_payload()
    assert payload["keywords"] == ["iPhone 15 Pro Max", "پراید ۱۳۱"]
    assert payload["all_enabled_sources"] is True
    assert "category" not in payload

    # 5. Crawler Monitor
    mon: CrawlerMonitorPage = pages[4]
    mon.apply_status(
        {
            "is_running": True,
            "worker_state": "running",
            "scheduler": {"is_running": True, "scheduled_keywords_count": 2},
            "active_jobs": [
                {
                    "job_id": "job_live",
                    "status": "running",
                    "progress_percent": 50.0,
                    "active_source": "divar",
                    "active_keyword": "iPhone 15",
                    "pages_processed": 2,
                    "listings_discovered": 10,
                    "listings_saved": 8,
                    "tasks": [{"source_code": "divar", "keyword_id": 1, "keyword_text": "iPhone 15", "status": "running", "pages_processed": 2}],
                }
            ],
            "recent_logs": [{"timestamp": "2026-12-10T10:00:00Z", "level": "INFO", "source_code": "divar", "event": "page_discovered", "message": "Found 3 ads"}],
        }
    )
    assert mon.pause_btn.disabled is False
    assert mon.stop_btn.disabled is False

    # 6. Source Management
    src_page: SourceManagementPage = pages[5]
    src_page.apply_sources(
        [{"code": "divar", "display_name": "Divar.ir", "base_url": "https://divar.ir", "is_enabled": True, "health_status": "healthy", "capabilities": {"keyword_search": True}, "config": {"request_delay_sec": 3.5}, "total_listings": 10, "active_listings": 9, "total_tasks": 3, "error_logs_count": 0, "recent_errors": []}]
    )
    assert len(src_page.sources_list.controls) == 1

    # 7. Listings Explorer
    exp: ListingsExplorerPage = pages[6]
    exp.apply_listings(
        {
            "total": 1,
            "total_pages": 1,
            "items": [
                {"id": 10, "source_code": "divar", "external_id": "elec0001", "canonical_url": "https://divar.ir/v/elec0001", "title": "آیفون ۱۵", "category": "کالای دیجیتال", "city": "تهران", "price_amount": 89_500_000, "attributes_count": 4, "status": "active", "matched_keywords": [{"original_keyword": "iPhone 15"}]}
            ],
        }
    )
    assert len(exp.table.rows) == 1

    # 8. Listing Details (Dynamic JSONB attributes)
    details: ListingDetailsPage = pages[7]
    details.apply_detail(
        {
            "id": 10,
            "source_code": "divar",
            "external_id": "elec0001",
            "canonical_url": "https://divar.ir/v/elec0001",
            "title": "آیفون ۱۵",
            "description": "سالم",
            "price_amount": 89_500_000,
            "attributes": {"brand": "Apple", "storage": "256GB"},
            "images": [{"url": "https://s100.divarcdn.com/img.webp"}],
            "matched_keywords": [{"original_keyword": "iPhone 15", "match_type": "exact", "relevance_score": 0.95}],
            "quality_flags": [],
            "raw_payload": {"token": "elec0001"},
        }
    )
    assert details.history_btn.disabled is False

    # 9. Historical Changes
    hist: HistoricalChangesPage = pages[8]
    hist.apply_recent_changes(
        [{"snapshot_id": 2, "listing_id": 10, "source_code": "divar", "external_id": "elec0001", "title": "آیفون ۱۵", "snapshot_version": 2, "price_amount": 85_000_000, "status": "active", "changed_fields": ["price_amount"], "change_summary": {"price_amount": {"old": 89_500_000, "new": 85_000_000, "delta": -4_500_000}}, "observed_at": "2026-12-10T12:00:00Z"}]
    )
    assert len(hist.recent_table.rows) == 1

    # 10. Data Quality
    qual: DataQualityPage = pages[9]
    qual.apply_quality_data(
        {"live_summary": {"total_records": 10, "valid_records": 9, "average_quality_score": 0.92}, "flagged_listings": []}
    )
    assert qual.table_host.content is qual.empty_state_holder

    # 11. Export Center
    export_pg: ExportCenterPage = pages[10]
    assert export_pg.include_history_cb.disabled is True
    export_pg.tier_dd.value = "complete"
    export_pg._on_tier_change()
    assert export_pg.include_history_cb.disabled is False
    export_pg.include_contacts_cb.value = True
    assert export_pg.build_export_payload()["include_contacts"] is True
    export_pg.apply_preview(
        {"format": "parquet", "tier": "complete", "row_count": 25, "columns": ["id", "title", "contact_phone", "attributes"], "missing_value_stats": [{"column": "title", "missing_count": 0, "missing_percent": 0.0}], "estimated_file_size_bytes": 4096}
    )
    assert "25" in export_pg.preview_summary.value

    # 12. Divar Account & Universal Contact Queue
    account_pg: DivarAccountPage = pages[11]
    account_pg.apply_session(
        {
            "authenticated": True,
            "status": "authenticated",
            "auth_method": "otp",
            "phone_masked": "0912***6789",
            "token_preview": "eyJhbGciOi...abcdef",
            "has_pending_otp": False,
            "has_refresh_token": True,
            "daily_quota_limit": 25,
            "daily_fetches_used": 3,
            "daily_quota_remaining": 22,
            "quota_reset_date": "2026-12-10",
            "total_fetches": 12,
            "status_message": "Connected via OTP.",
        }
    )
    assert account_pg.logout_btn.disabled is False
    account_pg.quota_limit_field.value = "30"
    assert account_pg.validate_quota_input() == 30
    account_pg.quota_limit_field.value = "999"
    assert account_pg.validate_quota_input() is None
    account_pg.queue_mode_dd.value = "filtered"
    account_pg._on_queue_mode_change()
    assert account_pg.queue_filters_container.visible is True
    account_pg.q_category_field.value = "موبایل"
    q_payload = account_pg.build_queue_payload()
    assert q_payload is not None
    assert q_payload["category"] == "موبایل"
    assert q_payload["max_items"] == 10

    # 13. Settings
    settings_pg: SettingsPage = pages[12]
    settings_pg.apply_health({"status": "ok", "database": "connected", "worker_state": "idle", "scheduler_running": True, "registered_sources": ["divar"], "version": "1.0.0"})
    assert "connected" in settings_pg.health_details_text.value


def test_controls_avoid_expand_false_and_config_persists(tmp_path: Path, monkeypatch) -> None:
    import flet as ft
    from frontend.components.ui_kit import build_section_card, primary_button, secondary_button, styled_dropdown, styled_text_field

    assert build_section_card(ft.Text("x"), title="T").expand is None
    assert primary_button("Go").expand is None
    assert secondary_button("No").expand is None
    assert styled_text_field("F").expand is None
    assert styled_dropdown("D", "", []).expand is None

    monkeypatch.delenv("API_BASE_URL", raising=False)
    env_file = tmp_path / ".env"
    save_frontend_settings(api_base_url="https://vps.example.com/", api_key="secret123", export_dir="./out", target_path=env_file)
    txt = env_file.read_text(encoding="utf-8")
    assert "API_BASE_URL=https://vps.example.com" in txt
    assert "API_KEY=secret123" in txt
