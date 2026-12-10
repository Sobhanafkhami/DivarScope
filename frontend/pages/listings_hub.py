"""Listings Hub — Combines Browse & Filter, Recent Price/Edit Changes, Inline Filtered Export, and In-Context Ad Inspector."""

from __future__ import annotations

from typing import Any

import flet as ft

from frontend.components.ui_kit import (
    SegmentedTabSpec,
    SegmentedTabView,
    build_page_header,
    secondary_button,
)
from frontend.pages.export_center import ExportCenterPage
from frontend.pages.historical_changes import HistoricalChangesPage
from frontend.pages.listing_details import ListingDetailsPage
from frontend.pages.listings_explorer import ListingsExplorerPage
from frontend.services.api_client import ApiClient
from frontend.state.app_state import LISTINGS_BROWSE, LISTINGS_CHANGES, AppState


class ListingsHubPage:
    """Unified Listings destination with inline Export and in-context breadcrumb Ad Inspector."""

    def __init__(self, api: ApiClient, state: AppState) -> None:
        self.api = api
        self.state = state
        self._page: ft.Page | None = None
        self.inspecting: bool = False

        self.export_dialog = ExportCenterPage(api, state)
        self.explorer_page = ListingsExplorerPage(
            api,
            state,
            on_inspect_listing=lambda lid: self.open_inspector(lid, initial_tab=0),
            on_open_export=self._open_export_dialog,
        )
        self.changes_page = HistoricalChangesPage(
            api,
            state,
            on_open_listing_history=lambda lid: self.open_inspector(lid, initial_tab=1),
        )
        self.details_page = ListingDetailsPage(
            api,
            state,
            on_back=self.close_inspector,
        )

        self.mode_tabs = SegmentedTabView(
            tabs=[
                SegmentedTabSpec("All Listings", icon=ft.Icons.VIEW_LIST_OUTLINED),
                SegmentedTabSpec("Recent Price & Edit Changes", icon=ft.Icons.HISTORY_ROUNDED),
            ],
            panels=[
                self.explorer_page.root,
                self.changes_page.root,
            ],
            on_change=self._on_mode_change,
            trailing=secondary_button(
                "Export Current View",
                icon=ft.Icons.DOWNLOAD_ROUNDED,
                on_click=lambda _e: self._open_export_dialog(
                    self.explorer_page.get_active_export_filters(),
                    self.explorer_page._cached_keywords,
                    self.explorer_page._cached_sources,
                ),
            ),
        )

        self.browse_shell = ft.Column(
            expand=True,
            spacing=16,
            controls=[
                build_page_header(
                    title="Listings",
                    subtitle="Browse collected ads, inspect details & price history, and export filtered results",
                ),
                self.mode_tabs.root,
            ],
        )
        self.root = ft.Container(expand=True, content=self.browse_shell)

    @property
    def page(self) -> ft.Page | None:
        return self._page

    @page.setter
    def page(self, value: ft.Page | None) -> None:
        self._page = value
        self.explorer_page.page = value
        self.changes_page.page = value
        self.details_page.page = value
        self.export_dialog.page = value

    def _open_export_dialog(
        self,
        filters: dict[str, Any],
        keywords: list[dict[str, Any]],
        sources: list[dict[str, Any]],
    ) -> None:
        self.export_dialog.open_dialog(filters, keywords=keywords, sources=sources)

    def _on_mode_change(self, _idx: int) -> None:
        if self._page is not None:
            self._page.run_task(self.refresh)

    def set_sub_tab(self, idx: int) -> None:
        self.inspecting = False
        self.root.content = self.browse_shell
        self.mode_tabs.set_tab(idx)

    def open_inspector(self, listing_id: int, *, initial_tab: int = 0) -> None:
        self.state.selected_listing_id = listing_id
        self.inspecting = True
        self.details_page.set_inspector_tab(initial_tab)
        self.root.content = self.details_page.root
        if self._page is not None:
            self._page.run_task(self.details_page.refresh)
            self._page.update()

    def close_inspector(self) -> None:
        self.inspecting = False
        self.root.content = self.browse_shell
        if self._page is not None:
            self._page.update()

    async def refresh(self) -> None:
        if self.inspecting:
            await self.details_page.refresh()
            return
        if self.mode_tabs.selected_index == LISTINGS_CHANGES:
            await self.changes_page.refresh()
        else:
            await self.explorer_page.refresh()
