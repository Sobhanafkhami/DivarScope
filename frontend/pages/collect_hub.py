"""Collect Hub — Unifies New Search, Live Activity Monitor, and Saved Keywords."""

from __future__ import annotations

import flet as ft

from frontend.components.ui_kit import (
    SegmentedTabSpec,
    SegmentedTabView,
    build_page_header,
)
from frontend.pages.crawler_monitor import CrawlerMonitorPage
from frontend.pages.create_job import CreateJobPage
from frontend.pages.keyword_manager import KeywordManagerPage
from frontend.services.api_client import ApiClient
from frontend.state.app_state import COLLECT_LIVE, COLLECT_NEW_SEARCH, TAB_COLLECT, AppState
from frontend.theme.tokens import ACCENT_CYAN, COLOR_WARNING


class CollectHubPage:
    """Cohesive 3-tab workflow for starting searches, watching live runs, and managing keywords."""

    def __init__(self, api: ApiClient, state: AppState) -> None:
        self.api = api
        self.state = state
        self._page: ft.Page | None = None
        self._hub_active: bool = False

        self.create_page = CreateJobPage(
            api, state, on_job_started=self._handle_job_started
        )
        self.monitor_page = CrawlerMonitorPage(
            api,
            state,
            on_start_new_search=lambda: self.set_sub_tab(COLLECT_NEW_SEARCH),
            on_worker_update=self._sync_live_tab_dot,
        )
        self.keywords_page = KeywordManagerPage(
            api, state, on_job_started=self._handle_job_started
        )

        self.tabs = SegmentedTabView(
            tabs=[
                SegmentedTabSpec("New Search", icon=ft.Icons.ROCKET_LAUNCH_OUTLINED),
                SegmentedTabSpec("Live Activity", icon=ft.Icons.MONITOR_HEART_OUTLINED),
                SegmentedTabSpec("Saved Keywords", icon=ft.Icons.BOOKMARK_OUTLINE_ROUNDED),
            ],
            panels=[
                self.create_page.root,
                self.monitor_page.root,
                self.keywords_page.root,
            ],
            on_change=self._on_tab_change,
        )
        self.root = ft.Column(
            expand=True,
            spacing=16,
            controls=[
                build_page_header(
                    title="Collect",
                    subtitle="Launch keyword searches, watch live progress, and manage saved keywords",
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
        self.create_page.page = value
        self.monitor_page.page = value
        self.keywords_page.page = value

    def _sync_live_tab_dot(self, worker_state: str) -> None:
        if not hasattr(self, "tabs"):
            return
        st = (worker_state or "idle").lower()
        dot = ACCENT_CYAN if st == "running" else (COLOR_WARNING if st in {"paused", "stopping"} else None)
        self.tabs.set_tab_badge(COLLECT_LIVE, dot_color=dot)

    def _handle_job_started(self, _job_id: str | None) -> None:
        self.state.active_worker_state = "running"
        self._sync_live_tab_dot("running")
        if self.state.on_status_change:
            self.state.on_status_change()
        self.set_sub_tab(COLLECT_LIVE)

    def _on_tab_change(self, idx: int) -> None:
        self._sync_polling()
        if self._page is not None:
            self._page.run_task(self.refresh)

    def _sync_polling(self) -> None:
        if self._hub_active and self.tabs.selected_index == COLLECT_LIVE:
            self.monitor_page.start_polling()
        else:
            self.monitor_page.stop_polling()

    def on_hub_enter(self) -> None:
        self._hub_active = True
        self._sync_polling()

    def on_hub_leave(self) -> None:
        self._hub_active = False
        self.monitor_page.stop_polling()

    def set_sub_tab(self, idx: int) -> None:
        self.tabs.set_tab(idx)

    async def refresh(self) -> None:
        idx = self.tabs.selected_index
        if idx == 0:
            await self.create_page.refresh()
        elif idx == 1:
            await self.monitor_page.refresh()
        else:
            await self.keywords_page.refresh()
        self._sync_live_tab_dot(self.state.active_worker_state)
