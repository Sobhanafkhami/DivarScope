"""Screen 3: Create Collection Job — Multi-keyword & multi-source job launcher (category-agnostic)."""

from __future__ import annotations

from typing import Any

import flet as ft

from frontend.components.ui_kit import (
    build_callout_banner,
    build_error_state,
    build_loading_indicator,
    build_page_header,
    build_section_card,
    primary_button,
    secondary_button,
    styled_checkbox,
    styled_dropdown,
    styled_text_field,
)
from frontend.services.api_client import ApiClient, ApiClientError
from frontend.state.app_state import AppState
from frontend.theme.tokens import COLOR_WARNING, TEXT_MUTED, show_toast


class CreateJobPage:
    """Launch universal multi-keyword, multi-source collection jobs without mandatory category selection."""

    def __init__(self, api: ApiClient, state: AppState) -> None:
        self.api = api
        self.state = state
        self.page: ft.Page | None = None

        self.job_name_field = styled_text_field(
            "Job Name (Optional)",
            hint_text="e.g. Electronics & Vehicles Daily Sweep",
            col={"xs": 12, "md": 6},
        )
        self.keywords_field = styled_text_field(
            "Keywords (one per line or comma-separated)",
            hint_text="iPhone 15 Pro Max\nپراید ۱۳۱\nاستخدام برنامه نویس پایتون\nدستگاه CNC",
            multiline=True,
            min_lines=3,
            max_lines=6,
        )
        self.saved_kw_checks: dict[int, ft.Checkbox] = {}
        self.saved_kw_wrap = ft.Row(wrap=True, spacing=10, run_spacing=6)

        self.all_sources_cb = styled_checkbox(
            "All Enabled Sources (Recommended)",
            value=True,
            on_change=self._on_all_sources_toggle,
        )
        self.source_checks: dict[str, ft.Checkbox] = {}
        self.sources_wrap = ft.Row(wrap=True, spacing=12, run_spacing=8)

        self.cities_field = styled_text_field(
            "Cities (Optional)",
            value="tehran",
            hint_text="tehran, mashhad, isfahan or all",
            col={"xs": 12, "sm": 6, "md": 3},
        )
        self.match_mode_dd = styled_dropdown(
            "Keyword Matching Mode",
            value="partial",
            options=[
                ft.dropdown.Option("partial", "Partial Match"),
                ft.dropdown.Option("exact", "Exact Phrase"),
                ft.dropdown.Option("multi_token", "Multi-Token"),
            ],
            col={"xs": 12, "sm": 6, "md": 3},
        )
        self.max_pages_field = styled_text_field(
            "Max Pages / Keyword",
            value="3",
            col={"xs": 6, "md": 2},
        )
        self.limit_field = styled_text_field(
            "Limit / Keyword",
            value="30",
            col={"xs": 6, "md": 2},
        )
        self.delay_field = styled_text_field(
            "Request Delay (sec)",
            value="3.5",
            helper="Min 2.5s polite floor",
            col={"xs": 6, "md": 2},
        )

        # Optional Opt-In Divar Seller Phone Collection Controls
        self.collect_phones_cb = styled_checkbox(
            "Collect Seller Phone Numbers during crawl (Divar Only · Opt-In)",
            value=False,
            on_change=self._on_collect_phones_toggle,
        )
        self.max_contacts_field = styled_text_field(
            "Max Phone Lookups / Job (1–200)",
            value="10",
            helper="Hard cap: 200 per job",
            col={"xs": 6, "md": 4},
            on_change=self._update_contact_warning,
        )
        self.contact_delay_field = styled_text_field(
            "Contact Lookup Delay (sec)",
            value="5.0",
            helper="Min 4.0s polite floor",
            col={"xs": 6, "md": 4},
            on_change=self._update_contact_warning,
        )
        self.contact_warning = ft.Text(
            "",
            size=12,
            color=COLOR_WARNING,
            weight=ft.FontWeight.W_600,
            visible=False,
        )
        self.max_contacts_field.disabled = True
        self.contact_delay_field.disabled = True
        self.divar_auth_hint = ft.Text(
            "Requires a connected Divar account (Divar Account tab).",
            size=12,
            color=TEXT_MUTED,
        )

        self.launch_btn = primary_button(
            "Start Collection Job",
            icon=ft.Icons.ROCKET_LAUNCH_ROUNDED,
            on_click=self._on_launch,
        )
        self.loading_indicator = build_loading_indicator("Loading sources & keywords...", visible=False)
        self.error_slot = ft.Container(visible=False)
        self.root = self._build()

    def _build(self) -> ft.Control:
        header = build_page_header(
            title="Create Collection Job",
            subtitle="Search ANY category using arbitrary keywords across one or multiple enabled sources",
            actions=[
                self.loading_indicator,
                secondary_button("Reload Options", icon=ft.Icons.REFRESH_ROUNDED, on_click=self._on_refresh),
                self.launch_btn,
            ],
        )

        info_banner = build_callout_banner(
            title="Keyword-First & Category-Agnostic",
            message=(
                "Manual category selection is never required. Enter any keywords — electronics, cars, "
                "real estate, jobs, furniture, services, or industrial equipment — and dynamic attributes "
                "will be extracted automatically."
            ),
            variant="info",
        )

        kw_card = build_section_card(
            title="1. Target Keywords",
            subtitle="Type new keywords below and/or pick from your saved keywords",
            content=ft.Column(
                spacing=12,
                controls=[
                    ft.ResponsiveRow(spacing=12, controls=[self.job_name_field]),
                    self.keywords_field,
                    ft.Text("Saved Active Keywords:", size=12, color=TEXT_MUTED),
                    self.saved_kw_wrap,
                ],
            ),
        )

        src_card = build_section_card(
            title="2. Target Sources (Multi-Source Isolation)",
            subtitle="Each selected source runs independently inside the parent job; failure in one source will not stop others",
            content=ft.Column(
                spacing=10,
                controls=[self.all_sources_cb, self.sources_wrap],
            ),
        )

        opts_card = build_section_card(
            title="3. Execution & Rate-Limit Guardrails",
            content=ft.ResponsiveRow(
                spacing=12,
                run_spacing=12,
                controls=[
                    self.cities_field,
                    self.match_mode_dd,
                    self.max_pages_field,
                    self.limit_field,
                    self.delay_field,
                ],
            ),
        )

        contacts_card = build_section_card(
            title="4. Optional: Divar Seller Phone Collection",
            subtitle="Strictly opt-in, rate-limited (>=4s), count-capped (<=200/job), and halts immediately on 401/403/429 or CAPTCHA",
            header_right=secondary_button(
                "Divar Account",
                icon=ft.Icons.ACCOUNT_CIRCLE_OUTLINED,
                on_click=lambda _e: self.state.on_navigate(11) if self.state.on_navigate else None,
            ),
            content=ft.Column(
                spacing=10,
                controls=[
                    self.collect_phones_cb,
                    self.divar_auth_hint,
                    self.contact_warning,
                    ft.ResponsiveRow(
                        spacing=12,
                        run_spacing=10,
                        controls=[self.max_contacts_field, self.contact_delay_field],
                    ),
                ],
            ),
        )

        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=18,
            controls=[header, self.error_slot, info_banner, kw_card, src_card, opts_card, contacts_card],
        )

    HIGH_VOLUME_CONTACTS = 50
    SAFE_CONTACT_DELAY_SEC = 20.0

    def _contact_warning_text(self) -> str | None:
        """Return a warning when many lookups are paired with a short delay."""
        if not self.collect_phones_cb.value:
            return None
        try:
            mc = int((self.max_contacts_field.value or "").strip())
            cd = float((self.contact_delay_field.value or "").strip())
        except ValueError:
            return None
        if mc > self.HIGH_VOLUME_CONTACTS and cd < self.SAFE_CONTACT_DELAY_SEC:
            return (
                f"⚠ Warning: {mc} lookups is a high volume (over {self.HIGH_VOLUME_CONTACTS}). "
                f"Increase the Contact Lookup Delay to {int(self.SAFE_CONTACT_DELAY_SEC)} seconds or more "
                "to reduce the risk of Divar rate-limiting or blocking your account."
            )
        return None

    def _update_contact_warning(self, _e: ft.ControlEvent | None = None) -> None:
        msg = self._contact_warning_text()
        self.contact_warning.value = msg or ""
        self.contact_warning.visible = bool(msg)
        if self.page:
            self.page.update()

    def _on_collect_phones_toggle(self, _e: ft.ControlEvent | None = None) -> None:
        enabled = bool(self.collect_phones_cb.value)
        self.max_contacts_field.disabled = not enabled
        self.contact_delay_field.disabled = not enabled
        self._update_contact_warning()
        if self.page:
            self.page.update()

    def _on_all_sources_toggle(self, _e: ft.ControlEvent | None = None) -> None:
        disabled = bool(self.all_sources_cb.value)
        for cb in self.source_checks.values():
            cb.disabled = disabled
        if self.page:
            self.page.update()

    def apply_options(self, sources: list[dict[str, Any]], keywords: list[dict[str, Any]]) -> None:
        self.source_checks.clear()
        src_controls: list[ft.Control] = []
        for s in sources:
            code = str(s["code"])
            enabled = bool(s.get("is_enabled", True))
            cb = styled_checkbox(
                f"{s.get('display_name', code)} ({code})" + ("" if enabled else " [Disabled]"),
                value=enabled,
                disabled=bool(self.all_sources_cb.value) or not enabled,
            )
            self.source_checks[code] = cb
            src_controls.append(cb)
        self.sources_wrap.controls = src_controls or [ft.Text("No sources registered.", size=12, color=TEXT_MUTED)]

        self.saved_kw_checks.clear()
        kw_controls: list[ft.Control] = []
        for kw in keywords:
            if not kw.get("is_enabled", True):
                continue
            kid = int(kw["id"])
            cb = styled_checkbox(str(kw.get("original_keyword", "")), value=False)
            self.saved_kw_checks[kid] = cb
            kw_controls.append(cb)
        self.saved_kw_wrap.controls = kw_controls or [
            ft.Text("No saved keywords yet — type any keywords above.", size=12, color=TEXT_MUTED)
        ]

    def _parse_inline_keywords(self) -> list[str]:
        raw = self.keywords_field.value or ""
        parts: list[str] = []
        for line in raw.splitlines():
            for piece in line.split(","):
                cleaned = piece.strip()
                if cleaned and cleaned not in parts:
                    parts.append(cleaned)
        return parts

    def validate_form(self) -> bool:
        self.keywords_field.error = None
        self.max_pages_field.error = None
        self.limit_field.error = None
        self.delay_field.error = None
        ok = True

        inline_kws = self._parse_inline_keywords()
        selected_ids = [kid for kid, cb in self.saved_kw_checks.items() if cb.value]
        if not inline_kws and not selected_ids:
            self.keywords_field.error = "Enter at least one keyword or select a saved keyword."
            ok = False

        try:
            mp = int((self.max_pages_field.value or "").strip())
            if not (1 <= mp <= 25):
                raise ValueError
        except ValueError:
            self.max_pages_field.error = "1–25"
            ok = False

        try:
            lim = int((self.limit_field.value or "").strip())
            if not (1 <= lim <= 500):
                raise ValueError
        except ValueError:
            self.limit_field.error = "1–500"
            ok = False

        try:
            delay = float((self.delay_field.value or "").strip())
            if delay < 2.5:
                raise ValueError
        except ValueError:
            self.delay_field.error = "Min 2.5s"
            ok = False

        self.max_contacts_field.error = None
        self.contact_delay_field.error = None
        if self.collect_phones_cb.value:
            try:
                mc = int((self.max_contacts_field.value or "").strip())
                if not (1 <= mc <= 200):
                    raise ValueError
            except ValueError:
                self.max_contacts_field.error = "1–200"
                ok = False
            try:
                cd = float((self.contact_delay_field.value or "").strip())
                if not (4.0 <= cd <= 120.0):
                    raise ValueError
            except ValueError:
                self.contact_delay_field.error = "4.0–120.0s"
                ok = False

        return ok

    def build_start_payload(self) -> dict[str, Any]:
        all_enabled = bool(self.all_sources_cb.value)
        selected_sources = (
            [] if all_enabled else [code for code, cb in self.source_checks.items() if cb.value]
        )
        cities = [c.strip() for c in (self.cities_field.value or "").split(",") if c.strip()]
        collect_phones = bool(self.collect_phones_cb.value)
        return {
            "name": (self.job_name_field.value or "").strip() or None,
            "keywords": self._parse_inline_keywords(),
            "keyword_ids": [kid for kid, cb in self.saved_kw_checks.items() if cb.value],
            "source_ids": selected_sources,
            "all_enabled_sources": all_enabled,
            "cities": cities,
            "match_mode": self.match_mode_dd.value or "partial",
            "max_pages": int((self.max_pages_field.value or "3").strip()),
            "limit_per_keyword": int((self.limit_field.value or "30").strip()),
            "request_delay_sec": float((self.delay_field.value or "3.5").strip()),
            "concurrency": 1,
            "collect_phone_numbers": collect_phones,
            "max_contact_fetches": int((self.max_contacts_field.value or "10").strip()) if collect_phones else 10,
            "contact_delay_sec": float((self.contact_delay_field.value or "5.0").strip()) if collect_phones else 5.0,
        }

    async def _on_launch(self, _e: ft.ControlEvent) -> None:
        if not self.validate_form():
            if self.page:
                self.page.update()
            return
        warn = self._contact_warning_text()
        if warn:
            show_toast(self.page, warn, is_error=True)
        try:
            res = await self.api.start_crawler(self.build_start_payload())
            self.state.selected_job_id = res.get("job_id")
            show_toast(self.page, f"Launched job {res.get('job_id')}")
            if self.state.on_navigate:
                self.state.on_navigate(4)  # Jump to Crawler Monitor
        except ApiClientError as exc:
            show_toast(self.page, str(exc), is_error=True)

    async def refresh(self) -> None:
        self.loading_indicator.visible = True
        if self.page:
            self.page.update()
        try:
            sources = await self.api.list_sources()
            keywords = await self.api.list_keywords(enabled_only=True)
            try:
                auth = await self.api.get_divar_auth_status()
                if auth.get("authenticated"):
                    self.divar_auth_hint.value = (
                        f"Divar connected ({auth.get('phone_masked') or 'session'}) · "
                        f"{auth.get('daily_quota_remaining', 0)}/{auth.get('daily_quota_limit', 25)} daily phone lookups remaining."
                    )
                else:
                    self.divar_auth_hint.value = (
                        "Divar account not connected — sign in via the Divar Account tab before enabling phone collection."
                    )
            except ApiClientError:
                pass
            self.error_slot.visible = False
            self.apply_options(sources, keywords)
        except ApiClientError as exc:
            self.error_slot.visible = True
            self.error_slot.content = build_error_state("Failed to load options", str(exc), on_retry=self._on_refresh)
        finally:
            self.loading_indicator.visible = False
            if self.page:
                self.page.update()

    async def _on_refresh(self, _e: ft.ControlEvent) -> None:
        await self.refresh()
