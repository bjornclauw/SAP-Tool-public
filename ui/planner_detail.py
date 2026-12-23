"""Planner detail panel: the main editing surface for the selected card(s).

A ``CTkFrame`` built once and re-populated on every selection, so typing and
focus survive a redraw of the board. Each editable field comes from
``planner_model.FIELDS``; values are validated while typing and staged when the
field is applied (Enter, Tab/focus-out, a stepper or a pick). The panel never
changes a card itself: it asks the board through ``PanelActions`` and then
re-reads the card.

Keyboard flow: Tab / Shift+Tab move between fields, Enter applies the field,
Esc puts the field back and returns to the board, Up/Down on a date steps a
workday and on a list cycles its options, Ctrl+Enter applies the long text.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

import customtkinter as ctk

from core import i18n
from tools import planner_model as model
from ui import ui_styles

P = ui_styles.PLANNER_COLORS
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
UNPLANNED_DASH = "\u2014"


# --- text helpers shared with the board --------------------------------------

def tr(key: str, default: str, **params) -> str:
    """Planner text through the i18n helper (English fallback)."""
    return i18n.t(key, default, **params)


def weekday_label(day: date) -> str:
    return tr(f"planner.day.{day.weekday()}", WEEKDAYS[day.weekday()])


def card_order(task: dict) -> str:
    """Displayed order number; unsent draft copies have no SAP number yet."""
    return str(task.get("order") or "").strip() or tr(
        "planner.card.draft_order", "DRAFT")


def sync_time_text(value: object) -> str:
    """Display a stored sync timestamp as dd-mm-yyyy HH:MM."""
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        return datetime.fromisoformat(text).strftime("%d-%m-%Y %H:%M")
    except ValueError:
        return text


def message_text(message: model.Message) -> str:
    return tr(f"planner.err.{message.code}",
              model.MESSAGE_TEXT.get(message.code, message.code),
              **message.params)


def field_label(spec: model.FieldSpec) -> str:
    key = spec.key or spec.attr
    return tr(f"planner.field.{key}", model.field_label(spec))


def state_text(state: str) -> str:
    return tr(f"planner.state.{state}", {"staged": "Staged",
                                         "sap_changed": "SAP changed",
                                         "sap_updated": "SAP updated",
                                         "new": "New",
                                         "draft": "Draft"}[state])


def attachment_state_text(state: str) -> str:
    defaults = {"synced": "In SAP", "downloading": "Downloading",
                "pending_upload": "Not in SAP yet", "uploading": "Uploading",
                "missing": "Missing", "error": "Error"}
    return tr(f"planner.att.{state}", defaults.get(state, state))


def _draw_picture_icon(canvas, x, y, w, h, mountains, sun):
    """A simple landscape glyph used by the cover and gallery placeholders."""
    if w <= 4 or h <= 4:
        return
    left, top, right, bottom = x, y, x + w, y + h
    span_w = right - left
    span_h = bottom - top
    canvas.create_polygon(
        left, bottom,
        left + span_w * 0.34, top + span_h * 0.46,
        left + span_w * 0.52, top + span_h * 0.70,
        left + span_w * 0.67, top + span_h * 0.34,
        right, bottom,
        fill=mountains, outline="")
    r = max(2.5, min(7.0, span_h * 0.11))
    sx = left + span_w * 0.72
    sy = top + span_h * 0.22
    canvas.create_oval(sx - r, sy - r, sx + r, sy + r, fill=sun, outline="")


def _round_shape(canvas, x1, y1, x2, y2, radius, **kw):
    points = [
        x1 + radius, y1, x2 - radius, y1, x2, y1, x2, y1 + radius,
        x2, y2 - radius, x2, y2, x2 - radius, y2, x1 + radius, y2,
        x1, y2, x1, y2 - radius, x1, y1 + radius, x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, **kw)


@dataclass
class PanelActions:
    """What the panel can ask the board to do."""

    on_commit: Callable[[dict, str, str], model.Check]
    on_revert: Callable[[dict, list[str] | None], None]
    on_clear_flag: Callable[[dict, str], None]
    on_restore_sync: Callable[[dict, list[str] | None], None]
    on_resolve_conflict: Callable[[dict, str], None]
    on_collapse: Callable[[], None]
    on_escape: Callable[[], None]
    on_bulk: Callable[[str, str], None]
    today: Callable[[], date]
    is_general: Callable[[dict], bool]
    on_toggle_tech: Callable[[dict, str], None]
    technicians: Callable[[str], list[str]]
    on_clone: Callable[[dict], None]


class _FieldRow:
    """One labelled input and its hint/error lines."""

    def __init__(self, panel: PlannerDetailPanel, parent, spec: model.FieldSpec):
        self.panel = panel
        self.spec = spec
        self.shown = ""
        self.values: list[str] = []
        self.frame = ctk.CTkFrame(parent, fg_color="transparent")
        head = ctk.CTkFrame(self.frame, fg_color="transparent")
        head.pack(fill="x")
        self.label = ctk.CTkLabel(head, text=field_label(spec), anchor="w",
                                  text_color=P["muted"], font=panel.font_s)
        self.label.pack(side="left")
        self.counter = ctk.CTkLabel(head, text="", text_color=P["faint"],
                                    font=panel.font_xs)
        self.was = ctk.CTkButton(
            head, text="", height=18, width=10, corner_radius=4,
            fg_color="transparent", hover_color=P["chip"],
            text_color=P["staged_text"], font=panel.font_xs,
            command=lambda: panel.revert_field(self))
        body = ctk.CTkFrame(self.frame, fg_color="transparent")
        body.pack(fill="x", pady=(2, 0))
        self.entry = None
        self.weekday = None
        kind = spec.kind
        if kind == "multiline":
            # A plain Text in a bordered frame: CTkTextbox raises TclError on
            # teardown when it lives inside a CTkScrollableFrame.
            self.box = ctk.CTkFrame(
                body, fg_color=P["panel"], border_width=1,
                border_color=P["border"], corner_radius=6)
            self.box.pack(fill="x")
            self.widget = tk.Text(
                self.box, height=5, wrap="word", relief="flat", bd=0,
                highlightthickness=0, padx=6, pady=4, bg=P["panel"],
                fg=P["text"], insertbackground=P["text"],
                font=panel.font_m)
            self.widget.pack(fill="x", padx=2, pady=2)
            self.focus_widget = self.widget
            self._event_widget = self.widget
        elif kind in ("select", "combo"):
            self.widget = ctk.CTkComboBox(
                body, values=[""], height=28, font=panel.font_m,
                dropdown_font=panel.font_m, fg_color=P["panel"],
                border_color=P["border"], button_color=P["chip_hover"],
                button_hover_color=P["scroll_hover"], text_color=P["text"],
                dropdown_fg_color=P["panel"], dropdown_text_color=P["text"],
                state="readonly" if kind == "select" else "normal",
                command=lambda _value: panel.commit(self))
            self.widget.pack(fill="x")
            self.focus_widget = self.widget
            self._event_widget = self.widget
        else:
            if kind == "date":
                step_l = self._step_button(body, "\u2039", -1)
                step_l.pack(side="left", padx=(0, 3))
            self.widget = ctk.CTkEntry(
                body, height=28, font=panel.font_m, fg_color=P["panel"],
                border_color=P["border"], text_color=P["text"],
                width=112 if kind == "date" else 140)
            self.widget.pack(side="left", fill="x" if kind != "date" else None,
                             expand=kind != "date")
            self.focus_widget = self.widget
            self._event_widget = self.widget
            if kind == "date":
                self._step_button(body, "\u203a", 1).pack(side="left", padx=(3, 0))
                self.weekday = ctk.CTkLabel(body, text="", width=34,
                                            text_color=P["muted"],
                                            font=panel.font_s)
                self.weekday.pack(side="left", padx=(6, 0))
        self.message = ctk.CTkLabel(self.frame, text="", anchor="w",
                                    justify="left", font=panel.font_xs,
                                    text_color=P["invalid"], wraplength=240)
        self._wire()

    def _step_button(self, parent, text, step):
        return ctk.CTkButton(
            parent, text=text, width=24, height=28, corner_radius=6,
            font=self.panel.font_l, fg_color=P["chip"],
            hover_color=P["chip_hover"], text_color=P["text"],
            command=lambda: self.panel.step_date(self, step))

    def _wire(self):
        panel, widget = self.panel, self._event_widget
        widget.bind("<KeyRelease>", lambda _e: panel.live_validate(self))
        widget.bind("<FocusOut>", lambda _e: panel.commit(self))
        widget.bind("<FocusIn>", lambda _e: panel.reveal(self.frame))
        widget.bind("<Escape>", lambda _e: panel.escape(self))
        if self.spec.kind == "multiline":
            widget.bind("<Control-Return>", lambda _e: (panel.commit(self),
                                                         panel.escape(self),
                                                         "break")[-1])
            widget.bind("<Tab>", lambda _e: panel.focus_next(self, 1))
            widget.bind("<Shift-Tab>", lambda _e: panel.focus_next(self, -1))
            try:
                # X11 reports Shift+Tab as ISO_Left_Tab; Windows Tk rejects it.
                widget.bind("<ISO_Left_Tab>",
                            lambda _e: panel.focus_next(self, -1))
            except tk.TclError:
                pass
        else:
            widget.bind("<Return>", lambda _e: (panel.commit(self), "break")[-1])
            widget.bind("<KP_Enter>", lambda _e: (panel.commit(self), "break")[-1])
        if self.spec.kind == "date":
            widget.bind("<Up>", lambda _e: (panel.step_date(self, 1), "break")[-1])
            widget.bind("<Down>", lambda _e: (panel.step_date(self, -1), "break")[-1])
        elif self.spec.kind == "time":
            widget.bind("<Up>", lambda _e: (panel.step_time(self, 1), "break")[-1])
            widget.bind("<Down>", lambda _e: (panel.step_time(self, -1), "break")[-1])
        elif self.spec.kind == "select":
            widget.bind("<Up>", lambda _e: (panel.cycle(self, -1), "break")[-1])
            widget.bind("<Down>", lambda _e: (panel.cycle(self, 1), "break")[-1])

    # -- value access --

    def get_text(self) -> str:
        if self.spec.kind == "multiline":
            return self.widget.get("1.0", "end-1c")
        if self.spec.kind in ("select", "combo"):
            return self.widget.get()
        return self.widget.get()

    def set_text(self, text: str) -> None:
        if self.spec.kind == "multiline":
            self.widget.delete("1.0", "end")
            self.widget.insert("1.0", text)
        elif self.spec.kind in ("select", "combo"):
            self.widget.set(text)
        else:
            self.widget.delete(0, "end")
            self.widget.insert(0, text)
        self.shown = text

    def set_values(self, values: list[str]) -> None:
        self.values = list(values)
        if self.spec.kind in ("select", "combo"):
            self.widget.configure(values=self.values or [""])

    # -- feedback --

    def set_state(self, error: str = "", warning: str = "") -> None:
        text = error or warning
        colour = P["invalid"] if error else P["staged_text"]
        if text:
            self.message.configure(text=text, text_color=colour)
            self.message.pack(fill="x", pady=(2, 0))
        else:
            self.message.pack_forget()
        border = P["invalid"] if error else P["border"]
        try:
            getattr(self, "box", self.widget).configure(border_color=border)
        except Exception:
            pass

    def set_was(self, text: str | None) -> None:
        if text is None:
            self.was.pack_forget()
            return
        self.was.configure(text=f"\u21ba {text}")
        self.was.pack(side="right")

    def set_counter(self, text: str) -> None:
        if text:
            self.counter.configure(text=text)
            self.counter.pack(side="right", padx=(0, 6))
        else:
            self.counter.pack_forget()


class PlannerDetailPanel(ctk.CTkFrame):
    """The editing surface for one selected card (or a bulk bar for several)."""

    def __init__(self, master, actions: PanelActions, vocab_provider:
                 Callable[[], model.Vocabulary], width: int = 300):
        super().__init__(master, width=width, fg_color=P["panel"],
                         corner_radius=12, border_width=1,
                         border_color=P["border"])
        self.pack_propagate(False)
        self._actions = actions
        self._vocab_provider = vocab_provider
        self._vocab = model.Vocabulary()
        self._task: dict | None = None
        self._busy = False
        self._att_signature: object = None
        self._sap_callout_open = False
        self._sap_callout_task = None
        self.font_xs = ctk.CTkFont("Segoe UI", 10, "bold")
        self.font_meta = ctk.CTkFont("Segoe UI", 9)
        self.font_meta_bold = ctk.CTkFont("Segoe UI", 9, "bold")
        self.font_symbol = ctk.CTkFont("Segoe UI Symbol", 11)
        self.font_s = ctk.CTkFont("Segoe UI", 11)
        self.font_m = ctk.CTkFont("Segoe UI", 12)
        self.font_l = ctk.CTkFont("Segoe UI", 13, "bold")
        self.font_xl = ctk.CTkFont("Segoe UI", 15, "bold")
        self.rows: dict[str, _FieldRow] = {}
        self._build_header()
        self._build_empty()
        self._build_card()
        self._build_multi()
        self._show_view("empty")

    # ---- construction -------------------------------------------------------

    def _build_header(self):
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=14, pady=(12, 0))
        ctk.CTkLabel(bar, text=tr("planner.detail.title", "CARD DETAIL"),
                     text_color=P["muted"], font=self.font_xs).pack(side="left")
        self.collapse_btn = ctk.CTkButton(
            bar, text="\u203a", width=26, height=24, corner_radius=6,
            fg_color=P["chip"], hover_color=P["chip_hover"],
            text_color=P["text"], font=self.font_l,
            command=self._actions.on_collapse)
        self.collapse_btn.pack(side="right")

    def _build_empty(self):
        self.empty = ctk.CTkFrame(self, fg_color="transparent")
        ctk.CTkLabel(self.empty, text=tr("planner.detail.none", "Select a card"),
                     text_color=P["text"], font=self.font_l, anchor="w"
                     ).pack(fill="x", padx=14, pady=(8, 2))
        ctk.CTkLabel(
            self.empty, anchor="w", justify="left", wraplength=250,
            text=tr("planner.detail.none_hint",
                    "Click a card to edit its SAP fields here, or drag it to a "
                    "day and team.\n\nBadges show staged, SAP changed since load "
                    "and new. Ctrl+click selects several cards; press F1 for "
                    "the shortcuts."),
            text_color=P["muted"], font=self.font_s,
        ).pack(fill="x", padx=14)

    def _build_card(self):
        self.card = ctk.CTkFrame(self, fg_color="transparent")
        self.cover_frame = ctk.CTkFrame(self.card, fg_color="transparent")
        self.cover_frame.pack(fill="x", padx=14, pady=(6, 2))
        self.cover_canvas = tk.Canvas(
            self.cover_frame, height=84, bg=P["panel"],
            highlightthickness=0, bd=0)
        self.cover_canvas.pack(fill="x")
        self.cover_canvas.bind("<Configure>", lambda _e: self._draw_cover())

        head = ctk.CTkFrame(self.card, fg_color="transparent")
        head.pack(fill="x", padx=14, pady=(4, 0))
        self.order_label = ctk.CTkLabel(head, text="", anchor="w",
                                        text_color=P["muted"], font=self.font_s)
        self.order_label.pack(fill="x")
        self.title_label = ctk.CTkLabel(
            head, text="", anchor="w", justify="left", wraplength=250,
            text_color=P["text"], font=self.font_l)
        self.title_label.pack(fill="x", pady=(0, 3))
        self.chips = ctk.CTkFrame(head, fg_color="transparent", height=1)
        self.chips.pack(fill="x")
        self.chip_labels = {
            "staged": self._chip("staged"),
            "sap_changed": self._chip("sap_changed"),
            "sap_updated": self._chip("sap_updated"),
            "new": self._chip("new"),
            "draft": self._chip("draft"),
        }
        self.state_actions = ctk.CTkFrame(head, fg_color="transparent")
        self.new_btn = ctk.CTkButton(
            self.state_actions, text=tr("planner.detail.clear_new",
                                        "Dismiss"),
            height=20, width=80, corner_radius=6, fg_color=P["chip"],
            hover_color=P["chip_hover"], text_color=P["text"], font=self.font_xs,
            command=lambda: self._clear_flag("is_new"))
        self.conflict_label = ctk.CTkLabel(
            self.state_actions, text="", anchor="w", justify="left",
            wraplength=240, text_color=P["conflict"], font=self.font_xs)
        self.sap_action_box = ctk.CTkFrame(self.state_actions,
                                           fg_color="transparent")
        self.new_hint = ctk.CTkLabel(
            self.state_actions,
            text=tr("planner.detail.new_hint", "Added by the last reload."),
            anchor="w", justify="left", wraplength=240,
            text_color=P["muted"], font=self.font_xs)
        self.draft_hint = ctk.CTkLabel(
            self.state_actions,
            text=tr("planner.detail.draft_hint",
                    "Draft card \u2014 Send will create a new SAP order."),
            anchor="w", justify="left", wraplength=240,
            text_color=P["muted"], font=self.font_xs)
        self._tab_order: list[_FieldRow] = []
        self.core_holder = ctk.CTkFrame(self.card, fg_color="transparent")
        self.core_holder.pack(fill="x", padx=14, pady=(2, 0))
        for group in (("start_date",), ("stop_date",),
                      ("start_time", "stop_time"), ("team", "priority"),
                      ("ustatus", "title")):
            self._add_field_group(self.core_holder, group, padx=0, pady=(2, 0))

        foot = ctk.CTkFrame(self.card, fg_color="transparent")
        foot.pack(side="bottom", fill="x", padx=14, pady=(2, 8))
        self.clone_btn = ctk.CTkButton(
            foot, text=tr("planner.detail.clone", "Clone card"),
            height=30, corner_radius=8, fg_color=P["chip"],
            hover_color=P["chip_hover"], text_color=P["text"], font=self.font_s,
            command=lambda: self._task is not None
            and self._actions.on_clone(self._task))
        self.clone_btn.pack(fill="x", pady=(0, 4))
        self.discard_btn = ctk.CTkButton(
            foot, text=tr("planner.detail.discard", "Discard changes"),
            height=30, corner_radius=8, fg_color=P["chip"],
            hover_color=P["chip_hover"], text_color=P["text"], font=self.font_s,
            command=lambda: self._actions.on_revert(self._task, None))
        self.discard_btn.pack(fill="x")
        ctk.CTkLabel(foot, anchor="w", justify="left", wraplength=250,
                     text=tr("planner.detail.keys",
                             "Enter applies a field \u00b7 Esc returns to the board"),
                     text_color=P["faint"], font=self.font_xs
                     ).pack(fill="x", pady=(4, 0))

        self.scroll = ctk.CTkScrollableFrame(self.card, fg_color="transparent",
                                             corner_radius=0)
        self.scroll.pack(fill="both", expand=True, pady=(2, 0))
        self._add_field_group(self.scroll, ("rev", "floc"), padx=14,
                              pady=(4, 0))

        ctk.CTkLabel(self.scroll, anchor="w", font=self.font_xs,
                     text=tr("planner.detail.tech_section", "TECHNICIANS"),
                     text_color=P["muted"]).pack(fill="x", padx=14,
                                                 pady=(10, 0))
        self.tech_holder = ctk.CTkFrame(self.scroll, fg_color="transparent")
        self.tech_holder.pack(fill="x", padx=14, pady=(2, 0))
        ctk.CTkLabel(self.scroll, anchor="w", justify="left", wraplength=250,
                     text=tr("planner.detail.tech_hint",
                             "Click a name to assign it to this card."),
                     text_color=P["faint"], font=self.font_xs
                     ).pack(fill="x", padx=14, pady=(2, 0))

        self.board_info = ctk.CTkLabel(
            self.scroll, anchor="w", justify="left", wraplength=250,
            text_color=P["muted"], font=self.font_s)
        self.board_info.pack(fill="x", padx=14, pady=(10, 0))
        ctk.CTkLabel(self.scroll, anchor="w", justify="left", wraplength=250,
                     text=tr("planner.detail.board_only",
                             "Technicians and board order are board-only; SAP "
                             "gets the team."),
                     text_color=P["soft"], font=self.font_xs
                     ).pack(fill="x", padx=14, pady=(2, 0))

        ctk.CTkLabel(self.scroll, anchor="w", font=self.font_xs,
                     text=tr("planner.detail.gallery", "IMAGES"),
                     text_color=P["muted"]).pack(fill="x", padx=14, pady=(12, 0))
        self.att_holder = ctk.CTkFrame(self.scroll, fg_color="transparent")
        self.att_holder.pack(fill="x", padx=14, pady=(2, 0))
        ctk.CTkLabel(self.scroll, anchor="w", justify="left", wraplength=250,
                     text=tr("planner.att.sample",
                             "Sample states only. Attachments are not connected "
                             "to SAP yet."),
                     text_color=P["soft"], font=self.font_xs
                     ).pack(fill="x", padx=14, pady=(2, 6))

        ctk.CTkFrame(self.scroll, height=1, fg_color=P["border"]).pack(
            fill="x", padx=14, pady=(10, 0))
        ctk.CTkLabel(self.scroll, anchor="w", font=self.font_xs,
                     text=tr("planner.detail.description_section",
                             "DESCRIPTION"),
                     text_color=P["muted"]).pack(fill="x", padx=14,
                                                 pady=(8, 0))
        desc_holder = ctk.CTkFrame(self.scroll, fg_color="transparent")
        desc_holder.pack(fill="x", padx=14, pady=(2, 10))
        self._add_field_group(desc_holder, ("ltext",), padx=0, pady=(0, 0))

    def _add_field_group(self, parent, group, *, padx, pady=(4, 0)):
        holder = ctk.CTkFrame(parent, fg_color="transparent")
        holder.pack(fill="x", padx=padx, pady=pady)
        by_attr = model.FIELD_BY_ATTR
        for column, attr in enumerate(group):
            row = _FieldRow(self, holder, by_attr[attr])
            row.frame.grid(row=0, column=column, sticky="ew",
                           padx=(0 if column == 0 else 8, 0))
            holder.grid_columnconfigure(column, weight=1,
                                        uniform=str(id(holder)))
            if len(group) > 1:
                row.message.configure(wraplength=112)
            self.rows[attr] = row
            self._tab_order.append(row)
        return holder

    def _chip(self, state):
        soft = {
            "staged": (P["staged_soft"], P["staged_text"]),
            "sap_changed": (P["conflict_soft"], P["conflict"]),
            "sap_updated": (P["accent_soft"], P["accent"]),
            "new": (P["new_soft"], P["new"]),
            "draft": (P["accent_soft"], P["accent"]),
        }
        fill, text_colour = soft.get(state, (P["chip"], P["text"]))
        return ctk.CTkLabel(self.chips, text=state_text(state),
                            fg_color=fill, text_color=text_colour,
                            corner_radius=6, height=18, font=self.font_xs,
                            padx=6)

    def _build_multi(self):
        self.multi = ctk.CTkFrame(self, fg_color="transparent")
        self.multi_count = ctk.CTkLabel(self.multi, text="", anchor="w",
                                        text_color=P["text"], font=self.font_l)
        self.multi_count.pack(fill="x", padx=14, pady=(8, 2))
        ctk.CTkLabel(self.multi, anchor="w", justify="left", wraplength=250,
                     text=tr("planner.multi.hint",
                             "Changes apply to every selected card. Drag one of "
                             "them to move the whole selection."),
                     text_color=P["muted"], font=self.font_s
                     ).pack(fill="x", padx=14)
        vocab = self._vocab
        ctk.CTkLabel(self.multi, text=tr("planner.multi.priority", "Priority"),
                     anchor="w", text_color=P["muted"], font=self.font_s
                     ).pack(fill="x", padx=14, pady=(12, 2))
        self.multi_priority = ctk.CTkSegmentedButton(
            self.multi, values=list(vocab.prior), font=self.font_s,
            command=lambda value: self._actions.on_bulk("priority", value))
        self.multi_priority.pack(fill="x", padx=14)
        ctk.CTkLabel(self.multi, text=tr("planner.multi.team", "Move to team"),
                     anchor="w", text_color=P["muted"], font=self.font_s
                     ).pack(fill="x", padx=14, pady=(12, 2))
        self.multi_team = ctk.CTkComboBox(
            self.multi, values=list(vocab.wp), state="readonly", height=28,
            font=self.font_m, dropdown_font=self.font_m, fg_color=P["panel"],
            border_color=P["border"], button_color=P["chip_hover"],
            text_color=P["text"], dropdown_fg_color=P["panel"],
            dropdown_text_color=P["text"],
            command=lambda value: self._actions.on_bulk("team", value))
        self.multi_team.set("")
        self.multi_team.pack(fill="x", padx=14)
        shift = ctk.CTkFrame(self.multi, fg_color="transparent")
        shift.pack(fill="x", padx=14, pady=(12, 0))
        for text, key in ((tr("planner.multi.earlier", "\u2039 Day"), "day-"),
                          (tr("planner.multi.later", "Day \u203a"), "day+")):
            ctk.CTkButton(shift, text=text, height=28, corner_radius=8,
                          fg_color=P["chip"], hover_color=P["chip_hover"],
                          text_color=P["text"], font=self.font_s,
                          command=lambda k=key: self._actions.on_bulk(k, "")
                          ).pack(side="left", expand=True, fill="x", padx=2)
        for text, key in ((tr("planner.multi.backlog", "Move to backlog"), "backlog"),
                          (tr("planner.detail.discard", "Discard changes"), "revert"),
                          (tr("planner.multi.clear", "Clear selection"), "clear")):
            ctk.CTkButton(self.multi, text=text, height=28, corner_radius=8,
                          fg_color=P["chip"], hover_color=P["chip_hover"],
                          text_color=P["text"], font=self.font_s,
                          command=lambda k=key: self._actions.on_bulk(k, "")
                          ).pack(fill="x", padx=14, pady=(8, 0))

    def _show_view(self, name: str) -> None:
        for view in (self.empty, self.card, self.multi):
            view.pack_forget()
        {"empty": self.empty, "card": self.card, "multi": self.multi}[name].pack(
            fill="both", expand=True)
        self._view = name

    # ---- public API ---------------------------------------------------------

    @property
    def task_id(self) -> int | None:
        return self._task["id"] if self._task else None

    def show(self, task: dict | None, count: int = 1) -> None:
        """Show ``task`` (or the bulk bar when ``count`` > 1, or the empty hint)."""
        self.commit_pending()
        self._task = task if count <= 1 else None
        if count > 1:
            self.multi_count.configure(text=tr(
                "planner.multi.count", "{count} cards selected", count=count))
            self.multi_priority.set("")
            self.multi_team.configure(values=list(self._vocab_provider().wp))
            self.multi_team.set("")
            self._show_view("multi")
        elif task is None:
            self._show_view("empty")
        else:
            self._vocab = self._vocab_provider()
            self._show_view("card")
            self.refresh()
            self.after_idle(self._scroll_top)

    def _scroll_top(self) -> None:
        """Reset the form scroll (a stale yview leaves a blank gap)."""
        try:
            self.update_idletasks()
            self.scroll._parent_canvas.yview_moveto(0)
        except Exception:
            pass

    def refresh(self) -> None:
        """Re-read the current card into every field."""
        task = self._task
        if task is None or self._view != "card":
            return
        self._busy = True
        try:
            self._fill(task)
        finally:
            self._busy = False

    def focus_first(self) -> None:
        if self._view != "card":
            return
        row = self.rows["start_date"]
        row.widget.focus_set()
        try:
            row.widget.select_range(0, "end")
        except Exception:
            pass

    def focus_field(self, attr: str) -> None:
        if self._view != "card":
            return
        row = self.rows.get(attr)
        if row is None:
            self.focus_first()
            return
        row.widget.focus_set()
        try:
            row.widget.select_range(0, "end")
        except Exception:
            pass

    def commit_pending(self) -> None:
        """Apply any valid text still sitting in a field (before a selection
        change, so the edit lands on the card it was typed for)."""
        if self._task is None or self._view != "card" or self._busy:
            return
        for row in self.rows.values():
            if row.get_text() != row.shown:
                self.commit(row)
                if self._task is None:
                    return

    # ---- filling ------------------------------------------------------------

    def _fill(self, task: dict) -> None:
        vocab = self._vocab
        label = card_order(task)
        if task.get("is_draft") and task.get("source_order"):
            label += " " + tr("planner.detail.from_order", "from {order}",
                              order=task["source_order"])
        self.order_label.configure(text=label)
        self.title_label.configure(text=task["title"])
        self._fill_state(task)
        known = task.get("known") or {}
        for attr, row in self.rows.items():
            spec = row.spec
            if spec.kind in ("select", "combo"):
                listed = list(vocab.options(spec.options))
                current = str(task.get(attr) or "")
                if current and current not in listed:
                    listed.insert(0, current)
                row.set_values(listed)
            row.set_text(model.display_value(attr, task.get(attr)))
            row.set_state()
            if spec.max_length:
                row.set_counter(f"{len(row.shown)}/{spec.max_length}")
            if attr in known and not model._same(attr, task.get(attr), known[attr]):
                was = model.display_value(attr, known[attr]) or UNPLANNED_DASH
                row.set_was(was if len(was) <= 18 else was[:17] + "\u2026")
            else:
                row.set_was(None)
        self._fill_weekdays(task)
        self._fill_technicians(task)
        if self._actions.is_general(task) and task.get("start_date"):
            self.rows["team"].set_state(warning=tr(
                "planner.detail.general_team",
                "General backlog team: pick a team lane to plan it"))
        if task["rev"] and vocab.rev_from_register and task["rev"] not in vocab.rev:
            self.rows["rev"].set_state(warning=tr(
                "planner.err.rev_not_in_register",
                "Not in this week's register"))
        bits = [
            tr("planner.detail.board_order", "Board order: {n}",
               n=task.get("rank", 0) + 1),
            tr("planner.detail.technicians", "Technicians: {names}",
               names=", ".join(task["techs"]) or tr("planner.detail.none_tech", "none")),
        ]
        self.board_info.configure(text="\n".join(bits))
        self._fill_attachments(task)
        self._draw_cover()
        changed = len(model.changes(task))
        self.discard_btn.configure(
            text=(tr("planner.detail.discard_n", "Discard changes ({count})",
                     count=changed) if changed
                  else tr("planner.detail.discard", "Discard changes")),
            state="normal" if changed else "disabled")

    def _fill_weekdays(self, task: dict) -> None:
        for attr in model.DATE_ATTRS:
            row = self.rows[attr]
            day = task.get(attr)
            row.weekday.configure(text=weekday_label(day) if day else "")
            if day is not None and not model.is_workday(day):
                row.set_state(warning=message_text(model.Message("weekend")))

    def _small_action_button(self, parent, text, command, *,
                             primary=False, width=74):
        return ctk.CTkButton(
            parent, text=text, command=command, height=22, width=width,
            corner_radius=6, font=self.font_xs,
            fg_color=P["accent"] if primary else P["chip"],
            hover_color=P["accent_hover"] if primary else P["chip_hover"],
            text_color="#ffffff" if primary else P["text"])

    def _clear_sap_actions(self) -> None:
        for child in self.sap_action_box.winfo_children():
            child.destroy()
        self.sap_action_box.pack_forget()

    @staticmethod
    def _short_cell(value: str, limit: int = 16) -> str:
        text = str(value or "")
        if len(text) <= limit:
            return text
        return text[:max(1, limit - 1)].rstrip() + "\u2026"

    def _toggle_sap_callout(self) -> None:
        self._sap_callout_open = not self._sap_callout_open
        self.refresh()

    def _build_sync_actions(self, task: dict,
                            fields: dict[str, dict]) -> None:
        ordered = [attr for attr in model.EDITABLE_ATTRS
                   if isinstance(fields.get(attr), dict)]
        if not ordered:
            return
        box = self.sap_action_box
        self.sap_action_box.pack(fill="x", pady=(0, 2))
        callout = ctk.CTkFrame(
            box, fg_color=P["accent_soft"], corner_radius=8,
            border_width=1, border_color=P["accent"])
        callout.pack(fill="x", pady=(0, 2))
        head = ctk.CTkFrame(callout, fg_color="transparent")
        head.pack(fill="x", padx=8, pady=(6, 0))
        count = len(ordered)
        title = (tr("planner.detail.sap_callout_one",
                    "Changed in SAP \u00b7 1 field")
                 if count == 1 else tr(
                     "planner.detail.sap_callout_many",
                     "Changed in SAP \u00b7 {count} fields", count=count))
        ctk.CTkLabel(
            head, text=title, anchor="w", justify="left", wraplength=162,
            text_color=P["accent"], font=self.font_xs
        ).pack(side="left", fill="x", expand=True)
        toggle_text = (
            tr("planner.detail.sap_view_short", "View") if not
            self._sap_callout_open else
            tr("planner.detail.sap_hide_short", "Hide"))
        toggle_text += " \u25b4" if self._sap_callout_open else " \u25be"
        self._small_action_button(
            head, toggle_text, self._toggle_sap_callout, width=58,
        ).pack(side="right", padx=(4, 0))
        restorable = [fields[attr] for attr in ordered]
        raw_ats = [str(entry.get("at") or "").strip()
                   for entry in restorable if entry.get("at")]
        replaced = sum(1 for entry in restorable if entry.get("had_local"))
        meta = []
        if raw_ats:
            meta.append(sync_time_text(max(raw_ats)))
        if replaced:
            meta.append(
                tr("planner.detail.sap_callout_replaced_one",
                   "1 planned value replaced") if replaced == 1 else tr(
                    "planner.detail.sap_callout_replaced_many",
                    "{count} planned values replaced", count=replaced))
        if meta:
            ctk.CTkLabel(
                callout, text=" \u00b7 ".join(meta), anchor="w",
                justify="left", wraplength=236,
                text_color=P["conflict"] if replaced else P["muted"],
                font=self.font_meta,
            ).pack(fill="x", padx=8, pady=(1, 4 if not self._sap_callout_open
                                            else 2))
        if not self._sap_callout_open:
            return
        table = ctk.CTkFrame(callout, fg_color=P["panel"], corner_radius=6)
        table.pack(fill="x", padx=8, pady=(0, 4))
        table.grid_columnconfigure(0, weight=1, minsize=96)
        table.grid_columnconfigure(1, minsize=56)
        table.grid_columnconfigure(2, minsize=56)
        table.grid_columnconfigure(3, minsize=26)
        for col, text in (
                (0, tr("planner.detail.sap_col_field", "Field")),
                (1, tr("planner.detail.sap_col_now", "SAP now")),
                (2, tr("planner.detail.sap_col_yours", "Yours"))):
            ctk.CTkLabel(
                table, text=text, anchor="w", text_color=P["muted"],
                font=self.font_meta_bold
            ).grid(row=0, column=col, sticky="w",
                   padx=(6 if col == 0 else 2, 2), pady=(4, 3))
        tk.Frame(table, height=1, bg=P["card_border"]).grid(
            row=1, column=0, columnspan=4, sticky="ew", padx=6)
        known = task.get("known") or {}
        for row_offset, attr in enumerate(ordered):
            row_index = 2 + row_offset * 2
            entry = fields[attr]
            spec = model.FIELD_BY_ATTR.get(attr)
            label = field_label(spec) if spec else attr
            cell = ctk.CTkFrame(table, fg_color="transparent")
            cell.grid(row=row_index, column=0, sticky="w", padx=(6, 2),
                      pady=3)
            ctk.CTkLabel(
                cell, text=label, anchor="w", justify="left", wraplength=92,
                text_color=P["text"], font=self.font_xs
            ).pack(anchor="w")
            when = sync_time_text(entry.get("at"))
            if when:
                ctk.CTkLabel(
                    cell, text=when, anchor="w", text_color=P["muted"],
                    font=self.font_meta
                ).pack(anchor="w")
            now = (model.display_value(attr, known.get(attr))
                   or UNPLANNED_DASH)
            ctk.CTkLabel(
                table, text=self._short_cell(now, 10), anchor="w", width=54,
                text_color=P["text"], font=self.font_meta
            ).grid(row=row_index, column=1, sticky="nw", padx=2, pady=(5, 3))
            had_local = bool(entry.get("had_local"))
            yours = (model.display_value(attr, entry.get("board"))
                     or UNPLANNED_DASH) if had_local else UNPLANNED_DASH
            ctk.CTkLabel(
                table, text=self._short_cell(yours, 10), anchor="w", width=54,
                text_color=P["conflict"] if had_local else P["faint"],
                font=self.font_meta
            ).grid(row=row_index, column=2, sticky="nw", padx=2, pady=(5, 3))
            ctk.CTkButton(
                table, text="\u21ba", width=24, height=20, corner_radius=5,
                font=self.font_symbol, fg_color=P["chip"],
                hover_color=P["chip_hover"], text_color=P["text"],
                command=lambda t=task, a=attr:
                self._actions.on_restore_sync(t, [a]),
            ).grid(row=row_index, column=3, sticky="e", padx=(2, 6), pady=3)
            if row_offset < len(ordered) - 1:
                tk.Frame(table, height=1, bg=P["card_border"]).grid(
                    row=row_index + 1, column=0, columnspan=4, sticky="ew",
                    padx=6)
        self._small_action_button(
            callout, tr("planner.detail.restore_all",
                        "Restore pre-sync values"),
            lambda t=task: self._actions.on_restore_sync(t, None),
            primary=True, width=180,
        ).pack(anchor="w", padx=8, pady=(0, 6))

    def _build_pending_actions(self, task: dict,
                               pending: dict[str, dict]) -> None:
        box = self.sap_action_box
        for attr in model.EDITABLE_ATTRS:
            entry = pending.get(attr)
            if not isinstance(entry, dict):
                continue
            spec = model.FIELD_BY_ATTR.get(attr)
            label = field_label(spec) if spec else attr
            was = model.display_value(attr, entry.get("known")) or UNPLANNED_DASH
            now = model.display_value(attr, entry.get("sap")) or UNPLANNED_DASH
            text = f"{label}: {was} \u2192 {now}"
            mine = model.display_value(attr, task.get(attr)) or UNPLANNED_DASH
            if not model._same(attr, task.get(attr), entry.get("known")):
                text += " \u00b7 " + tr(
                    "planner.detail.sap_your_value", "yours: {value}",
                    value=mine)
            ctk.CTkLabel(
                box, text=text, anchor="w", justify="left", wraplength=240,
                text_color=P["text"], font=self.font_xs
            ).pack(fill="x", pady=1)
        box.pack(fill="x", pady=(0, 2))
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(fill="x", pady=(3, 2))
        self._small_action_button(
            row, tr("planner.detail.use_sap", "Use SAP values"),
            lambda t=task: self._actions.on_resolve_conflict(t, "use_sap"),
            primary=True,
        ).pack(side="left")
        self._small_action_button(
            row, tr("planner.detail.keep_mine", "Keep my values"),
            lambda t=task: self._actions.on_resolve_conflict(t, "keep_mine"),
        ).pack(side="left", padx=(4, 0))

    def _fill_state(self, task: dict) -> None:
        task_id = task.get("id")
        if task_id != self._sap_callout_task:
            self._sap_callout_task = task_id
            self._sap_callout_open = False
        for chip in self.chip_labels.values():
            chip.pack_forget()
        sync_fields = (task.get("sap_sync") or {}).get("fields") or {}
        if not sync_fields:
            self._sap_callout_open = False
        pending = task.get("sap_pending") or {}
        flags = (("draft", bool(task.get("is_draft"))),
                 ("staged", bool(task.get("dirty"))),
                 ("sap_changed", bool(task.get("sap_conflict"))),
                 ("sap_updated", bool(sync_fields)),
                 ("new", bool(task.get("is_new"))))
        for state, on in flags:
            if on:
                self.chip_labels[state].pack(side="left", padx=(0, 4))
        self.conflict_label.pack_forget()
        self.new_hint.pack_forget()
        self.draft_hint.pack_forget()
        self.new_btn.pack_forget()
        self.state_actions.pack_forget()
        self._clear_sap_actions()
        if (task.get("sap_conflict") or sync_fields or pending
                or task.get("is_new") or task.get("is_draft")):
            self.state_actions.pack(fill="x", pady=(4, 0))
            if task.get("is_draft"):
                self.draft_hint.pack(fill="x", pady=(0, 3))
            if pending:
                self.conflict_label.configure(text=tr(
                    "planner.detail.sap_pending_title",
                    "SAP changed these fields. Choose which values to keep."),
                    text_color=P["conflict"])
                self.conflict_label.pack(fill="x", pady=(0, 3))
                self._build_pending_actions(task, pending)
            elif task.get("sap_conflict"):
                self.conflict_label.configure(text=tr(
                    "planner.detail.sap_changed",
                    "SAP changed silently: {field} {was} \u2192 {value}. "
                    "Your board value is written on Send.",
                    field=task.get("sap_field") or "?",
                    was=task.get("sap_was") or "?",
                    value=task.get("sap_value") or "?"),
                    text_color=P["conflict"])
                self.conflict_label.pack(fill="x", pady=(0, 3))
            if sync_fields:
                self._build_sync_actions(task, sync_fields)
            if task.get("is_new"):
                self.new_hint.pack(fill="x", pady=(0, 3))
                self.new_btn.pack(anchor="w", pady=(0, 2))

    def _fill_technicians(self, task: dict) -> None:
        holder = self.tech_holder
        for child in holder.winfo_children():
            child.destroy()
        names = list(self._actions.technicians(task["team"]))
        if not names:
            ctk.CTkLabel(
                holder, anchor="w",
                text=tr("planner.detail.team_techs_empty",
                        "No technicians in this team"),
                text_color=P["faint"], font=self.font_s,
            ).pack(fill="x")
            return
        assigned = {name.casefold() for name in task.get("techs") or []}
        for col in range(2):
            holder.grid_columnconfigure(col, weight=1, uniform="techs")
        for index, name in enumerate(names):
            chosen = name.casefold() in assigned
            ctk.CTkButton(
                holder, text=("\u2713 " + name) if chosen else name,
                height=24, corner_radius=6, font=self.font_s,
                fg_color=P["accent"] if chosen else P["chip"],
                hover_color=P["accent_hover"] if chosen else P["chip_hover"],
                text_color="#ffffff" if chosen else P["text"],
                command=lambda n=name, t=task:
                    self._actions.on_toggle_tech(t, n),
            ).grid(row=index // 2, column=index % 2, sticky="ew",
                   padx=(0 if index % 2 == 0 else 4, 0), pady=2)

    def _draw_cover(self) -> None:
        canvas = getattr(self, "cover_canvas", None)
        task = self._task
        if canvas is None or task is None:
            return
        try:
            canvas.delete("all")
            width = max(canvas.winfo_width(), 40)
            height = max(canvas.winfo_height(), 40)
        except Exception:
            return
        _round_shape(canvas, 0, 0, width, height, 8,
                     fill=P["lane_alt"], outline=P["card_border"])
        item = model.first_image_attachment(task)
        if item is None:
            _draw_picture_icon(canvas, width * 0.34, 10, width * 0.32,
                               height - 24, P["chip_hover"], P["scroll"])
            canvas.create_text(width / 2, height - 10,
                               text=tr("planner.card.no_image", "No image"),
                               anchor="center", fill=P["faint"],
                               font=("Segoe UI", 7))
            return
        state = str(item.get("state") or "synced")
        colour = ui_styles.PLANNER_ATTACHMENT.get(state, P["soft"])
        _draw_picture_icon(canvas, width * 0.2, 10, width * 0.6,
                           height - 24, P["scroll"], P["warn"])
        canvas.create_text(
            width - 10, 8,
            text="\u25cf " + attachment_state_text(state),
            anchor="ne", fill=colour, font=("Segoe UI", 7, "bold"))
        name = str(item.get("name") or "image")
        if len(name) > 36:
            name = name[:35] + "\u2026"
        canvas.create_text(10, height - 10, text=name, anchor="sw",
                           fill=P["title"], font=("Segoe UI", 8, "bold"))

    def _draw_gallery_thumb(self, canvas, item: dict, state_colour: str) -> None:
        try:
            canvas.delete("all")
            width = max(canvas.winfo_width(), 40)
            height = max(canvas.winfo_height(), 30)
        except Exception:
            return
        canvas.create_rectangle(0, 0, width, height,
                                fill=P["lane_alt"], outline="")
        name = str(item.get("name") or "").lower()
        if name.endswith(model.IMAGE_EXTENSIONS):
            _draw_picture_icon(canvas, width * 0.25, height * 0.14,
                               width * 0.5, height * 0.66,
                               P["scroll"], P["warn"])
        else:
            left, top = width / 2 - 10, height / 2 - 13
            right, bottom = width / 2 + 10, height / 2 + 13
            canvas.create_rectangle(left, top, right, bottom,
                                    fill=P["panel"], outline=P["soft"])
            for row in range(3):
                y = top + 6 + row * 5
                canvas.create_line(left + 4, y, right - 4, y, fill=P["soft"])
        canvas.create_oval(width - 13, 6, width - 5, 14,
                           fill=state_colour, outline=P["panel"])

    def _fill_attachments(self, task: dict) -> None:
        items = task.get("attachments") or []
        signature = (task["id"], tuple((a["name"], a["state"]) for a in items))
        if signature == self._att_signature:
            return
        self._att_signature = signature
        holder = self.att_holder
        for child in holder.winfo_children():
            child.destroy()
        if not items:
            ctk.CTkLabel(holder, text=tr("planner.att.none", "No attachments"),
                         anchor="w", text_color=P["faint"], font=self.font_s
                         ).pack(fill="x")
            return
        cols = 2 if len(items) > 1 else 1
        for col in range(cols):
            holder.grid_columnconfigure(col, weight=1, uniform="gallery")
        for index, item in enumerate(items):
            colour = ui_styles.PLANNER_ATTACHMENT.get(item["state"], P["soft"])
            tile = ctk.CTkFrame(holder, fg_color=P["lane_alt"], corner_radius=6,
                                border_width=1, border_color=P["card_border"])
            tile.grid(row=index // cols, column=index % cols, sticky="nsew",
                      padx=(0 if index % cols == 0 else 4, 0), pady=2)
            thumb = tk.Canvas(tile, height=58, bg=P["lane_alt"],
                              highlightthickness=0, bd=0)
            thumb.pack(fill="x", padx=4, pady=(4, 2))
            thumb.bind("<Configure>",
                       lambda _e, c=thumb, it=item, col=colour:
                           self._draw_gallery_thumb(c, it, col))
            ctk.CTkLabel(tile, text=item["name"], anchor="w", justify="left",
                         wraplength=100 if cols > 1 else 230,
                         text_color=P["text"], font=self.font_s
                         ).pack(fill="x", padx=6)
            state_row = ctk.CTkFrame(tile, fg_color="transparent")
            state_row.pack(fill="x", padx=6, pady=(0, 4))
            ctk.CTkLabel(state_row, text="\u25cf", width=12,
                         text_color=colour, font=self.font_xs
                         ).pack(side="left")
            ctk.CTkLabel(state_row, text=attachment_state_text(item["state"]),
                         anchor="w", text_color=colour, font=self.font_xs
                         ).pack(side="left", padx=(0, 4))

    # ---- editing ------------------------------------------------------------

    def live_validate(self, row: _FieldRow) -> None:
        """Show an error/warning for the text as it is typed (nothing staged)."""
        if self._task is None or self._busy:
            return
        text = row.get_text()
        if row.spec.max_length:
            row.set_counter(f"{len(text.strip())}/{row.spec.max_length}")
        check = model.check_value(self._task, row.spec.attr, text, self._vocab)
        row.set_state(
            error=message_text(check.error) if check.error else "",
            warning=message_text(check.warning) if check.warning else "")

    def commit(self, row: _FieldRow) -> None:
        """Stage the field's text on the card when it changed and is valid."""
        if self._task is None or self._busy or self._view != "card":
            return
        text = row.get_text()
        if text == row.shown:
            return
        check = self._actions.on_commit(self._task, row.spec.attr, text)
        if check.error is not None:
            row.set_state(error=message_text(check.error))
            return
        self.refresh()
        if check.warning is not None:
            self.rows[row.spec.attr].set_state(warning=message_text(check.warning))

    def revert_field(self, row: _FieldRow) -> None:
        if self._task is not None:
            self._actions.on_revert(self._task, [row.spec.attr])

    def step_date(self, row: _FieldRow, step: int) -> None:
        if self._task is None:
            return
        current = self._task.get(row.spec.attr)
        if current is None:
            current = self._actions.today()
            step = 0
        target = current + timedelta(days=step) if step else current
        row.widget.delete(0, "end")
        row.widget.insert(0, model.format_date(target))
        self.commit(row)

    def step_time(self, row: _FieldRow, step: int) -> None:
        if self._task is None:
            return
        attr = row.spec.attr
        current = model.time_minutes(self._task.get(attr),
                                     model.time_minutes(model.DAY_START_TIME))
        minutes = max(0, min(model.DAY_MINUTES,
                             current + step * model.TIME_SNAP_MIN))
        if attr == "start_time" and minutes >= model.DAY_MINUTES:
            minutes = model.DAY_MINUTES - model.TIME_SNAP_MIN
        row.widget.delete(0, "end")
        row.widget.insert(0, model.minutes_time(minutes))
        self.commit(row)

    def cycle(self, row: _FieldRow, step: int) -> None:
        if not row.values:
            return
        current = row.get_text()
        index = row.values.index(current) if current in row.values else -1
        row.set_text(row.values[(index + step) % len(row.values)])
        row.shown = current  # so commit sees a change
        self.commit(row)

    def escape(self, row: _FieldRow) -> str:
        """Put the field back as it was and hand focus back to the board."""
        if self._task is not None:
            row.set_text(model.display_value(row.spec.attr,
                                             self._task.get(row.spec.attr)))
            row.set_state()
        self._actions.on_escape()
        return "break"

    def _clear_flag(self, flag: str) -> None:
        if self._task is not None:
            self._actions.on_clear_flag(self._task, flag)

    # ---- focus / scrolling --------------------------------------------------

    def focus_next(self, row: _FieldRow, step: int) -> str:
        order = self._tab_order
        index = order.index(row)
        target = order[(index + step) % len(order)]
        target.focus_widget.focus_set()
        return "break"

    def reveal(self, widget) -> None:
        """Scroll the form so a focused row is fully visible."""
        canvas = getattr(self.scroll, "_parent_canvas", None)
        if canvas is None:
            return
        try:
            self.scroll.update_idletasks()
            top = widget.winfo_rooty() - self.scroll.winfo_rooty()
            bottom = top + widget.winfo_height()
            content = max(1, self.scroll.winfo_height())
            view_top = canvas.canvasy(0)
            view_h = canvas.winfo_height()
            if top < view_top:
                canvas.yview_moveto(max(0.0, (top - 6) / content))
            elif bottom > view_top + view_h:
                canvas.yview_moveto(min(1.0, (bottom - view_h + 6) / content))
        except tk.TclError:
            pass
