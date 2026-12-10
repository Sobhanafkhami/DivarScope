"""Connections & Settings Hub — Unifies Divar Account, Data Sources, and App Settings."""

from __future__ import annotations

from typing import Callable

import flet as ft

from frontend.components.ui_kit import (
    SegmentedTabSpec,
    SegmentedTabView,
    build_page_header,
)
from frontend.pages.divar_account import DivarAccountPage
from frontend.pages.settings import SettingsPage
from frontend.pages.source_management import SourceManagementPage
from frontend.services.api_client import ApiClient
from frontend.state.app_state import SETTINGS_APP, SETTINGS_DIVAR, SETTINGS_SOURCES, AppState


class SettingsHubPage:
    """Three-tab Connections & Settings hub for Divar Account, Sources, and Server Settings."""

    def __init__(
        self,
        api: ApiClient,
        state: AppState,
        on_settings_saved: Callable[[], None] | None = None,
    ) -> None:
        self.api = api
        self.state = state
        self._page: ft.Page | None = None

        self.divar_page = DivarAccountPage(api, state)
        self.sources_page = SourceManagementPage(
            api,
            state,
            on_open_app_settings=lambda: self.set_sub_tab(SETTINGS_APP),
        )
        self.settings_page = SettingsPage(api, state, on_settings_saved=on_settings_saved)

        self.tabs = SegmentedTabView(
            tabs=[
                SegmentedTabSpec("Divar Account & Contacts", icon=ft.Icons.ACCOUNT_CIRCLE_OUTLINED),
                SegmentedTabSpec("Data Sources", icon=ft.Icons.HUB_OUTLINED),
                SegmentedTabSpec("App Settings", icon=ft.Icons.SETTINGS_OUTLINED),
            ],
            panels=[
                self.divar_page.root,
                self.sources_page.root,
                self.settings_page.root,
            ],
            on_change=self._on_tab_change,
        )

        self.root = ft.Column(
            expand=True,
            spacing=16,
            controls=[
                build_page_header(
                    title="Connections & Settings",
                    subtitle="Manage your Divar account, listing websites, and server connection",
                ),
                self.tabs.root,
            ],
        )

    @property
    def page(self) -> ft.Page | None:
        return self._page

    @page.setter
    def page(self, value: ft.Page | None) -> None:
        self._page = value
        self.divar_page.page = value
        self.sources_page.page = value
        self.settings_page.page = value

    def _on_tab_change(self, idx: int) -> None:
        if idx != SETTINGS_DIVAR:
            self.divar_page.stop_polling()
        if self._page is not None:
            self._page.run_task(self.refresh)

    def on_hub_leave(self) -> None:
        self.divar_page.stop_polling()

    def set_sub_tab(self, idx: int) -> None:
        self.tabs.set_tab(idx)

    async def refresh(self) -> None:
        idx = self.tabs.selected_index
        if idx == SETTINGS_DIVAR:
            await self.divar_page.refresh()
        elif idx == SETTINGS_SOURCES:
            await self.sources_page.refresh()
        else:
            await self.settings_page.refresh()
