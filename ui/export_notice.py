"""Persistent in-window notice for SAP export column-mapping problems.

Columns are shown to the user as technical id plus field label, with the
literal export headers as available detail. Missing required columns block
the tool's dependent actions; missing optional columns only warn that those
details stay blank.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Iterable
from dataclasses import dataclass

from core import i18n
from core.sap_grid_columns import ColumnResolution, FieldMap
from ui import ui_styles

_COLORS = ui_styles.COLORS


@dataclass(frozen=True)
class ExportNotice:
    """One persistent notice: level is ``error`` or ``warning``."""

    level: str
    text: str
    detail: str = ""

    @property
    def display_text(self) -> str:
        return f"{self.text}\n{self.detail}" if self.detail else self.text


def _field_name(spec: FieldMap) -> str:
    return f"{spec.technical} ({spec.label})" if spec.label else spec.technical


def _field_list(specs: Iterable[FieldMap]) -> str:
    return ", ".join(_field_name(spec) for spec in specs)


def _available_columns(headers: Iterable[str]) -> str:
    names = [
        str(header).strip() for header in headers
        if str(header).strip() and not str(header).startswith("_spacer_")
    ]
    if not names:
        return i18n.t("sap_export.no_columns", "(none)")
    return ", ".join(names)


def _available_detail(headers: Iterable[str]) -> str:
    return i18n.t(
        "sap_export.available_columns",
        "Available columns: {columns}",
        columns=_available_columns(headers),
    )


def column_notice(
    resolution: ColumnResolution,
    headers: Iterable[str],
    report: str = "IW38",
) -> ExportNotice | None:
    """Build the notice for a resolution, or None when everything mapped."""
    header_list = list(headers)
    detail = _available_detail(header_list)
    if resolution.missing_required:
        specs = resolution.missing_required
        key = ("sap_export.missing_required" if len(specs) == 1
               else "sap_export.missing_required_many")
        default = ("Missing required column: {fields}. Add it to the "
                   "{report} layout and load again." if len(specs) == 1 else
                   "Missing required columns: {fields}. Add them to the "
                   "{report} layout and load again.")
        return ExportNotice(
            "error",
            i18n.t(key, default, fields=_field_list(specs), report=report),
            detail,
        )
    if resolution.error:
        return ExportNotice(
            "error",
            i18n.t(
                "sap_export.mapping_failed",
                "Could not map the {report} export: {error}",
                report=report,
                error=resolution.error,
            ),
            detail,
        )
    if resolution.missing_optional:
        specs = resolution.missing_optional
        key = ("sap_export.missing_optional" if len(specs) == 1
               else "sap_export.missing_optional_many")
        default = ("Optional column missing: {fields}. Related details will "
                   "stay blank." if len(specs) == 1 else
                   "Optional columns missing: {fields}. Related details will "
                   "stay blank.")
        return ExportNotice(
            "warning",
            i18n.t(key, default, fields=_field_list(specs)),
            detail,
        )
    return None


class ExportNoticeBar:
    """Pack-on-demand banner owned by a tool window (composition, no Tk subclass)."""

    def __init__(self, master: tk.Misc, **pack_kwargs):
        self._pack_kwargs = dict(pack_kwargs)
        self._before = self._pack_kwargs.pop("before", None)
        self.frame = tk.Frame(
            master,
            bg=_COLORS["warning_light"],
            highlightthickness=1,
            highlightbackground=_COLORS["warning"],
        )
        self.label = tk.Label(
            self.frame,
            text="",
            anchor="w",
            justify="left",
            font=ui_styles.FONTS["body"],
            bg=_COLORS["warning_light"],
            fg=_COLORS["text"],
            padx=10,
            pady=6,
        )
        self.label.pack(fill="x")
        self.frame.bind("<Configure>", self._on_configure)
        self.notice: ExportNotice | None = None

    def _on_configure(self, event):
        try:
            self.label.configure(wraplength=max(200, event.width - 24))
        except tk.TclError:
            pass

    @property
    def visible(self) -> bool:
        try:
            return bool(self.frame.winfo_manager())
        except tk.TclError:
            return False

    @property
    def text(self) -> str:
        return str(self.label.cget("text"))

    def show(self, notice: ExportNotice | None) -> None:
        if notice is None:
            self.hide()
            return
        if notice.level == "error":
            bg = _COLORS["error_light"]
            border = _COLORS["error"]
            fg = _COLORS["error"]
        else:
            bg = _COLORS["warning_light"]
            border = _COLORS["warning"]
            fg = _COLORS["text"]
        self.notice = notice
        self.frame.configure(bg=bg, highlightbackground=border)
        self.label.configure(
            text=notice.display_text, bg=bg, fg=fg)
        if not self.visible:
            kwargs = dict(self._pack_kwargs)
            if self._before is not None:
                try:
                    if self._before.winfo_exists():
                        kwargs["before"] = self._before
                except tk.TclError:
                    pass
            self.frame.pack(**kwargs)

    def hide(self) -> None:
        self.notice = None
        self.label.configure(text="")
        if self.visible:
            self.frame.pack_forget()


__all__ = [
    "ExportNotice",
    "ExportNoticeBar",
    "column_notice",
]
