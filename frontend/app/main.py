"""Independent 13-screen Flet Desktop Studio entrypoint for DivarScope Universal Crawler."""

from __future__ import annotations

import flet as ft

from frontend.components.sidebar import NavigationSidebar
from frontend.components.ui_kit import build_callout_banner, secondary_button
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
from frontend.services.api_client import ApiClient, ApiClientError
from frontend.services.client_config import load_frontend_env
from frontend.state.app_state import AppState
from frontend.theme.tokens import BG_PRIMARY, build_app_theme


def build_shell(page: ft.Page | None, api: ApiClient | None = None) -> tuple[ft.Row, list]:
    """Build the full 13-screen navigation shell (testable with page=None)."""
    client = api or ApiClient()
    state = AppState()

    def _on_settings_saved() -> None:
        sidebar.set_backend_host(client.base_url)
        export_page: ExportCenterPage = pages[10]  # type: ignore[assignment]
        export_page.output_dir_field.value = state.export_dir

    # Ordered to match NAV_ITEMS indices (0..12)
    pages = [
        DashboardPage(client, state),             # 0: Dashboard
        StatisticsAnalyticsPage(client, state),   # 1: Statistics & Analytics
        KeywordManagerPage(client, state),        # 2: Keyword Manager
        CreateJobPage(client, state),             # 3: Create Collection Job
        CrawlerMonitorPage(client, state),        # 4: Crawler Monitor
        SourceManagementPage(client, state),      # 5: Source Management
        ListingsExplorerPage(client, state),      # 6: Listings Explorer
        ListingDetailsPage(client, state),        # 7: Listing Details
        HistoricalChangesPage(client, state),     # 8: Historical Changes
        DataQualityPage(client, state),           # 9: Data Quality
        ExportCenterPage(client, state),          # 10: Export Center
        DivarAccountPage(client, state),          # 11: Divar Account & Contacts
        SettingsPage(client, state, on_settings_saved=_on_settings_saved),  # 12: Settings
    ]
    for p in pages:
        p.page = page

    content_host = ft.Container(
        content=pages[0].root,
        expand=True,
        padding=ft.Padding.symmetric(horizontal=26, vertical=22),
    )
    offline_banner_host = ft.Container(
        visible=False,
        padding=ft.Padding.only(left=26, right=26, top=16),
    )
    manual_collapse = {"pinned": False}

    def _on_sidebar_toggle(collapsed: bool) -> None:
        manual_collapse["pinned"] = True
        state.sidebar_collapsed = collapsed
        if page is not None:
            page.update()

    async def check_health_and_sync() -> None:
        try:
            health = await client.health()
            state.backend_online = True
            state.active_worker_state = str(health.get("worker_state", "idle"))
            try:
                auth_status = await client.get_divar_auth_status()
                state.divar_authenticated = bool(auth_status.get("authenticated", False))
                state.divar_phone_masked = auth_status.get("phone_masked")
                state.divar_quota_used = int(auth_status.get("daily_fetches_used", 0) or 0)
                state.divar_quota_limit = int(auth_status.get("daily_quota_limit", 25) or 25)
                state.divar_quota_remaining = int(auth_status.get("daily_quota_remaining", 25) or 0)
            except ApiClientError:
                pass
        except ApiClientError:
            state.backend_online = False
        _sync_shell_status()
        await pages[state.active_tab_index].refresh()
        if page is not None:
            page.update()

    def _trigger_health_retry(_e: ft.ControlEvent | None = None) -> None:
        if page is not None:
            page.run_task(check_health_and_sync)

    sidebar = NavigationSidebar(
        on_select=lambda idx: switch_tab(idx),
        on_retry_health=_trigger_health_retry,
        on_toggle_collapse=_on_sidebar_toggle,
        backend_host=client.base_url,
    )

    def _sync_shell_status() -> None:
        sidebar.set_backend_status(state.backend_online)
        sidebar.set_worker_state(state.active_worker_state)
        sidebar.set_divar_authenticated(state.divar_authenticated)

        if state.backend_online is False:
            offline_banner_host.visible = True
            offline_banner_host.content = build_callout_banner(
                title="FastAPI Backend Unreachable",
                message=f"Cannot reach API at {client.base_url}. Start the backend service or update URL in Settings.",
                variant="error",
                icon=ft.Icons.CLOUD_OFF_ROUNDED,
                action=ft.Row(
                    spacing=8,
                    tight=True,
                    controls=[
                        secondary_button("Settings", icon=ft.Icons.SETTINGS_OUTLINED, on_click=lambda _e: switch_tab(12)),
                        secondary_button("Retry", icon=ft.Icons.REFRESH_ROUNDED, on_click=_trigger_health_retry),
                    ],
                ),
            )
        else:
            offline_banner_host.visible = False

    state.on_status_change = _sync_shell_status

    def switch_tab(idx: int) -> None:
        if not (0 <= idx < len(pages)):
            return
        state.active_tab_index = idx
        sidebar.set_active(idx)
        content_host.content = pages[idx].root

        monitor_page: CrawlerMonitorPage = pages[4]  # type: ignore[assignment]
        if idx == 4:
            monitor_page.start_polling()
        else:
            monitor_page.stop_polling()

        account_page: DivarAccountPage = pages[11]  # type: ignore[assignment]
        if idx != 11:
            account_page.stop_polling()

        if page is not None:
            page.run_task(pages[idx].refresh)
            page.update()

    def open_listing(listing_id: int) -> None:
        state.selected_listing_id = listing_id
        switch_tab(7)

    def open_history(listing_id: int) -> None:
        state.selected_listing_id = listing_id
        switch_tab(8)

    state.on_navigate = switch_tab
    state.on_open_listing = open_listing
    state.on_open_history = open_history

    workspace_column = ft.Column(expand=True, spacing=0, controls=[offline_banner_host, content_host])
    layout = ft.Row(expand=True, spacing=0, controls=[sidebar.root, workspace_column])

    def _handle_resize(_e: ft.ControlEvent) -> None:
        if page is None or page.width is None or manual_collapse["pinned"]:
            return
        should_collapse = page.width < 1140
        if sidebar.collapsed != should_collapse:
            sidebar.set_collapsed(should_collapse)
            state.sidebar_collapsed = should_collapse
            page.update()

    if page is not None:
        page.on_resize = _handle_resize
        page.run_task(check_health_and_sync)

    return layout, pages


async def main(page: ft.Page) -> None:
    """Flet desktop entrypoint."""
    load_frontend_env()
    page.title = "DivarScope — Universal Multi-Source Classifieds Studio"
    page.theme = build_app_theme()
    page.dark_theme = build_app_theme()
    page.theme_mode = ft.ThemeMode.DARK
    page.bgcolor = BG_PRIMARY
    page.padding = 0
    page.window.width = 1420
    page.window.height = 900
    page.window.min_width = 1040
    page.window.min_height = 680

    layout, _pages = build_shell(page)
    page.add(layout)


def run_desktop() -> None:
    """Launch Flet desktop application."""
    ft.run(main)


if __name__ == "__main__":
    run_desktop()
