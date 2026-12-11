"""Unit tests verifying Flet 1.1.4 5-hub UI redesign, progressive disclosure, inline export, and zero-backend isolation."""

from __future__ import annotations

import ast
import io
import zipfile
from pathlib import Path

import flet as ft

from frontend.app.main import (
    DEFAULT_WINDOW_HEIGHT,
    DEFAULT_WINDOW_WIDTH,
    MIN_WINDOW_HEIGHT,
    MIN_WINDOW_WIDTH,
    build_shell,
)
from frontend.components.sidebar import NAV_ITEMS, NavigationSidebar
from frontend.pages.collect_hub import CollectHubPage
from frontend.pages.dashboard import DashboardPage
from frontend.pages.insights import InsightsPage
from frontend.pages.listings_hub import ListingsHubPage
from frontend.pages.settings_hub import SettingsHubPage
from frontend.services.api_client import ApiClient
from frontend.services.client_config import save_frontend_settings
from frontend.services.export_utils import records_to_xlsx_bytes
from frontend.state.app_state import (
    COLLECT_LIVE,
    INSIGHTS_QUALITY,
    SETTINGS_APP,
    TAB_COLLECT,
    TAB_INSIGHTS,
    TAB_LISTINGS,
    TAB_SETTINGS,
)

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


def test_five_hub_shell_instantiates_and_renders_all_flows() -> None:
    api = ApiClient(base_url="http://127.0.0.1:8000")
    layout, pages = build_shell(page=None, api=api)
    assert layout is not None
    assert len(NAV_ITEMS) == 5
    assert len(pages) == 5

    # 1. Home / Overview (4 core KPIs + Guided Onboarding when empty)
    dash: DashboardPage = pages[0]
    assert len(dash.kpi_grid.controls) == 4
    assert dash.onboarding_host.visible is True
    assert dash.charts_host.visible is False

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
            "recent_activity": [
                {
                    "job_id": "job_01",
                    "name": "Morning Check",
                    "source_ids": ["divar"],
                    "status": "completed",
                    "listings_discovered": 10,
                    "listings_saved": 8,
                    "started_at": "2026-12-10T10:00:00Z",
                }
            ],
        }
    )
    assert len(dash.kpi_grid.controls) == 4
    assert dash.onboarding_host.visible is False
    assert dash.charts_host.visible is True
    assert len(dash.activity_table.rows) == 1

    # 2. Collect Hub (New Search + Live Activity + Saved Keywords)
    collect: CollectHubPage = pages[1]
    assert len(collect.tabs.panels) == 3

    # 2a. New Search (Progressive disclosure + presets + inline Divar auth prompt)
    create_page = collect.create_page
    assert create_page.advanced_section.expanded is False
    create_page.apply_options(
        sources=[{"code": "divar", "display_name": "Divar.ir", "is_enabled": True}],
        keywords=[{"id": 1, "original_keyword": "iPhone 15", "is_enabled": True}],
    )
    assert create_page.province_dd.value == "tehran"
    assert create_page.city_dd.value == "tehran"
    assert create_page.custom_city_host.visible is False
    create_page.select_province("fars")
    assert create_page.city_dd.value == "shiraz"
    assert create_page.build_start_payload()["cities"] == ["shiraz"]
    create_page.select_province("all")
    assert len(create_page.city_dd.options) >= 22
    create_page.select_city_preset("all")
    assert create_page.province_dd.value == "all"
    assert create_page.city_dd.value == "all"
    assert create_page.build_start_payload()["cities"] == ["all"]
    create_page.select_city("custom")
    assert create_page.custom_city_host.visible is True
    create_page.cities_field.value = "tehran, karaj"
    assert create_page.build_start_payload()["cities"] == ["tehran", "karaj"]

    create_page.toggle_saved_keyword(1)
    create_page.keywords_field.value = "iPhone 15 Pro Max\nپراید ۱۳۱"
    create_page.select_city_preset("mashhad")
    assert create_page.province_dd.value == "khorasan-razavi"
    assert create_page.city_dd.value == "mashhad"
    create_page.select_speed_preset("safe")
    assert create_page.validate_form() is True
    payload = create_page.build_start_payload()
    assert payload["keywords"] == ["iPhone 15 Pro Max", "پراید ۱۳۱"]
    assert payload["keyword_ids"] == [1]
    assert payload["all_enabled_sources"] is True
    assert payload["request_delay_sec"] == 6.0
    assert payload["max_pages"] == 2
    assert "mashhad" in payload["cities"]
    assert "category" not in payload

    # Enabling phone collection while logged out surfaces inline Connect Divar CTA
    create_page.state.divar_authenticated = False
    create_page.collect_phones_cb.value = True
    create_page._on_collect_phones_toggle()
    assert create_page.divar_connect_banner.visible is True

    # 2b. Live Activity Monitor
    mon = collect.monitor_page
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
                    "tasks": [
                        {
                            "source_code": "divar",
                            "keyword_id": 1,
                            "keyword_text": "iPhone 15",
                            "status": "running",
                            "pages_processed": 2,
                        }
                    ],
                }
            ],
            "recent_logs": [
                {
                    "timestamp": "2026-12-10T10:00:00Z",
                    "level": "INFO",
                    "source_code": "divar",
                    "event": "page_discovered",
                    "message": "Found 3 ads",
                }
            ],
        }
    )
    assert mon.pause_btn.disabled is False
    assert mon.stop_btn.disabled is False
    assert collect.tabs.tabs[COLLECT_LIVE].dot_color is not None

    # 2c. Saved Keywords
    kw_page = collect.keywords_page
    kw_page.kw_input.value = "دستگاه CNC"
    kw_page.interval_input.value = "60"
    assert kw_page.validate_create_form() is True
    assert kw_page.build_create_payload()["schedule_enabled"] is True
    kw_page.apply_keywords(
        [
            {
                "id": 1,
                "original_keyword": "دستگاه CNC",
                "normalized_keyword": "دستگاه cnc",
                "match_mode": "partial",
                "is_enabled": True,
                "schedule_enabled": True,
                "schedule_interval_minutes": 60,
                "linked_listings_count": 5,
                "last_status": "completed",
            }
        ]
    )
    assert len(kw_page.table.rows) == 1

    # 3. Listings Hub (Decluttered Explorer + Active Filter Chips + Inline Export + In-Context Inspector)
    listings_hub: ListingsHubPage = pages[2]
    exp = listings_hub.explorer_page
    assert exp.secondary_filters_panel.visible is False
    exp._toggle_secondary_filters()
    assert exp.secondary_filters_panel.visible is True

    exp.apply_filter_options(
        [{"id": 1, "original_keyword": "iPhone 15"}],
        [{"code": "divar", "display_name": "Divar.ir"}],
    )
    exp.source_dd.value = "divar"
    exp.min_price_field.value = "1000000"
    exp.apply_listings(
        {
            "total": 1,
            "total_pages": 1,
            "items": [
                {
                    "id": 10,
                    "source_code": "divar",
                    "external_id": "elec0001",
                    "canonical_url": "https://divar.ir/v/elec0001",
                    "title": "آیفون ۱۵",
                    "category": "کالای دیجیتال",
                    "city": "تهران",
                    "price_amount": 89_500_000,
                    "attributes_count": 4,
                    "status": "active",
                    "matched_keywords": [{"original_keyword": "iPhone 15"}],
                }
            ],
        }
    )
    assert len(exp.table.columns) == 6
    assert len(exp.table.rows) == 1
    assert exp.active_filter_count() == 2
    assert exp.active_chips_host.visible is True

    # Inline Export inherits active Listings filters automatically
    export_pg = listings_hub.export_dialog
    export_pg.sync_from_filters(
        exp.get_active_export_filters(),
        keywords=exp._cached_keywords,
        sources=exp._cached_sources,
    )
    assert export_pg.include_history_cb.disabled is True
    export_pg.tier_dd.value = "complete"
    export_pg._on_tier_change()
    assert export_pg.include_history_cb.disabled is False
    export_pg.include_contacts_cb.value = True
    exp_payload = export_pg.build_export_payload()
    assert exp_payload["source_codes"] == ["divar"]
    assert exp_payload["min_price"] == 1_000_000
    assert exp_payload["include_contacts"] is True
    export_pg.apply_preview(
        {
            "format": "parquet",
            "tier": "complete",
            "row_count": 25,
            "columns": ["id", "title", "contact_phone", "attributes"],
            "missing_value_stats": [{"column": "title", "missing_count": 0, "missing_percent": 0.0}],
            "estimated_file_size_bytes": 4096,
        }
    )
    assert "25" in export_pg.preview_summary.value

    # In-context Ad Inspector with Overview & Specs, Price & Edit History, Raw Data + Breadcrumb Back
    listings_hub.open_inspector(10)
    assert listings_hub.inspecting is True
    assert listings_hub.root.content is listings_hub.details_page.root

    details = listings_hub.details_page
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
        },
        snapshots=[
            {
                "snapshot_version": 1,
                "price_amount": 89_500_000,
                "status": "active",
                "observed_at": "2026-12-10T10:00:00Z",
            },
            {
                "snapshot_version": 2,
                "price_amount": 85_000_000,
                "status": "active",
                "changed_fields": ["price_amount"],
                "change_summary": {"price_amount": {"old": 89_500_000, "new": 85_000_000, "delta": -4_500_000}},
                "observed_at": "2026-12-10T12:00:00Z",
            },
        ],
    )
    assert details.fetch_phone_btn.disabled is False
    assert len(details.tabs.panels) == 3

    listings_hub.close_inspector()
    assert listings_hub.inspecting is False
    assert listings_hub.root.content is listings_hub.browse_shell

    # Recent Changes feed + deep link into Inspector History tab
    changes_pg = listings_hub.changes_page
    changes_pg.apply_recent_changes(
        [
            {
                "snapshot_id": 2,
                "listing_id": 10,
                "source_code": "divar",
                "external_id": "elec0001",
                "title": "آیفون ۱۵",
                "snapshot_version": 2,
                "price_amount": 85_000_000,
                "status": "active",
                "changed_fields": ["price_amount"],
                "change_summary": {"price_amount": {"old": 89_500_000, "new": 85_000_000, "delta": -4_500_000}},
                "observed_at": "2026-12-10T12:00:00Z",
            }
        ]
    )
    assert len(changes_pg.recent_table.rows) == 1

    # Calling on_open_history switches to Listings hub & opens Inspector on Price & Edit History tab
    dash.state.on_open_history(10)
    assert dash.state.active_tab_index == TAB_LISTINGS
    assert listings_hub.inspecting is True
    assert details.tabs.selected_index == 1

    # 4. Insights Hub (Performance & Trends + Data Quality)
    insights: InsightsPage = pages[3]
    assert len(insights.tabs.panels) == 2
    analytics = insights.analytics_page
    analytics.apply_analytics(
        [
            {
                "keyword_id": 1,
                "original_keyword": "iPhone 15",
                "listings_count": 12,
                "discovered_count": 15,
                "avg_relevance": 0.91,
                "avg_price": 89_500_000,
                "last_status": "completed",
            }
        ],
        [
            {
                "category": "کالای دیجیتال",
                "subcategories_count": 2,
                "listings_count": 20,
                "avg_price": 85_000_000,
                "min_price": 40_000_000,
                "max_price": 120_000_000,
            }
        ],
    )
    assert len(analytics.kw_table.rows) == 1
    assert len(analytics.cat_table.rows) == 1

    qual = insights.quality_page
    qual.apply_quality_data(
        {"live_summary": {"total_records": 10, "valid_records": 9, "average_quality_score": 0.92}, "flagged_listings": []}
    )
    assert qual.table_host.content is qual.empty_state_holder

    # 5. Connections & Settings Hub (Divar Account + Data Sources + App Settings)
    settings_hub: SettingsHubPage = pages[4]
    assert len(settings_hub.tabs.panels) == 3

    account_pg = settings_hub.divar_page
    assert dash.state.divar_quota_limit == 200
    assert dash.state.divar_quota_remaining == 200
    assert account_pg.quota_limit_field.value == "200"
    assert "200" in account_pg.quota_summary_text.value
    account_pg.apply_session(
        {
            "authenticated": True,
            "status": "authenticated",
            "auth_method": "otp",
            "phone_masked": "0912***6789",
            "token_preview": "eyJhbGciOi...abcdef",
            "has_pending_otp": False,
            "has_refresh_token": True,
            "daily_quota_limit": 200,
            "daily_fetches_used": 3,
            "daily_quota_remaining": 197,
            "quota_reset_date": "2026-12-10",
            "total_fetches": 12,
            "status_message": "Connected via OTP.",
        }
    )
    assert account_pg.logout_btn.disabled is False
    account_pg.quota_limit_field.value = "200"
    assert account_pg.validate_quota_input() == 200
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

    src_page = settings_hub.sources_page
    src_page.apply_sources(
        [
            {
                "code": "divar",
                "display_name": "Divar.ir",
                "base_url": "https://divar.ir",
                "is_enabled": True,
                "health_status": "healthy",
                "capabilities": {"keyword_search": True},
                "config": {"request_delay_sec": 3.5},
                "total_listings": 10,
                "active_listings": 9,
                "total_tasks": 3,
                "error_logs_count": 0,
                "recent_errors": [],
            }
        ]
    )
    assert len(src_page.sources_list.controls) == 1

    settings_pg = settings_hub.settings_page
    settings_pg.apply_health(
        {
            "status": "ok",
            "database": "connected",
            "worker_state": "idle",
            "scheduler_running": True,
            "registered_sources": ["divar"],
            "version": "1.0.0",
        }
    )
    assert "connected" in settings_pg.health_details_text.value

    # Sub-tab deep navigation via AppState
    dash.state.navigate_to(TAB_COLLECT, COLLECT_LIVE)
    assert dash.state.active_tab_index == TAB_COLLECT
    assert collect.tabs.selected_index == COLLECT_LIVE

    dash.state.navigate_to(TAB_INSIGHTS, INSIGHTS_QUALITY)
    assert dash.state.active_tab_index == TAB_INSIGHTS
    assert insights.tabs.selected_index == INSIGHTS_QUALITY

    dash.state.navigate_to(TAB_SETTINGS, SETTINGS_APP)
    assert dash.state.active_tab_index == TAB_SETTINGS
    assert settings_hub.tabs.selected_index == SETTINGS_APP


def test_sidebar_status_and_xlsx_export() -> None:
    selected: list[int] = []
    sidebar = NavigationSidebar(on_select=lambda idx: selected.append(idx))
    assert len(NAV_ITEMS) == 5
    sidebar.set_backend_status(True)
    sidebar.set_worker_state("running")
    sidebar.set_divar_authenticated(True)
    sidebar.set_collapsed(True)
    assert sidebar.collapsed is True
    sidebar.set_collapsed(False)
    assert sidebar.collapsed is False

    xlsx_bytes = records_to_xlsx_bytes(
        [
            {"id": 1, "title": "آیفون ۱۵ پرو & سالم\x00", "price_amount": 89_500_000, "is_valid": True},
        ]
    )
    with zipfile.ZipFile(io.BytesIO(xlsx_bytes), "r") as zf:
        names = set(zf.namelist())
        assert {"[Content_Types].xml", "xl/workbook.xml", "xl/worksheets/sheet1.xml"}.issubset(names)
        sheet_xml = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
        assert "آیفون ۱۵ پرو &amp; سالم" in sheet_xml
        assert "<v>89500000</v>" in sheet_xml


def test_controls_avoid_expand_false_and_config_persists(tmp_path: Path, monkeypatch) -> None:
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


def test_responsive_window_bounds_fullscreen_and_adaptive_tables() -> None:
    from types import SimpleNamespace

    from frontend.components.ui_kit import (
        build_data_table,
        responsive_dialog_height,
        responsive_dialog_width,
        wrap_responsive_table,
    )

    assert MIN_WINDOW_WIDTH == 900
    assert MIN_WINDOW_HEIGHT == 620
    assert DEFAULT_WINDOW_WIDTH >= MIN_WINDOW_WIDTH
    assert DEFAULT_WINDOW_HEIGHT >= MIN_WINDOW_HEIGHT

    layout, _pages = build_shell(page=None, api=ApiClient(base_url="http://127.0.0.1:8000"))
    shell_meta = layout.data
    apply_viewport = shell_meta["apply_viewport_size"]
    toggle_fullscreen = shell_meta["toggle_fullscreen"]
    sidebar = shell_meta["sidebar"]
    content_host = shell_meta["content_host"]
    state = shell_meta["state"]

    # Minimum size (900x620) collapses sidebar and tightens padding
    apply_viewport(MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)
    assert sidebar.collapsed is True
    assert state.sidebar_collapsed is True
    assert content_host.padding == ft.Padding.symmetric(horizontal=14, vertical=14)

    # Full-screen / wide desktop (1920x1080) expands sidebar and uses generous padding
    apply_viewport(1920, 1080)
    assert sidebar.collapsed is False
    assert state.sidebar_collapsed is False
    assert content_host.padding == ft.Padding.symmetric(horizontal=30, vertical=22)

    # Shrinking back down forces compact sidebar even if user pinned expanded
    sidebar.set_collapsed(False)
    apply_viewport(MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)
    assert sidebar.collapsed is True

    # Full-screen toggle updates state & sidebar icon
    toggle_fullscreen()
    assert state.is_fullscreen is True
    assert sidebar.is_fullscreen is True
    toggle_fullscreen(False)
    assert state.is_fullscreen is False
    assert sidebar.is_fullscreen is False

    # Dialog sizing respects both minimum window and full-screen dimensions
    small_page = SimpleNamespace(width=MIN_WINDOW_WIDTH, height=MIN_WINDOW_HEIGHT)
    large_page = SimpleNamespace(width=1920, height=1080)
    assert responsive_dialog_width(small_page, preferred=760) <= 820
    assert responsive_dialog_height(small_page, preferred=520) <= 440
    assert responsive_dialog_width(large_page, preferred=760) == 760
    assert responsive_dialog_height(large_page, preferred=520) == 520

    # Responsive DataTable stretches to card width when wide, keeps min_width when narrow
    tbl = build_data_table([ft.DataColumn(ft.Text("Title"))])
    host = wrap_responsive_table(tbl, min_width=700)
    assert tbl.width == 700.0
    host.on_size_change(SimpleNamespace(width=1450.0, height=400.0))
    assert tbl.width == 1448.0
    host.on_size_change(SimpleNamespace(width=550.0, height=400.0))
    assert tbl.width == 700.0

