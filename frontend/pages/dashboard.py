"""Screen 1: Dashboard — KPIs, collection trends, top keywords, category distribution, recent activity."""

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
    mono_text,
    primary_button,
    secondary_button,
    set_button_loading,
)
from frontend.services.api_client import ApiClient, ApiClientError
from frontend.state.app_state import AppState
from frontend.theme.tokens import (
    ACCENT_CYAN,
    ACCENT_PRIMARY,
    ACCENT_PRIMARY_LIGHT,
    COLOR_ERROR,
    COLOR_INFO,
    COLOR_SUCCESS,
    COLOR_WARNING,
    TEXT_SECONDARY,
    format_int,
    format_timestamp,
    show_toast,
)


class DashboardPage:
    """Universal multi-source operations dashboard."""

    def __init__(self, api: ApiClient, state: AppState) -> None:
        self.api = api
        self.state = state
        self.page: ft.Page | None = None

        self.kpi_grid = ft.ResponsiveRow(spacing=14, run_spacing=14)
        self.charts_grid = ft.ResponsiveRow(spacing=16, run_spacing=16)
        self.activity_table = build_data_table(
            columns=[
                ft.DataColumn(ft.Text("Job ID")),
                ft.DataColumn(ft.Text("Name")),
                ft.DataColumn(ft.Text("Sources")),
                ft.DataColumn(ft.Text("Status")),
                ft.DataColumn(ft.Text("Discovered"), numeric=True),
                ft.DataColumn(ft.Text("Saved"), numeric=True),
                ft.DataColumn(ft.Text("Started")),
            ]
        )
        self.activity_host = ft.Container()
        self.status_holder = ft.Row(spacing=6, tight=True)
        self.error_slot = ft.Container(visible=False)
        self.loading_indicator = build_loading_indicator("Syncing telemetry...", visible=False)
        self.refresh_btn = secondary_button("Refresh", icon=ft.Icons.REFRESH_ROUNDED, on_click=self._on_refresh)
        self.new_job_btn = primary_button(
            "New Collection Job",
            icon=ft.Icons.ADD_TASK_ROUNDED,
            on_click=lambda _e: self.state.on_navigate(3) if self.state.on_navigate else None,
        )
        self.root = self._build()

    def _build(self) -> ft.Control:
        header = build_page_header(
            title="Operations Dashboard",
            subtitle="Universal multi-source classified advertisements collection overview",
            badge=self.status_holder,
            actions=[self.loading_indicator, self.refresh_btn, self.new_job_btn],
        )
        self.apply_statistics({})
        activity_card = build_section_card(
            title="Recent Collection Activity",
            subtitle="Latest multi-source keyword collection runs",
            content=self.activity_host,
        )
        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=18,
            controls=[header, self.error_slot, self.kpi_grid, self.charts_grid, activity_card],
        )

    def apply_statistics(self, stats: dict[str, Any]) -> None:
        total_ads = int(stats.get("total_listings", 0) or 0)
        ads_today = int(stats.get("listings_today", 0) or 0)
        active_kws = int(stats.get("active_keywords", 0) or 0)
        total_kws = int(stats.get("total_keywords", 0) or 0)
        running_jobs = int(stats.get("running_jobs", 0) or 0)
        completed_jobs = int(stats.get("completed_jobs", 0) or 0)
        failed_jobs = int(stats.get("failed_jobs", 0) or 0)
        changed_ads = int(stats.get("changed_listings_count", 0) or 0)
        worker_state = str(stats.get("worker_state", "idle") or "idle")

        self.state.active_worker_state = worker_state
        self.status_holder.controls = [build_status_badge(worker_state)]

        kpi_col = {"xs": 12, "sm": 6, "lg": 3}
        self.kpi_grid.controls = [
            build_kpi_card("Total Advertisements", format_int(total_ads), "Deduplicated across sources", ft.Icons.STORAGE_ROUNDED, ACCENT_PRIMARY, col=kpi_col),
            build_kpi_card("Collected Today", format_int(ads_today), "New ads discovered today", ft.Icons.TODAY_ROUNDED, ACCENT_CYAN, col=kpi_col),
            build_kpi_card("Active Keywords", format_int(active_kws), f"{total_kws} total configured", ft.Icons.KEY_ROUNDED, COLOR_INFO, col=kpi_col),
            build_kpi_card("Running Jobs", format_int(running_jobs), f"Worker: {worker_state.title()}", ft.Icons.PLAY_CIRCLE_OUTLINE_ROUNDED, ACCENT_PRIMARY_LIGHT, col=kpi_col),
            build_kpi_card("Completed Jobs", format_int(completed_jobs), "Finished cleanly", ft.Icons.CHECK_CIRCLE_OUTLINE_ROUNDED, COLOR_SUCCESS, col=kpi_col),
            build_kpi_card("Failed / Restricted", format_int(failed_jobs), "Jobs needing review", ft.Icons.ERROR_OUTLINE_ROUNDED, COLOR_ERROR, col=kpi_col),
            build_kpi_card("Tracked Changes", format_int(changed_ads), "Ads with price/field history", ft.Icons.HISTORY_ROUNDED, COLOR_WARNING, col=kpi_col),
            build_kpi_card("Snapshots Stored", format_int(int(stats.get("total_snapshots", 0) or 0)), "Append-only change versions", ft.Icons.TIMELINE_ROUNDED, COLOR_SUCCESS, col=kpi_col),
        ]

        trends = stats.get("collection_trends") or []
        top_kws = (stats.get("top_keywords") or [])[:8]
        cat_dist = (stats.get("category_distribution") or [])[:8]
        src_dist = stats.get("source_distribution") or []

        chart_col = {"xs": 12, "lg": 6}
        self.charts_grid.controls = [
            build_line_chart_card(
                "Collection Trends",
                trends,
                subtitle="Daily newly collected advertisements",
                col=chart_col,
            ),
            build_bar_chart_card(
                "Top Keywords",
                [str(k["keyword"]) for k in top_kws],
                [int(k["listings_count"]) for k in top_kws],
                bar_color=ACCENT_PRIMARY,
                subtitle="Highest-volume search keywords",
                col=chart_col,
            ),
            build_bar_chart_card(
                "Category Distribution",
                [str(c["category"]) for c in cat_dist],
                [int(c["count"]) for c in cat_dist],
                bar_color=ACCENT_CYAN,
                subtitle="Automatically discovered ad categories",
                col=chart_col,
            ),
            build_donut_chart_card(
                "Multi-Source Distribution",
                [(str(s["display_name"]), int(s["listings_count"])) for s in src_dist],
                subtitle="Collected ads split by platform source",
                center_label="ads",
                col=chart_col,
            ),
        ]

        recent = stats.get("recent_activity") or []
        if not recent:
            self.activity_host.content = build_empty_state(
                title="No collection jobs yet",
                description="Create a keyword-based collection job to start discovering classified ads.",
                icon=ft.Icons.ROCKET_LAUNCH_OUTLINED,
                height=160,
            )
        else:
            self.activity_table.rows = [
                ft.DataRow(
                    cells=[
                        ft.DataCell(mono_text(str(j.get("job_id", "")), size=11)),
                        ft.DataCell(ft.Text(str(j.get("name") or "Collection Job"), size=12)),
                        ft.DataCell(
                            ft.Row(
                                spacing=4,
                                tight=True,
                                controls=[build_tag_chip(sc, ACCENT_CYAN, mono=True) for sc in (j.get("source_ids") or [])],
                            )
                        ),
                        ft.DataCell(build_status_badge(str(j.get("status", "pending")))),
                        ft.DataCell(ft.Text(format_int(j.get("listings_discovered")), size=12)),
                        ft.DataCell(ft.Text(format_int(j.get("listings_saved")), size=12)),
                        ft.DataCell(ft.Text(format_timestamp(j.get("started_at")), size=11, color=TEXT_SECONDARY)),
                    ]
                )
                for j in recent
            ]
            self.activity_host.content = ft.Row(scroll=ft.ScrollMode.AUTO, controls=[self.activity_table])

    async def refresh(self) -> None:
        self.loading_indicator.visible = True
        set_button_loading(self.refresh_btn, True, "Refresh", "Syncing...")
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
                title="Failed to load dashboard", message=str(exc), on_retry=self._on_refresh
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
