"""Collect -> Saved Keywords: CRUD, enable/disable, recurring auto-search, and quick Run."""

from __future__ import annotations

from typing import Any, Callable

import flet as ft

from frontend.components.status_badge import build_status_badge
from frontend.components.ui_kit import (
    build_data_table,
    build_empty_state,
    build_error_state,
    build_loading_indicator,
    build_section_card,
    build_tag_chip,
    ghost_button,
    open_confirm_dialog,
    primary_button,
    responsive_dialog_width,
    secondary_button,
    styled_dropdown,
    styled_text_field,
    wrap_responsive_table,
)
from frontend.services.api_client import ApiClient, ApiClientError
from frontend.state.app_state import COLLECT_LIVE, TAB_COLLECT, AppState
from frontend.theme.tokens import (
    ACCENT_CYAN,
    ACCENT_PRIMARY_LIGHT,
    BG_SURFACE,
    COLOR_SUCCESS,
    RADIUS_XL,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    format_int,
    format_timestamp,
    show_toast,
)


class KeywordManagerPage:
    """Manage saved keywords, match rules, recurring auto-runs, and one-click execution."""

    def __init__(
        self,
        api: ApiClient,
        state: AppState,
        on_job_started: Callable[[str | None], None] | None = None,
    ) -> None:
        self.api = api
        self.state = state
        self.on_job_started = on_job_started
        self.page: ft.Page | None = None
        self._keywords: list[dict[str, Any]] = []

        self.search_field = styled_text_field(
            "Filter keywords",
            hint_text="e.g. iPhone, لپ تاپ, پراید...",
            prefix_icon=ft.Icons.SEARCH_ROUNDED,
            col={"xs": 12, "sm": 8, "md": 9},
            on_submit=self._on_refresh,
        )
        self.kw_input = styled_text_field(
            "New Keyword",
            hint_text="iPhone 15 Pro / استخدام پایتون / دستگاه CNC",
            col={"xs": 12, "md": 6, "xl": 4},
        )
        self.match_mode_dd = styled_dropdown(
            "Match Mode",
            value="partial",
            options=[
                ft.dropdown.Option("partial", "Partial Match"),
                ft.dropdown.Option("exact", "Exact Phrase"),
                ft.dropdown.Option("multi_token", "All Words"),
            ],
            col={"xs": 12, "sm": 6, "md": 3, "xl": 2},
        )
        self.cities_input = styled_text_field(
            "City (Optional)",
            value="tehran",
            hint_text="tehran, mashhad or all",
            col={"xs": 12, "sm": 6, "md": 3, "xl": 2},
        )
        self.interval_input = styled_text_field(
            "Auto-Repeat (min)",
            value="",
            hint_text="60 (blank = manual)",
            col={"xs": 12, "sm": 6, "md": 6, "xl": 2},
        )
        self.add_btn = primary_button("Save Keyword", icon=ft.Icons.ADD_ROUNDED, on_click=self._on_add_keyword)
        self.loading_indicator = build_loading_indicator("Loading keywords...", visible=False)
        self.error_slot = ft.Container(visible=False)

        self.table = build_data_table(
            columns=[
                ft.DataColumn(ft.Text("Keyword")),
                ft.DataColumn(ft.Text("Match")),
                ft.DataColumn(ft.Text("Active")),
                ft.DataColumn(ft.Text("Schedule")),
                ft.DataColumn(ft.Text("Ads"), numeric=True),
                ft.DataColumn(ft.Text("Last Run")),
                ft.DataColumn(ft.Text("Actions")),
            ],
            column_spacing=14,
            row_min_height=50,
            row_max_height=66,
        )
        self.table_host = ft.Container()
        self.root = self._build()

    def _build(self) -> ft.Control:
        add_card = build_section_card(
            title="Save a New Keyword",
            subtitle="Save searches you run often, or set an auto-repeat interval",
            header_right=ft.Row(
                spacing=8,
                controls=[
                    self.loading_indicator,
                    secondary_button("Refresh", icon=ft.Icons.REFRESH_ROUNDED, on_click=self._on_refresh),
                ],
            ),
            content=ft.ResponsiveRow(
                spacing=12,
                run_spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    self.kw_input,
                    self.match_mode_dd,
                    self.cities_input,
                    self.interval_input,
                    ft.Container(col={"xs": 12, "sm": 6, "md": 6, "xl": 2}, content=self.add_btn),
                ],
            ),
        )

        list_card = build_section_card(
            title="Saved Keywords",
            content=ft.Column(
                spacing=12,
                controls=[
                    ft.ResponsiveRow(
                        spacing=10,
                        run_spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            self.search_field,
                            ft.Container(
                                col={"xs": 12, "sm": 4, "md": 3},
                                content=ft.Row(
                                    wrap=True,
                                    spacing=8,
                                    alignment=ft.MainAxisAlignment.END,
                                    controls=[secondary_button("Search", icon=ft.Icons.SEARCH_ROUNDED, on_click=self._on_refresh)],
                                ),
                            ),
                        ],
                    ),
                    self.table_host,
                ],
            ),
        )
        self.apply_keywords([])

        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=16,
            controls=[self.error_slot, add_card, list_card],
        )

    def build_create_payload(self) -> dict[str, Any]:
        kw = (self.kw_input.value or "").strip()
        cities = [c.strip() for c in (self.cities_input.value or "").split(",") if c.strip()]
        interval_raw = (self.interval_input.value or "").strip()
        sched_enabled = bool(interval_raw)
        interval_val = int(interval_raw) if interval_raw.isdigit() else None
        return {
            "original_keyword": kw,
            "match_mode": self.match_mode_dd.value or "partial",
            "is_enabled": True,
            "schedule_enabled": sched_enabled and interval_val is not None,
            "schedule_interval_minutes": interval_val,
            "cities": cities,
            "max_pages": 5,
        }

    def validate_create_form(self) -> bool:
        self.kw_input.error = None
        self.interval_input.error = None
        ok = True
        if not (self.kw_input.value or "").strip():
            self.kw_input.error = "Keyword is required"
            ok = False
        interval_raw = (self.interval_input.value or "").strip()
        if interval_raw:
            if not interval_raw.isdigit() or int(interval_raw) < 10:
                self.interval_input.error = "Min 10 min"
                ok = False
        return ok

    def apply_keywords(self, items: list[dict[str, Any]]) -> None:
        self._keywords = items
        if not items:
            self.table.rows = []
            has_search = bool((self.search_field.value or "").strip())
            self.table_host.content = build_empty_state(
                title="No matching saved keywords" if has_search else "No saved keywords yet",
                description=(
                    "Try clearing your search filter to see all saved keywords."
                    if has_search
                    else "Save a keyword above to reuse it in searches or run it automatically on a schedule."
                ),
                icon=ft.Icons.BOOKMARK_OUTLINE_ROUNDED,
                action=(
                    secondary_button("Clear Filter", on_click=self._on_clear_search)
                    if has_search
                    else primary_button("Add First Keyword", icon=ft.Icons.ADD_ROUNDED, on_click=self._focus_input)
                ),
                height=180,
            )
            return

        rows: list[ft.DataRow] = []
        for kw in items:
            kid = int(kw["id"])
            orig = str(kw.get("original_keyword", ""))
            norm = str(kw.get("normalized_keyword", ""))
            sched_txt = (
                f"Every {kw['schedule_interval_minutes']}m"
                if kw.get("schedule_enabled") and kw.get("schedule_interval_minutes")
                else "Manual"
            )
            enabled_sw = ft.Switch(
                value=bool(kw.get("is_enabled", True)),
                active_color=COLOR_SUCCESS,
                on_change=lambda e, kw_id=kid: self._trigger_toggle_enabled(kw_id, bool(e.control.value)),
            )
            kw_cell_controls: list[ft.Control] = [ft.Text(orig, size=12.5, weight=ft.FontWeight.W_600)]
            if norm and norm != orig:
                kw_cell_controls.append(ft.Text(f"Normalized: {norm}", size=10.5, color=TEXT_MUTED))

            rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(
                            ft.Column(
                                spacing=2,
                                alignment=ft.MainAxisAlignment.CENTER,
                                controls=kw_cell_controls,
                            )
                        ),
                        ft.DataCell(build_tag_chip(str(kw.get("match_mode", "partial")), ACCENT_PRIMARY_LIGHT)),
                        ft.DataCell(enabled_sw),
                        ft.DataCell(build_tag_chip(sched_txt, ACCENT_CYAN if kw.get("schedule_enabled") else TEXT_MUTED)),
                        ft.DataCell(ft.Text(format_int(kw.get("linked_listings_count", kw.get("saved_count", 0))))),
                        ft.DataCell(
                            ft.Column(
                                spacing=2,
                                alignment=ft.MainAxisAlignment.CENTER,
                                controls=[
                                    build_status_badge(str(kw.get("last_status") or "idle")),
                                    ft.Text(format_timestamp(kw.get("last_success_at"), "Never run"), size=10.5, color=TEXT_MUTED),
                                ],
                            )
                        ),
                        ft.DataCell(
                            ft.Row(
                                spacing=4,
                                tight=True,
                                controls=[
                                    ghost_button("Run", icon=ft.Icons.PLAY_ARROW_ROUNDED, on_click=lambda _e, kw_id=kid: self._trigger_run_now(kw_id)),
                                    ghost_button("Edit", icon=ft.Icons.EDIT_OUTLINED, on_click=lambda _e, item=kw: self._open_edit_dialog(item)),
                                    ghost_button("Delete", icon=ft.Icons.DELETE_OUTLINE_ROUNDED, color="#F87171", on_click=lambda _e, item=kw: self._confirm_delete(item)),
                                ],
                            )
                        ),
                    ]
                )
            )
        self.table.rows = rows
        self.table_host.content = wrap_responsive_table(self.table, min_width=740)

    def _focus_input(self, _e: ft.ControlEvent) -> None:
        if self.page and hasattr(self.kw_input, "focus"):
            self.page.run_task(self.kw_input.focus)  # type: ignore[arg-type]

    async def _on_clear_search(self, _e: ft.ControlEvent) -> None:
        self.search_field.value = ""
        await self.refresh()

    def _trigger_toggle_enabled(self, keyword_id: int, enabled: bool) -> None:
        if self.page is None:
            return

        async def _do() -> None:
            try:
                await self.api.update_keyword(keyword_id, {"is_enabled": enabled})
                show_toast(self.page, f"Keyword {'enabled' if enabled else 'paused'}.")
                await self.refresh()
            except ApiClientError as exc:
                show_toast(self.page, str(exc), is_error=True)

        self.page.run_task(_do)

    def _trigger_run_now(self, keyword_id: int) -> None:
        if self.page is None:
            return

        async def _do() -> None:
            try:
                res = await self.api.start_crawler(
                    {"keyword_ids": [keyword_id], "all_enabled_sources": True}
                )
                job_id = res.get("job_id")
                self.state.selected_job_id = job_id
                show_toast(self.page, f"Search started ({job_id})")
                if self.on_job_started is not None:
                    self.on_job_started(job_id)
                else:
                    self.state.navigate_to(TAB_COLLECT, COLLECT_LIVE)
            except ApiClientError as exc:
                show_toast(self.page, str(exc), is_error=True)

        self.page.run_task(_do)

    def _open_edit_dialog(self, item: dict[str, Any]) -> None:
        if self.page is None:
            return
        kw_field = styled_text_field("Keyword", value=str(item.get("original_keyword", "")))
        mode_dd = styled_dropdown(
            "Match Mode",
            value=str(item.get("match_mode", "partial")),
            options=[
                ft.dropdown.Option("partial", "Partial Match"),
                ft.dropdown.Option("exact", "Exact Phrase"),
                ft.dropdown.Option("multi_token", "All Words"),
            ],
        )
        sched_sw = ft.Switch(label="Repeat automatically on schedule", value=bool(item.get("schedule_enabled", False)))
        interval_field = styled_text_field(
            "Repeat Every (minutes, min 10)",
            value=str(item.get("schedule_interval_minutes") or 60),
        )
        cities_field = styled_text_field(
            "Cities (comma-separated)",
            value=", ".join(item.get("cities") or []),
        )

        def _save(_e: ft.ControlEvent) -> None:
            interval_txt = (interval_field.value or "").strip()
            interval_val = int(interval_txt) if interval_txt.isdigit() else 60
            payload = {
                "original_keyword": (kw_field.value or "").strip(),
                "match_mode": mode_dd.value or "partial",
                "schedule_enabled": bool(sched_sw.value),
                "schedule_interval_minutes": interval_val if sched_sw.value else None,
                "cities": [c.strip() for c in (cities_field.value or "").split(",") if c.strip()],
            }
            self.page.pop_dialog()  # type: ignore[union-attr]

            async def _do() -> None:
                try:
                    await self.api.update_keyword(int(item["id"]), payload)
                    show_toast(self.page, "Keyword updated.")
                    await self.refresh()
                except ApiClientError as exc:
                    show_toast(self.page, str(exc), is_error=True)

            self.page.run_task(_do)  # type: ignore[union-attr]

        dlg = ft.AlertDialog(
            modal=True,
            scrollable=True,
            bgcolor=BG_SURFACE,
            shape=ft.RoundedRectangleBorder(radius=RADIUS_XL),
            title=ft.Text(f"Edit Keyword: {item.get('original_keyword')}", size=16, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
            content=ft.Container(
                width=responsive_dialog_width(self.page, preferred=460),
                content=ft.Column(
                    tight=True,
                    spacing=12,
                    controls=[kw_field, mode_dd, cities_field, sched_sw, interval_field],
                ),
            ),
            actions=[
                secondary_button("Cancel", on_click=lambda _e: self.page.pop_dialog()),  # type: ignore[union-attr]
                primary_button("Save Changes", on_click=_save),
            ],
        )
        self.page.show_dialog(dlg)

    def _confirm_delete(self, item: dict[str, Any]) -> None:
        async def _delete() -> None:
            try:
                await self.api.delete_keyword(int(item["id"]))
                show_toast(self.page, f"Removed keyword '{item.get('original_keyword')}'.")
                await self.refresh()
            except ApiClientError as exc:
                show_toast(self.page, str(exc), is_error=True)

        open_confirm_dialog(
            self.page,
            title="Delete Saved Keyword?",
            message=f"Delete '{item.get('original_keyword')}'? Ads already collected will stay in Listings.",
            confirm_label="Delete",
            is_destructive=True,
            on_confirm=_delete,
        )

    async def _on_add_keyword(self, _e: ft.ControlEvent) -> None:
        if not self.validate_create_form():
            if self.page:
                self.page.update()
            return
        try:
            await self.api.create_keyword(self.build_create_payload())
            self.kw_input.value = ""
            self.interval_input.value = ""
            show_toast(self.page, "Keyword saved.")
            await self.refresh()
        except ApiClientError as exc:
            show_toast(self.page, str(exc), is_error=True)

    async def refresh(self) -> None:
        self.loading_indicator.visible = True
        if self.page:
            self.page.update()
        try:
            items = await self.api.list_keywords(search=(self.search_field.value or "").strip() or None)
            self.error_slot.visible = False
            self.apply_keywords(items)
        except ApiClientError as exc:
            self.error_slot.visible = True
            self.error_slot.content = build_error_state(
                "Could not load saved keywords", str(exc), on_retry=self._on_refresh
            )
        finally:
            self.loading_indicator.visible = False
            if self.page:
                self.page.update()

    async def _on_refresh(self, _e: ft.ControlEvent) -> None:
        await self.refresh()
