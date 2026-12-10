"""Inline Export Dialog & Export Builder — Exports current filtered Listings view to CSV, Excel (.xlsx), JSON, or Parquet."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import flet as ft

from frontend.components.ui_kit import (
    build_callout_banner,
    build_data_table,
    build_error_state,
    build_loading_indicator,
    build_section_card,
    build_tag_chip,
    ghost_button,
    primary_button,
    responsive_dialog_height,
    responsive_dialog_width,
    secondary_button,
    styled_checkbox,
    styled_dropdown,
    styled_text_field,
    wrap_responsive_table,
)
from frontend.services.api_client import ApiClient, ApiClientError
from frontend.services.export_utils import records_to_xlsx_bytes
from frontend.state.app_state import AppState
from frontend.theme.tokens import (
    ACCENT_CYAN,
    ACCENT_PRIMARY,
    ACCENT_PRIMARY_LIGHT,
    BG_SURFACE,
    COLOR_SUCCESS,
    RADIUS_XL,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    format_bytes,
    format_int,
    show_toast,
)


class ExportCenterPage:
    """Export configuration panel & modal dialog supporting CSV, Excel (.xlsx), JSON, and Parquet."""

    def __init__(self, api: ApiClient, state: AppState) -> None:
        self.api = api
        self.state = state
        self.page: ft.Page | None = None

        self._active_view_filters: dict[str, Any] = {}
        self._search_text_note_visible: bool = False

        self.format_dd = styled_dropdown(
            "File Format",
            value="csv",
            options=[
                ft.dropdown.Option("csv", "CSV (Excel-Ready .csv)"),
                ft.dropdown.Option("xlsx", "Excel (.xlsx)"),
                ft.dropdown.Option("json", "JSON (.json)"),
                ft.dropdown.Option("parquet", "Apache Parquet (.parquet)"),
            ],
            col={"xs": 12, "sm": 6, "md": 4},
        )
        self.tier_dd = styled_dropdown(
            "Detail Level",
            value="cleaned",
            options=[
                ft.dropdown.Option("cleaned", "Cleaned (Recommended)"),
                ft.dropdown.Option("raw", "Raw (Original + Quality Flags)"),
                ft.dropdown.Option("complete", "Complete (All Specs + Optional History)"),
            ],
            col={"xs": 12, "sm": 6, "md": 4},
            on_select=self._on_tier_change,
        )
        self.output_dir_field = styled_text_field(
            "Save to Folder",
            value=self.state.export_dir,
            prefix_icon=ft.Icons.FOLDER_OPEN_OUTLINED,
            col={"xs": 12, "md": 4},
        )

        self.use_current_filters_cb = styled_checkbox(
            "Export only ads matching my current Listings filters",
            value=True,
            on_change=self._on_use_filters_toggle,
        )
        self.active_filters_wrap = ft.Row(wrap=True, spacing=6, run_spacing=6)
        self.search_note_banner = build_callout_banner(
            message="Text search applies to the table view; source, city, keyword, category, status, and price filters are passed directly to export.",
            variant="info",
        )
        self.search_note_banner.visible = False

        # Editable filter controls (hidden in modal behind 'Adjust Filters' or populated automatically)
        self.keyword_dd = styled_dropdown(
            "Saved Keyword", value="", options=[ft.dropdown.Option("", "All Keywords")], col={"xs": 12, "sm": 6, "md": 4}
        )
        self.source_dd = styled_dropdown(
            "Source", value="", options=[ft.dropdown.Option("", "All Sources")], col={"xs": 12, "sm": 6, "md": 4}
        )
        self.category_field = styled_text_field("Category", hint_text="Optional", col={"xs": 12, "sm": 6, "md": 4})
        self.location_field = styled_text_field("City / Area", hint_text="Optional", col={"xs": 12, "sm": 6, "md": 4})
        self.status_dd = styled_dropdown(
            "Status",
            value="",
            options=[
                ft.dropdown.Option("", "All Statuses"),
                ft.dropdown.Option("active", "Active"),
                ft.dropdown.Option("unavailable", "Unavailable"),
            ],
            col={"xs": 6, "md": 4},
        )
        self.min_price_field = styled_text_field("Min Price", hint_text="Optional", col={"xs": 6, "md": 4})
        self.max_price_field = styled_text_field("Max Price", hint_text="Optional", col={"xs": 6, "md": 4})
        self.job_id_field = styled_text_field("Search Run ID", hint_text="Optional", col={"xs": 6, "md": 4})

        self.include_contacts_cb = styled_checkbox("Include Seller Phone Numbers (where fetched)", value=False)
        self.flatten_attrs_cb = styled_checkbox("Expand Ad Specs into Separate Columns", value=False)
        self.include_history_cb = styled_checkbox("Include Price & Edit History (Complete level)", value=False, disabled=True)

        self.preview_summary = ft.Text(
            "Click 'Preview Count & Size' to check how many records will be exported.",
            size=12.5,
            color=TEXT_SECONDARY,
        )
        self.columns_wrap = ft.Row(wrap=True, spacing=6, run_spacing=6)
        self.missing_table = build_data_table(
            columns=[
                ft.DataColumn(ft.Text("Column")),
                ft.DataColumn(ft.Text("Missing Count"), numeric=True),
                ft.DataColumn(ft.Text("Missing %"), numeric=True),
            ],
            row_min_height=42,
            row_max_height=52,
        )
        self.missing_host = ft.Container()
        self.saved_banner_host = ft.Container(visible=False)
        self.loading_indicator = build_loading_indicator("Preparing export...", visible=False)
        self.error_slot = ft.Container(visible=False)

        self.preview_btn = secondary_button("Preview Count & Size", icon=ft.Icons.PREVIEW_ROUNDED, on_click=self._on_preview)
        self.download_btn = primary_button("Download File", icon=ft.Icons.DOWNLOAD_ROUNDED, on_click=self._on_download)
        self.root = self._build()

    def _build(self) -> ft.Control:
        scope_card = build_section_card(
            title="Current View Scope",
            content=ft.Column(
                spacing=8,
                controls=[
                    self.use_current_filters_cb,
                    self.active_filters_wrap,
                    self.search_note_banner,
                ],
            ),
        )
        options_card = build_section_card(
            title="Format & Content",
            content=ft.Column(
                spacing=12,
                controls=[
                    ft.ResponsiveRow(
                        spacing=12,
                        run_spacing=12,
                        controls=[self.format_dd, self.tier_dd, self.output_dir_field],
                    ),
                    ft.Row(
                        spacing=18,
                        wrap=True,
                        controls=[
                            self.include_contacts_cb,
                            self.flatten_attrs_cb,
                            self.include_history_cb,
                        ],
                    ),
                ],
            ),
        )
        preview_card = build_section_card(
            title="Preview",
            header_right=ft.Row(spacing=8, controls=[self.loading_indicator, self.preview_btn]),
            content=ft.Column(
                spacing=10,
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
            spacing=14,
            controls=[self.error_slot, self.saved_banner_host, scope_card, options_card, preview_card],
        )

    def sync_from_filters(
        self,
        filters: dict[str, Any],
        *,
        keywords: list[dict[str, Any]] | None = None,
        sources: list[dict[str, Any]] | None = None,
    ) -> None:
        """Populate export filters directly from Listings Explorer's active filter state."""
        if keywords is not None:
            self.keyword_dd.options = [ft.dropdown.Option("", "All Keywords")] + [
                ft.dropdown.Option(str(k["id"]), str(k["original_keyword"])) for k in keywords
            ]
        if sources is not None:
            self.source_dd.options = [ft.dropdown.Option("", "All Sources")] + [
                ft.dropdown.Option(str(s["code"]), str(s.get("display_name", s["code"]))) for s in sources
            ]

        self._active_view_filters = dict(filters)
        self.output_dir_field.value = self.state.export_dir
        self._apply_filter_dict(filters)
        self._rebuild_filter_summary(filters)

    def _apply_filter_dict(self, filters: dict[str, Any]) -> None:
        self.keyword_dd.value = str(filters.get("keyword_id") or "")
        self.source_dd.value = str(filters.get("source_code") or "")
        self.category_field.value = str(filters.get("category") or "")
        self.location_field.value = str(filters.get("location") or "")
        self.status_dd.value = str(filters.get("status") or "")
        self.min_price_field.value = str(filters["min_price"]) if filters.get("min_price") is not None else ""
        self.max_price_field.value = str(filters["max_price"]) if filters.get("max_price") is not None else ""
        self.job_id_field.value = str(filters.get("job_id") or "")

    def _rebuild_filter_summary(self, filters: dict[str, Any]) -> None:
        chips: list[ft.Control] = []
        if filters.get("source_code"):
            chips.append(build_tag_chip(f"Source: {filters['source_code']}", ACCENT_CYAN))
        if filters.get("location"):
            chips.append(build_tag_chip(f"City/Area: {filters['location']}", ACCENT_PRIMARY_LIGHT))
        if filters.get("category"):
            chips.append(build_tag_chip(f"Category: {filters['category']}", ACCENT_PRIMARY_LIGHT))
        if filters.get("keyword_id"):
            chips.append(build_tag_chip(f"Keyword #{filters['keyword_id']}", ACCENT_PRIMARY))
        if filters.get("status"):
            chips.append(build_tag_chip(f"Status: {filters['status']}", COLOR_SUCCESS))
        if filters.get("min_price") is not None:
            chips.append(build_tag_chip(f"Min Price: {format_int(filters['min_price'])}", TEXT_PRIMARY))
        if filters.get("max_price") is not None:
            chips.append(build_tag_chip(f"Max Price: {format_int(filters['max_price'])}", TEXT_PRIMARY))

        self.search_note_banner.visible = bool((filters.get("search") or "").strip()) and bool(self.use_current_filters_cb.value)
        if not chips:
            self.active_filters_wrap.controls = [
                ft.Text("No filters active — exporting all collected ads.", size=12, color=TEXT_MUTED)
            ]
        elif not self.use_current_filters_cb.value:
            self.active_filters_wrap.controls = [
                ft.Text("Active filters ignored — exporting all collected ads.", size=12, color=TEXT_MUTED)
            ]
        else:
            self.active_filters_wrap.controls = chips

    def _on_use_filters_toggle(self, _e: ft.ControlEvent | None = None) -> None:
        if self.use_current_filters_cb.value:
            self._apply_filter_dict(self._active_view_filters)
        else:
            self._apply_filter_dict({})
        self._rebuild_filter_summary(self._active_view_filters)
        if self.page:
            self.page.update()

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

    def apply_preview(self, preview: dict[str, Any], *, display_format: str | None = None) -> None:
        row_count = int(preview.get("row_count", 0) or 0)
        cols = preview.get("columns") or []
        est_size = format_bytes(int(preview.get("estimated_file_size_bytes", 0) or 0))
        fmt_label = (display_format or str(preview.get("format", ""))).upper()
        self.preview_summary.value = (
            f"{format_int(row_count)} matching ads  ·  {len(cols)} columns  ·  "
            f"Approx. {est_size}  ({fmt_label})"
        )
        self.columns_wrap.controls = [build_tag_chip(str(c), ACCENT_PRIMARY_LIGHT, mono=True) for c in cols[:24]]
        if len(cols) > 24:
            self.columns_wrap.controls.append(build_tag_chip(f"+{len(cols) - 24} more", TEXT_MUTED))

        miss_stats = preview.get("missing_value_stats") or []
        if miss_stats:
            self.missing_table.rows = [
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(str(m["column"]), size=12)),
                        ft.DataCell(ft.Text(format_int(m["missing_count"]), size=12)),
                        ft.DataCell(
                            ft.Text(
                                f"{float(m['missing_percent']):.1f}%",
                                size=12,
                                color=COLOR_SUCCESS if m["missing_percent"] == 0 else ACCENT_CYAN,
                            )
                        ),
                    ]
                )
                for m in miss_stats[:15]
            ]
            self.missing_host.content = wrap_responsive_table(self.missing_table, min_width=460)
        else:
            self.missing_host.content = None

    async def _on_preview(self, _e: ft.ControlEvent | None = None) -> None:
        self.loading_indicator.visible = True
        if self.page:
            self.page.update()
        try:
            payload = self.build_export_payload()
            selected_fmt = payload["format"]
            backend_fmt = "csv" if selected_fmt == "xlsx" else selected_fmt
            params = {
                "format": backend_fmt,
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
            self.apply_preview(preview, display_format=selected_fmt)
            show_toast(self.page, f"Preview ready ({preview.get('row_count', 0)} ads).")
        except ApiClientError as exc:
            self.error_slot.visible = True
            self.error_slot.content = build_error_state("Could not preview export", str(exc))
            show_toast(self.page, str(exc), is_error=True)
        finally:
            self.loading_indicator.visible = False
            if self.page:
                self.page.update()

    async def _on_download(self, _e: ft.ControlEvent | None = None) -> None:
        self.loading_indicator.visible = True
        if self.page:
            self.page.update()
        try:
            payload = self.build_export_payload()
            selected_fmt = payload["format"]
            out_dir = Path((self.output_dir_field.value or self.state.export_dir or "./exports").strip())
            out_dir.mkdir(parents=True, exist_ok=True)
            ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            out_path = out_dir / f"divarscope_{payload['tier']}_{ts}.{selected_fmt}"

            if selected_fmt == "xlsx":
                json_bytes, headers = await self.api.download_export({**payload, "format": "json"})
                rows = json.loads(json_bytes.decode("utf-8"))
                data_bytes = records_to_xlsx_bytes(rows if isinstance(rows, list) else [])
                row_cnt = headers.get("x-export-row-count", str(len(rows) if isinstance(rows, list) else "?"))
            else:
                data_bytes, headers = await self.api.download_export(payload)
                row_cnt = headers.get("x-export-row-count", "?")

            out_path.write_bytes(data_bytes)
            self.saved_banner_host.visible = True
            self.saved_banner_host.content = build_callout_banner(
                title="Export saved",
                message=f"Saved {row_cnt} ads ({format_bytes(len(data_bytes))}) to {out_path}",
                variant="success",
            )
            show_toast(self.page, f"Saved {row_cnt} records to {out_path}")
        except (ApiClientError, OSError, ValueError) as exc:
            show_toast(self.page, f"Export failed: {exc}", is_error=True)
        finally:
            self.loading_indicator.visible = False
            if self.page:
                self.page.update()

    def open_dialog(
        self,
        filters: dict[str, Any],
        *,
        keywords: list[dict[str, Any]] | None = None,
        sources: list[dict[str, Any]] | None = None,
    ) -> None:
        """Open an inline modal dialog with active Listings filters pre-applied."""
        self.saved_banner_host.visible = False
        self.error_slot.visible = False
        self.use_current_filters_cb.value = True
        self.sync_from_filters(filters, keywords=keywords, sources=sources)
        if self.page is None:
            return

        dlg = ft.AlertDialog(
            modal=True,
            scrollable=True,
            bgcolor=BG_SURFACE,
            shape=ft.RoundedRectangleBorder(radius=RADIUS_XL),
            title=ft.Text("Export Current View", size=17, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
            content=ft.Container(
                width=responsive_dialog_width(self.page, preferred=760, minimum=420),
                height=responsive_dialog_height(self.page, preferred=520, minimum=320),
                content=self.root,
            ),
            actions_padding=ft.Padding.only(left=20, right=20, bottom=16),
            actions=[
                ghost_button("Close", on_click=lambda _e: self.page.pop_dialog()),  # type: ignore[union-attr]
                self.preview_btn,
                self.download_btn,
            ],
        )
        self.page.show_dialog(dlg)

    async def refresh(self) -> None:
        try:
            keywords = await self.api.list_keywords()
            sources = await self.api.list_sources()
            self.sync_from_filters(self._active_view_filters, keywords=keywords, sources=sources)
        except ApiClientError:
            pass
        if self.page:
            self.page.update()
