"""Reusable Flet 1.1.4 UI component library for DivarScope desktop application."""

from __future__ import annotations

import inspect
from typing import Any, Callable

import flet as ft

from frontend.theme.tokens import (
    ACCENT_PRIMARY,
    ACCENT_PRIMARY_HOVER,
    ACCENT_PRIMARY_LIGHT,
    BG_ELEVATED,
    BG_HOVER,
    BG_INPUT,
    BG_SURFACE,
    BORDER_DEFAULT,
    BORDER_STRONG,
    BORDER_SUBTLE,
    COLOR_ERROR,
    COLOR_INFO,
    COLOR_SUCCESS,
    COLOR_WARNING,
    FONT_MONO,
    RADIUS_LG,
    RADIUS_MD,
    RADIUS_PILL,
    RADIUS_SM,
    RADIUS_XL,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    card_container,
)


def page_title(text: str) -> ft.Text:
    return ft.Text(text, size=22, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY)


def page_subtitle(text: str) -> ft.Text:
    return ft.Text(text, size=13, color=TEXT_SECONDARY)


def section_title(text: str) -> ft.Text:
    return ft.Text(text, size=15, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY)


def mono_text(
    text: str,
    size: int = 12,
    color: str = TEXT_PRIMARY,
    selectable: bool = False,
    weight: ft.FontWeight | None = None,
) -> ft.Text:
    return ft.Text(
        text, size=size, color=color, font_family=FONT_MONO, selectable=selectable, weight=weight
    )


def build_page_header(
    title: str,
    subtitle: str = "",
    actions: list[ft.Control] | None = None,
    badge: ft.Control | None = None,
) -> ft.Container:
    title_controls: list[ft.Control] = [page_title(title)]
    if badge is not None:
        title_controls.append(badge)

    left_col = ft.Column(
        spacing=4,
        expand=True,
        controls=[
            ft.Row(
                spacing=10,
                tight=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=title_controls,
            ),
            *([page_subtitle(subtitle)] if subtitle else []),
        ],
    )
    right_controls = actions or []
    header_row = ft.Row(
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        spacing=16,
        controls=[
            left_col,
            *(
                [
                    ft.Row(
                        spacing=10,
                        tight=True,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=right_controls,
                    )
                ]
                if right_controls
                else []
            ),
        ],
    )
    return ft.Container(content=header_row, margin=ft.Margin.only(bottom=4))


def build_section_card(
    content: ft.Control,
    title: str | None = None,
    subtitle: str | None = None,
    header_right: ft.Control | None = None,
    padding: int = 18,
    expand: bool | int | None = None,
    col: dict | int | None = None,
    bgcolor: str = BG_SURFACE,
    border_color: str = BORDER_SUBTLE,
) -> ft.Container:
    resolved_expand = expand if expand else None
    if not title and not subtitle and header_right is None:
        return card_container(
            content,
            padding=padding,
            expand=resolved_expand,
            bgcolor=bgcolor,
            border_color=border_color,
            col=col,
        )

    header_left: list[ft.Control] = []
    if title:
        header_left.append(section_title(title))
    if subtitle:
        header_left.append(ft.Text(subtitle, size=12, color=TEXT_SECONDARY))

    header_row = ft.Row(
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        spacing=12,
        controls=[
            ft.Column(spacing=2, expand=True, controls=header_left),
            *([header_right] if header_right is not None else []),
        ],
    )
    return card_container(
        ft.Column(spacing=14, controls=[header_row, content]),
        padding=padding,
        expand=resolved_expand,
        bgcolor=bgcolor,
        border_color=border_color,
        col=col,
    )


def primary_button(
    label: str,
    icon: ft.IconData | None = None,
    on_click: Callable | None = None,
    disabled: bool = False,
    url: str | None = None,
    tooltip: str | None = None,
    expand: bool | int | None = None,
) -> ft.FilledButton:
    return ft.FilledButton(
        content=label,
        icon=icon,
        on_click=on_click,
        disabled=disabled,
        url=url,
        tooltip=tooltip,
        expand=expand if expand else None,
        style=ft.ButtonStyle(
            bgcolor={
                ft.ControlState.DEFAULT: ACCENT_PRIMARY,
                ft.ControlState.HOVERED: ACCENT_PRIMARY_HOVER,
                ft.ControlState.PRESSED: ACCENT_PRIMARY_HOVER,
                ft.ControlState.DISABLED: BORDER_SUBTLE,
            },
            color={ft.ControlState.DEFAULT: TEXT_PRIMARY, ft.ControlState.DISABLED: TEXT_MUTED},
            icon_color={ft.ControlState.DEFAULT: TEXT_PRIMARY, ft.ControlState.DISABLED: TEXT_MUTED},
            shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
            padding=ft.Padding.symmetric(horizontal=16, vertical=11),
            elevation=0,
            text_style=ft.TextStyle(size=13, weight=ft.FontWeight.W_600),
        ),
    )


def secondary_button(
    label: str,
    icon: ft.IconData | None = None,
    on_click: Callable | None = None,
    disabled: bool = False,
    url: str | None = None,
    tooltip: str | None = None,
    expand: bool | int | None = None,
) -> ft.OutlinedButton:
    return ft.OutlinedButton(
        content=label,
        icon=icon,
        on_click=on_click,
        disabled=disabled,
        url=url,
        tooltip=tooltip,
        expand=expand if expand else None,
        style=ft.ButtonStyle(
            bgcolor={
                ft.ControlState.DEFAULT: BG_SURFACE,
                ft.ControlState.HOVERED: BG_HOVER,
                ft.ControlState.DISABLED: "transparent",
            },
            color={ft.ControlState.DEFAULT: TEXT_PRIMARY, ft.ControlState.DISABLED: TEXT_MUTED},
            icon_color={
                ft.ControlState.DEFAULT: TEXT_SECONDARY,
                ft.ControlState.HOVERED: TEXT_PRIMARY,
                ft.ControlState.DISABLED: TEXT_MUTED,
            },
            side={
                ft.ControlState.DEFAULT: ft.BorderSide(1, BORDER_DEFAULT),
                ft.ControlState.HOVERED: ft.BorderSide(1, BORDER_STRONG),
                ft.ControlState.DISABLED: ft.BorderSide(1, BORDER_SUBTLE),
            },
            shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
            padding=ft.Padding.symmetric(horizontal=14, vertical=10),
            text_style=ft.TextStyle(size=13, weight=ft.FontWeight.W_500),
        ),
    )


def ghost_button(
    label: str,
    icon: ft.IconData | None = None,
    on_click: Callable | None = None,
    disabled: bool = False,
    url: str | None = None,
    tooltip: str | None = None,
    color: str = TEXT_SECONDARY,
) -> ft.TextButton:
    return ft.TextButton(
        content=label,
        icon=icon,
        on_click=on_click,
        disabled=disabled,
        url=url,
        tooltip=tooltip,
        style=ft.ButtonStyle(
            bgcolor={ft.ControlState.DEFAULT: "transparent", ft.ControlState.HOVERED: BG_HOVER},
            color={
                ft.ControlState.DEFAULT: color,
                ft.ControlState.HOVERED: TEXT_PRIMARY,
                ft.ControlState.DISABLED: TEXT_MUTED,
            },
            icon_color={
                ft.ControlState.DEFAULT: color,
                ft.ControlState.HOVERED: TEXT_PRIMARY,
                ft.ControlState.DISABLED: TEXT_MUTED,
            },
            shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
            padding=ft.Padding.symmetric(horizontal=10, vertical=8),
            text_style=ft.TextStyle(size=12, weight=ft.FontWeight.W_500),
        ),
    )


def danger_button(
    label: str,
    icon: ft.IconData | None = None,
    on_click: Callable | None = None,
    disabled: bool = False,
    tooltip: str | None = None,
) -> ft.OutlinedButton:
    return ft.OutlinedButton(
        content=label,
        icon=icon,
        on_click=on_click,
        disabled=disabled,
        tooltip=tooltip,
        style=ft.ButtonStyle(
            bgcolor={
                ft.ControlState.DEFAULT: ft.Colors.with_opacity(0.12, COLOR_ERROR),
                ft.ControlState.HOVERED: ft.Colors.with_opacity(0.22, COLOR_ERROR),
                ft.ControlState.DISABLED: "transparent",
            },
            color={ft.ControlState.DEFAULT: COLOR_ERROR, ft.ControlState.DISABLED: TEXT_MUTED},
            icon_color={ft.ControlState.DEFAULT: COLOR_ERROR, ft.ControlState.DISABLED: TEXT_MUTED},
            side={
                ft.ControlState.DEFAULT: ft.BorderSide(1, ft.Colors.with_opacity(0.35, COLOR_ERROR)),
                ft.ControlState.HOVERED: ft.BorderSide(1, ft.Colors.with_opacity(0.60, COLOR_ERROR)),
                ft.ControlState.DISABLED: ft.BorderSide(1, BORDER_SUBTLE),
            },
            shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
            padding=ft.Padding.symmetric(horizontal=14, vertical=10),
            text_style=ft.TextStyle(size=13, weight=ft.FontWeight.W_600),
        ),
    )


def set_button_loading(
    button: ft.FilledButton | ft.OutlinedButton | ft.TextButton,
    loading: bool,
    default_label: str,
    loading_label: str = "Working...",
) -> None:
    button.disabled = loading
    button.content = loading_label if loading else default_label


def styled_text_field(
    label: str,
    value: str | None = None,
    hint_text: str | None = None,
    helper: str | None = None,
    width: int | float | None = None,
    expand: bool | int | None = None,
    col: dict | int | None = None,
    prefix_icon: ft.IconData | None = None,
    multiline: bool = False,
    min_lines: int | None = None,
    max_lines: int | None = None,
    on_submit: Callable | None = None,
    on_change: Callable | None = None,
    read_only: bool = False,
    keyboard_type: ft.KeyboardType | None = None,
) -> ft.TextField:
    kwargs: dict[str, Any] = {
        "label": label,
        "value": value,
        "hint_text": hint_text,
        "helper": helper,
        "width": width,
        "expand": expand if expand else None,
        "prefix_icon": prefix_icon,
        "multiline": multiline,
        "min_lines": min_lines,
        "max_lines": max_lines,
        "on_submit": on_submit,
        "on_change": on_change,
        "read_only": read_only,
        "keyboard_type": keyboard_type,
        "dense": True,
        "filled": True,
        "fill_color": BG_INPUT,
        "bgcolor": BG_INPUT,
        "border": ft.OutlineInputBorder(border_radius=ft.BorderRadius.all(RADIUS_MD)),
        "border_color": BORDER_DEFAULT,
        "focused_border_color": ACCENT_PRIMARY,
        "border_width": 1,
        "focused_border_width": 1.5,
        "content_padding": ft.Padding.symmetric(horizontal=12, vertical=11),
        "text_size": 13,
        "text_style": ft.TextStyle(size=13, color=TEXT_PRIMARY),
        "label_style": ft.TextStyle(size=12, color=TEXT_SECONDARY),
        "hint_style": ft.TextStyle(size=12, color=TEXT_MUTED),
        "helper_style": ft.TextStyle(size=11, color=TEXT_MUTED),
        "error_style": ft.TextStyle(size=11, color=COLOR_ERROR),
        "cursor_color": ACCENT_PRIMARY_LIGHT,
    }
    if col is not None:
        kwargs["col"] = col
    return ft.TextField(**kwargs)


def styled_dropdown(
    label: str,
    value: str | None,
    options: list[ft.dropdown.Option],
    width: int | float | None = None,
    expand: bool | int | None = None,
    col: dict | int | None = None,
    on_select: Callable | None = None,
) -> ft.Dropdown:
    kwargs: dict[str, Any] = {
        "label": label,
        "value": value,
        "options": options,
        "width": width,
        "expand": expand if expand else None,
        "on_select": on_select,
        "dense": True,
        "filled": True,
        "fill_color": BG_INPUT,
        "bgcolor": BG_INPUT,
        "border": ft.OutlineInputBorder(border_radius=ft.BorderRadius.all(RADIUS_MD)),
        "border_color": BORDER_DEFAULT,
        "focused_border_color": ACCENT_PRIMARY,
        "border_width": 1,
        "focused_border_width": 1.5,
        "content_padding": ft.Padding.symmetric(horizontal=12, vertical=10),
        "text_size": 13,
        "text_style": ft.TextStyle(size=13, color=TEXT_PRIMARY),
        "label_style": ft.TextStyle(size=12, color=TEXT_SECONDARY),
        "menu_style": ft.MenuStyle(
            bgcolor=BG_ELEVATED,
            side=ft.BorderSide(1, BORDER_DEFAULT),
            shape=ft.RoundedRectangleBorder(radius=RADIUS_LG),
            elevation=6,
        ),
    }
    if col is not None:
        kwargs["col"] = col
    return ft.Dropdown(**kwargs)


def styled_checkbox(
    label: str,
    value: bool = False,
    disabled: bool = False,
    on_change: Callable | None = None,
) -> ft.Checkbox:
    return ft.Checkbox(
        label=label,
        value=value,
        disabled=disabled,
        on_change=on_change,
        active_color=ACCENT_PRIMARY,
        check_color=TEXT_PRIMARY,
        border_side=ft.BorderSide(1.5, BORDER_STRONG),
        shape=ft.RoundedRectangleBorder(radius=4),
        label_style=ft.TextStyle(size=12, color=TEXT_MUTED if disabled else TEXT_PRIMARY),
    )


_VARIANT_STYLES: dict[str, tuple[str, ft.IconData]] = {
    "info": (COLOR_INFO, ft.Icons.INFO_OUTLINE_ROUNDED),
    "success": (COLOR_SUCCESS, ft.Icons.CHECK_CIRCLE_OUTLINE_ROUNDED),
    "warning": (COLOR_WARNING, ft.Icons.WARNING_AMBER_ROUNDED),
    "error": (COLOR_ERROR, ft.Icons.ERROR_OUTLINE_ROUNDED),
}


def build_callout_banner(
    message: str,
    title: str | None = None,
    variant: str = "info",
    icon: ft.IconData | None = None,
    action: ft.Control | None = None,
) -> ft.Container:
    accent, default_icon = _VARIANT_STYLES.get(variant, _VARIANT_STYLES["info"])
    text_controls: list[ft.Control] = []
    if title:
        text_controls.append(ft.Text(title, size=13, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY))
    text_controls.append(ft.Text(message, size=12, color=TEXT_SECONDARY))

    row_controls: list[ft.Control] = [
        ft.Container(
            width=32,
            height=32,
            border_radius=ft.BorderRadius.all(RADIUS_MD),
            bgcolor=ft.Colors.with_opacity(0.14, accent),
            alignment=ft.Alignment.CENTER,
            content=ft.Icon(icon or default_icon, size=18, color=accent),
        ),
        ft.Column(spacing=2, expand=True, controls=text_controls),
    ]
    if action is not None:
        row_controls.append(action)

    return ft.Container(
        bgcolor=ft.Colors.with_opacity(0.08, accent),
        border=ft.Border.all(1, ft.Colors.with_opacity(0.28, accent)),
        border_radius=ft.BorderRadius.all(RADIUS_LG),
        padding=ft.Padding.symmetric(horizontal=14, vertical=12),
        content=ft.Row(spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER, controls=row_controls),
    )


def build_empty_state(
    title: str,
    description: str,
    icon: ft.IconData = ft.Icons.INBOX_OUTLINED,
    action: ft.Control | None = None,
    height: int | None = 200,
) -> ft.Container:
    controls: list[ft.Control] = [
        ft.Container(
            width=44,
            height=44,
            border_radius=ft.BorderRadius.all(RADIUS_PILL),
            bgcolor=BG_ELEVATED,
            border=ft.Border.all(1, BORDER_SUBTLE),
            alignment=ft.Alignment.CENTER,
            content=ft.Icon(icon, size=22, color=TEXT_MUTED),
        ),
        ft.Text(title, size=14, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY, text_align=ft.TextAlign.CENTER),
        ft.Text(description, size=12, color=TEXT_MUTED, text_align=ft.TextAlign.CENTER),
    ]
    if action is not None:
        controls.append(ft.Container(margin=ft.Margin.only(top=4), content=action))

    return ft.Container(
        height=height,
        alignment=ft.Alignment.CENTER,
        padding=ft.Padding.all(16),
        content=ft.Column(
            alignment=ft.MainAxisAlignment.CENTER,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=6,
            controls=controls,
        ),
    )


def build_error_state(
    title: str, message: str, on_retry: Callable | None = None
) -> ft.Container:
    action = (
        secondary_button("Retry", icon=ft.Icons.REFRESH_ROUNDED, on_click=on_retry)
        if on_retry is not None
        else None
    )
    return build_callout_banner(message=message, title=title, variant="error", action=action)


def build_loading_indicator(label: str = "Loading...", visible: bool = False) -> ft.Row:
    return ft.Row(
        spacing=8,
        tight=True,
        visible=visible,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        controls=[
            ft.ProgressRing(width=14, height=14, stroke_width=2, color=ACCENT_PRIMARY_LIGHT),
            ft.Text(label, size=12, color=TEXT_SECONDARY),
        ],
    )


def build_tag_chip(
    label: str,
    color: str = TEXT_SECONDARY,
    mono: bool = False,
    tooltip: str | None = None,
) -> ft.Container:
    return ft.Container(
        bgcolor=ft.Colors.with_opacity(0.12, color),
        border=ft.Border.all(1, ft.Colors.with_opacity(0.28, color)),
        border_radius=ft.BorderRadius.all(RADIUS_SM),
        padding=ft.Padding.symmetric(horizontal=8, vertical=3),
        tooltip=tooltip,
        content=ft.Text(
            label,
            size=11,
            color=color,
            font_family=FONT_MONO if mono else None,
            weight=ft.FontWeight.W_500,
        ),
    )


def build_data_table(columns: list[ft.DataColumn], column_spacing: int = 18) -> ft.DataTable:
    return ft.DataTable(
        columns=columns,
        rows=[],
        column_spacing=column_spacing,
        horizontal_margin=14,
        heading_row_color=BG_ELEVATED,
        heading_row_height=42,
        data_row_min_height=46,
        data_row_max_height=58,
        divider_thickness=0.8,
        horizontal_lines=ft.BorderSide(1, BORDER_SUBTLE),
        heading_text_style=ft.TextStyle(size=11, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
        data_text_style=ft.TextStyle(size=12, color=TEXT_PRIMARY),
        data_row_color={ft.ControlState.HOVERED: BG_HOVER, ft.ControlState.DEFAULT: "transparent"},
        border=ft.Border.all(1, BORDER_SUBTLE),
        border_radius=ft.BorderRadius.all(RADIUS_MD),
    )


def open_confirm_dialog(
    page: ft.Page | None,
    title: str,
    message: str,
    confirm_label: str = "Confirm",
    cancel_label: str = "Cancel",
    is_destructive: bool = False,
    on_confirm: Callable | None = None,
) -> None:
    if page is None:
        return
    accent = COLOR_ERROR if is_destructive else ACCENT_PRIMARY
    icon_name = ft.Icons.WARNING_AMBER_ROUNDED if is_destructive else ft.Icons.HELP_OUTLINE_ROUNDED

    def _handle_cancel(_e: ft.ControlEvent) -> None:
        page.pop_dialog()

    def _handle_confirm(_e: ft.ControlEvent) -> None:
        page.pop_dialog()
        if on_confirm is None:
            return
        if inspect.iscoroutinefunction(on_confirm):
            if hasattr(page, "run_task"):
                page.run_task(on_confirm)
        else:
            res = on_confirm()
            if inspect.isawaitable(res) and hasattr(page, "run_task"):
                async def _await_res() -> None:
                    await res

                page.run_task(_await_res)

    confirm_btn = (
        danger_button(confirm_label, on_click=_handle_confirm)
        if is_destructive
        else primary_button(confirm_label, on_click=_handle_confirm)
    )
    dialog = ft.AlertDialog(
        modal=True,
        bgcolor=BG_SURFACE,
        shape=ft.RoundedRectangleBorder(radius=RADIUS_XL),
        title=ft.Row(
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Container(
                    width=34,
                    height=34,
                    border_radius=ft.BorderRadius.all(RADIUS_MD),
                    bgcolor=ft.Colors.with_opacity(0.14, accent),
                    alignment=ft.Alignment.CENTER,
                    content=ft.Icon(icon_name, size=18, color=accent),
                ),
                ft.Text(title, size=16, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY, expand=True),
            ],
        ),
        content=ft.Container(
            width=440,
            padding=ft.Padding.only(top=4),
            content=ft.Text(message, size=13, color=TEXT_SECONDARY),
        ),
        actions_padding=ft.Padding.only(left=20, right=20, bottom=16),
        actions=[ghost_button(cancel_label, on_click=_handle_cancel), confirm_btn],
    )
    page.show_dialog(dialog)
