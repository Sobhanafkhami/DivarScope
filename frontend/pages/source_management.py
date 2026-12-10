"""Connections & Settings -> Data Sources: Enable/disable websites, health checks, and safe spacing."""

from __future__ import annotations

from typing import Any, Callable

import flet as ft

from frontend.components.status_badge import build_status_badge
from frontend.components.ui_kit import (
    build_empty_state,
    build_error_state,
    build_loading_indicator,
    build_section_card,
    build_tag_chip,
    mono_text,
    primary_button,
    responsive_dialog_width,
    secondary_button,
    styled_text_field,
)
from frontend.services.api_client import ApiClient, ApiClientError
from frontend.state.app_state import SETTINGS_APP, TAB_SETTINGS, AppState
from frontend.theme.tokens import (
    ACCENT_PRIMARY_LIGHT,
    BG_ELEVATED,
    BG_SURFACE,
    BORDER_SUBTLE,
    COLOR_ERROR,
    COLOR_SUCCESS,
    RADIUS_MD,
    RADIUS_XL,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    format_int,
    format_timestamp,
    show_toast,
)


class SourceManagementPage:
    """View, toggle, health-check, and configure connected classified-ad websites."""

    def __init__(
        self,
        api: ApiClient,
        state: AppState,
        on_open_app_settings: Callable[[], None] | None = None,
    ) -> None:
        self.api = api
        self.state = state
        self.on_open_app_settings = on_open_app_settings
        self.page: ft.Page | None = None
        self.sources_list = ft.Column(spacing=16)
        self.loading_indicator = build_loading_indicator("Loading sources...", visible=False)
        self.error_slot = ft.Container(visible=False)
        self.root = self._build()

    def _build(self) -> ft.Control:
        toolbar = ft.ResponsiveRow(
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=12,
            run_spacing=8,
            controls=[
                ft.Text(
                    "Enable or disable listing sites, check connectivity, and adjust safe request delays",
                    size=12.5,
                    color=TEXT_SECONDARY,
                    col={"xs": 12, "md": 8},
                ),
                ft.Container(
                    col={"xs": 12, "md": 4},
                    content=ft.Row(
                        wrap=True,
                        spacing=8,
                        alignment=ft.MainAxisAlignment.END,
                        controls=[
                            self.loading_indicator,
                            secondary_button("Refresh", icon=ft.Icons.REFRESH_ROUNDED, on_click=self._on_refresh),
                        ],
                    ),
                ),
            ],
        )
        self.apply_sources([])
        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=16,
            controls=[toolbar, self.error_slot, self.sources_list],
        )

    def apply_sources(self, sources: list[dict[str, Any]]) -> None:
        if not sources:
            self.sources_list.controls = [
                build_empty_state(
                    "No listing sites found",
                    "Check your server URL and connection in App Settings.",
                    icon=ft.Icons.HUB_OUTLINED,
                    action=secondary_button(
                        "Open App Settings",
                        on_click=lambda _e: (
                            self.on_open_app_settings()
                            if self.on_open_app_settings
                            else self.state.navigate_to(TAB_SETTINGS, SETTINGS_APP)
                        ),
                    ),
                    height=190,
                )
            ]
            return

        cards: list[ft.Control] = []
        for src in sources:
            code = str(src["code"])
            caps = src.get("capabilities") or {}
            cap_chips = [
                build_tag_chip(k.replace("_", " ").title(), ACCENT_PRIMARY_LIGHT)
                for k, enabled in caps.items()
                if enabled
            ]
            recent_errors = src.get("recent_errors") or []
            err_controls: list[ft.Control] = []
            if recent_errors:
                for err in recent_errors[:5]:
                    err_controls.append(
                        ft.Text(
                            f"[{format_timestamp(err.get('timestamp'))}] {err.get('message')}",
                            size=11,
                            color=COLOR_ERROR if err.get("level") == "ERROR" else TEXT_SECONDARY,
                        )
                    )
            else:
                err_controls.append(ft.Text("No recent errors recorded.", size=11, color=TEXT_MUTED))

            enable_switch = ft.Switch(
                label="Enabled",
                value=bool(src.get("is_enabled", True)),
                active_color=COLOR_SUCCESS,
                on_change=lambda e, sc=code: self._toggle_source(sc, bool(e.control.value)),
            )

            header_right = ft.Row(
                spacing=8,
                run_spacing=8,
                wrap=True,
                alignment=ft.MainAxisAlignment.END,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    build_status_badge(str(src.get("health_status", "unknown"))),
                    enable_switch,
                    secondary_button("Check Health", icon=ft.Icons.HEALTH_AND_SAFETY_OUTLINED, on_click=lambda _e, sc=code: self._run_healthcheck(sc)),
                    secondary_button("Configure", icon=ft.Icons.TUNE_ROUNDED, on_click=lambda _e, item=src: self._open_config_dialog(item)),
                ],
            )

            stats_row = ft.Row(
                spacing=20,
                wrap=True,
                controls=[
                    ft.Text(f"Site URL: {src.get('base_url', '')}", size=12, color=TEXT_SECONDARY),
                    ft.Text(f"Ads: {format_int(src.get('total_listings', 0))}", size=12, color=TEXT_PRIMARY, weight=ft.FontWeight.W_600),
                    ft.Text(f"Active: {format_int(src.get('active_listings', 0))}", size=12, color=COLOR_SUCCESS),
                    ft.Text(f"Tasks Run: {format_int(src.get('total_tasks', 0))}", size=12, color=TEXT_SECONDARY),
                    ft.Text(f"Errors: {format_int(src.get('error_logs_count', 0))}", size=12, color=COLOR_ERROR if src.get("error_logs_count") else TEXT_MUTED),
                    ft.Text(f"Checked: {format_timestamp(src.get('last_health_check_at'), 'Never')}", size=11, color=TEXT_MUTED),
                ],
            )

            safe_cfg_text = ", ".join(f"{k}={v}" for k, v in (src.get("config") or {}).items()) or "Defaults"

            body = ft.Column(
                spacing=10,
                controls=[
                    stats_row,
                    ft.Row(wrap=True, spacing=6, run_spacing=6, controls=cap_chips),
                    mono_text(f"Settings: {safe_cfg_text}", size=11, color=TEXT_SECONDARY),
                    ft.Container(
                        bgcolor=BG_ELEVATED,
                        border=ft.Border.all(1, BORDER_SUBTLE),
                        border_radius=ft.BorderRadius.all(RADIUS_MD),
                        padding=ft.Padding.all(10),
                        content=ft.Column(spacing=4, controls=[ft.Text("Recent Events", size=11, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY), *err_controls]),
                    ),
                ],
            )
            cards.append(
                build_section_card(
                    title=f"{src.get('display_name', code)} ({code})",
                    subtitle=src.get("last_error") or "Connected listing website",
                    header_right=header_right,
                    content=body,
                )
            )
        self.sources_list.controls = cards

    def _toggle_source(self, source_code: str, enabled: bool) -> None:
        if self.page is None:
            return

        async def _do() -> None:
            try:
                await self.api.update_source(source_code, {"is_enabled": enabled})
                show_toast(self.page, f"Source '{source_code}' {'enabled' if enabled else 'disabled'}.")
                await self.refresh()
            except ApiClientError as exc:
                show_toast(self.page, str(exc), is_error=True)

        self.page.run_task(_do)

    def _run_healthcheck(self, source_code: str) -> None:
        if self.page is None:
            return

        async def _do() -> None:
            try:
                res = await self.api.check_source_health(source_code)
                show_toast(
                    self.page,
                    f"{source_code}: {res.get('status')} ({res.get('latency_ms')}ms) — {res.get('message')}",
                    is_error=not res.get("healthy", False),
                )
                await self.refresh()
            except ApiClientError as exc:
                show_toast(self.page, str(exc), is_error=True)

        self.page.run_task(_do)

    def _open_config_dialog(self, src: dict[str, Any]) -> None:
        if self.page is None:
            return
        cfg = dict(src.get("config") or {})
        delay_f = styled_text_field("Default Request Delay (sec)", value=str(cfg.get("request_delay_sec", 3.5)))
        timeout_f = styled_text_field("Request Timeout (sec)", value=str(cfg.get("timeout_sec", 20.0)))
        retries_f = styled_text_field("Max Retries", value=str(cfg.get("max_retries", 2)))
        cities_f = styled_text_field("Default Cities (comma-separated)", value=", ".join(cfg.get("default_cities") or ["tehran"]))

        def _save(_e: ft.ControlEvent) -> None:
            try:
                new_cfg = {
                    "request_delay_sec": max(2.5, float((delay_f.value or "3.5").strip())),
                    "timeout_sec": max(5.0, float((timeout_f.value or "20.0").strip())),
                    "max_retries": max(0, min(5, int((retries_f.value or "2").strip()))),
                    "default_cities": [c.strip() for c in (cities_f.value or "").split(",") if c.strip()],
                }
            except ValueError:
                show_toast(self.page, "Please enter valid numbers.", is_error=True)
                return
            self.page.pop_dialog()  # type: ignore[union-attr]

            async def _do() -> None:
                try:
                    await self.api.update_source(str(src["code"]), {"config": new_cfg})
                    show_toast(self.page, f"Saved settings for '{src['code']}'.")
                    await self.refresh()
                except ApiClientError as exc:
                    show_toast(self.page, str(exc), is_error=True)

            self.page.run_task(_do)  # type: ignore[union-attr]

        dlg = ft.AlertDialog(
            modal=True,
            scrollable=True,
            bgcolor=BG_SURFACE,
            shape=ft.RoundedRectangleBorder(radius=RADIUS_XL),
            title=ft.Text(f"Configure {src.get('display_name')}", size=16, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
            content=ft.Container(
                width=responsive_dialog_width(self.page, preferred=440),
                content=ft.Column(
                    tight=True,
                    spacing=12,
                    controls=[
                        ft.Text("Sensitive credentials are never stored or exposed here.", size=11.5, color=TEXT_MUTED),
                        delay_f,
                        timeout_f,
                        retries_f,
                        cities_f,
                    ],
                ),
            ),
            actions=[
                secondary_button("Cancel", on_click=lambda _e: self.page.pop_dialog()),  # type: ignore[union-attr]
                primary_button("Save Settings", on_click=_save),
            ],
        )
        self.page.show_dialog(dlg)

    async def refresh(self) -> None:
        self.loading_indicator.visible = True
        if self.page:
            self.page.update()
        try:
            sources = await self.api.list_sources()
            self.error_slot.visible = False
            self.apply_sources(sources)
        except ApiClientError as exc:
            self.error_slot.visible = True
            self.error_slot.content = build_error_state(
                "Could not load listing sites", str(exc), on_retry=self._on_refresh
            )
        finally:
            self.loading_indicator.visible = False
            if self.page:
                self.page.update()

    async def _on_refresh(self, _e: ft.ControlEvent) -> None:
        await self.refresh()
