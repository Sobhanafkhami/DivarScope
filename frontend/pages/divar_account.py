"""Connections & Settings -> Divar Account & Seller Contact Lookup Queue."""

from __future__ import annotations

import asyncio
from typing import Any

import flet as ft

from frontend.components.status_badge import build_status_badge
from frontend.components.ui_kit import (
    build_callout_banner,
    build_data_table,
    build_error_state,
    build_loading_indicator,
    build_section_card,
    build_tag_chip,
    danger_button,
    mono_text,
    open_confirm_dialog,
    primary_button,
    secondary_button,
    set_button_loading,
    styled_checkbox,
    styled_dropdown,
    styled_text_field,
    wrap_responsive_table,
)
from frontend.services.api_client import ApiClient, ApiClientError
from frontend.state.app_state import AppState
from frontend.theme.tokens import (
    ACCENT_CYAN,
    ACCENT_PRIMARY,
    BG_ELEVATED,
    BG_INPUT,
    BORDER_SUBTLE,
    COLOR_ERROR,
    COLOR_SUCCESS,
    COLOR_WARNING,
    RADIUS_MD,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    format_int,
    format_price,
    format_timestamp,
    show_toast,
)


def _format_duration(seconds: float) -> str:
    sec = max(0, int(round(seconds)))
    if sec < 60:
        return f"~{sec}s"
    mins, rem = divmod(sec, 60)
    return f"~{mins}m {rem}s" if rem else f"~{mins}m"


class DivarAccountPage:
    """Connect Divar account (OTP or Browser Session Token) and run bounded seller phone lookups."""

    def __init__(self, api: ApiClient, state: AppState) -> None:
        self.api = api
        self.state = state
        self.page: ft.Page | None = None

        self._poll_task: asyncio.Task | None = None
        self._queue_running = False

        # --- Hero status controls ---
        self.status_badge_slot = ft.Container(content=build_status_badge("logged_out"))
        self.phone_display = ft.Text("Not connected", size=18, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY)
        self.method_chip_slot = ft.Container()
        self.token_preview_text = mono_text("Session: —", size=11, color=TEXT_MUTED)
        self.expiry_text = ft.Text("Expires: —", size=12, color=TEXT_SECONDARY)
        self.status_message_text = ft.Text(
            "Sign in with your Divar account to enable optional, rate-limited seller phone lookups.",
            size=12,
            color=TEXT_SECONDARY,
        )
        self.quota_summary_text = ft.Text("0 / 200 daily lookups used (200 remaining)", size=12, color=TEXT_PRIMARY, weight=ft.FontWeight.W_600)
        self.quota_bar = ft.ProgressBar(value=0.0, height=7, color=ACCENT_CYAN, bgcolor=BG_INPUT, border_radius=4)
        self.total_fetches_text = ft.Text("Total lookups: 0", size=11, color=TEXT_MUTED)
        self.logout_btn = danger_button("Sign Out", icon=ft.Icons.LOGOUT_ROUNDED, on_click=self._confirm_logout, disabled=True)

        # --- Method 1: Direct OTP ---
        self.otp_phone_field = styled_text_field(
            "Mobile Number",
            hint_text="09123456789",
            prefix_icon=ft.Icons.PHONE_ANDROID_ROUNDED,
            keyboard_type=ft.KeyboardType.PHONE,
            col={"xs": 12, "md": 6},
        )
        self.otp_method_dd = styled_dropdown(
            "Delivery Method",
            value="SMS",
            options=[
                ft.dropdown.Option("SMS", "SMS (Text Message)"),
                ft.dropdown.Option("CALL", "Voice Call"),
                ft.dropdown.Option("BALE", "Bale Messenger"),
            ],
            col={"xs": 12, "md": 6},
        )
        self.send_otp_btn = primary_button("Send Code", icon=ft.Icons.SMS_OUTLINED, on_click=self._on_request_otp)
        self.resend_otp_btn = secondary_button("Resend", icon=ft.Icons.REFRESH_ROUNDED, on_click=self._on_resend_otp, disabled=True)

        self.otp_code_field = styled_text_field(
            "6-Digit Verification Code",
            hint_text="123456",
            prefix_icon=ft.Icons.PIN_OUTLINED,
            keyboard_type=ft.KeyboardType.NUMBER,
            col={"xs": 12, "md": 6},
            on_submit=self._on_confirm_otp,
        )
        self.confirm_otp_btn = primary_button("Verify & Connect", icon=ft.Icons.VERIFIED_USER_OUTLINED, on_click=self._on_confirm_otp)
        self.otp_feedback_slot = ft.Container(visible=False)

        # --- Method 2: Browser Session Token Fallback ---
        self.token_input_field = styled_text_field(
            "Session Token, Cookie Header, or cURL",
            hint_text="Paste eyJ... token, 'token=eyJ...; did=...', or Copy as cURL from browser DevTools",
            multiline=True,
            min_lines=3,
            max_lines=5,
        )
        self.token_phone_hint_field = styled_text_field(
            "Phone Label (Optional)",
            hint_text="09123456789",
            col={"xs": 12, "sm": 7},
        )
        self.import_token_btn = secondary_button(
            "Connect Token",
            icon=ft.Icons.KEY_ROUNDED,
            on_click=self._on_import_token,
        )

        # --- Daily Safety Quota Settings ---
        self.quota_limit_field = styled_text_field(
            "Daily Lookup Cap (1–200)",
            value="200",
            helper="Max 200/day; resets at midnight Tehran time.",
            col={"xs": 12, "sm": 7},
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        self.save_quota_btn = secondary_button("Save Cap", icon=ft.Icons.SAVE_OUTLINED, on_click=self._on_save_quota)

        # --- Background Contact Lookup Queue ---
        self.queue_mode_dd = styled_dropdown(
            "Which Ads to Check",
            value="all_unfetched",
            options=[
                ft.dropdown.Option("all_unfetched", "All Unfetched Divar Ads"),
                ft.dropdown.Option("filtered", "Filtered Divar Ads"),
            ],
            col={"xs": 12, "md": 4},
            on_select=self._on_queue_mode_change,
        )
        self.queue_max_field = styled_text_field(
            "Max Ads This Run (1–200)",
            value="10",
            keyboard_type=ft.KeyboardType.NUMBER,
            col={"xs": 12, "sm": 6, "md": 4},
        )
        self.queue_delay_field = styled_text_field(
            "Delay Between Lookups (sec)",
            value="15.0",
            helper="Min 4.0s (recommended 12–20s)",
            keyboard_type=ft.KeyboardType.NUMBER,
            col={"xs": 12, "sm": 6, "md": 4},
        )
        self.queue_skip_unavail_cb = styled_checkbox(
            "Skip ads marked chat-only, hidden, or unavailable",
            value=True,
        )

        # Filter Controls (visible when mode == "filtered")
        self.q_keyword_dd = styled_dropdown(
            "Saved Keyword",
            value="",
            options=[ft.dropdown.Option("", "Any Keyword")],
            col={"xs": 12, "sm": 6, "md": 3},
        )
        self.q_category_field = styled_text_field("Category", hint_text="e.g. موبایل, خودرو...", col={"xs": 12, "sm": 6, "md": 3})
        self.q_city_field = styled_text_field("City", hint_text="e.g. تهران", col={"xs": 12, "sm": 6, "md": 3})
        self.q_location_field = styled_text_field("Neighborhood / Area", hint_text="e.g. گیشا, ونک...", col={"xs": 12, "sm": 6, "md": 3})
        self.q_search_field = styled_text_field("Search Text", hint_text="Title / description / ID", col={"xs": 12, "sm": 6, "md": 4})
        self.q_min_price_field = styled_text_field("Min Price", hint_text="Optional", col={"xs": 6, "md": 3})
        self.q_max_price_field = styled_text_field("Max Price", hint_text="Optional", col={"xs": 6, "md": 3})
        self.q_valid_dd = styled_dropdown(
            "Completeness",
            value="",
            options=[
                ft.dropdown.Option("", "All"),
                ft.dropdown.Option("true", "Complete Only"),
                ft.dropdown.Option("false", "Flagged Only"),
            ],
            col={"xs": 12, "md": 2},
        )
        self.queue_filters_container = ft.Container(
            visible=False,
            bgcolor=BG_ELEVATED,
            border=ft.Border.all(1, BORDER_SUBTLE),
            border_radius=ft.BorderRadius.all(RADIUS_MD),
            padding=ft.Padding.all(12),
            content=ft.ResponsiveRow(
                spacing=10,
                run_spacing=10,
                controls=[
                    self.q_keyword_dd,
                    self.q_category_field,
                    self.q_city_field,
                    self.q_location_field,
                    self.q_search_field,
                    self.q_min_price_field,
                    self.q_max_price_field,
                    self.q_valid_dd,
                ],
            ),
        )

        self.preview_queue_btn = secondary_button("Preview Queue", icon=ft.Icons.PREVIEW_ROUNDED, on_click=self._on_preview_queue)
        self.start_queue_btn = primary_button("Start Queue", icon=ft.Icons.PLAY_ARROW_ROUNDED, on_click=self._on_start_queue)
        self.pause_queue_btn = secondary_button("Pause", icon=ft.Icons.PAUSE_ROUNDED, on_click=self._on_pause_queue, disabled=True)
        self.resume_queue_btn = secondary_button("Resume", icon=ft.Icons.PLAY_ARROW_OUTLINED, on_click=self._on_resume_queue, disabled=True)
        self.stop_queue_btn = danger_button("Stop", icon=ft.Icons.STOP_ROUNDED, on_click=self._confirm_stop_queue, disabled=True)

        self.queue_preview_summary = ft.Text("Click 'Preview Queue' to see matching Divar ads without phone numbers.", size=12, color=TEXT_SECONDARY)
        self.preview_table = build_data_table(
            columns=[
                ft.DataColumn(ft.Text("ID")),
                ft.DataColumn(ft.Text("Ad ID")),
                ft.DataColumn(ft.Text("Title")),
                ft.DataColumn(ft.Text("Category")),
                ft.DataColumn(ft.Text("Location")),
                ft.DataColumn(ft.Text("Price")),
            ],
            column_spacing=12,
            row_min_height=46,
            row_max_height=56,
        )
        self.preview_table_host = ft.Container(visible=False)

        # Live Queue Progress Panel
        self.queue_status_badge_slot = ft.Container(content=build_status_badge("idle"))
        self.queue_progress_bar = ft.ProgressBar(value=0.0, height=7, color=ACCENT_PRIMARY, bgcolor=BG_INPUT, border_radius=4)
        self.queue_stats_text = ft.Text("Checked: 0/0  ·  Phones Found: 0  ·  Unavailable: 0  ·  Errors: 0", size=12, color=TEXT_PRIMARY)
        self.queue_reason_text = ft.Text("", size=12, color=TEXT_SECONDARY)
        self.events_list = ft.Column(spacing=4)

        self.loading_indicator = build_loading_indicator("Updating...", visible=False)
        self.error_slot = ft.Container(visible=False)
        self.root = self._build()

    def _build(self) -> ft.Control:
        compliance_banner = build_callout_banner(
            title="Opt-In & Account-Safe Phone Lookups",
            message=(
                "Seller phone numbers are only requested when you opt in using your own Divar account, "
                "with >=4s spacing, daily caps, and immediate auto-pause on rate limits."
            ),
            variant="info",
            icon=ft.Icons.SHIELD_OUTLINED,
            action=ft.Row(
                spacing=8,
                controls=[
                    self.loading_indicator,
                    secondary_button("Refresh", icon=ft.Icons.REFRESH_ROUNDED, on_click=self._on_refresh),
                ],
            ),
        )

        # Hero Connection Card
        hero_card = build_section_card(
            title="Divar Account & Daily Quota",
            header_right=ft.Row(spacing=8, controls=[self.status_badge_slot, self.logout_btn]),
            content=ft.Column(
                spacing=12,
                controls=[
                    ft.Row(
                        wrap=True,
                        spacing=14,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            self.phone_display,
                            self.method_chip_slot,
                            self.token_preview_text,
                            self.expiry_text,
                        ],
                    ),
                    self.status_message_text,
                    ft.Divider(height=1, color=BORDER_SUBTLE),
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[self.quota_summary_text, self.total_fetches_text],
                    ),
                    self.quota_bar,
                ],
            ),
        )

        # Method 1: OTP Login Card
        otp_card = build_section_card(
            title="Sign In via OTP Code (Recommended)",
            subtitle="Sign in with a 6-digit code via SMS, Voice Call, or Bale",
            col={"xs": 12, "lg": 6},
            content=ft.Column(
                spacing=12,
                controls=[
                    ft.ResponsiveRow(
                        spacing=10,
                        run_spacing=10,
                        controls=[self.otp_phone_field, self.otp_method_dd],
                    ),
                    ft.Row(wrap=True, spacing=8, run_spacing=8, controls=[self.send_otp_btn, self.resend_otp_btn]),
                    ft.Divider(height=1, color=BORDER_SUBTLE),
                    ft.ResponsiveRow(
                        spacing=10,
                        run_spacing=10,
                        controls=[self.otp_code_field],
                    ),
                    ft.Row(wrap=True, spacing=8, controls=[self.confirm_otp_btn]),
                    self.otp_feedback_slot,
                ],
            ),
        )

        # Method 2: Browser Session Token Fallback + Quota
        token_card = build_section_card(
            title="Import Browser Token & Safety Limit",
            subtitle="Sign in on divar.ir in Chrome/Edge → F12 → Cookies → copy 'token' or 'sAccessToken'",
            col={"xs": 12, "lg": 6},
            content=ft.Column(
                spacing=12,
                controls=[
                    self.token_input_field,
                    ft.ResponsiveRow(
                        spacing=10,
                        run_spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            self.token_phone_hint_field,
                            ft.Container(col={"xs": 12, "sm": 5}, content=self.import_token_btn),
                        ],
                    ),
                    ft.Divider(height=1, color=BORDER_SUBTLE),
                    ft.ResponsiveRow(
                        spacing=10,
                        run_spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            self.quota_limit_field,
                            ft.Container(col={"xs": 12, "sm": 5}, content=self.save_quota_btn),
                        ],
                    ),
                ],
            ),
        )

        # Background Contact Lookup Queue Card
        queue_card = build_section_card(
            title="Batch Phone Lookup Queue",
            subtitle="Fetch seller phone numbers gradually for Divar ads already in your database",
            header_right=self.queue_status_badge_slot,
            content=ft.Column(
                spacing=14,
                controls=[
                    ft.ResponsiveRow(
                        spacing=12,
                        run_spacing=10,
                        controls=[self.queue_mode_dd, self.queue_max_field, self.queue_delay_field],
                    ),
                    self.queue_skip_unavail_cb,
                    self.queue_filters_container,
                    ft.Row(
                        wrap=True,
                        spacing=8,
                        run_spacing=8,
                        controls=[
                            self.preview_queue_btn,
                            self.start_queue_btn,
                            self.pause_queue_btn,
                            self.resume_queue_btn,
                            self.stop_queue_btn,
                        ],
                    ),
                    self.queue_preview_summary,
                    self.preview_table_host,
                    ft.Divider(height=1, color=BORDER_SUBTLE),
                    self.queue_stats_text,
                    self.queue_progress_bar,
                    self.queue_reason_text,
                    ft.Container(
                        bgcolor=BG_INPUT,
                        border=ft.Border.all(1, BORDER_SUBTLE),
                        border_radius=ft.BorderRadius.all(RADIUS_MD),
                        padding=ft.Padding.all(10),
                        height=160,
                        content=ft.Column(
                            scroll=ft.ScrollMode.AUTO,
                            spacing=4,
                            controls=[self.events_list],
                        ),
                    ),
                ],
            ),
        )

        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=16,
            controls=[
                self.error_slot,
                compliance_banner,
                hero_card,
                ft.ResponsiveRow(spacing=16, run_spacing=16, controls=[otp_card, token_card]),
                queue_card,
            ],
        )

    def apply_session(self, data: dict[str, Any]) -> None:
        """Bind non-sensitive DivarSession status into hero UI and shared AppState."""
        auth = bool(data.get("authenticated", False))
        status_str = str(data.get("status") or "logged_out")
        used = int(data.get("daily_fetches_used", 0) or 0)
        limit = max(1, int(data.get("daily_quota_limit", 200) or 200))
        rem = int(data.get("daily_quota_remaining", max(0, limit - used)) or 0)

        self.state.divar_authenticated = auth
        self.state.divar_phone_masked = data.get("phone_masked")
        self.state.divar_quota_used = used
        self.state.divar_quota_limit = limit
        self.state.divar_quota_remaining = rem
        if self.state.on_status_change:
            self.state.on_status_change()

        self.status_badge_slot.content = build_status_badge("active" if auth else status_str)
        self.phone_display.value = str(data.get("phone_masked") or ("Connected" if auth else "Not Connected"))

        method = data.get("auth_method")
        if method:
            label = "OTP + Auto-Refresh" if data.get("has_refresh_token") else str(method).upper()
            self.method_chip_slot.content = build_tag_chip(label, COLOR_SUCCESS if auth else ACCENT_CYAN)
        else:
            self.method_chip_slot.content = None

        self.token_preview_text.value = f"Session: {data.get('token_preview') or '—'}"
        exp = data.get("token_expires_at")
        self.expiry_text.value = f"Expires: {format_timestamp(exp)}" if exp else "Expires: —"
        self.status_message_text.value = str(data.get("status_message") or "")
        self.quota_summary_text.value = f"{used} / {limit} daily lookups used ({rem} remaining · resets {data.get('quota_reset_date') or 'daily'})"
        self.quota_bar.value = min(1.0, used / limit)
        self.quota_bar.color = COLOR_ERROR if rem == 0 else (COLOR_WARNING if rem <= 5 else ACCENT_CYAN)
        self.total_fetches_text.value = f"Total lookups: {format_int(data.get('total_fetches', 0))}"
        self.quota_limit_field.value = str(limit)

        self.logout_btn.disabled = not auth and status_str == "logged_out"
        self.resend_otp_btn.disabled = not bool(data.get("has_pending_otp", False))

    def apply_queue_status(self, data: dict[str, Any]) -> None:
        running = bool(data.get("is_running", False))
        self._queue_running = running
        st = str(data.get("status") or "idle")
        self.queue_status_badge_slot.content = build_status_badge(st)

        queued = int(data.get("queued_total", 0) or 0)
        processed = int(data.get("processed", 0) or 0)
        fetched = int(data.get("fetched", 0) or 0)
        unavail = int(data.get("unavailable", 0) or 0)
        errors = int(data.get("errors", 0) or 0)
        pct = float(data.get("progress_percent", 0.0) or 0.0)
        curr_ext = data.get("current_external_id")

        curr_str = f"  ·  Checking: {curr_ext}" if curr_ext else ""
        self.queue_stats_text.value = (
            f"Checked: {processed}/{queued} ({pct:.1f}%)  ·  Phones Found: {fetched}  ·  "
            f"Unavailable: {unavail}  ·  Errors: {errors}{curr_str}"
        )
        self.queue_progress_bar.value = min(1.0, pct / 100.0)
        self.queue_reason_text.value = str(data.get("stop_reason") or "")

        self.start_queue_btn.disabled = running
        self.pause_queue_btn.disabled = not (running and st == "running")
        self.resume_queue_btn.disabled = not (running and st == "paused")
        self.stop_queue_btn.disabled = not running

        events = data.get("recent_events") or []
        if not events:
            self.events_list.controls = [ft.Text("No lookup events yet.", size=11, color=TEXT_MUTED)]
        else:
            rows: list[ft.Control] = []
            for ev in events[:40]:
                lvl = str(ev.get("level", "INFO")).upper()
                color = COLOR_ERROR if lvl == "ERROR" else (COLOR_WARNING if lvl == "WARNING" else TEXT_SECONDARY)
                ts = format_timestamp(ev.get("timestamp"))
                rows.append(
                    ft.Text(
                        f"[{ts}] {ev.get('message', '')}",
                        size=11,
                        color=color,
                        selectable=True,
                    )
                )
            self.events_list.controls = rows

        if running:
            self.start_polling()
        elif self._poll_task is not asyncio.current_task():
            # Never cancel ourselves from inside the poll loop; it exits on its own.
            self.stop_polling()

    def apply_queue_preview(self, data: dict[str, Any]) -> None:
        matched = int(data.get("matched_total", 0) or 0)
        eff = int(data.get("effective_queue_size", 0) or 0)
        rem = int(data.get("daily_quota_remaining", 0) or 0)
        est = _format_duration(float(data.get("estimated_duration_sec", 0.0) or 0.0))
        self.queue_preview_summary.value = (
            f"{format_int(matched)} matching Divar ad(s) without phone  ·  "
            f"Will check {eff} ad(s) (daily quota remaining: {rem})  ·  Est. time: {est}"
        )
        samples = data.get("sample_listings") or []
        if not samples:
            self.preview_table.rows = []
            self.preview_table_host.visible = False
            return
        self.preview_table.rows = [
            ft.DataRow(
                cells=[
                    ft.DataCell(ft.Text(str(s.get("id", "")), size=11)),
                    ft.DataCell(mono_text(str(s.get("external_id", "")), size=11, color=ACCENT_CYAN)),
                    ft.DataCell(ft.Text(str(s.get("title") or "Untitled")[:36], size=11)),
                    ft.DataCell(ft.Text(str(s.get("category") or "—")[:20], size=11, color=TEXT_SECONDARY)),
                    ft.DataCell(ft.Text(", ".join(x for x in (s.get("city"), s.get("location")) if x) or "—", size=11, color=TEXT_SECONDARY)),
                    ft.DataCell(ft.Text(format_price(s.get("price_amount"), "IRT", None, None), size=11)),
                ]
            )
            for s in samples[:10]
        ]
        self.preview_table_host.content = wrap_responsive_table(self.preview_table, min_width=640)
        self.preview_table_host.visible = True

    def _on_queue_mode_change(self, _e: ft.ControlEvent | None = None) -> None:
        self.queue_filters_container.visible = (self.queue_mode_dd.value == "filtered")
        if self.page:
            self.page.update()

    def validate_quota_input(self) -> int | None:
        self.quota_limit_field.error = None
        raw = (self.quota_limit_field.value or "").strip()
        try:
            val = int(raw)
            if not (1 <= val <= 200):
                raise ValueError
            return val
        except ValueError:
            self.quota_limit_field.error = "Enter a number between 1 and 200."
            return None

    def build_queue_payload(self) -> dict[str, Any] | None:
        self.queue_max_field.error = None
        self.queue_delay_field.error = None
        self.q_min_price_field.error = None
        self.q_max_price_field.error = None
        ok = True

        try:
            max_items = int((self.queue_max_field.value or "10").strip())
            if not (1 <= max_items <= 200):
                raise ValueError
        except ValueError:
            self.queue_max_field.error = "1–200"
            max_items = 10
            ok = False

        try:
            delay_sec = float((self.queue_delay_field.value or "15.0").strip())
            if not (4.0 <= delay_sec <= 120.0):
                raise ValueError
        except ValueError:
            self.queue_delay_field.error = "4.0–120.0s"
            delay_sec = 15.0
            ok = False

        min_p = None
        max_p = None
        if (self.q_min_price_field.value or "").strip():
            if not self.q_min_price_field.value.strip().isdigit():
                self.q_min_price_field.error = "Integer"
                ok = False
            else:
                min_p = int(self.q_min_price_field.value.strip())
        if (self.q_max_price_field.value or "").strip():
            if not self.q_max_price_field.value.strip().isdigit():
                self.q_max_price_field.error = "Integer"
                ok = False
            else:
                max_p = int(self.q_max_price_field.value.strip())
        if min_p is not None and max_p is not None and min_p > max_p:
            self.q_max_price_field.error = ">= Min"
            ok = False

        if not ok:
            return None

        mode = self.queue_mode_dd.value or "all_unfetched"
        payload: dict[str, Any] = {
            "mode": mode,
            "max_items": max_items,
            "delay_sec": delay_sec,
            "skip_unavailable": bool(self.queue_skip_unavail_cb.value),
        }
        if mode == "filtered":
            is_valid_raw = self.q_valid_dd.value or ""
            payload.update(
                {
                    "keyword_id": int(self.q_keyword_dd.value) if (self.q_keyword_dd.value or "").isdigit() else None,
                    "category": (self.q_category_field.value or "").strip() or None,
                    "city": (self.q_city_field.value or "").strip() or None,
                    "location": (self.q_location_field.value or "").strip() or None,
                    "search": (self.q_search_field.value or "").strip() or None,
                    "min_price": min_p,
                    "max_price": max_p,
                    "is_valid": True if is_valid_raw == "true" else (False if is_valid_raw == "false" else None),
                }
            )
        return payload

    def _show_otp_feedback(self, message: str, *, variant: str = "info") -> None:
        self.otp_feedback_slot.visible = True
        self.otp_feedback_slot.content = build_callout_banner(message=message, variant=variant)

    async def _on_request_otp(self, _e: ft.ControlEvent) -> None:
        phone = (self.otp_phone_field.value or "").strip()
        if not phone:
            self.otp_phone_field.error = "Enter mobile number (e.g. 09123456789)"
            if self.page:
                self.page.update()
            return
        self.otp_phone_field.error = None
        set_button_loading(self.send_otp_btn, True, "Send Code", "Sending...")
        if self.page:
            self.page.update()
        try:
            res = await self.api.request_divar_otp(phone, method=self.otp_method_dd.value or "SMS")
            if res.get("session"):
                self.apply_session(res["session"])
            self._show_otp_feedback(res.get("message", ""), variant="success" if res.get("ok") else "warning")
            show_toast(self.page, res.get("message", "Verification code sent"), is_error=not res.get("ok"))
        except ApiClientError as exc:
            self._show_otp_feedback(str(exc), variant="error")
            show_toast(self.page, str(exc), is_error=True)
        finally:
            set_button_loading(self.send_otp_btn, False, "Send Code")
            if self.page:
                self.page.update()

    async def _on_resend_otp(self, _e: ft.ControlEvent) -> None:
        set_button_loading(self.resend_otp_btn, True, "Resend", "Resending...")
        if self.page:
            self.page.update()
        try:
            res = await self.api.resend_divar_otp(method=self.otp_method_dd.value or "SMS")
            if res.get("session"):
                self.apply_session(res["session"])
            self._show_otp_feedback(res.get("message", ""), variant="success" if res.get("ok") else "warning")
            show_toast(self.page, res.get("message", ""), is_error=not res.get("ok"))
        except ApiClientError as exc:
            self._show_otp_feedback(str(exc), variant="error")
            show_toast(self.page, str(exc), is_error=True)
        finally:
            set_button_loading(self.resend_otp_btn, False, "Resend")
            if self.page:
                self.page.update()

    async def _on_confirm_otp(self, _e: ft.ControlEvent) -> None:
        phone = (self.otp_phone_field.value or "").strip()
        code = (self.otp_code_field.value or "").strip()
        if not phone:
            self.otp_phone_field.error = "Required"
        if not code:
            self.otp_code_field.error = "Enter 6-digit verification code"
        if not phone or not code:
            if self.page:
                self.page.update()
            return
        self.otp_phone_field.error = None
        self.otp_code_field.error = None
        set_button_loading(self.confirm_otp_btn, True, "Verify & Connect", "Verifying...")
        if self.page:
            self.page.update()
        try:
            res = await self.api.confirm_divar_otp(phone, code, method=self.otp_method_dd.value or "SMS")
            if res.get("session"):
                self.apply_session(res["session"])
            if res.get("ok"):
                self.otp_code_field.value = ""
            self._show_otp_feedback(res.get("message", ""), variant="success" if res.get("ok") else "error")
            show_toast(self.page, res.get("message", ""), is_error=not res.get("ok"))
        except ApiClientError as exc:
            self._show_otp_feedback(str(exc), variant="error")
            show_toast(self.page, str(exc), is_error=True)
        finally:
            set_button_loading(self.confirm_otp_btn, False, "Verify & Connect")
            if self.page:
                self.page.update()

    async def _on_import_token(self, _e: ft.ControlEvent) -> None:
        raw = (self.token_input_field.value or "").strip()
        if not raw:
            self.token_input_field.error = "Paste your Divar token, Cookie header, or cURL snippet."
            if self.page:
                self.page.update()
            return
        self.token_input_field.error = None
        set_button_loading(self.import_token_btn, True, "Connect Token", "Connecting...")
        if self.page:
            self.page.update()
        try:
            hint = (self.token_phone_hint_field.value or "").strip() or None
            res = await self.api.import_divar_token(raw, phone_hint=hint)
            if res.get("session"):
                self.apply_session(res["session"])
            self.token_input_field.value = ""
            show_toast(self.page, res.get("message", "Divar account connected."))
        except ApiClientError as exc:
            show_toast(self.page, str(exc), is_error=True)
        finally:
            set_button_loading(self.import_token_btn, False, "Connect Token")
            if self.page:
                self.page.update()

    async def _on_save_quota(self, _e: ft.ControlEvent) -> None:
        val = self.validate_quota_input()
        if val is None:
            if self.page:
                self.page.update()
            return
        try:
            res = await self.api.update_divar_auth_settings(daily_quota_limit=val)
            if res.get("session"):
                self.apply_session(res["session"])
            show_toast(self.page, res.get("message", "Daily cap updated."))
        except ApiClientError as exc:
            show_toast(self.page, str(exc), is_error=True)
        if self.page:
            self.page.update()

    def _confirm_logout(self, _e: ft.ControlEvent) -> None:
        open_confirm_dialog(
            self.page,
            title="Disconnect Divar Account?",
            message="This removes your saved Divar session from the local database. You can sign in again anytime.",
            confirm_label="Sign Out",
            is_destructive=True,
            on_confirm=self._do_logout,
        )

    async def _do_logout(self) -> None:
        try:
            res = await self.api.logout_divar()
            if res.get("session"):
                self.apply_session(res["session"])
            show_toast(self.page, res.get("message", "Signed out."))
        except ApiClientError as exc:
            show_toast(self.page, str(exc), is_error=True)
        if self.page:
            self.page.update()

    async def _on_preview_queue(self, _e: ft.ControlEvent) -> None:
        payload = self.build_queue_payload()
        if payload is None:
            if self.page:
                self.page.update()
            return
        try:
            res = await self.api.preview_contact_queue(payload)
            self.apply_queue_preview(res)
            show_toast(self.page, f"Preview ready: {res.get('effective_queue_size', 0)} ad(s) ready.")
        except ApiClientError as exc:
            show_toast(self.page, str(exc), is_error=True)
        if self.page:
            self.page.update()

    async def _on_start_queue(self, _e: ft.ControlEvent) -> None:
        payload = self.build_queue_payload()
        if payload is None:
            if self.page:
                self.page.update()
            return
        try:
            res = await self.api.start_contact_queue(payload)
            self.apply_queue_status(res)
            show_toast(self.page, "Started phone lookup queue.")
        except ApiClientError as exc:
            show_toast(self.page, str(exc), is_error=True)
        if self.page:
            self.page.update()

    async def _on_pause_queue(self, _e: ft.ControlEvent) -> None:
        try:
            await self.api.pause_contact_queue()
            await self.refresh_queue_only()
            show_toast(self.page, "Queue paused.")
        except ApiClientError as exc:
            show_toast(self.page, str(exc), is_error=True)

    async def _on_resume_queue(self, _e: ft.ControlEvent) -> None:
        try:
            await self.api.resume_contact_queue()
            await self.refresh_queue_only()
            show_toast(self.page, "Queue resumed.")
        except ApiClientError as exc:
            show_toast(self.page, str(exc), is_error=True)

    def _confirm_stop_queue(self, _e: ft.ControlEvent) -> None:
        open_confirm_dialog(
            self.page,
            title="Stop Phone Lookup Queue?",
            message="Stop cleanly after finishing the current phone lookup?",
            confirm_label="Stop Queue",
            is_destructive=True,
            on_confirm=self._do_stop_queue,
        )

    async def _do_stop_queue(self) -> None:
        try:
            await self.api.stop_contact_queue()
            await self.refresh_queue_only()
            show_toast(self.page, "Stop requested for phone lookup queue.")
        except ApiClientError as exc:
            show_toast(self.page, str(exc), is_error=True)

    def start_polling(self) -> None:
        if self.page is None or not hasattr(self.page, "run_task"):
            return
        if self._poll_task is not None and not self._poll_task.done():
            return
        self._poll_task = self.page.run_task(self._poll_loop)

    def stop_polling(self) -> None:
        if self._poll_task is not None and not self._poll_task.done():
            self._poll_task.cancel()
        self._poll_task = None

    async def _poll_loop(self) -> None:
        try:
            while self._queue_running:
                await asyncio.sleep(2.0)
                await self.refresh_queue_only()
        except asyncio.CancelledError:
            pass
        finally:
            self._poll_task = None
            # Final sync so Start is re-enabled once the queue has finished/stopped.
            if not self._queue_running and self.page:
                self.start_queue_btn.disabled = False
                self.page.update()

    async def refresh_queue_only(self) -> None:
        try:
            q = await self.api.get_contact_queue_status()
            self.apply_queue_status(q)
            sess = await self.api.get_divar_auth_status()
            self.apply_session(sess)
            if self.page:
                self.page.update()
        except (ApiClientError, Exception):
            pass

    async def refresh(self) -> None:
        self.loading_indicator.visible = True
        if self.page:
            self.page.update()
        try:
            sess = await self.api.get_divar_auth_status()
            self.apply_session(sess)
            q = await self.api.get_contact_queue_status()
            self.apply_queue_status(q)
            try:
                kws = await self.api.list_keywords()
                self.q_keyword_dd.options = [ft.dropdown.Option("", "Any Keyword")] + [
                    ft.dropdown.Option(str(k["id"]), str(k["original_keyword"])) for k in kws
                ]
            except ApiClientError:
                pass
            self.error_slot.visible = False
        except ApiClientError as exc:
            self.error_slot.visible = True
            self.error_slot.content = build_error_state(
                "Could not load Divar account status", str(exc), on_retry=self._on_refresh
            )
        finally:
            self.loading_indicator.visible = False
            if self.page:
                self.page.update()

    async def _on_refresh(self, _e: ft.ControlEvent) -> None:
        await self.refresh()
