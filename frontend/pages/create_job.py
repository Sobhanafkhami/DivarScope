"""Collect -> New Search: Simple-by-default job launcher with progressive disclosure."""

from __future__ import annotations

from typing import Any, Callable

import flet as ft

from frontend.components.ui_kit import (
    CollapsibleSection,
    build_callout_banner,
    build_error_state,
    build_loading_indicator,
    build_section_card,
    build_selectable_chip,
    primary_button,
    secondary_button,
    styled_checkbox,
    styled_dropdown,
    styled_text_field,
)
from frontend.services.api_client import ApiClient, ApiClientError
from frontend.state.app_state import COLLECT_LIVE, SETTINGS_DIVAR, TAB_COLLECT, TAB_SETTINGS, AppState
from frontend.theme.tokens import (
    ACCENT_CYAN,
    ACCENT_PRIMARY,
    COLOR_SUCCESS,
    COLOR_WARNING,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    show_toast,
)

SPEED_PRESETS: dict[str, dict[str, Any]] = {
    "fast": {
        "label": "Fast",
        "subtitle": "5 pages · 2.5s delay",
        "max_pages": "5",
        "limit": "50",
        "delay": "2.5",
    },
    "balanced": {
        "label": "Balanced (Recommended)",
        "subtitle": "3 pages · 3.5s delay",
        "max_pages": "3",
        "limit": "30",
        "delay": "3.5",
    },
    "safe": {
        "label": "Safe / Account-Friendly",
        "subtitle": "2 pages · 6.0s delay",
        "max_pages": "2",
        "limit": "20",
        "delay": "6.0",
    },
}

CITY_PRESETS: tuple[tuple[str, str], ...] = (
    ("Tehran", "tehran"),
    ("Mashhad", "mashhad"),
    ("Isfahan", "isfahan"),
    ("Shiraz", "shiraz"),
    ("Tabriz", "tabriz"),
    ("All Cities", "all"),
)

# (province_key, display_label, tuple_of_(city_label, city_slug))
IRAN_PROVINCES: tuple[tuple[str, str, tuple[tuple[str, str], ...]], ...] = (
    ("all", "All Provinces — همه استان‌ها", ()),
    ("tehran", "Tehran — تهران", (("Tehran — تهران", "tehran"),)),
    ("alborz", "Alborz — البرز", (("Karaj — کرج", "karaj"),)),
    ("khorasan-razavi", "Khorasan Razavi — خراسان رضوی", (("Mashhad — مشهد", "mashhad"),)),
    ("isfahan", "Isfahan — اصفهان", (("Isfahan — اصفهان", "isfahan"),)),
    ("east-azerbaijan", "East Azerbaijan — آذربایجان شرقی", (("Tabriz — تبریز", "tabriz"),)),
    ("fars", "Fars — فارس", (("Shiraz — شیراز", "shiraz"),)),
    ("khuzestan", "Khuzestan — خوزستان", (("Ahvaz — اهواز", "ahvaz"),)),
    ("qom", "Qom — قم", (("Qom — قم", "qom"),)),
    ("kermanshah", "Kermanshah — کرمانشاه", (("Kermanshah — کرمانشاه", "kermanshah"),)),
    ("west-azerbaijan", "West Azerbaijan — آذربایجان غربی", (("Urmia — ارومیه", "urmia"),)),
    ("gilan", "Gilan — گیلان", (("Rasht — رشت", "rasht"),)),
    ("sistan-baluchestan", "Sistan & Baluchestan — سیستان و بلوچستان", (("Zahedan — زاهدان", "zahedan"),)),
    ("hamadan", "Hamadan — همدان", (("Hamadan — همدان", "hamadan"),)),
    ("kerman", "Kerman — کرمان", (("Kerman — کرمان", "kerman"),)),
    ("yazd", "Yazd — یزد", (("Yazd — یزد", "yazd"),)),
    ("ardabil", "Ardabil — اردبیل", (("Ardabil — اردبیل", "ardabil"),)),
    ("hormozgan", "Hormozgan — هرمزگان", (("Bandar Abbas — بندرعباس", "bandar-abbas"),)),
    ("markazi", "Markazi — مرکزی", (("Arak — اراک", "arak"),)),
    ("zanjan", "Zanjan — زنجان", (("Zanjan — زنجان", "zanjan"),)),
    ("mazandaran", "Mazandaran — مازندران", (("Sari — ساری", "sari"),)),
    ("qazvin", "Qazvin — قزوین", (("Qazvin — قزوین", "qazvin"),)),
)

PROVINCE_CITIES_MAP: dict[str, tuple[tuple[str, str], ...]] = {
    prov_key: cities for prov_key, _label, cities in IRAN_PROVINCES if prov_key != "all"
}

ALL_IRAN_CITIES: tuple[tuple[str, str], ...] = tuple(
    city for _prov_key, _label, cities in IRAN_PROVINCES for city in cities
)

CITY_TO_PROVINCE: dict[str, str] = {
    slug: prov_key for prov_key, cities in PROVINCE_CITIES_MAP.items() for _label, slug in cities
}


class CreateJobPage:
    """Simple-by-default collection launcher with presets, chips, and collapsible Advanced Options."""

    HIGH_VOLUME_CONTACTS = 50
    SAFE_CONTACT_DELAY_SEC = 20.0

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

        # Simple primary controls
        self.keywords_field = styled_text_field(
            "Keywords",
            hint_text="e.g. iPhone 15 Pro, پراید ۱۳۱, استخدام برنامه نویس",
            helper="Type one or more keywords (comma or new line separated)",
            multiline=True,
            min_lines=2,
            max_lines=5,
        )
        self.selected_keyword_ids: set[int] = set()
        self._saved_keywords: list[dict[str, Any]] = []
        self.saved_kw_chips_wrap = ft.Row(wrap=True, spacing=8, run_spacing=8)

        self.province_dd = styled_dropdown(
            "Province — استان",
            value="tehran",
            options=[ft.dropdown.Option(key, label) for key, label, _cities in IRAN_PROVINCES],
            col={"xs": 12, "sm": 6},
            on_select=self._on_province_change,
            menu_height=340,
            helper_text="Filter cities by province or choose All Provinces",
        )
        self.city_dd = styled_dropdown(
            "City — شهر",
            value="tehran",
            options=[
                ft.dropdown.Option("tehran", "Tehran — تهران"),
                ft.dropdown.Option("custom", "Custom / Multiple Cities..."),
            ],
            col={"xs": 12, "sm": 6},
            on_select=self._on_city_change,
            menu_height=340,
            helper_text="Ready Divar cities, or Custom for slugs / IDs",
        )
        self.cities_field = styled_text_field(
            "Custom City Slugs / IDs",
            value="tehran",
            hint_text="tehran, mashhad or all",
            helper="Comma-separated city slugs or numeric Divar city IDs",
        )
        self.custom_city_host = ft.Container(
            visible=False,
            padding=ft.Padding.only(top=10),
            content=self.cities_field,
        )
        self.city_chips_wrap = ft.Row(wrap=True, spacing=8, run_spacing=8)

        self.speed_preset: str = "balanced"
        self.speed_chips_wrap = ft.Row(wrap=True, spacing=8, run_spacing=8)

        # Opt-in Phone Collection
        self.collect_phones_cb = styled_checkbox(
            "Collect Seller Phone Numbers (Divar only · Opt-in)",
            value=False,
            on_change=self._on_collect_phones_toggle,
        )
        self.divar_connect_banner = build_callout_banner(
            title="Divar account required for seller phone numbers",
            message="Connect your Divar account before running phone lookups, or turn this off to collect ads without phones.",
            variant="warning",
            action=primary_button(
                "Connect Divar Account",
                icon=ft.Icons.ACCOUNT_CIRCLE_OUTLINED,
                on_click=self._on_connect_divar_click,
            ),
        )
        self.divar_connect_banner.visible = False
        self.divar_status_text = ft.Text(
            "Optional: uses your connected Divar session with safe delays.",
            size=12,
            color=TEXT_MUTED,
        )

        # Advanced options (collapsed by default)
        self.job_name_field = styled_text_field(
            "Search Run Label (Optional)",
            hint_text="e.g. Tehran Phones Morning Check",
            col={"xs": 12, "md": 6},
        )
        self.match_mode_dd = styled_dropdown(
            "Keyword Matching Mode",
            value="partial",
            options=[
                ft.dropdown.Option("partial", "Partial Match (Recommended)"),
                ft.dropdown.Option("exact", "Exact Phrase"),
                ft.dropdown.Option("multi_token", "All Words (Any Order)"),
            ],
            col={"xs": 12, "md": 6},
        )
        self.max_pages_field = styled_text_field("Max Pages / Keyword", value="3", col={"xs": 12, "sm": 4})
        self.limit_field = styled_text_field("Max Ads / Keyword", value="30", col={"xs": 12, "sm": 4})
        self.delay_field = styled_text_field(
            "Request Delay (sec)",
            value="3.5",
            helper="Min 2.5s to respect source rate limits",
            col={"xs": 12, "sm": 4},
        )

        self.all_sources_cb = styled_checkbox(
            "All Enabled Sources (Recommended)",
            value=True,
            on_change=self._on_all_sources_toggle,
        )
        self.source_checks: dict[str, ft.Checkbox] = {}
        self.sources_wrap = ft.Row(wrap=True, spacing=12, run_spacing=8)

        self.max_contacts_field = styled_text_field(
            "Max Phone Lookups / Run (1–200)",
            value="10",
            helper="Hard limit: 200 lookups per run",
            col={"xs": 12, "sm": 6},
            on_change=self._update_contact_warning,
        )
        self.contact_delay_field = styled_text_field(
            "Delay Between Phone Lookups (sec)",
            value="5.0",
            helper="Min 4.0s safe floor",
            col={"xs": 12, "sm": 6},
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

        self.launch_btn = primary_button(
            "Start Collecting",
            icon=ft.Icons.ROCKET_LAUNCH_ROUNDED,
            on_click=self._on_launch,
        )
        self.loading_indicator = build_loading_indicator("Loading options...", visible=False)
        self.error_slot = ft.Container(visible=False)
        self.advanced_section = self._build_advanced_section()

        self._rebuild_city_chips()
        self._rebuild_speed_chips()
        self.root = self._build()

    def _build_advanced_section(self) -> CollapsibleSection:
        adv_content = ft.Column(
            spacing=14,
            controls=[
                ft.ResponsiveRow(spacing=12, run_spacing=12, controls=[self.job_name_field, self.match_mode_dd]),
                ft.Text(
                    "Partial matches words anywhere in the title or description; Exact requires the exact phrase.",
                    size=11.5,
                    color=TEXT_MUTED,
                ),
                ft.ResponsiveRow(
                    spacing=12,
                    run_spacing=12,
                    controls=[self.max_pages_field, self.limit_field, self.delay_field],
                ),
                ft.Divider(height=1),
                ft.Column(
                    spacing=6,
                    controls=[
                        ft.Text("Listing Sources & Source Isolation", size=13, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY),
                        ft.Text(
                            "Each enabled site runs independently — if one site has a temporary error, other sites still finish.",
                            size=11.5,
                            color=TEXT_MUTED,
                        ),
                        self.all_sources_cb,
                        self.sources_wrap,
                    ],
                ),
                ft.Divider(height=1),
                ft.Column(
                    spacing=8,
                    controls=[
                        ft.Text("Divar Phone Lookup Limits", size=13, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY),
                        self.contact_warning,
                        ft.ResponsiveRow(
                            spacing=12,
                            run_spacing=10,
                            controls=[self.max_contacts_field, self.contact_delay_field],
                        ),
                    ],
                ),
            ],
        )
        return CollapsibleSection(
            "Advanced Options",
            adv_content,
            subtitle="Match mode, page/result limits, request spacing, source selection, and phone lookup caps",
            initially_expanded=False,
        )

    def _build(self) -> ft.Control:
        main_card = build_section_card(
            title="Start a New Ad Collection",
            subtitle="Search any category using keywords — specs and prices are extracted automatically",
            header_right=ft.Row(
                spacing=8,
                controls=[
                    self.loading_indicator,
                    secondary_button("Reload", icon=ft.Icons.REFRESH_ROUNDED, on_click=self._on_refresh),
                ],
            ),
            content=ft.Column(
                spacing=20,
                controls=[
                    self.keywords_field,
                    ft.Column(
                        spacing=8,
                        controls=[
                            ft.Text("Saved Keywords (click to include):", size=12, color=TEXT_SECONDARY),
                            self.saved_kw_chips_wrap,
                        ],
                    ),
                    ft.Column(
                        spacing=10,
                        controls=[
                            ft.Text("Location (Quick Presets, Province & City):", size=12, color=TEXT_SECONDARY),
                            self.city_chips_wrap,
                            ft.Container(
                                padding=ft.Padding.only(top=14),
                                content=ft.Column(
                                    spacing=8,
                                    controls=[
                                        ft.ResponsiveRow(
                                            spacing=12,
                                            run_spacing=14,
                                            controls=[self.province_dd, self.city_dd],
                                        ),
                                        self.custom_city_host,
                                    ],
                                ),
                            ),
                        ],
                    ),
                    ft.Column(
                        spacing=10,
                        controls=[
                            ft.Text("Crawl Speed & Safety:", size=12, color=TEXT_SECONDARY),
                            self.speed_chips_wrap,
                        ],
                    ),
                    ft.Column(
                        spacing=8,
                        controls=[
                            self.collect_phones_cb,
                            self.divar_status_text,
                            self.divar_connect_banner,
                        ],
                    ),
                    ft.Row(
                        alignment=ft.MainAxisAlignment.END,
                        wrap=True,
                        controls=[self.launch_btn],
                    ),
                ],
            ),
        )

        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=16,
            controls=[self.error_slot, main_card, self.advanced_section.root],
        )

    def _rebuild_saved_kw_chips(self) -> None:
        if not self._saved_keywords:
            self.saved_kw_chips_wrap.controls = [
                ft.Text("No saved keywords yet — type any keywords above.", size=12, color=TEXT_MUTED)
            ]
            return
        chips: list[ft.Control] = []
        for kw in self._saved_keywords:
            kid = int(kw["id"])
            label = str(kw.get("original_keyword", ""))
            chips.append(
                build_selectable_chip(
                    label,
                    selected=(kid in self.selected_keyword_ids),
                    accent=ACCENT_PRIMARY,
                    on_click=lambda _e, target=kid: self.toggle_saved_keyword(target),
                )
            )
        self.saved_kw_chips_wrap.controls = chips

    def toggle_saved_keyword(self, keyword_id: int) -> None:
        if keyword_id in self.selected_keyword_ids:
            self.selected_keyword_ids.remove(keyword_id)
        else:
            self.selected_keyword_ids.add(keyword_id)
        self._rebuild_saved_kw_chips()
        if self.page:
            self.page.update()

    def _city_options_for_province(self, province_key: str) -> list[ft.dropdown.Option]:
        if province_key == "all":
            opts = [ft.dropdown.Option("all", "All Major Cities — همه شهرها")]
            opts.extend(ft.dropdown.Option(slug, label) for label, slug in ALL_IRAN_CITIES)
        else:
            prov_cities = PROVINCE_CITIES_MAP.get(province_key, ())
            opts = [ft.dropdown.Option(slug, label) for label, slug in prov_cities]
        opts.append(ft.dropdown.Option("custom", "Custom / Multiple Cities..."))
        return opts

    def select_province(self, province_key: str) -> None:
        valid_keys = {k for k, _lbl, _c in IRAN_PROVINCES}
        key = province_key if province_key in valid_keys else "all"
        self.province_dd.value = key
        options = self._city_options_for_province(key)
        self.city_dd.options = options

        if key == "all":
            current_city = (self.city_dd.value or "").strip().lower()
            valid_cities = {opt.key for opt in options}
            target_city = current_city if current_city in valid_cities else "all"
        else:
            prov_cities = PROVINCE_CITIES_MAP.get(key, ())
            target_city = prov_cities[0][1] if prov_cities else "all"

        self.city_dd.value = target_city
        if target_city == "custom":
            self.custom_city_host.visible = True
        else:
            self.custom_city_host.visible = False
            self.cities_field.value = target_city
        self._rebuild_city_chips()
        if self.page:
            self.page.update()

    def select_city(self, city_slug: str) -> None:
        slug = (city_slug or "").strip().lower() or "tehran"
        if slug == "custom":
            self.city_dd.value = "custom"
            self.custom_city_host.visible = True
            if (self.cities_field.value or "").strip().lower() in {"", "custom"}:
                self.cities_field.value = "tehran"
        elif slug == "all":
            self.province_dd.value = "all"
            self.city_dd.options = self._city_options_for_province("all")
            self.city_dd.value = "all"
            self.custom_city_host.visible = False
            self.cities_field.value = "all"
        else:
            prov_key = CITY_TO_PROVINCE.get(slug)
            if self.province_dd.value == "all":
                self.city_dd.options = self._city_options_for_province("all")
            elif prov_key:
                self.province_dd.value = prov_key
                self.city_dd.options = self._city_options_for_province(prov_key)

            valid_keys = {opt.key for opt in self.city_dd.options}
            if slug in valid_keys:
                self.city_dd.value = slug
                self.custom_city_host.visible = False
            else:
                self.city_dd.value = "custom"
                self.custom_city_host.visible = True
            self.cities_field.value = slug

        self._rebuild_city_chips()
        if self.page:
            self.page.update()

    def _on_province_change(self, _e: ft.ControlEvent) -> None:
        self.select_province(self.province_dd.value or "all")

    def _on_city_change(self, _e: ft.ControlEvent) -> None:
        self.select_city(self.city_dd.value or "tehran")

    def _rebuild_city_chips(self) -> None:
        current_cities = {c.strip().lower() for c in (self.cities_field.value or "").split(",") if c.strip()}
        self.city_chips_wrap.controls = [
            build_selectable_chip(
                label,
                selected=(slug in current_cities),
                accent=ACCENT_CYAN,
                on_click=lambda _e, s=slug: self.select_city_preset(s),
            )
            for label, slug in CITY_PRESETS
        ]

    def select_city_preset(self, slug: str) -> None:
        target = (slug or "").strip().lower() or "tehran"
        if target == "all":
            self.select_city("all")
            return
        prov_key = CITY_TO_PROVINCE.get(target)
        if prov_key:
            self.province_dd.value = prov_key
            self.city_dd.options = self._city_options_for_province(prov_key)
        self.select_city(target)

    def _rebuild_speed_chips(self) -> None:
        self.speed_chips_wrap.controls = [
            build_selectable_chip(
                f"{cfg['label']} · {cfg['subtitle']}",
                selected=(key == self.speed_preset),
                accent=COLOR_SUCCESS if key == "safe" else ACCENT_PRIMARY,
                on_click=lambda _e, k=key: self.select_speed_preset(k),
            )
            for key, cfg in SPEED_PRESETS.items()
        ]

    def select_speed_preset(self, preset_key: str) -> None:
        cfg = SPEED_PRESETS.get(preset_key)
        if not cfg:
            return
        self.speed_preset = preset_key
        self.max_pages_field.value = cfg["max_pages"]
        self.limit_field.value = cfg["limit"]
        self.delay_field.value = cfg["delay"]
        self._rebuild_speed_chips()
        if self.page:
            self.page.update()

    def _on_connect_divar_click(self, _e: ft.ControlEvent) -> None:
        self.state.navigate_to(TAB_SETTINGS, SETTINGS_DIVAR)

    def _sync_divar_connect_banner(self) -> None:
        enabled = bool(self.collect_phones_cb.value)
        self.divar_connect_banner.visible = enabled and not self.state.divar_authenticated

    def _contact_warning_text(self) -> str | None:
        if not self.collect_phones_cb.value:
            return None
        try:
            mc = int((self.max_contacts_field.value or "").strip())
            cd = float((self.contact_delay_field.value or "").strip())
        except ValueError:
            return None
        if mc > self.HIGH_VOLUME_CONTACTS and cd < self.SAFE_CONTACT_DELAY_SEC:
            return (
                f"High lookup volume ({mc} > {self.HIGH_VOLUME_CONTACTS}): "
                f"increase delay to at least {int(self.SAFE_CONTACT_DELAY_SEC)}s to protect your account."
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
        self._sync_divar_connect_banner()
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
        self.sources_wrap.controls = src_controls or [ft.Text("No sources available.", size=12, color=TEXT_MUTED)]

        enabled_kws = [kw for kw in keywords if kw.get("is_enabled", True)]
        valid_ids = {int(kw["id"]) for kw in enabled_kws}
        self.selected_keyword_ids &= valid_ids
        self._saved_keywords = enabled_kws
        self._rebuild_saved_kw_chips()
        self._sync_divar_connect_banner()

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
        self.cities_field.error = None
        self.max_pages_field.error = None
        self.limit_field.error = None
        self.delay_field.error = None
        ok = True

        inline_kws = self._parse_inline_keywords()
        if not inline_kws and not self.selected_keyword_ids:
            self.keywords_field.error = "Type at least one keyword or click a saved keyword chip."
            ok = False

        if self.city_dd.value == "custom" and not (self.cities_field.value or "").strip():
            self.cities_field.error = "Enter at least one city slug or numeric ID."
            ok = False

        try:
            mp = int((self.max_pages_field.value or "").strip())
            if not (1 <= mp <= 25):
                raise ValueError
        except ValueError:
            self.max_pages_field.error = "1–25"
            self.advanced_section.set_expanded(True)
            ok = False

        try:
            lim = int((self.limit_field.value or "").strip())
            if not (1 <= lim <= 500):
                raise ValueError
        except ValueError:
            self.limit_field.error = "1–500"
            self.advanced_section.set_expanded(True)
            ok = False

        try:
            delay = float((self.delay_field.value or "").strip())
            if delay < 2.5:
                raise ValueError
        except ValueError:
            self.delay_field.error = "Min 2.5s"
            self.advanced_section.set_expanded(True)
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
                self.advanced_section.set_expanded(True)
                ok = False
            try:
                cd = float((self.contact_delay_field.value or "").strip())
                if not (4.0 <= cd <= 120.0):
                    raise ValueError
            except ValueError:
                self.contact_delay_field.error = "4.0–120.0s"
                self.advanced_section.set_expanded(True)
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
            "keyword_ids": sorted(self.selected_keyword_ids),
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
            show_toast(self.page, warn, variant="warning")
        try:
            res = await self.api.start_crawler(self.build_start_payload())
            job_id = res.get("job_id")
            self.state.selected_job_id = job_id
            show_toast(self.page, f"Collection started ({job_id})")
            if self.on_job_started is not None:
                self.on_job_started(job_id)
            else:
                self.state.navigate_to(TAB_COLLECT, COLLECT_LIVE)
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
                self.state.divar_authenticated = bool(auth.get("authenticated", False))
                if auth.get("authenticated"):
                    self.divar_status_text.value = (
                        f"Divar connected ({auth.get('phone_masked') or 'session'}) · "
                        f"{auth.get('daily_quota_remaining', 0)}/{auth.get('daily_quota_limit', 200)} daily lookups left."
                    )
                else:
                    self.divar_status_text.value = (
                        "Optional: sign in to your Divar account to fetch seller phone numbers."
                    )
            except ApiClientError:
                pass
            self.error_slot.visible = False
            self.apply_options(sources, keywords)
        except ApiClientError as exc:
            self.error_slot.visible = True
            self.error_slot.content = build_error_state(
                "Could not load search options", str(exc), on_retry=self._on_refresh
            )
        finally:
            self.loading_indicator.visible = False
            if self.page:
                self.page.update()

    async def _on_refresh(self, _e: ft.ControlEvent) -> None:
        await self.refresh()
