"""Insights Hub — Combines Performance & Trends and Data Quality into a 2-tab workspace."""

from __future__ import annotations

import flet as ft

from frontend.components.ui_kit import (
    SegmentedTabSpec,
    SegmentedTabView,
    build_page_header,
)
from frontend.pages.data_quality import DataQualityPage
from frontend.pages.statistics_analytics import StatisticsAnalyticsPage
from frontend.services.api_client import ApiClient
from frontend.state.app_state import INSIGHTS_QUALITY, AppState


class InsightsPage:
    """Two-tab Insights workspace: Performance & Trends + Data Quality."""

    def __init__(self, api: ApiClient, state: AppState) -> None:
        self.api = api
        self.state = state
        self._page: ft.Page | None = None

        self.analytics_page = StatisticsAnalyticsPage(api, state)
        self.quality_page = DataQualityPage(api, state)

        self.tabs = SegmentedTabView(
            tabs=[
                SegmentedTabSpec("Performance & Trends", icon=ft.Icons.INSIGHTS_ROUNDED),
                SegmentedTabSpec("Data Quality", icon=ft.Icons.FACT_CHECK_OUTLINED),
            ],
            panels=[
                self.analytics_page.root,
                self.quality_page.root,
            ],
            on_change=self._on_tab_change,
        )

        self.root = ft.Column(
            expand=True,
            spacing=16,
            controls=[
                build_page_header(
                    title="Insights",
                    subtitle="Track keyword performance, category pricing, and data completeness",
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
        self.analytics_page.page = value
        self.quality_page.page = value

    def _on_tab_change(self, _idx: int) -> None:
        if self._page is not None:
            self._page.run_task(self.refresh)

    def set_sub_tab(self, idx: int) -> None:
        self.tabs.set_tab(idx)

    async def refresh(self) -> None:
        if self.tabs.selected_index == INSIGHTS_QUALITY:
            await self.quality_page.refresh()
        else:
            await self.analytics_page.refresh()
