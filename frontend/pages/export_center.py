"""Screen 11: Export Center — Domain-independent Raw/Cleaned/Complete exports in CSV, JSON & Parquet."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import flet as ft

from frontend.components.ui_kit import (
    build_data_table,
    build_error_state,
    build_loading_indicator,
    build_page_header,
    build_section_card,
    build_tag_chip,
    primary_button,
    secondary_button,
    styled_checkbox,
    styled_dropdown,
    styled_text_field,
)
from frontend.services.api_client import ApiClient, ApiClientError
from frontend.state.app_state import AppState
from frontend.theme.tokens import (
    ACCENT_CYAN,
    ACCENT_PRIMARY_LIGHT,
    COLOR_SUCCESS,
    TEXT_SECONDARY,
    format_bytes,
    format_int,
    show_toast,
)


class ExportCenterPage:
    """Preview column missingness, file sizes, and download CSV/JSON/Parquet datasets."""

    def __init__(self, api: ApiClient, state: AppState) -> None:
        self.api = api
        self.state = state
        self.page: ft.Page | None = None

        self.tier_dd = styled_dropdown(
            "Export Tier",
            value="cleaned",
            options=[
                ft.dropdown.Option("raw", "Raw (Original + Quality Flags)"),
                ft.dropdown.Option("cleaned", "Cleaned (Normalized & Validated)"),
                ft.dropdown.Option("complete", "Complete (All Normalized + Dynamic Attributes + Optional History)"),
            ],
            col={"xs": 12, "md": 4},
            on_select=self._on_tier_change,
        )
        self.format_dd = styled_dropdown(
            "Output Format",
            value="csv",
            options=[
                ft.dropdown.Option("csv", "CSV (.csv)"),
                ft.dropdown.Option("json", "JSON (.json)"),
                ft.dropdown.Option("parquet", "Apache Parquet (.parquet)"),
            ],
            col={"xs": 12, "sm": 6, "md": 3},
        )
        self.output_dir_field = styled_text_field(
            "Local Output Directory",
            value=self.state.export_dir,
            prefix_icon=ft.Icons.FOLDER_OPEN_OUTLINED,
            col={"xs": 12, "md": 5},
        )

        self.keyword_dd = styled_dropdown(
            "Keyword Filter", value="", options=[ft.dropdown.Option("", "All Keywords")], col={"xs": 12, "sm": 6, "md": 3}
        )
        self.source_dd = styled_dropdown(
            "Source Filter", value="", options=[ft.dropdown.Option("", "All Sources")], col={"xs": 12, "sm": 6, "md": 3}
        )
        self.category_field = styled_text_field("Category Filter", hint_text="Optional", col={"xs": 12, "sm": 6, "md": 3})
        self.location_field = styled_text_field("Location Filter", hint_text="Optional", col={"xs": 12, "sm": 6, "md": 3})
        self.status_dd = styled_dropdown(
            "Ad Status",
            value="",
            options=[
                ft.dropdown.Option("", "All Statuses"),
                ft.dropdown.Option("active", "Active"),
                ft.dropdown.Option("unavailable", "Unavailable"),
            ],
            col={"xs": 6, "md": 3},
        )
        self.min_price_field = styled_text_field("Min Price", hint_text="Optional", col={"xs": 6, "md": 3})
        self.max_price_field = styled_text_field("Max Price", hint_text="Optional", col={"xs": 6, "md": 3})
        self.job_id_field = styled_text_field("Job ID Filter", hint_text="Optional job_xxx", col={"xs": 6, "md": 3})

        self.include_history_cb = styled_checkbox("Include Historical Snapshots (Complete tier)", value=False, disabled=True)
        self.flatten_attrs_cb = styled_checkbox("Flatten Dynamic Attributes into Columns (attr_*)", value=False)
        self.include_contacts_cb = styled_checkbox("Include Seller Contact Phones (Opt-In)", value=False)

        self.preview_summary = ft.Text("Click 'Preview Export' to inspect record counts, columns, missingness, and estimated size.", size=13, color=TEXT_SECONDARY)
        self.columns_wrap = ft.Row(wrap=True, spacing=6, run_spacing=6)
        self.missing_table = build_data_table(
            columns=[
                ft.DataColumn(ft.Text("Column")),
                ft.DataColumn(ft.Text("Missing Count"), numeric=True),
                ft.DataColumn(ft.Text("Missing %"), numeric=True),
            ]
        )
        self.missing_host = ft.Container()
        self.loading_indicator = build_loading_indicator("Preparing export...", visible=False)
        self.error_slot = ft.Container(visible=False)
        self.root = self._build()

    def _build(self) -> ft.Control:
        header = build_page_header(
            title="Export Center",
            subtitle="Domain-independent dataset exports in CSV, JSON, and Apache Parquet across Raw, Cleaned, and Complete tiers",
            actions=[
                self.loading_indicator,
                secondary_button("Preview Export", icon=ft.Icons.PREVIEW_ROUNDED, on_click=self._on_preview),
                primary_button("Download Export", icon=ft.Icons.DOWNLOAD_ROUNDED, on_click=self._on_download),
            ],
        )

        config_card = build_section_card(
            title="Export Configuration & Filters",
            content=ft.Column(
                spacing=12,
                controls=[
                    ft.ResponsiveRow(spacing=12, run_spacing=12, controls=[self.tier_dd, self.format_dd, self.output_dir_field]),
                    ft.ResponsiveRow(
                        spacing=12,
                        run_spacing=12,
                        controls=[
                            self.keyword_dd,
                            self.source_dd,
                            self.category_field,
                            self.location_field,
                            self.status_dd,
                            self.min_price_field,
                            self.max_price_field,
                            self.job_id_field,
                        ],
                    ),
                    ft.Row(spacing=20, wrap=True, controls=[self.include_history_cb, self.flatten_attrs_cb, self.include_contacts_cb]),
                ],
            ),
        )

        preview_card = build_section_card(
            title="Export Preview & Schema Missingness",
            content=ft.Column(
                spacing=12,
                controls=[
                    self.preview_summary,
                    self.columns_wrap,
                    self.missing_host,
                ],
            ),
        )

        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=18,
            controls=[header, self.error_slot, config_card, preview_card],
        )

    def _on_tier_change(self, _e: ft.ControlEvent | None = None) -> None:
        is_complete = (self.tier_dd.value or "cleaned") == "complete"
        self.include_history_cb.disabled = not is_complete
        if not is_complete:
            self.include_history_cb.value = False
        if self.page:
            self.page.update()

    def build_export_payload(self) -> dict[str, Any]:
        kw_ids = [int(self.keyword_dd.value)] if (self.keyword_dd.value or "").isdigit() else []
        src_codes = [self.source_dd.value] if (self.source_dd.value or "").strip() else []
        return {
            "format": self.format_dd.value or "csv",
            "tier": self.tier_dd.value or "cleaned",
            "keyword_ids": kw_ids,
            "source_codes": src_codes,
            "job_id": (self.job_id_field.value or "").strip() or None,
            "category": (self.category_field.value or "").strip() or None,
            "location": (self.location_field.value or "").strip() or None,
            "status": (self.status_dd.value or "").strip() or None,
            "min_price": int(self.min_price_field.value.strip()) if (self.min_price_field.value or "").strip().isdigit() else None,
            "max_price": int(self.max_price_field.value.strip()) if (self.max_price_field.value or "").strip().isdigit() else None,
            "include_history": bool(self.include_history_cb.value),
            "flatten_attributes": bool(self.flatten_attrs_cb.value),
            "include_contacts": bool(self.include_contacts_cb.value),
        }

    def apply_preview(self, preview: dict[str, Any]) -> None:
        row_count = int(preview.get("row_count", 0) or 0)
        cols = preview.get("columns") or []
        est_size = format_bytes(int(preview.get("estimated_file_size_bytes", 0) or 0))
        self.preview_summary.value = (
            f"Ready to export {format_int(row_count)} records  ·  "
            f"{len(cols)} columns  ·  Estimated file size: {est_size}  "
            f"({str(preview.get('tier', '')).upper()} / {str(preview.get('format', '')).upper()})"
        )
        self.columns_wrap.controls = [build_tag_chip(str(c), ACCENT_PRIMARY_LIGHT, mono=True) for c in cols]

        miss_stats = preview.get("missing_value_stats") or []
        if miss_stats:
            self.missing_table.rows = [
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(str(m["column"]), size=12)),
                        ft.DataCell(ft.Text(format_int(m["missing_count"]), size=12)),
                        ft.DataCell(ft.Text(f"{float(m['missing_percent']):.1f}%", size=12, color=COLOR_SUCCESS if m["missing_percent"] == 0 else ACCENT_CYAN)),
                    ]
                )
                for m in miss_stats[:25]
            ]
            self.missing_host.content = ft.Row(scroll=ft.ScrollMode.AUTO, controls=[self.missing_table])
        else:
            self.missing_host.content = None

    async def _on_preview(self, _e: ft.ControlEvent) -> None:
        self.loading_indicator.visible = True
        if self.page:
            self.page.update()
        try:
            payload = self.build_export_payload()
            params = {
                "format": payload["format"],
                "tier": payload["tier"],
                "keyword_ids": ",".join(str(i) for i in payload["keyword_ids"]) or None,
                "source_codes": ",".join(payload["source_codes"]) or None,
                "job_id": payload["job_id"],
                "category": payload["category"],
                "location": payload["location"],
                "status": payload["status"],
                "min_price": payload["min_price"],
                "max_price": payload["max_price"],
                "include_history": "true" if payload["include_history"] else "false",
                "flatten_attributes": "true" if payload["flatten_attributes"] else "false",
                "include_contacts": "true" if payload["include_contacts"] else "false",
            }
            preview = await self.api.preview_export(**params)
            self.error_slot.visible = False
            self.apply_preview(preview)
            show_toast(self.page, f"Preview loaded ({preview.get('row_count', 0)} records).")
        except ApiClientError as exc:
            self.error_slot.visible = True
            self.error_slot.content = build_error_state("Preview failed", str(exc))
            show_toast(self.page, str(exc), is_error=True)
        finally:
            self.loading_indicator.visible = False
            if self.page:
                self.page.update()

    async def _on_download(self, _e: ft.ControlEvent) -> None:
        self.loading_indicator.visible = True
        if self.page:
            self.page.update()
        try:
            payload = self.build_export_payload()
            data_bytes, headers = await self.api.download_export(payload)
            out_dir = Path((self.output_dir_field.value or self.state.export_dir or "./exports").strip())
            out_dir.mkdir(parents=True, exist_ok=True)
            ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            out_path = out_dir / f"divarscope_{payload['tier']}_{ts}.{payload['format']}"
            out_path.write_bytes(data_bytes)
            row_cnt = headers.get("x-export-row-count", "?")
            show_toast(self.page, f"Saved {row_cnt} records ({format_bytes(len(data_bytes))}) to {out_path}")
        except (ApiClientError, OSError) as exc:
            show_toast(self.page, f"Export failed: {exc}", is_error=True)
        finally:
            self.loading_indicator.visible = False
            if self.page:
                self.page.update()

    async def refresh(self) -> None:
        try:
            keywords = await self.api.list_keywords()
            sources = await self.api.list_sources()
            self.keyword_dd.options = [ft.dropdown.Option("", "All Keywords")] + [
                ft.dropdown.Option(str(k["id"]), str(k["original_keyword"])) for k in keywords
            ]
            self.source_dd.options = [ft.dropdown.Option("", "All Sources")] + [
                ft.dropdown.Option(str(s["code"]), str(s.get("display_name", s["code"]))) for s in sources
            ]
        except ApiClientError:
            pass
        if self.page:
            self.page.update()
