"""Independent 5-hub Flet Desktop Studio entrypoint for DivarScope."""

from __future__ import annotations

import flet as ft

from frontend.components.sidebar import NavigationSidebar
from frontend.components.ui_kit import build_callout_banner, secondary_button
from frontend.pages.collect_hub import CollectHubPage
from frontend.pages.dashboard import DashboardPage
from frontend.pages.insights import InsightsPage
from frontend.pages.listings_hub import ListingsHubPage
from frontend.pages.settings_hub import SettingsHubPage
from frontend.services.api_client import ApiClient, ApiClientError
from frontend.services.client_config import load_frontend_env
from frontend.state.app_state import (
    COLLECT_LIVE,
    SETTINGS_APP,
    SETTINGS_DIVAR,
    TAB_COLLECT,
    TAB_HOME,
    TAB_INSIGHTS,
    TAB_LISTINGS,
    TAB_SETTINGS,
    AppState,
)
from frontend.theme.tokens import BG_PRIMARY, build_app_theme

MIN_WINDOW_WIDTH = 900
MIN_WINDOW_HEIGHT = 620
DEFAULT_WINDOW_WIDTH = 1440
DEFAULT_WINDOW_HEIGHT = 900
SIDEBAR_FORCE_COLLAPSE_WIDTH = 1040
SIDEBAR_AUTO_COLLAPSE_WIDTH = 1180


def build_shell(page: ft.Page | None, api: ApiClient | None = None) -> tuple[ft.Row, list]:
    """Build the streamlined 5-hub responsive navigation shell (headless-testable with page=None)."""
    client = api or ApiClient()
    state = AppState()

    def _on_settings_saved() -> None:
        sidebar.set_backend_host(client.base_url)
        listings_hub: ListingsHubPage = pages[TAB_LISTINGS]  # type: ignore[assignment]
        listings_hub.export_dialog.output_dir_field.value = state.export_dir

    # Ordered to match NAV_ITEMS indices (0..4)
    pages = [
        DashboardPage(client, state),                                        # 0: Home
        CollectHubPage(client, state),                                       # 1: Collect
        ListingsHubPage(client, state),                                      # 2: Listings
        InsightsPage(client, state),                                         # 3: Insights
        SettingsHubPage(client, state, on_settings_saved=_on_settings_saved),  # 4: Connections & Settings
    ]
    for p in pages:
        p.page = page

    content_host = ft.Container(
        content=pages[TAB_HOME].root,
        expand=True,
        padding=ft.Padding.symmetric(horizontal=22, vertical=18),
    )
    offline_banner_host = ft.Container(
        visible=False,
        padding=ft.Padding.only(left=22, right=22, top=14),
    )
    manual_collapse: dict[str, bool] = {"pinned": False, "value": False}

    def _on_sidebar_toggle(collapsed: bool) -> None:
        manual_collapse["pinned"] = True
        manual_collapse["value"] = collapsed
        state.sidebar_collapsed = collapsed
        if page is not None:
            page.update()

    def toggle_fullscreen(force: bool | None = None) -> None:
        new_fs = (not state.is_fullscreen) if force is None else bool(force)
        state.is_fullscreen = new_fs
        sidebar.set_fullscreen(new_fs)
        if page is not None:
            page.window.full_screen = new_fs
            if not new_fs:
                page.window.maximized = True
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
                state.divar_quota_limit = int(auth_status.get("daily_quota_limit", 200) or 200)
                state.divar_quota_remaining = int(auth_status.get("daily_quota_remaining", 200) or 0)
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
        on_toggle_fullscreen=lambda: toggle_fullscreen(),
        on_open_crawl_status=lambda: switch_tab(TAB_COLLECT, COLLECT_LIVE),
        on_open_divar_account=lambda: switch_tab(TAB_SETTINGS, SETTINGS_DIVAR),
        backend_host=client.base_url,
    )

    def _sync_shell_status() -> None:
        sidebar.set_backend_status(state.backend_online)
        sidebar.set_worker_state(state.active_worker_state)
        sidebar.set_divar_authenticated(state.divar_authenticated)

        if state.backend_online is False:
            offline_banner_host.visible = True
            offline_banner_host.content = build_callout_banner(
                title="Server Offline",
                message=f"Cannot reach DivarScope backend at {client.base_url}. Start the server or update the URL in App Settings.",
                variant="error",
                icon=ft.Icons.CLOUD_OFF_ROUNDED,
                action=ft.Row(
                    spacing=8,
                    wrap=True,
                    controls=[
                        secondary_button(
                            "App Settings",
                            icon=ft.Icons.SETTINGS_OUTLINED,
                            on_click=lambda _e: switch_tab(TAB_SETTINGS, SETTINGS_APP),
                        ),
                        secondary_button("Retry", icon=ft.Icons.REFRESH_ROUNDED, on_click=_trigger_health_retry),
                    ],
                ),
            )
        else:
            offline_banner_host.visible = False

    state.on_status_change = _sync_shell_status

    def switch_tab(idx: int, sub_tab: int | None = None) -> None:
        if not (0 <= idx < len(pages)):
            return
        state.active_tab_index = idx
        sidebar.set_active(idx)
        content_host.content = pages[idx].root

        collect_hub: CollectHubPage = pages[TAB_COLLECT]  # type: ignore[assignment]
        if idx == TAB_COLLECT:
            if sub_tab is not None:
                collect_hub.set_sub_tab(sub_tab)
            collect_hub.on_hub_enter()
        else:
            collect_hub.on_hub_leave()

        if idx == TAB_LISTINGS and sub_tab is not None:
            listings_hub: ListingsHubPage = pages[TAB_LISTINGS]  # type: ignore[assignment]
            listings_hub.set_sub_tab(sub_tab)

        if idx == TAB_INSIGHTS and sub_tab is not None:
            insights_hub: InsightsPage = pages[TAB_INSIGHTS]  # type: ignore[assignment]
            insights_hub.set_sub_tab(sub_tab)

        settings_hub: SettingsHubPage = pages[TAB_SETTINGS]  # type: ignore[assignment]
        if idx == TAB_SETTINGS:
            if sub_tab is not None:
                settings_hub.set_sub_tab(sub_tab)
        else:
            settings_hub.on_hub_leave()

        if page is not None:
            page.run_task(pages[idx].refresh)
            page.update()

    def open_listing(listing_id: int) -> None:
        state.selected_listing_id = listing_id
        switch_tab(TAB_LISTINGS)
        listings_hub: ListingsHubPage = pages[TAB_LISTINGS]  # type: ignore[assignment]
        listings_hub.open_inspector(listing_id, initial_tab=0)

    def open_history(listing_id: int) -> None:
        state.selected_listing_id = listing_id
        switch_tab(TAB_LISTINGS)
        listings_hub: ListingsHubPage = pages[TAB_LISTINGS]  # type: ignore[assignment]
        listings_hub.open_inspector(listing_id, initial_tab=1)

    state.on_navigate = switch_tab
    state.on_open_listing = open_listing
    state.on_open_history = open_history

    workspace_column = ft.Column(expand=True, spacing=0, controls=[offline_banner_host, content_host])
    layout = ft.Row(expand=True, spacing=0, controls=[sidebar.root, workspace_column])

    def apply_viewport_size(width: float | None, height: float | None = None) -> None:
        if width is not None and width > 0:
            state.viewport_width = float(width)
            if width < SIDEBAR_FORCE_COLLAPSE_WIDTH:
                h_pad, v_pad = 14, 14
                should_collapse = True
            elif width < 1440:
                h_pad, v_pad = 22, 18
                should_collapse = (
                    manual_collapse["value"]
                    if manual_collapse["pinned"]
                    else (width < SIDEBAR_AUTO_COLLAPSE_WIDTH)
                )
            else:
                h_pad, v_pad = 30, 22
                should_collapse = manual_collapse["value"] if manual_collapse["pinned"] else False

            content_host.padding = ft.Padding.symmetric(horizontal=h_pad, vertical=v_pad)
            offline_banner_host.padding = ft.Padding.only(left=h_pad, right=h_pad, top=v_pad)
            if sidebar.collapsed != should_collapse:
                sidebar.set_collapsed(should_collapse)
                state.sidebar_collapsed = should_collapse

        if height is not None and height > 0:
            state.viewport_height = float(height)

    layout.data = {
        "apply_viewport_size": apply_viewport_size,
        "toggle_fullscreen": toggle_fullscreen,
        "sidebar": sidebar,
        "content_host": content_host,
        "state": state,
    }

    def _handle_resize(_e: ft.ControlEvent) -> None:
        if page is None:
            return
        apply_viewport_size(page.width, page.height)
        page.update()

    def _handle_keyboard(e: ft.KeyboardEvent) -> None:
        if e.key == "F11":
            toggle_fullscreen()
        elif e.key == "Escape" and state.is_fullscreen:
            toggle_fullscreen(force=False)

    if page is not None:
        page.on_resize = _handle_resize
        page.on_keyboard_event = _handle_keyboard
        apply_viewport_size(page.width, page.height)
        page.run_task(check_health_and_sync)

    return layout, pages


async def main(page: ft.Page) -> None:
    """Flet desktop entrypoint with minimum window bounds and maximized full-screen workspace."""
    load_frontend_env()
    page.title = "DivarScope — Ad Explorer & Collector"
    page.theme = build_app_theme()
    page.dark_theme = build_app_theme()
    page.theme_mode = ft.ThemeMode.DARK
    page.bgcolor = BG_PRIMARY
    page.padding = 0
    page.window.min_width = MIN_WINDOW_WIDTH
    page.window.min_height = MIN_WINDOW_HEIGHT
    page.window.width = DEFAULT_WINDOW_WIDTH
    page.window.height = DEFAULT_WINDOW_HEIGHT
    page.window.resizable = True
    page.window.maximizable = True
    page.window.maximized = True

    layout, _pages = build_shell(page)
    page.add(layout)


def run_desktop() -> None:
    """Launch Flet desktop application."""
    ft.run(main)


if __name__ == "__main__":
    run_desktop()
