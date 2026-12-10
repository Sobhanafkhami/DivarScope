"""Connections & Settings -> App Settings: Server URL, API Key, Export Folder, and Connection Test."""

from __future__ import annotations

from typing import Any, Callable

import flet as ft

from frontend.components.status_badge import build_status_badge
from frontend.components.ui_kit import (
    build_callout_banner,
    build_section_card,
    mono_text,
    primary_button,
    secondary_button,
    styled_text_field,
)
from frontend.services.api_client import ApiClient, ApiClientError
from frontend.services.client_config import get_user_config_env_path, save_frontend_settings
from frontend.state.app_state import AppState
from frontend.theme.tokens import TEXT_SECONDARY, show_toast


class SettingsPage:
    """Configure FastAPI server URL, optional API key, and default export directory."""

    def __init__(
        self,
        api: ApiClient,
        state: AppState,
        on_settings_saved: Callable[[], None] | None = None,
    ) -> None:
        self.api = api
        self.state = state
        self.on_settings_saved = on_settings_saved
        self.page: ft.Page | None = None

        self.url_field = styled_text_field(
            "Server URL",
            value=self.api.base_url,
            hint_text="http://127.0.0.1:8000 or https://your-server.example.com",
            prefix_icon=ft.Icons.LINK_ROUNDED,
        )
        self.api_key_field = styled_text_field(
            "API Key (Optional)",
            value=self.api.api_key,
            hint_text="Leave blank for local dev without API_KEY",
            prefix_icon=ft.Icons.VPN_KEY_OUTLINED,
        )
        self.api_key_field.password = True
        self.api_key_field.can_reveal_password = True

        self.export_dir_field = styled_text_field(
            "Default Export Folder",
            value=self.state.export_dir,
            prefix_icon=ft.Icons.FOLDER_OPEN_OUTLINED,
        )
        self.health_status_holder = ft.Row(spacing=8, tight=True)
        self.health_details_text = mono_text("Click 'Test Connection' to verify server status.", size=12, color=TEXT_SECONDARY)
        self.root = self._build()

    def _build(self) -> ft.Control:
        conn_card = build_section_card(
            title="Server Connection & Export Preferences",
            subtitle=f"Saved locally to {get_user_config_env_path()}",
            header_right=ft.Row(
                spacing=8,
                run_spacing=8,
                wrap=True,
                alignment=ft.MainAxisAlignment.END,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    self.health_status_holder,
                    secondary_button("Test Connection", icon=ft.Icons.WIFI_FIND_ROUNDED, on_click=self._on_test),
                    primary_button("Save Settings", icon=ft.Icons.SAVE_ROUNDED, on_click=self._on_save),
                ],
            ),
            content=ft.Column(
                spacing=14,
                controls=[
                    self.url_field,
                    self.api_key_field,
                    self.export_dir_field,
                    self.health_details_text,
                ],
            ),
        )

        arch_banner = build_callout_banner(
            title="How DivarScope Connects",
            message=(
                "This desktop app communicates exclusively with your DivarScope backend via REST API. "
                "Your database and scraping worker stay cleanly isolated on the server."
            ),
            variant="info",
        )

        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=16,
            controls=[conn_card, arch_banner],
        )

    def apply_health(self, data: dict[str, Any] | None, error: str | None = None) -> None:
        if error:
            self.health_status_holder.controls = [build_status_badge("error")]
            self.health_details_text.value = f"Connection error: {error}"
            return
        if not data:
            self.health_status_holder.controls = [build_status_badge("unknown")]
            return
        ok = data.get("status") == "ok"
        self.health_status_holder.controls = [build_status_badge("healthy" if ok else "degraded")]
        sources = ", ".join(data.get("registered_sources") or [])
        self.health_details_text.value = (
            f"API: {data.get('status')}  |  Database: {data.get('database')}  |  "
            f"Crawler: {data.get('worker_state')}  |  Auto-Repeat: {data.get('scheduler_running')}  |  "
            f"Sources: [{sources}]  |  Version: {data.get('version')}"
        )

    async def _on_save(self, _e: ft.ControlEvent) -> None:
        raw_url = (self.url_field.value or "").strip()
        self.url_field.error = None
        if not (raw_url.startswith("http://") or raw_url.startswith("https://")):
            self.url_field.error = "URL must start with http:// or https://"
            if self.page:
                self.page.update()
            return

        new_key = (self.api_key_field.value or "").strip()
        new_export = (self.export_dir_field.value or "./exports").strip() or "./exports"
        saved_path = save_frontend_settings(
            api_base_url=raw_url,
            api_key=new_key,
            export_dir=new_export,
        )
        self.api.configure(base_url=raw_url, api_key=new_key)
        self.state.export_dir = new_export
        if self.on_settings_saved:
            self.on_settings_saved()
        show_toast(self.page, f"Settings saved to {saved_path}")
        await self.refresh()

    async def _on_test(self, _e: ft.ControlEvent) -> None:
        await self.refresh()

    async def refresh(self) -> None:
        try:
            health = await self.api.health()
            self.state.backend_online = True
            self.apply_health(health)
        except ApiClientError as exc:
            self.state.backend_online = False
            self.apply_health(None, error=str(exc))
        if self.state.on_status_change:
            self.state.on_status_change()
        if self.page:
            self.page.update()
