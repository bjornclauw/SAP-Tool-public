"""UI Theme System -- Single source of truth for all styling.

Provides centralized colors, fonts, spacing, and helper functions for creating
consistent styled widgets throughout the application.

Usage:
    from ui_styles import styled_button, primary_button, styled_entry

    styled_button(master, "Click me")  # -> tk.Button with theme styles
    primary_button(master, "Submit")   # -> blue action button
"""

from __future__ import annotations

import tkinter as tk
from typing import Any

# ============================================================================
# THEME: Colors
# ============================================================================
COLORS: dict[str, str] = {
    # Brand / Primary
    "primary": "#5a9bce",
    "primary_hover": "#106ebe",
    "primary_active": "#006cc1",
    # Brand / Secondary (Helpers)
    "secondary": "#e8963f",
    "secondary_hover": "#d07a20",
    "secondary_active": "#b86a15",
    # Brand / Edit
    "edit": "#8e44ad",
    "edit_hover": "#7d3c98",
    "edit_active": "#6c3483",
    # Brand / Debug
    "debug": "#d13438",
    "debug_hover": "#b82828",
    "debug_active": "#a01d1d",
    # Brand / Order Search
    "order_search": "#2e7d32",
    "order_search_hover": "#236b27",
    "order_search_active": "#1b5e20",
    # Surfaces
    "bg": "#f5f5f5",  # Window / frame background
    "surface": "#ffffff",  # Cards, buttons, entries (raised surface)
    "surface_hover": "#f8f8f8",  # Hover state for surfaces
    # Text
    "text": "#1a1a1a",  # Primary text
    "text_secondary": "#666666",  # Secondary text
    "text_disabled": "#999999",  # Disabled text
    "text_on_primary": "#ffffff",  # Text on primary color
    # Borders
    "border": "#d0d0d0",  # Standard border
    "border_light": "#e0e0e0",  # Light border
    "border_dark": "#b0b0b0",  # Dark border for contrast
    # Semantic
    "success": "#107c10",  # Success state
    "success_light": "#e6f5e6",  # Success light background
    "success_flash": "#c6efce",  # Bright attention tint (order-driven updates)
    "error": "#d13438",  # Error state
    "error_light": "#fde7e9",  # Error light background
    "warning": "#ff8c00",  # Warning state
    "warning_text": "#8a4b00",  # Warning text on warning_light rows/notices
    "warning_light": "#fff3e0",  # Warning light background
    "info": "#0078d4",  # Info state
    "info_light": "#e1f0ff",  # Info light background
    # Debugger
    "debug_breakpoint": "#ffe6e6",
    "debug_active_bg": "#e8f4fd",  # Light blue for active row
    "debug_breakpoint_active": "#ffd6d6",
}

# ============================================================================
# THEME: Fonts
# ============================================================================
FONTS: dict[str, tuple] = {
    "title": ("Segoe UI", 10, "bold"),
    "header": ("Segoe UI", 9, "bold"),
    "body": ("Segoe UI", 9),
    "small": ("Segoe UI", 8),
    "mono": ("Consolas", 9),
}

# ============================================================================
# THEME: Window title-bar conventions
# ============================================================================
# The toolbar is primary (blue) and the debugger is debug (red). Every other
# window follows one rule: a tool window takes its own accent from
# TOOL_COLORS; every helper modal shares SUPPORT_COLOR. Placement is handled
# by ui/window_chrome.py, which centres each window on the toolbar's monitor.
TOOL_COLORS: dict[str, str] = {
    "purchase_request": "#e8963f",  # orange
    "print_orders": "#00796b",  # teal
    "sap_import": "#5c6bc0",  # indigo
    "order_searcher": "#2e7d32",  # green
    "vendor_manager": "#795548",  # brown
    "planner": "#6d65e8",  # violet
}
SUPPORT_COLOR = "#546e7a"  # blue-grey: every helper modal

# The Planner board's light "Command Planner" surface (Canvas drawing and
# CustomTkinter widgets). Kept in one dict so the board never hard-codes a hex.
PLANNER_COLORS: dict[str, str] = {
    "bg": "#f2f4f8",
    "panel": "#ffffff",
    "border": "#e2e6ee",
    "text": "#1a1f2b",
    "muted": "#7b8496",
    "faint": "#b3bccb",
    "soft": "#98a2b3",
    "title": "#4a5363",
    "floc": "#8a94a6",
    "chip": "#eef1f6",
    "chip_hover": "#dde2ea",
    "scroll": "#dfe4ec",
    "scroll_hover": "#c9d1dd",
    "lane": "#fbfcfe",
    "lane_alt": "#f7f9fc",
    "grid": "#eef1f6",
    "card_border": "#dde3ec",
    "more": "#e9edf4",
    "more_text": "#5b6577",
    "accent": "#2f6fd0",
    "accent_hover": "#255cb0",
    "accent_soft": "#eef4ff",
    "accent_ink": "#ffffff",
    # staged = amber, SAP changed = red, new = green
    "staged": "#d99b2b",
    "staged_fill": "#fffdf5",
    "staged_text": "#b06a1f",
    "staged_soft": "#fff1d6",
    "conflict": "#d13438",
    "conflict_fill": "#fff7f7",
    "conflict_soft": "#fde7e7",
    # weekend markers (schedule strip + board headers)
    "weekend": "#d13438",
    "weekend_soft": "#fff7f7",
    "weekend_on_accent": "#ffd9d7",
    "new": "#1f9d6b",
    "new_fill": "#f2fbf6",
    "new_soft": "#e4f6ed",
    "invalid": "#d13438",
    "ok": "#54c6a3",
    "warn": "#f4b860",
    # general backlog rail
    "rail": "#fffaf0",
    "rail_lane": "#fffdf7",
    "rail_head": "#fdf3df",
    "rail_border": "#f0d9a8",
    "rail_text": "#7a4a08",
    "rail_label": "#9a6212",
    "rail_count": "#b07a1f",
    "rail_scroll": "#e4d3b3",
    "rail_scroll_hover": "#d6bf94",
}
PLANNER_PRIORITY: dict[str, str] = {
    "1": "#ff6b7a", "2": "#f4b860", "3": "#8ab4f8", "4": "#54c6a3",
    "5": "#b794f4", "6": "#f6ad55", "7": "#63b3ed", "8": "#a0aec0",
}
# Stable technician dot colours (hash of the roster name, never roster order).
PLANNER_TECH: tuple[str, ...] = (
    "#2f6fd0", "#d99b2b", "#1f9d6b", "#9b59b6", "#d13438",
    "#00838f", "#e67e22", "#5c6bc0", "#c2185b",
)
# Sample attachment states (placeholder UI; see context/attachments-async.md).
PLANNER_ATTACHMENT: dict[str, str] = {
    "synced": "#54c6a3",
    "downloading": "#8ab4f8",
    "pending_upload": "#8ab4f8",
    "uploading": "#6d65e8",
    "missing": "#98a2b3",
    "error": "#d13438",
}

# ============================================================================
# THEME: Spacing
# ============================================================================
SPACING: dict[str, int] = {
    "tight": 4,
    "normal": 8,
    "comfortable": 12,
    "loose": 16,
}

# ============================================================================
# THEME: Button Styles
# ============================================================================
BUTTON_STYLES: dict[str, dict[str, Any]] = {
    "secondary": {
        "font": FONTS["body"],
        "bg": COLORS["surface"],
        "fg": COLORS["text"],
        "activebackground": COLORS["border_light"],
        "activeforeground": COLORS["text"],
        "bd": 1,
        "borderwidth": 1,
        "highlightthickness": 1,
        "highlightbackground": COLORS["border"],
        "highlightcolor": COLORS["border"],
        "relief": "solid",
        "pady": 4,
        "padx": 8,
    },
    "primary": {
        "font": FONTS["body"],
        "bg": COLORS["primary"],
        "fg": COLORS["text_on_primary"],
        "activebackground": COLORS["primary_hover"],
        "activeforeground": COLORS["text_on_primary"],
        "bd": 0,
        "borderwidth": 0,
        "highlightthickness": 0,
        "highlightbackground": COLORS["primary"],
        "highlightcolor": COLORS["primary"],
        "relief": "flat",
        "pady": 4,
        "padx": 8,
    },
}

# ============================================================================
# THEME: Entry Styles
# ============================================================================
ENTRY_STYLES: dict[str, dict[str, Any]] = {
    "default": {
        "font": FONTS["body"],
        "bg": COLORS["surface"],
        "fg": COLORS["text"],
        "insertbackground": COLORS["text"],
        "selectbackground": COLORS["primary"],
        "selectforeground": COLORS["text_on_primary"],
        "bd": 1,
        "highlightthickness": 1,
        "highlightbackground": COLORS["border"],
        "highlightcolor": COLORS["primary"],
    },
}

# ============================================================================
# THEME: Label Styles
# ============================================================================
LABEL_STYLES: dict[str, dict[str, Any]] = {
    "default": {
        "font": FONTS["body"],
        "bg": COLORS["bg"],
        "fg": COLORS["text"],
    },
    "header": {
        "font": FONTS["header"],
        "bg": COLORS["bg"],
        "fg": COLORS["text"],
    },
    "secondary": {
        "font": FONTS["body"],
        "bg": COLORS["bg"],
        "fg": COLORS["text_secondary"],
    },
}

# ============================================================================
# THEME: Frame Styles
# ============================================================================
FRAME_STYLES: dict[str, dict[str, Any]] = {
    "default": {
        "bg": COLORS["bg"],
    },
    "surface": {
        "bg": COLORS["surface"],
    },
    "card": {
        "bg": COLORS["surface"],
        "relief": "solid",
        "bd": 1,
        "highlightthickness": 1,
        "highlightbackground": COLORS["border_light"],
    },
    "status_bar": {
        "bg": COLORS["surface"],
        "relief": "sunken",
        "bd": 1,
    },
}

# ============================================================================
# THEME: Checkbox Styles
# ============================================================================
CHECKBOX_STYLES: dict[str, dict[str, Any]] = {
    "default": {
        "font": FONTS["body"],
        "bg": COLORS["bg"],
        "fg": COLORS["text"],
        "activebackground": COLORS["bg"],
        "activeforeground": COLORS["text"],
        "selectcolor": COLORS["bg"],
    },
}

# ============================================================================
# THEME: Text Widget Styles
# ============================================================================
TEXT_STYLES: dict[str, dict[str, Any]] = {
    "default": {
        "font": FONTS["body"],
        "bg": COLORS["bg"],
        "fg": COLORS["text"],
        "insertbackground": COLORS["text"],
        "selectbackground": COLORS["primary"],
        "selectforeground": COLORS["text_on_primary"],
        "bd": 1,
        "highlightthickness": 1,
        "highlightbackground": COLORS["border"],
    },
}

# ============================================================================
# PUBLIC API
# ============================================================================
__all__ = [
    # Theme data
    "COLORS",
    "FONTS",
    "SPACING",
    "BUTTON_STYLES",
    "ENTRY_STYLES",
    "LABEL_STYLES",
    "FRAME_STYLES",
    "CHECKBOX_STYLES",
    "TEXT_STYLES",
    "TOOL_COLORS",
    "SUPPORT_COLOR",
    "PLANNER_COLORS",
    "PLANNER_PRIORITY",
    "PLANNER_TECH",
    "PLANNER_ATTACHMENT",
    # Helper functions
    "planner_tech_color",
    "styled_button",
    "primary_button",
    "styled_entry",
    "styled_label",
    "styled_frame",
    "card_frame",
    "surface_panel",
    "styled_checkbox",
    "styled_text",
    "styled_status_bar",
]


# --- Helpers ---------------------------------------------------------------


def planner_tech_color(name: object) -> str:
    """Stable colour for a technician name, shared by cards and the roster."""
    text = str(name or "")
    index = sum((i + 1) * ord(ch) for i, ch in enumerate(text)) % len(PLANNER_TECH)
    return PLANNER_TECH[index]


def _apply_defaults(defaults: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
    """Merge user kwargs over defaults, returning a new dict."""
    merged = defaults.copy()
    merged.update(kwargs)
    return merged


# --- Button Helpers --------------------------------------------------------


def styled_button(master: tk.Misc, text: str, **kwargs: Any) -> tk.Button:
    """Create a styled secondary button with theme styling."""
    defaults = BUTTON_STYLES["secondary"].copy()
    defaults.update(kwargs)
    return tk.Button(master, text=text, **defaults)


def primary_button(master: tk.Misc, text: str, **kwargs: Any) -> tk.Button:
    """Create a primary action button with theme styling."""
    defaults = BUTTON_STYLES["primary"].copy()
    defaults.update(kwargs)
    return tk.Button(master, text=text, **defaults)


# --- Entry Helpers ---------------------------------------------------------


def styled_entry(master: tk.Misc, **kwargs: Any) -> tk.Entry:
    """Create a styled entry field with theme styling."""
    defaults = ENTRY_STYLES["default"].copy()
    defaults.update(kwargs)
    return tk.Entry(master, **defaults)


# --- Label Helpers ---------------------------------------------------------


def styled_label(master: tk.Misc, text: str, **kwargs: Any) -> tk.Label:
    """Create a styled label with theme styling."""
    # Auto-select header style if font is header
    if "font" in kwargs and kwargs["font"] == FONTS["header"]:
        defaults = LABEL_STYLES["header"].copy()
    elif "fg" in kwargs and kwargs["fg"] == COLORS["text_secondary"]:
        defaults = LABEL_STYLES["secondary"].copy()
    else:
        defaults = LABEL_STYLES["default"].copy()

    defaults.update(kwargs)
    return tk.Label(master, text=text, **defaults)


# --- Frame Helpers ---------------------------------------------------------


def styled_frame(master: tk.Misc, **kwargs: Any) -> tk.Frame:
    """Create a styled frame with theme styling."""
    defaults = FRAME_STYLES["default"].copy()
    defaults.update(kwargs)
    return tk.Frame(master, **defaults)


def card_frame(master: tk.Misc, **kwargs: Any) -> tk.Frame:
    """Raised white card for grouping a row/section (toolbar strips etc.)."""
    defaults = FRAME_STYLES["card"].copy()
    defaults.update(kwargs)
    return tk.Frame(master, **defaults)


def surface_panel(master: tk.Misc, **kwargs: Any):
    """A subtle white panel with an inner padded frame.

    Returns ``(outer, inner)`` so callers can grid/pack the outer frame and
    put content on the inner one. Shared by the Settings tabs so their cards
    use one border/padding treatment.
    """
    defaults = {
        "bg": COLORS["surface"],
        "highlightbackground": COLORS["border"],
        "highlightthickness": 1,
    }
    defaults.update(kwargs)
    outer = tk.Frame(master, **defaults)
    inner = tk.Frame(outer, bg=COLORS["surface"])
    inner.pack(
        fill="both", expand=True,
        padx=SPACING["comfortable"], pady=SPACING["comfortable"],
    )
    return outer, inner


# --- Checkbox Helpers ------------------------------------------------------


def styled_checkbox(master: tk.Misc, text: str, **kwargs: Any) -> tk.Checkbutton:
    """Create a styled checkbox with theme styling."""
    defaults = CHECKBOX_STYLES["default"].copy()
    defaults.update(kwargs)
    return tk.Checkbutton(master, text=text, **defaults)


# --- Text Widget Helpers ---------------------------------------------------


def styled_text(master: tk.Misc, **kwargs: Any) -> tk.Text:
    """Create a styled text widget with theme styling."""
    defaults = TEXT_STYLES["default"].copy()
    defaults.update(kwargs)
    return tk.Text(master, **defaults)


# --- Status Bar Helpers ----------------------------------------------------


def styled_status_bar(master: tk.Misc, **kwargs: Any) -> tk.Frame:
    """Create a styled status bar frame with theme styling."""
    defaults = FRAME_STYLES["status_bar"].copy()
    defaults.update(kwargs)
    return tk.Frame(master, **defaults)
