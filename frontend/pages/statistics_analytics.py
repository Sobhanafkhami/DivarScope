"""Insights -> Performance & Trends: Keyword performance, categories, and pricing summary."""

from __future__ import annotations

from typing import Any

import flet as ft

from frontend.components.charts import build_bar_chart_card
from frontend.components.status_badge import build_status_badge
from frontend.components.ui_kit import (
    build_data_table,
    build_empty_state,
    build_error_state,
    build_loading_indicator,
    build_section_card,
    primary_button,
    secondary_button,
    wrap_responsive_table,
)
from frontend.services.api_client import ApiClient, ApiClientError
from frontend.state.app_state import COLLECT_NEW_SEARCH, TAB_COLLECT, AppState
from frontend.theme.tokens import (
    ACCENT_CYAN,
    ACCENT_PRIMARY,
    TEXT_SECONDARY,
    format_int,
    format_price,
    format_timestamp,
    show_toast,
)


class StatisticsAnalyticsPage:
    """Keyword-level and category-level performance analytics across collected ads."""

    def __init__(self, api: ApiClient, state: AppState) -> None:
        self.api = api
        self.state = state
        self.page: ft.Page | None = None

        self.charts_row = ft.ResponsiveRow(spacing=16, run_spacing=16)
        self.kw_table = build_data_table(
            columns=[
                ft.DataColumn(ft.Text("Keyword")),
                ft.DataColumn(ft.Text("Ads"), numeric=True),
                ft.DataColumn(ft.Text("Found"), numeric=True),
                ft.DataColumn(ft.Text("Match Score"), numeric=True),
                ft.DataColumn(ft.Text("Avg Price")),
                ft.DataColumn(ft.Text("Last Run")),
                ft.DataColumn(ft.Text("Last Updated")),
            ],
            row_min_height=48,
            row_max_height=60,
        )
        self.kw_host = ft.Container()

        self.cat_table = build_data_table(
            columns=[
                ft.DataColumn(ft.Text("Category")),
                ft.DataColumn(ft.Text("Subcategories"), numeric=True),
                ft.DataColumn(ft.Text("Ads"), numeric=True),
                ft.DataColumn(ft.Text("Avg Price")),
                ft.DataColumn(ft.Text("Min Price")),
                ft.DataColumn(ft.Text("Max Price")),
            ],
            row_min_height=48,
            row_max_height=60,
        )
        self.cat_host = ft.Container()
        self.loading_indicator = build_loading_indicator("Loading insights...", visible=False)
        self.error_slot = ft.Container(visible=False)
        self.root = self._build()

    def _build(self) -> ft.Control:
        toolbar = ft.ResponsiveRow(
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=12,
            run_spacing=8,
            controls=[
                ft.Text(
                    "Compare how each keyword and category is performing",
                    size=13,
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
        self.apply_analytics([], [])
        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=16,
            controls=[
                toolbar,
                self.error_slot,
                self.charts_row,
                build_section_card(title="Keyword Performance", content=self.kw_host),
                build_section_card(title="Category Pricing Summary", content=self.cat_host),
            ],
        )

    def apply_analytics(
        self, kw_stats: list[dict[str, Any]], cat_stats: list[dict[str, Any]]
    ) -> None:
        col = {"xs": 12, "xl": 6}
        self.charts_row.controls = [
            build_bar_chart_card(
                "Ads per Keyword",
                [str(k["original_keyword"]) for k in kw_stats[:8]],
                [int(k["listings_count"]) for k in kw_stats[:8]],
                bar_color=ACCENT_PRIMARY,
                subtitle="Unique ads matched to each keyword",
                col=col,
            ),
            build_bar_chart_card(
                "Ads per Category",
                [str(c["category"]) for c in cat_stats[:8]],
                [int(c["listings_count"]) for c in cat_stats[:8]],
                bar_color=ACCENT_CYAN,
                subtitle="Categories detected automatically",
                col=col,
            ),
        ]

        if not kw_stats:
            self.kw_host.content = build_empty_state(
                "No keyword stats yet",
                "Run a keyword search to start tracking ad volume and average prices.",
                action=primary_button(
                    "Run First Search",
                    icon=ft.Icons.SEARCH_ROUNDED,
                    on_click=lambda _e: self.state.navigate_to(TAB_COLLECT, COLLECT_NEW_SEARCH),
                ),
                height=160,
            )
        else:
            self.kw_table.rows = [
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(str(k.get("original_keyword", "")), weight=ft.FontWeight.W_600)),
                        ft.DataCell(ft.Text(format_int(k.get("listings_count", 0)))),
                        ft.DataCell(ft.Text(format_int(k.get("discovered_count", 0)))),
                        ft.DataCell(ft.Text(f"{float(k.get('avg_relevance', 0.0)) * 100:.0f}%")),
                        ft.DataCell(ft.Text(format_price(k.get("avg_price")))),
                        ft.DataCell(build_status_badge(str(k.get("last_status") or "idle"))),
                        ft.DataCell(ft.Text(format_timestamp(k.get("last_success_at"), "Never"), size=11, color=TEXT_SECONDARY)),
                    ]
                )
                for k in kw_stats
            ]
            self.kw_host.content = wrap_responsive_table(self.kw_table, min_width=680)

        if not cat_stats:
            self.cat_host.content = build_empty_state(
                "No category breakdown yet",
                "Categories and price ranges populate automatically once ads are collected.",
                height=150,
            )
        else:
            self.cat_table.rows = [
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(str(c.get("category", "")), weight=ft.FontWeight.W_600)),
                        ft.DataCell(ft.Text(format_int(c.get("subcategories_count", 0)))),
                        ft.DataCell(ft.Text(format_int(c.get("listings_count", 0)))),
                        ft.DataCell(ft.Text(format_price(c.get("avg_price")))),
                        ft.DataCell(ft.Text(format_price(c.get("min_price")))),
                        ft.DataCell(ft.Text(format_price(c.get("max_price")))),
                    ]
                )
                for c in cat_stats
            ]
            self.cat_host.content = wrap_responsive_table(self.cat_table, min_width=680)

    async def refresh(self) -> None:
        self.loading_indicator.visible = True
        if self.page:
            self.page.update()
        try:
            kw_stats = await self.api.get_keyword_statistics()
            cat_stats = await self.api.get_category_statistics()
            self.error_slot.visible = False
            self.apply_analytics(kw_stats, cat_stats)
        except ApiClientError as exc:
            self.error_slot.visible = True
            self.error_slot.content = build_error_state(
                "Could not load insights", str(exc), on_retry=self._on_refresh
            )
            show_toast(self.page, str(exc), is_error=True)
        finally:
            self.loading_indicator.visible = False
            if self.page:
                self.page.update()

    async def _on_refresh(self, _e: ft.ControlEvent) -> None:
        await self.refresh()
