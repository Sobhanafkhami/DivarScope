"""Home / Overview — 4 core KPIs, Quick Search CTA, Guided Onboarding Checklist, and recent runs."""

from __future__ import annotations

from typing import Any

import flet as ft

from frontend.components.charts import (
    build_bar_chart_card,
    build_donut_chart_card,
    build_line_chart_card,
)
from frontend.components.kpi_card import build_kpi_card
from frontend.components.status_badge import build_status_badge
from frontend.components.ui_kit import (
    build_data_table,
    build_empty_state,
    build_error_state,
    build_loading_indicator,
    build_page_header,
    build_section_card,
    build_tag_chip,
    ghost_button,
    primary_button,
    secondary_button,
    set_button_loading,
    wrap_responsive_table,
)
from frontend.services.api_client import ApiClient, ApiClientError
from frontend.state.app_state import (
    COLLECT_KEYWORDS,
    COLLECT_LIVE,
    COLLECT_NEW_SEARCH,
    SETTINGS_SOURCES,
    TAB_COLLECT,
    TAB_LISTINGS,
    TAB_SETTINGS,
    AppState,
)
from frontend.theme.tokens import (
    ACCENT_CYAN,
    ACCENT_PRIMARY,
    ACCENT_PRIMARY_LIGHT,
    BG_ELEVATED,
    BORDER_SUBTLE,
    COLOR_INFO,
    COLOR_SUCCESS,
    COLOR_WARNING,
    RADIUS_MD,
    RADIUS_PILL,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    format_int,
    format_timestamp,
    humanize_worker_state,
    show_toast,
)


class DashboardPage:
    """Streamlined Home overview with 4 core KPIs, onboarding checklist, and quick search CTA."""

    def __init__(self, api: ApiClient, state: AppState) -> None:
        self.api = api
        self.state = state
        self.page: ft.Page | None = None

        self.kpi_grid = ft.ResponsiveRow(spacing=14, run_spacing=14)
        self.onboarding_host = ft.Container(visible=False)
        self.charts_grid = ft.ResponsiveRow(spacing=16, run_spacing=16)
        self.charts_host = ft.Container(visible=False)
        self.activity_table = build_data_table(
            columns=[
                ft.DataColumn(ft.Text("Search Run")),
                ft.DataColumn(ft.Text("Sites")),
                ft.DataColumn(ft.Text("Status")),
                ft.DataColumn(ft.Text("Found"), numeric=True),
                ft.DataColumn(ft.Text("Saved"), numeric=True),
                ft.DataColumn(ft.Text("Started")),
                ft.DataColumn(ft.Text("")),
            ],
            row_min_height=48,
            row_max_height=60,
        )
        self.activity_host = ft.Container()
        self.status_holder = ft.Row(spacing=6, tight=True)
        self.error_slot = ft.Container(visible=False)
        self.loading_indicator = build_loading_indicator("Updating...", visible=False)
        self.refresh_btn = secondary_button("Refresh", icon=ft.Icons.REFRESH_ROUNDED, on_click=self._on_refresh)
        self.explore_btn = secondary_button(
            "Explore Ads",
            icon=ft.Icons.VIEW_LIST_ROUNDED,
            on_click=lambda _e: self.state.navigate_to(TAB_LISTINGS),
        )
        self.new_job_btn = primary_button(
            "Quick Search / New Crawl",
            icon=ft.Icons.ROCKET_LAUNCH_ROUNDED,
            on_click=lambda _e: self.state.navigate_to(TAB_COLLECT, COLLECT_NEW_SEARCH),
        )
        self.root = self._build()

    def _build(self) -> ft.Control:
        header = build_page_header(
            title="Home",
            subtitle="Overview of your collected ads, active searches, and saved keywords",
            badge=self.status_holder,
            actions=[self.loading_indicator, self.refresh_btn, self.explore_btn, self.new_job_btn],
        )
        self.apply_statistics({})
        activity_card = build_section_card(
            title="Recent Searches",
            subtitle="Latest keyword collection runs",
            content=self.activity_host,
        )
        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=18,
            controls=[
                header,
                self.error_slot,
                self.kpi_grid,
                self.onboarding_host,
                self.charts_host,
                activity_card,
            ],
        )

    def _build_checklist_step(
        self,
        step_num: str,
        title: str,
        description: str,
        completed: bool,
        action_label: str,
        on_action: Any,
    ) -> ft.Container:
        badge_bg = COLOR_SUCCESS if completed else ACCENT_PRIMARY
        badge_content: ft.Control = (
            ft.Icon(ft.Icons.CHECK_ROUNDED, size=15, color=TEXT_PRIMARY)
            if completed
            else ft.Text(step_num, size=12, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY)
        )
        return ft.Container(
            col={"xs": 12, "md": 4},
            bgcolor=BG_ELEVATED,
            border=ft.Border.all(1, ft.Colors.with_opacity(0.35, COLOR_SUCCESS) if completed else BORDER_SUBTLE),
            border_radius=ft.BorderRadius.all(RADIUS_MD),
            padding=ft.Padding.all(14),
            content=ft.Column(
                spacing=10,
                controls=[
                    ft.Row(
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Container(
                                width=26,
                                height=26,
                                border_radius=ft.BorderRadius.all(RADIUS_PILL),
                                bgcolor=badge_bg,
                                alignment=ft.Alignment.CENTER,
                                content=badge_content,
                            ),
                            ft.Text(title, size=13, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY, expand=True),
                        ],
                    ),
                    ft.Text(description, size=12, color=TEXT_SECONDARY),
                    secondary_button(action_label, icon=ft.Icons.ARROW_FORWARD_ROUNDED, on_click=on_action),
                ],
            ),
        )

    def apply_statistics(self, stats: dict[str, Any]) -> None:
        total_ads = int(stats.get("total_listings", 0) or 0)
        ads_today = int(stats.get("listings_today", 0) or 0)
        active_kws = int(stats.get("active_keywords", 0) or 0)
        total_kws = int(stats.get("total_keywords", 0) or 0)
        running_jobs = int(stats.get("running_jobs", 0) or 0)
        completed_jobs = int(stats.get("completed_jobs", 0) or 0)
        worker_state = str(stats.get("worker_state", "idle") or "idle")

        self.state.active_worker_state = worker_state
        self.status_holder.controls = [build_status_badge(worker_state)]

        crawler_accent = (
            ACCENT_CYAN
            if worker_state == "running"
            else (COLOR_WARNING if worker_state in {"paused", "stopping"} else COLOR_SUCCESS)
        )
        crawler_sub = (
            f"{running_jobs} active · {completed_jobs} finished"
            if (running_jobs or completed_jobs)
            else "No active runs"
        )

        kpi_col = {"xs": 12, "sm": 6, "lg": 3}
        self.kpi_grid.controls = [
            build_kpi_card(
                "Total Ads",
                format_int(total_ads),
                "Unique ads collected",
                ft.Icons.INVENTORY_2_OUTLINED,
                ACCENT_PRIMARY,
                on_click=lambda _e: self.state.navigate_to(TAB_LISTINGS),
                col=kpi_col,
            ),
            build_kpi_card(
                "New Today",
                format_int(ads_today),
                "Found in the last 24 hours",
                ft.Icons.TODAY_ROUNDED,
                ACCENT_CYAN,
                on_click=lambda _e: self.state.navigate_to(TAB_LISTINGS),
                col=kpi_col,
            ),
            build_kpi_card(
                "Crawler Status",
                humanize_worker_state(worker_state),
                crawler_sub,
                ft.Icons.PLAY_CIRCLE_OUTLINE_ROUNDED,
                crawler_accent,
                on_click=lambda _e: self.state.navigate_to(TAB_COLLECT, COLLECT_LIVE),
                col=kpi_col,
            ),
            build_kpi_card(
                "Saved Keywords",
                format_int(active_kws),
                f"{total_kws} total saved" if total_kws else "Click to add keywords",
                ft.Icons.BOOKMARK_OUTLINE_ROUNDED,
                COLOR_INFO,
                on_click=lambda _e: self.state.navigate_to(TAB_COLLECT, COLLECT_KEYWORDS),
                col=kpi_col,
            ),
        ]

        # Guided Onboarding Checklist when no ads or runs exist yet
        recent = stats.get("recent_activity") or []
        show_onboarding = total_ads == 0 and not recent
        self.onboarding_host.visible = show_onboarding
        if show_onboarding:
            backend_ok = self.state.backend_online is True
            has_search = (total_kws > 0) or (running_jobs > 0) or (completed_jobs > 0)
            self.onboarding_host.content = build_section_card(
                title="Get Started in 3 Simple Steps",
                subtitle="Follow these steps to collect and export your first ads",
                content=ft.ResponsiveRow(
                    spacing=12,
                    run_spacing=12,
                    controls=[
                        self._build_checklist_step(
                            "1",
                            "Check Backend & Sources",
                            "Confirm the server is online and your target listing sites are enabled.",
                            backend_ok,
                            "Check Sources",
                            lambda _e: self.state.navigate_to(TAB_SETTINGS, SETTINGS_SOURCES),
                        ),
                        self._build_checklist_step(
                            "2",
                            "Run First Keyword Search",
                            "Enter any keywords and city to start collecting ads automatically.",
                            has_search,
                            "Start Search",
                            lambda _e: self.state.navigate_to(TAB_COLLECT, COLLECT_NEW_SEARCH),
                        ),
                        self._build_checklist_step(
                            "3",
                            "Explore & Export Ads",
                            "Filter collected ads, view price history, and export to CSV, Excel, or JSON.",
                            total_ads > 0,
                            "Open Listings",
                            lambda _e: self.state.navigate_to(TAB_LISTINGS),
                        ),
                    ],
                ),
            )

        trends = stats.get("collection_trends") or []
        top_kws = (stats.get("top_keywords") or [])[:8]
        cat_dist = (stats.get("category_distribution") or [])[:8]
        src_dist = stats.get("source_distribution") or []

        has_chart_data = bool(trends or top_kws or cat_dist or src_dist or total_ads > 0)
        self.charts_host.visible = has_chart_data
        chart_col = {"xs": 12, "xl": 6}
        self.charts_grid.controls = [
            build_line_chart_card(
                "Collection Trends",
                trends,
                subtitle="Newly collected ads per day",
                col=chart_col,
            ),
            build_bar_chart_card(
                "Top Keywords",
                [str(k["keyword"]) for k in top_kws],
                [int(k["listings_count"]) for k in top_kws],
                bar_color=ACCENT_PRIMARY,
                subtitle="Keywords with the most ads",
                col=chart_col,
            ),
            build_bar_chart_card(
                "Categories",
                [str(c["category"]) for c in cat_dist],
                [int(c["count"]) for c in cat_dist],
                bar_color=ACCENT_CYAN,
                subtitle="Detected automatically from listings",
                col=chart_col,
            ),
            build_donut_chart_card(
                "Ads by Site",
                [(str(s["display_name"]), int(s["listings_count"])) for s in src_dist],
                subtitle="Share across connected websites",
                center_label="ads",
                col=chart_col,
            ),
        ]
        self.charts_host.content = self.charts_grid

        if not recent:
            self.activity_host.content = build_empty_state(
                title="No searches run yet",
                description="Run your first keyword search to start collecting classified ads and tracking results here.",
                icon=ft.Icons.ROCKET_LAUNCH_OUTLINED,
                action=primary_button(
                    "Run Your First Search",
                    icon=ft.Icons.SEARCH_ROUNDED,
                    on_click=lambda _e: self.state.navigate_to(TAB_COLLECT, COLLECT_NEW_SEARCH),
                ),
                height=180,
            )
        else:
            self.activity_table.rows = [
                ft.DataRow(
                    cells=[
                        ft.DataCell(
                            ft.Column(
                                spacing=2,
                                alignment=ft.MainAxisAlignment.CENTER,
                                controls=[
                                    ft.Text(str(j.get("name") or "Keyword Search"), size=12.5, weight=ft.FontWeight.W_600),
                                    ft.Text(str(j.get("job_id", "")), size=10.5, color=TEXT_MUTED),
                                ],
                            )
                        ),
                        ft.DataCell(
                            ft.Row(
                                spacing=4,
                                tight=True,
                                controls=[build_tag_chip(sc, ACCENT_CYAN, mono=True) for sc in (j.get("source_ids") or [])],
                            )
                        ),
                        ft.DataCell(build_status_badge(str(j.get("status", "pending")))),
                        ft.DataCell(ft.Text(format_int(j.get("listings_discovered")), size=12)),
                        ft.DataCell(ft.Text(format_int(j.get("listings_saved")), size=12, weight=ft.FontWeight.W_600)),
                        ft.DataCell(ft.Text(format_timestamp(j.get("started_at")), size=11, color=TEXT_SECONDARY)),
                        ft.DataCell(
                            ghost_button(
                                "Monitor",
                                icon=ft.Icons.OPEN_IN_NEW_ROUNDED,
                                on_click=lambda _e: self.state.navigate_to(TAB_COLLECT, COLLECT_LIVE),
                            )
                        ),
                    ]
                )
                for j in recent
            ]
            self.activity_host.content = wrap_responsive_table(self.activity_table, min_width=680)

    async def refresh(self) -> None:
        self.loading_indicator.visible = True
        set_button_loading(self.refresh_btn, True, "Refresh", "Updating...")
        if self.page is not None:
            self.page.update()
        try:
            stats = await self.api.get_statistics()
            self.state.backend_online = True
            self.error_slot.visible = False
            self.apply_statistics(stats)
            if self.state.on_status_change:
                self.state.on_status_change()
        except ApiClientError as exc:
            self.state.backend_online = False
            self.error_slot.visible = True
            self.error_slot.content = build_error_state(
                title="Could not load Home overview", message=str(exc), on_retry=self._on_refresh
            )
            if self.state.on_status_change:
                self.state.on_status_change()
            show_toast(self.page, str(exc), is_error=True)
        finally:
            self.loading_indicator.visible = False
            set_button_loading(self.refresh_btn, False, "Refresh")
            if self.page is not None:
                self.page.update()

    async def _on_refresh(self, _e: ft.ControlEvent) -> None:
        await self.refresh()
