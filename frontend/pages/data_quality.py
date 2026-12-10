"""Screen 10: Data Quality — Domain-independent completeness scores, issue flags & reports."""

from __future__ import annotations

from typing import Any

import flet as ft

from frontend.components.kpi_card import build_kpi_card
from frontend.components.status_badge import build_flag_pill
from frontend.components.ui_kit import (
    build_data_table,
    build_empty_state,
    build_error_state,
    build_loading_indicator,
    build_page_header,
    build_section_card,
    build_tag_chip,
    ghost_button,
    secondary_button,
    styled_dropdown,
)
from frontend.services.api_client import ApiClient, ApiClientError
from frontend.state.app_state import AppState
from frontend.theme.tokens import (
    ACCENT_CYAN,
    ACCENT_PRIMARY,
    COLOR_ERROR,
    COLOR_INFO,
    COLOR_SUCCESS,
    COLOR_WARNING,
    TEXT_SECONDARY,
    format_int,
    show_toast,
)


class DataQualityPage:
    """Inspect universal validation completeness, quality reports, and flagged advertisements."""

    def __init__(self, api: ApiClient, state: AppState) -> None:
        self.api = api
        self.state = state
        self.page: ft.Page | None = None

        self.flag_dd = styled_dropdown(
            "Filter by Quality Flag",
            value="",
            options=[
                ft.dropdown.Option("", "All Flagged Listings"),
                ft.dropdown.Option("missing_price", "missing_price"),
                ft.dropdown.Option("ambiguous_currency", "ambiguous_currency"),
                ft.dropdown.Option("missing_location", "missing_location"),
                ft.dropdown.Option("missing_category", "missing_category"),
                ft.dropdown.Option("missing_attributes", "missing_attributes"),
                ft.dropdown.Option("missing_title", "missing_title"),
                ft.dropdown.Option("invalid_price", "invalid_price"),
            ],
            width=240,
            on_select=self._on_refresh,
        )
        self.kpi_row = ft.ResponsiveRow(spacing=12, run_spacing=12)
        self.table = build_data_table(
            columns=[
                ft.DataColumn(ft.Text("Title / ID")),
                ft.DataColumn(ft.Text("Source")),
                ft.DataColumn(ft.Text("Category")),
                ft.DataColumn(ft.Text("Raw Price")),
                ft.DataColumn(ft.Text("Score"), numeric=True),
                ft.DataColumn(ft.Text("Quality Flags")),
                ft.DataColumn(ft.Text("Action")),
            ],
            column_spacing=14,
        )
        self.table_host = ft.Container()
        self.empty_state_holder = build_empty_state(
            title="All listings look clean",
            description="No advertisements match the selected quality flag.",
            icon=ft.Icons.VERIFIED_OUTLINED,
            height=180,
        )
        self.loading_indicator = build_loading_indicator("Checking quality...", visible=False)
        self.error_slot = ft.Container(visible=False)
        self.root = self._build()

    def _build(self) -> ft.Control:
        header = build_page_header(
            title="Data Quality",
            subtitle="Universal completeness tracking and non-destructive validation flags across all sources",
            actions=[
                self.loading_indicator,
                self.flag_dd,
                secondary_button("Refresh", icon=ft.Icons.REFRESH_ROUNDED, on_click=self._on_refresh),
            ],
        )
        self.apply_quality_data({"live_summary": {}, "flagged_listings": []})
        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=18,
            controls=[
                header,
                self.error_slot,
                self.kpi_row,
                build_section_card(
                    title="Flagged Advertisements",
                    subtitle="Click any issue KPI card above to filter by that quality flag",
                    content=self.table_host,
                ),
            ],
        )

    def _toggle_flag_filter(self, flag_key: str) -> None:
        self.flag_dd.value = "" if self.flag_dd.value == flag_key else flag_key
        if self.page:
            self.page.run_task(self.refresh)

    def apply_quality_data(self, data: dict[str, Any]) -> None:
        summary = data.get("live_summary") or {}
        selected = self.flag_dd.value or ""
        col = {"xs": 12, "sm": 6, "lg": 3}
        self.kpi_row.controls = [
            build_kpi_card("Avg Quality Score", f"{float(summary.get('average_quality_score', 0.0)) * 100:.1f}%", f"{format_int(summary.get('valid_records', 0))} valid / {format_int(summary.get('total_records', 0))} total", ft.Icons.VERIFIED_ROUNDED, COLOR_SUCCESS, col=col),
            build_kpi_card("Missing Price", format_int(summary.get("missing_price_count", 0)), "Click to filter", ft.Icons.MONEY_OFF_ROUNDED, COLOR_WARNING, selected=(selected == "missing_price"), on_click=lambda _e: self._toggle_flag_filter("missing_price"), col=col),
            build_kpi_card("Ambiguous Currency", format_int(summary.get("ambiguous_currency_count", 0)), "Never silently converted", ft.Icons.CURRENCY_EXCHANGE_ROUNDED, COLOR_ERROR, selected=(selected == "ambiguous_currency"), on_click=lambda _e: self._toggle_flag_filter("ambiguous_currency"), col=col),
            build_kpi_card("Missing Location", format_int(summary.get("missing_location_count", 0)), "Click to filter", ft.Icons.LOCATION_OFF_OUTLINED, COLOR_INFO, selected=(selected == "missing_location"), on_click=lambda _e: self._toggle_flag_filter("missing_location"), col=col),
            build_kpi_card("Missing Category", format_int(summary.get("missing_category_count", 0)), "Click to filter", ft.Icons.CATEGORY_OUTLINED, ACCENT_PRIMARY, selected=(selected == "missing_category"), on_click=lambda _e: self._toggle_flag_filter("missing_category"), col=col),
            build_kpi_card("Missing Attributes", format_int(summary.get("missing_attributes_count", 0)), "Empty JSONB attrs", ft.Icons.DATA_OBJECT_ROUNDED, ACCENT_CYAN, selected=(selected == "missing_attributes"), on_click=lambda _e: self._toggle_flag_filter("missing_attributes"), col=col),
            build_kpi_card("Multi-Keyword Links", format_int(summary.get("duplicate_associations_count", 0)), "Deduplicated shared ads", ft.Icons.LINK_ROUNDED, COLOR_SUCCESS, col=col),
            build_kpi_card("Flagged Records", format_int(summary.get("flagged_records", 0)), "Preserved with metadata", ft.Icons.FLAG_OUTLINED, COLOR_WARNING, col=col),
        ]

        flagged = data.get("flagged_listings") or []
        if not flagged:
            self.table.rows = []
            self.table_host.content = self.empty_state_holder
            return

        rows: list[ft.DataRow] = []
        for item in flagged:
            lid = int(item["id"])
            title = str(item.get("title") or item.get("external_id") or f"#{lid}")
            flags = [build_flag_pill(str(f)) for f in (item.get("quality_flags") or [])[:4]]
            rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(title[:38] + ("…" if len(title) > 38 else ""), size=12, tooltip=title)),
                        ft.DataCell(build_tag_chip(str(item.get("source_code", "")), ACCENT_CYAN, mono=True)),
                        ft.DataCell(ft.Text(str(item.get("category") or "—"), size=11, color=TEXT_SECONDARY)),
                        ft.DataCell(ft.Text(str(item.get("price_raw") or "—"), size=11, color=TEXT_SECONDARY)),
                        ft.DataCell(ft.Text(f"{float(item.get('quality_score', 0)):.2f}", size=12)),
                        ft.DataCell(ft.Row(spacing=4, tight=True, controls=flags)),
                        ft.DataCell(
                            ghost_button("Inspect", icon=ft.Icons.VISIBILITY_OUTLINED, on_click=lambda _e, target=lid: self.state.on_open_listing(target) if self.state.on_open_listing else None)
                        ),
                    ]
                )
            )
        self.table.rows = rows
        self.table_host.content = ft.Row(scroll=ft.ScrollMode.AUTO, controls=[self.table])

    async def refresh(self) -> None:
        self.loading_indicator.visible = True
        if self.page:
            self.page.update()
        try:
            data = await self.api.get_data_quality(quality_flag=(self.flag_dd.value or "").strip() or None)
            self.error_slot.visible = False
            self.apply_quality_data(data)
        except ApiClientError as exc:
            self.error_slot.visible = True
            self.error_slot.content = build_error_state("Failed to load data quality", str(exc), on_retry=self._on_refresh)
            show_toast(self.page, str(exc), is_error=True)
        finally:
            self.loading_indicator.visible = False
            if self.page:
                self.page.update()

    async def _on_refresh(self, _e: ft.ControlEvent | None = None) -> None:
        await self.refresh()
