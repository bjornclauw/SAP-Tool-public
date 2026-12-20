"""Planner board -- the Command Planner day x team surface.

Lifted from prototype variant D (see
``work/planner-tool/prototype/prototype_planner_ctk.py``). The Canvas drawing,
geometry, drag/resize, drop preview, general-backlog rail, collapsed lanes and
Week/Day modes are carried over and now run on real planned start/stop dates
(``tools/planner_model.py``). The board is also the host of the editable
detail panel (``ui/planner_detail.py``): every edit, inline or from the panel,
goes through the model so staged/known-good state stays in one place.

SAP loading and Send Changes are still placeholders owned by the tool window
(``on_send`` / ``on_reload``); persistence is the window's job too -- the board
just reports ``on_state_change`` and hands over ``export_state()``.
"""

from __future__ import annotations

import math
import tkinter as tk
import tkinter.font as tkfont
from collections.abc import Callable, Iterable, Mapping
from datetime import date, timedelta
from tkinter import messagebox
from typing import Any

import customtkinter as ctk

from tools import planner_model as model
from tools.planner_data import PLANNER_TEAMS
from tools.planner_model import normalise_tasks  # noqa: F401  (public name)
from ui import planner_board_input as board_input
from ui import planner_board_paint as board_paint
from ui import planner_board_popovers as board_popovers
from ui import planner_roster, ui_styles
from ui.planner_detail import (
    PanelActions,
    PlannerDetailPanel,
    state_text,
    tr,
    weekday_label,
)

# Keep CustomTkinter from switching the process to per-monitor DPI awareness
# when it creates a popup: Tk 8.6 cannot rescale on DPI changes, so that would
# resize every window (the docked toolbar included) on a monitor move.
ctk.deactivate_automatic_dpi_awareness()

P = ui_styles.PLANNER_COLORS
PRIORITY_BY_CODE = ui_styles.PLANNER_PRIORITY
LIGHT_BG = P["bg"]
LIGHT_PANEL = P["panel"]
LIGHT_BORDER = P["border"]
LIGHT_TEXT = P["text"]
LIGHT_MUTED = P["muted"]

ALL = "\x00all"   # internal sentinel for "no filter" in option menus


class PlannerBoard(ctk.CTkFrame):
    """Day columns x team swimlanes with a general-backlog rail and a
    collapsible, editable detail panel."""

    D_GUTTER = 164
    D_GUTTER_COMPACT = 132
    D_BACKLOG = 148
    D_BACKLOG_COMPACT = 124
    D_BACKLOG_FOLDED = 40
    D_HEADER = 56
    D_LANE_PAD = 10
    D_LANE_COLLAPSED = 56
    D_CAP = 3
    D_DAY_CAP = 8
    D_CARD_H = 56
    D_CARD_H_COMFORT = 84
    D_DAY_CARD_H = 112
    D_ROW = D_CARD_H + 6
    D_ROW_COMFORT = D_CARD_H_COMFORT + 6
    D_ROW_DAY = D_DAY_CARD_H + 6
    D_DAY_MIN = 144
    D_DAY_MIN_COMPACT = 128
    D_DAY_MIN_ROOMY = 176
    D_DAY_MIN_SINGLE = 220
    D_COMPACT_BELOW = 900        # canvas px: tighter gutter/backlog/day columns
    D_RAIL_HEADER = 54
    D_RAIL_CARD_H = 64
    D_RAIL_SLOT = 70
    D_RAIL_OPEN_W = 278
    D_RAIL_CLOSED_W = 44
    D_PANEL_MIN = 300
    D_PANEL_MAX = 360
    D_PANEL_BAR_W = 40
    D_PANEL_NARROW_BELOW = 1280  # window px: details start collapsed
    D_TOOLBAR_COMPACT_BELOW = 1320

    def __init__(self, master, tasks: Iterable[dict] | None = None,
                 general_workplaces: Iterable[str] | None = None,
                 on_send: Callable[[], None] | None = None,
                 on_reload: Callable[[], None] | None = None,
                 on_state_change: Callable[[], None] | None = None,
                 ui_state: dict | None = None,
                 today: date | None = None,
                 vocabulary: model.Vocabulary | None = None,
                 confirm: Callable[[str, str], bool] | None = None,
                 technicians: Mapping[str, Iterable[str]] | None = None):
        super().__init__(master, fg_color=LIGHT_BG, corner_radius=0)
        ui_state = ui_state if isinstance(ui_state, dict) else {}
        self._on_send = on_send
        self._on_reload = on_reload
        self._on_state_change = on_state_change
        self._vocab_static = vocabulary
        self._confirm = confirm or self._ask_confirm
        self._today = today or date.today()
        self._d_week = model.workweek_start(self._today)
        self._d_day = model.default_day(self._today)
        self._d_mode = "day" if ui_state.get("mode") == "day" else "week"
        self._d_day_24h = bool(ui_state.get("day_24h"))
        self._d_day_drag: dict | None = None
        self._d_day_range: tuple[int, int] = (0, 1440) if self._d_day_24h else (360, 1080)
        self._d_tech_pin: str | None = None
        self._d_tech_hover: str | None = None
        saved_week = model.coerce_date(ui_state.get("week_start"))
        saved_day = model.coerce_date(ui_state.get("day"))
        if saved_day is not None and model.is_workday(saved_day):
            self._d_day = saved_day
        if self._d_mode == "day":
            self._d_week = model.workweek_start(self._d_day)
        elif saved_week is not None:
            self._d_week = saved_week - timedelta(days=saved_week.weekday())
        self.planner_tasks = model.normalise_tasks(tasks,
                                                   week_start=self._d_week)
        self._d_roster = model.roster_for_cards(self.planner_tasks, technicians)
        self._d_roster_editor: dict | None = None
        self._d_density = ("compact" if ui_state.get("density") == "compact"
                           else "comfort")
        self._d_general = set(general_workplaces or ("WP-G",))
        self._d_selected: int | None = None
        self._d_selection: list[int] = []
        self._d_preview = []
        self._d_backlog_folded = bool(ui_state.get("backlog_folded"))
        self._d_rail_open = bool(ui_state.get("rail_open"))
        pref = ui_state.get("panel_collapsed")
        self._panel_pref: bool | None = pref if isinstance(pref, bool) else None
        self._d_collapsed = {str(t) for t in ui_state.get("collapsed_lanes", [])
                             if isinstance(t, str)}
        self._d_redraw_job = None
        self._d_initial_redraw = None
        self._d_rail_offset = 0
        self._d_rail_maxoff = 0
        self._d_rail_hits = []
        self._d_rail_overlay = []
        self._d_offset = 0
        self._d_maxoff = 0
        self._d_xoffset = 0
        self._d_maxxoff = 0
        self._filters = model.Filters()
        self._d_drag = None
        self._d_preview_tasks: list[dict] | None = None
        self._d_preview_info: dict | None = None
        self._d_ghost_map: dict = {}
        self._d_hits = []
        self._d_ghost = []
        self._d_layouts: dict | None = None
        self._d_compact = False
        self._d_toolbar_compact = False
        self._d_panel_shown: bool | None = None
        self._d_alive = True
        self._d_canvas = None
        self._d_send_btn = None
        self._d_menu_cache: dict[str, tuple] = {}
        self._d_state_labels: dict[str, str] = {}
        self._d_popovers: list = []

        self.font_xxl = ctk.CTkFont("Segoe UI", 19, "bold")
        self.font_l = ctk.CTkFont("Segoe UI", 13, "bold")
        self.font_m = ctk.CTkFont("Segoe UI", 12)
        self.font_s = ctk.CTkFont("Segoe UI", 11)
        self.font_xs = ctk.CTkFont("Segoe UI", 10, "bold")
        self._d_font_bold = tkfont.Font(family="Segoe UI", size=9,
                                        weight="bold")
        self._d_font_small = tkfont.Font(family="Segoe UI", size=6)
        self._d_font_title = tkfont.Font(family="Segoe UI", size=8)
        self._d_font_tiny = tkfont.Font(family="Segoe UI", size=7,
                                        weight="bold")
        self._d_font_badge_small = tkfont.Font(family="Segoe UI", size=6,
                                               weight="bold")
        self._d_font_order_compact = tkfont.Font(family="Segoe UI", size=8,
                                                 weight="bold")
        self._d_font_order_comfort = tkfont.Font(family="Segoe UI", size=10,
                                                 weight="bold")
        self._d_font_floc_compact = tkfont.Font(family="Segoe UI", size=6)
        self._d_font_floc_comfort = tkfont.Font(family="Segoe UI", size=7)
        self._d_font_week_title_comfort = tkfont.Font(family="Segoe UI", size=9)
        self._d_font_day_order = tkfont.Font(family="Segoe UI", size=12,
                                             weight="bold")
        self._d_font_day_floc = tkfont.Font(family="Segoe UI", size=8)
        self._d_font_day_title = tkfont.Font(family="Segoe UI", size=11,
                                             weight="bold")
        self._d_font_day_meta = tkfont.Font(family="Segoe UI", size=8)

        self.stage = ctk.CTkFrame(self, fg_color="transparent")
        self.stage.pack(fill="both", expand=True)
        self._build()

    # ---- model access ----------------------------------------------------------

    def _d_vocab(self) -> model.Vocabulary:
        return self._vocab_static or model.load_vocabulary()

    def _d_task(self, task_id):
        for task in self.planner_tasks:
            if task["id"] == task_id:
                return task
        return None

    def replace_tasks(self, tasks: Iterable[dict]) -> None:
        """Replace all cards after a SAP load; keep local roster names."""
        self.planner_tasks = model.normalise_tasks(tasks,
                                                   week_start=self._d_week)
        self._d_roster = model.roster_for_cards(self.planner_tasks,
                                                self._d_roster)
        self._d_drag = None
        self._d_day_drag = None
        self._d_preview_tasks = None
        self._d_preview_info = None
        self._d_ghost_map = {}
        self._d_layouts = None
        self._d_selection = []
        self._d_selected = None
        self._d_tech_pin = None
        self._d_tech_hover = None
        self._d_render_detail()
        self._d_redraw()
        self._d_render_rail()
        self._d_update_send()
        self._d_emit()

    def _d_all_teams(self):
        present = {task["team"] for task in self.planner_tasks}
        general = {team for team in self._d_general if team in present}
        ordered = [team for team in PLANNER_TEAMS
                   if team in present and team not in general]
        ordered += sorted(present - set(ordered) - general)
        return ordered

    def _d_teams(self):
        """Lanes to draw: every team, or only those with a match when filtered."""
        teams = self._d_all_teams()
        if not self._filters.active():
            return teams
        shown = {task["team"] for task in self._d_visible()}
        return [team for team in teams if team in shown]

    def _d_days(self) -> list[date]:
        if self._d_mode == "week":
            return model.week_dates(self._d_week)
        return [self._d_day]

    def _d_span(self, task):
        return model.view_span(task, self._d_days())

    def _d_backlog_w(self):
        if self._d_backlog_folded:
            return self.D_BACKLOG_FOLDED
        return self.D_BACKLOG_COMPACT if self._d_compact else self.D_BACKLOG

    def _d_gutter(self):
        return self.D_GUTTER_COMPACT if self._d_compact else self.D_GUTTER

    def _d_days_x(self):
        return self._d_gutter() + self._d_backlog_w()

    def _d_floc(self, task):
        parts = [p for p in (task.get("floc") or "").split("-") if p]
        return "-".join(parts[:4])

    def _d_day_text(self, day: date) -> str:
        return f"{weekday_label(day)} {day.day:02d}-{day.month:02d}"

    def _d_date_text(self, task) -> str:
        start, stop = task.get("start_date"), task.get("stop_date")
        if start is None:
            return tr("planner.board.backlog_word", "Backlog")
        if stop is None or stop == start:
            return self._d_day_text(start)
        return f"{self._d_day_text(start)} \u2192 {self._d_day_text(stop)}"

    def _d_week_label(self) -> str:
        if self._d_mode == "day":
            day = self._d_day
            return tr("planner.nav.day_label", "{day} {date} \u00b7 week {week}",
                      day=weekday_label(day), date=model.format_date(day),
                      week=model.iso_week(day))
        monday = self._d_week
        friday = monday + timedelta(days=model.WORKDAYS - 1)
        return tr("planner.nav.week_label", "Week {week} \u00b7 {start} \u2013 {stop}",
                  week=model.iso_week(monday),
                  start=f"{monday.day:02d}-{monday.month:02d}",
                  stop=model.format_date(friday))

    # ---- build -----------------------------------------------------------------

    def _btn(self, parent, text, command, width, *, primary=False, **kw):
        return ctk.CTkButton(
            parent, text=text, width=width, height=kw.pop("height", 30),
            corner_radius=8, font=kw.pop("font", self.font_s),
            fg_color=P["accent"] if primary else P["chip"],
            hover_color=P["accent_hover"] if primary else P["chip_hover"],
            text_color="#ffffff" if primary else P["text"],
            command=command, **kw)

    def _menu(self, parent, values, command, width):
        return ctk.CTkOptionMenu(
            parent, values=values, width=width, height=30, font=self.font_s,
            fg_color=P["chip"], button_color=P["chip_hover"],
            button_hover_color=P["scroll_hover"], text_color=P["text"],
            dropdown_fg_color=P["panel"], dropdown_text_color=P["text"],
            dropdown_font=self.font_s, dynamic_resizing=False,
            command=command)

    def _build(self):
        shell = ctk.CTkFrame(self.stage, fg_color=LIGHT_BG, corner_radius=0)
        shell.pack(fill="both", expand=True)
        self._build_toolbar(shell)
        self._build_filter_bar(shell)

        content = ctk.CTkFrame(shell, fg_color=LIGHT_BG, corner_radius=0)
        content.pack(fill="both", expand=True, padx=18, pady=(4, 14))
        self._d_content = content

        self._build_detail(content)

        self._d_rail = ctk.CTkFrame(
            content, width=self.D_RAIL_CLOSED_W, fg_color=LIGHT_PANEL,
            corner_radius=12, border_width=1, border_color=LIGHT_BORDER)
        self._d_rail.pack(side="left", fill="y", padx=(0, 10))
        self._d_rail.pack_propagate(False)
        self._d_rail.grid_propagate(False)
        self._d_rail.grid_rowconfigure(0, weight=1)
        self._d_rail.grid_columnconfigure(0, weight=1)
        self._d_rail_canvas = tk.Canvas(
            self._d_rail, bg=P["rail"], highlightthickness=0, bd=0)
        self._d_rail_canvas.grid(row=0, column=0, sticky="nsew",
                                 padx=1, pady=1)
        self._d_rail_scroll = ctk.CTkScrollbar(
            self._d_rail, command=self._d_rail_scroll_cmd,
            button_color=P["rail_scroll"],
            button_hover_color=P["rail_scroll_hover"])
        self._d_rail_canvas.bind("<Configure>",
                                 lambda _e: self._d_rail_redraw())
        self._d_rail_canvas.bind("<ButtonPress-1>", self._d_rail_press)
        self._d_rail_canvas.bind("<B1-Motion>", self._d_rail_motion)
        self._d_rail_canvas.bind("<ButtonRelease-1>", self._d_rail_release)
        self._d_rail_canvas.bind("<MouseWheel>", self._d_rail_wheel)
        self._d_render_rail()

        board = ctk.CTkFrame(content, fg_color=LIGHT_PANEL, corner_radius=12,
                             border_width=1, border_color=LIGHT_BORDER)
        board.pack(side="left", fill="both", expand=True)
        self._d_board_frame = board
        board.grid_rowconfigure(0, weight=1)
        board.grid_columnconfigure(0, weight=1)

        self._d_sb = ctk.CTkScrollbar(board, command=self._d_scroll,
                                      button_color=P["scroll"],
                                      button_hover_color=P["scroll_hover"])
        self._d_sb.grid(row=0, column=1, sticky="ns", padx=(0, 4),
                        pady=(6, 0))
        self._d_hsb = ctk.CTkScrollbar(board, orientation="horizontal",
                                       command=self._d_scroll_x,
                                       button_color=P["scroll"],
                                       button_hover_color=P["scroll_hover"])
        self._d_hsb.grid(row=1, column=0, sticky="ew", padx=(6, 0),
                         pady=(0, 4))

        self._d_canvas = tk.Canvas(board, bg=LIGHT_BG, highlightthickness=0,
                                   bd=0, takefocus=True)
        self._d_canvas.grid(row=0, column=0, sticky="nsew", padx=(6, 0),
                            pady=(6, 0))
        canvas = self._d_canvas
        canvas.bind("<Configure>", self._d_on_canvas_configure)
        canvas.bind("<ButtonPress-1>", self._d_press)
        canvas.bind("<B1-Motion>", self._d_motion)
        canvas.bind("<ButtonRelease-1>", self._d_release)
        canvas.bind("<Double-Button-1>", self._d_double_click)
        canvas.bind("<Button-3>", self._d_context_menu)
        canvas.bind("<MouseWheel>", self._d_wheel)
        canvas.bind("<Motion>", self._d_hover)
        canvas.bind("<Leave>", self._d_leave)
        self._d_bind_keys(canvas)
        self.bind("<Configure>", self._d_on_resize)
        self._d_install_shortcuts()
        self._d_initial_redraw = self.after(40, self._d_redraw)
        self._d_update_mode_buttons()
        self._d_update_send()
        self._d_apply_panel()

    def _build_toolbar(self, shell):
        top = ctk.CTkFrame(shell, fg_color=LIGHT_PANEL, corner_radius=0,
                           height=62)
        top.pack(fill="x")
        top.pack_propagate(False)
        self._d_toolbar = top

        # Right-hand group first: pack gives earlier widgets priority, so the
        # action buttons are never the ones clipped on a narrow window.
        self._d_send_btn = self._btn(
            top, tr("planner.send", "Send changes"), self._d_send, 142,
            primary=True, height=34, font=self.font_l)
        self._d_send_btn.pack(side="right", padx=(0, 18))
        self._d_reload_btn = self._btn(
            top, tr("planner.reload", "Reload SAP"), self._d_reload, 100)
        self._d_reload_btn.pack(side="right", padx=(0, 8))
        self._d_discard_btn = self._btn(
            top, tr("planner.discard_all", "Discard all"),
            self._d_discard_all, 100)
        self._d_discard_btn.pack(side="right", padx=(0, 8))
        self._d_panel_btn = self._btn(
            top, tr("planner.panel.toggle", "Details"), self._d_toggle_panel,
            72)
        self._d_panel_btn.pack(side="right", padx=(0, 8))

        title = ctk.CTkFrame(top, fg_color="transparent")
        title.pack(side="left", padx=(20, 12), pady=6)
        ctk.CTkLabel(title, text=tr("planner.title", "Planner"),
                     text_color=LIGHT_TEXT, font=self.font_xxl).pack(anchor="w")
        self._d_subtitle = ctk.CTkLabel(title, text="", text_color=LIGHT_MUTED,
                                        font=self.font_s, anchor="w",
                                        width=190)
        self._d_subtitle.pack(anchor="w")

        nav = ctk.CTkFrame(top, fg_color="transparent")
        nav.pack(side="left", padx=(4, 0))
        self._btn(nav, "\u2039", lambda: self._d_shift_week(-1), 28,
                  font=self.font_l).pack(side="left", padx=2)
        self._btn(nav, tr("planner.nav.today", "Today"), self._d_go_today,
                  58).pack(side="left", padx=2)
        self._btn(nav, "\u203a", lambda: self._d_shift_week(1), 28,
                  font=self.font_l).pack(side="left", padx=2)

        mode = ctk.CTkFrame(top, fg_color="transparent")
        mode.pack(side="left", padx=(14, 0))
        self._d_mode_btns = {}
        for label, value in ((tr("planner.mode.week", "Week"), "week"),
                             (tr("planner.mode.day", "Day"), "day")):
            button = ctk.CTkButton(
                mode, text=label, width=50, height=30, corner_radius=8,
                font=self.font_s, fg_color=P["chip"],
                hover_color=P["chip_hover"], text_color=P["muted"],
                command=lambda v=value: self._d_set_mode(v))
            button.pack(side="left", padx=2)
            self._d_mode_btns[value] = button
        self._btn(mode, "\u2039", lambda: self._d_shift_day(-1), 26,
                  font=self.font_l).pack(side="left", padx=(8, 2))
        self._d_day_label = ctk.CTkLabel(
            mode, text="", width=66, text_color=LIGHT_TEXT, font=self.font_s)
        self._d_day_label.pack(side="left")
        self._btn(mode, "\u203a", lambda: self._d_shift_day(1), 26,
                  font=self.font_l).pack(side="left", padx=(2, 0))

        density = ctk.CTkFrame(top, fg_color="transparent")
        density.pack(side="left", padx=(14, 0))
        self._d_density_btns = {}
        for key, value in (("planner.density.compact", "compact"),
                           ("planner.density.comfort", "comfort")):
            button = ctk.CTkButton(
                density, text=tr(key, value.title()), width=58, height=30,
                corner_radius=8, font=self.font_s, fg_color=P["chip"],
                hover_color=P["chip_hover"], text_color=P["muted"],
                command=lambda v=value: self._d_set_density(v))
            button.pack(side="left", padx=2)
            self._d_density_btns[value] = button
        self._d_day_hour_btn = ctk.CTkButton(
            density, text="00\u201324", width=52, height=30, corner_radius=8,
            font=self.font_s, fg_color=P["chip"], hover_color=P["chip_hover"],
            text_color=P["muted"], command=self._d_toggle_day_24h)
        self._d_day_hour_btn.pack(side="left", padx=(10, 2))

    def _build_filter_bar(self, shell):
        bar = ctk.CTkFrame(shell, fg_color=LIGHT_BG, corner_radius=0,
                           height=48)
        bar.pack(fill="x", padx=18)
        bar.pack_propagate(False)

        self._d_count_label = ctk.CTkLabel(bar, text="", text_color=LIGHT_MUTED,
                                           font=self.font_s)
        self._d_count_label.pack(side="right", padx=(8, 4))
        self._d_offview_btn = self._btn(bar, "", self._d_offview_popover, 120,
                                        height=28)
        self._d_offview_btn.configure(fg_color=P["rail_head"],
                                      hover_color=P["rail_border"],
                                      text_color=P["rail_text"])

        self._d_search_var = tk.StringVar()
        self._d_search = ctk.CTkEntry(
            bar, textvariable=self._d_search_var, height=30, width=150,
            font=self.font_s, fg_color=P["panel"], border_color=P["border"],
            text_color=P["text"],
            placeholder_text=tr("planner.filter.search",
                                "Search order, text, FLOC, team\u2026"))
        self._d_search.pack(side="left", fill="x", expand=True, padx=(0, 6),
                            pady=9)
        self._d_search.bind("<KeyRelease>", self._d_search_changed)
        self._d_search.bind("<Escape>", lambda _e: (self._d_clear_search(),
                                                     self._d_focus_canvas())[-1])
        self._d_search.bind("<Return>", lambda _e: self._d_focus_canvas())
        self._d_filter_menus = {}
        for key, width in (("team", 104), ("priority", 104), ("ustatus", 104),
                           ("state", 118), ("tech", 104)):
            menu = self._menu(bar, [""], lambda v, k=key: self._d_set_filter(k, v),
                              width)
            menu.pack(side="left", padx=3, pady=9)
            self._d_filter_menus[key] = menu
        self._d_clear_btn = self._btn(bar, tr("planner.filter.clear", "Clear"),
                                      self._d_clear_filters, 58, height=28)
        self._d_clear_btn.pack(side="left", padx=(6, 0), pady=9)
        self._d_refresh_filter_menus()

    def _build_detail(self, content):
        actions = PanelActions(
            on_commit=self._d_stage,
            on_revert=self._d_revert,
            on_clear_flag=self._d_clear_flag,
            on_collapse=lambda: self._d_set_panel_collapsed(True),
            on_escape=self._d_focus_canvas,
            on_bulk=self._d_bulk,
            today=lambda: self._today,
            is_general=lambda team: team in self._d_general,
            on_toggle_tech=self._d_toggle_tech,
            technicians=lambda team: list(self._d_roster.get(team, ())),
        )
        self._d_detail = PlannerDetailPanel(content, actions, self._d_vocab,
                                            width=self.D_PANEL_MIN)
        bar = ctk.CTkFrame(content, width=self.D_PANEL_BAR_W,
                           fg_color=LIGHT_PANEL, corner_radius=12,
                           border_width=1, border_color=LIGHT_BORDER)
        bar.pack_propagate(False)
        self._btn(bar, "\u2039", lambda: self._d_set_panel_collapsed(False), 28,
                  font=self.font_l, height=26).pack(pady=(8, 0))
        self._d_bar_canvas = tk.Canvas(bar, width=34, bg=LIGHT_PANEL,
                                       highlightthickness=0, bd=0)
        self._d_bar_canvas.pack(fill="both", expand=True, padx=2, pady=4)
        self._d_bar_canvas.bind("<Button-1>",
                                lambda _e: self._d_set_panel_collapsed(False))
        self._d_bar_canvas.bind("<Configure>", lambda _e: self._d_draw_bar())
        self._d_bar = bar
        self._d_render_detail()

    # ---- detail panel / layout ---------------------------------------------------

    def _d_panel_collapsed(self) -> bool:
        if self._panel_pref is not None:
            return self._panel_pref
        width = self.winfo_width()
        return width > 1 and width < self.D_PANEL_NARROW_BELOW

    def _d_apply_panel(self):
        """Show the full panel or the slim bar; size the panel to the window."""
        collapsed = self._d_panel_collapsed()
        width = self.winfo_width()
        if width > 1:
            wanted = max(self.D_PANEL_MIN, min(self.D_PANEL_MAX, int(width * 0.2)))
            if int(self._d_detail.cget("width")) != wanted:
                self._d_detail.configure(width=wanted)
        if self._d_panel_shown is collapsed:
            return
        self._d_panel_shown = collapsed
        self._d_detail.pack_forget()
        self._d_bar.pack_forget()
        if collapsed:
            self._d_bar.pack(side="right", fill="y", padx=(10, 0),
                             before=self._d_board_frame)
        else:
            self._d_detail.pack(side="right", fill="y", padx=(14, 0),
                                before=self._d_board_frame)
        label = self._d_panel_btn
        label.configure(fg_color=P["chip"] if collapsed else P["accent_soft"],
                        text_color=P["text"] if collapsed else P["accent"])
        self._d_draw_bar()
        self._d_schedule_redraw()

    def _d_set_panel_collapsed(self, collapsed: bool):
        self._panel_pref = collapsed
        self._d_apply_panel()
        if not collapsed:
            self._d_detail.refresh()
        self._d_emit()

    def _d_toggle_panel(self, _event=None):
        self._d_set_panel_collapsed(not self._d_panel_collapsed())
        return "break"

    def _d_on_resize(self, _event=None):
        if not self._d_alive:
            return
        width = self.winfo_width()
        compact = width > 1 and width < self.D_TOOLBAR_COMPACT_BELOW
        if compact != self._d_toolbar_compact:
            self._d_toolbar_compact = compact
            self._d_send_btn.configure(width=118 if compact else 142)
            self._d_reload_btn.configure(
                text=tr("planner.reload_short", "Reload") if compact
                else tr("planner.reload", "Reload SAP"),
                width=76 if compact else 100)
            self._d_discard_btn.configure(
                text=tr("planner.discard_short", "Discard") if compact
                else tr("planner.discard_all", "Discard all"),
                width=76 if compact else 100)
            self._d_panel_btn.configure(width=64 if compact else 72)
            self._d_update_send()
        self._d_apply_panel()

    def _d_on_canvas_configure(self, event):
        compact = event.width < self.D_COMPACT_BELOW
        if compact != self._d_compact:
            self._d_compact = compact
        self._d_schedule_redraw()

    def _d_draw_bar(self):
        return board_paint.draw_bar(self)

    def _d_render_detail(self):
        """Point the panel (and the slim bar) at the current selection."""
        detail = getattr(self, "_d_detail", None)
        if detail is None:
            return
        selection = [t for t in map(self._d_task, self._d_selection) if t]
        if len(selection) > 1:
            detail.show(None, len(selection))
        else:
            detail.show(selection[0] if selection else None)
        self._d_draw_bar()

    def _d_detail_refresh(self):
        self._d_detail.refresh()
        self._d_draw_bar()

    def _d_open_detail(self):
        """Show the panel (if hidden) and put the cursor in its first field."""
        if self._d_panel_collapsed():
            self._d_set_panel_collapsed(False)
        if self._d_selected is not None:
            self.update_idletasks()
            self._d_detail.focus_first()

    def _d_focus_canvas(self):
        if self._d_canvas is not None:
            self._d_canvas.focus_set()

    # ---- selection ---------------------------------------------------------------

    def select_task(self, task_id, additive=False, reveal=True):
        """Select a card (``additive``: toggle it within the selection)."""
        task = self._d_task(task_id)
        if task is None:
            return
        if additive:
            if task_id in self._d_selection:
                self._d_selection.remove(task_id)
                self._d_selected = (self._d_selection[-1]
                                    if self._d_selection else None)
            else:
                self._d_selection.append(task_id)
                self._d_selected = task_id
        else:
            self._d_selection = [task_id]
            self._d_selected = task_id
        self._d_render_detail()
        self._d_redraw()
        if reveal and self._d_selected is not None:
            self._d_ensure_visible(self._d_task(self._d_selected))

    def _d_clear_selection(self):
        if not self._d_selection:
            return
        self._d_selection = []
        self._d_selected = None
        self._d_render_detail()
        self._d_redraw()

    def _d_selected_tasks(self) -> list[dict]:
        return [t for t in map(self._d_task, self._d_selection) if t]

    def _d_prune_selection(self):
        keep = [i for i in self._d_selection if self._d_task(i)]
        if keep != self._d_selection:
            self._d_selection = keep
            self._d_selected = keep[-1] if keep else None

    # ---- filters ----------------------------------------------------------------

    def _d_active_tasks(self):
        return self._d_preview_tasks if self._d_preview_tasks is not None else self.planner_tasks

    def _d_visible(self):
        return [task for task in self._d_active_tasks()
                if task["team"] not in self._d_general
                and model.matches(task, self._filters)]

    def _d_rail_tasks(self):
        # The team filter scopes the lanes, not the general backlog.
        return sorted(
            [t for t in self.planner_tasks
             if t["team"] in self._d_general
             and model.matches(t, self._filters, skip=("team",))],
            key=lambda t: (t.get("start_date") is not None,
                           t.get("rail_rank", t.get("rank", 0)),
                           t["order"]))

    def _d_set_team(self, value):
        self._d_set_filter("team", value)

    def _d_set_priority(self, value):
        self._d_set_filter("priority", value)

    def _d_set_filter(self, key, label):
        """Apply a filter chosen from an option menu (``label`` is its text)."""
        values = self._d_filter_values(key)
        value = values.get(label, "")
        if key == "state":
            value = self._d_state_value(label)
        setattr(self._filters, key, value)
        self._d_after_filter()

    def _d_state_value(self, label):
        for key, text in self._d_state_labels.items():
            if text == label:
                return key
        return ""

    def _d_after_filter(self):
        self._d_offset = 0
        self._d_update_send()
        self._d_render_rail()
        self._d_redraw()

    def _d_search_changed(self, _event=None):
        self._filters.text = self._d_search_var.get()
        self._d_after_filter()

    def _d_clear_search(self):
        self._d_search_var.set("")
        self._filters.text = ""
        self._d_after_filter()

    def _d_clear_filters(self):
        self._filters.clear()
        self._d_search_var.set("")
        self._d_refresh_filter_menus()
        self._d_after_filter()

    def _d_filter_values(self, key) -> dict[str, str]:
        """Menu label -> filter value for one filter menu."""
        vocab = self._d_vocab()
        if key == "team":
            teams = self._d_all_teams() + sorted(self._d_general)
            return {tr("planner.filter.all_teams", "All teams"): "",
                    **{team: team for team in teams}}
        if key == "priority":
            return {tr("planner.filter.all_priorities", "All priorities"): "",
                    **{code: code for code in vocab.prior}}
        if key == "ustatus":
            current = {t["ustatus"] for t in self.planner_tasks}
            statuses = list(vocab.ustatus) + sorted(current - set(vocab.ustatus))
            return {tr("planner.filter.all_status", "All statuses"): "",
                    **{status: status for status in statuses}}
        if key == "tech":
            names = sorted({n for t in self.planner_tasks for n in t["techs"]})
            return {tr("planner.filter.all_techs", "All techs"): "",
                    **{name: name for name in names}}
        return {}

    def _d_state_counts(self) -> dict[str, int]:
        return {"staged": sum(1 for t in self.planner_tasks if t.get("dirty")),
                "sap_changed": sum(1 for t in self.planner_tasks
                                   if t.get("sap_conflict")),
                "new": sum(1 for t in self.planner_tasks if t.get("is_new"))}

    def _d_refresh_filter_menus(self):
        """Keep the option menus' lists and current labels in step with the data."""
        for key in ("team", "priority", "ustatus", "tech"):
            values = self._d_filter_values(key)
            menu = self._d_filter_menus[key]
            labels = list(values)
            if self._d_menu_cache.get(key) != tuple(labels):
                menu.configure(values=labels)
                self._d_menu_cache[key] = tuple(labels)
            current = getattr(self._filters, key)
            menu.set(next((label for label, value in values.items()
                           if value == current), labels[0]))
        counts = self._d_state_counts()
        self._d_state_labels = {
            "": tr("planner.filter.all_states", "All states"),
            **{state: f"{state_text(state)} ({counts[state]})"
               for state in model.STATE_FILTERS},
        }
        labels = list(self._d_state_labels.values())
        menu = self._d_filter_menus["state"]
        if self._d_menu_cache.get("state") != tuple(labels):
            menu.configure(values=labels)
            self._d_menu_cache["state"] = tuple(labels)
        menu.set(self._d_state_labels.get(self._filters.state, labels[0]))

    # ---- navigation -----------------------------------------------------------------

    def _d_set_mode(self, mode):
        if mode == "day" and self._d_mode != "day":
            week = self._d_days()
            if self._d_day not in week:
                self._d_day = (self._today if self._today in week else week[0])
        self._d_mode = mode
        self._d_week = model.workweek_start(
            self._d_day if mode == "day" else self._d_week)
        self._d_view_changed()

    def _d_shift_day(self, step):
        if self._d_mode != "day":
            week = self._d_days()
            self._d_day = self._today if self._today in week else week[0]
        self._d_mode = "day"
        self._d_day = model.shift_workdays(self._d_day, step)
        self._d_week = model.workweek_start(self._d_day)
        self._d_view_changed()

    def _d_shift_week(self, step):
        delta = timedelta(days=7 * step)
        self._d_week += delta
        if self._d_mode == "day":
            self._d_day += delta
        self._d_view_changed()

    def _d_go_today(self):
        self._today = date.today() if self._today_is_live else self._today
        self._d_week = model.workweek_start(self._today)
        self._d_day = model.default_day(self._today)
        self._d_view_changed()

    _today_is_live = False

    def _d_goto_date(self, day: date):
        self._d_week = model.workweek_start(day)
        if self._d_mode == "day":
            self._d_day = day if model.is_workday(day) else self._d_week
        self._d_view_changed()

    def _d_view_changed(self):
        self._d_xoffset = 0
        self._d_offset = 0
        self._d_update_mode_buttons()
        self._d_update_send()
        self._d_redraw()
        self._d_emit()

    def _d_update_mode_buttons(self):
        for value, button in getattr(self, "_d_mode_btns", {}).items():
            try:
                button.configure(
                    fg_color=LIGHT_TEXT if self._d_mode == value else P["chip"],
                    text_color="#ffffff" if self._d_mode == value else P["muted"])
            except Exception:
                pass
        week_mode = self._d_mode == "week"
        for value, button in getattr(self, "_d_density_btns", {}).items():
            try:
                active = week_mode and self._d_density == value
                button.configure(
                    state="normal" if week_mode else "disabled",
                    fg_color=(LIGHT_TEXT if active else
                              (P["chip"] if week_mode else P["lane_alt"])),
                    text_color=("#ffffff" if active else
                                (P["muted"] if week_mode else P["faint"])))
            except Exception:
                pass
        hour_btn = getattr(self, "_d_day_hour_btn", None)
        if hour_btn is not None:
            try:
                day_mode = self._d_mode == "day"
                active = day_mode and self._d_day_24h
                hour_btn.configure(
                    state="normal" if day_mode else "disabled",
                    fg_color=(P["accent"] if active else
                              (P["chip"] if day_mode else P["lane_alt"])),
                    text_color=("#ffffff" if active else
                                (P["muted"] if day_mode else P["faint"])))
            except Exception:
                pass
        label = getattr(self, "_d_day_label", None)
        if label is not None:
            try:
                label.configure(
                    text=(self._d_day_text(self._d_day) if self._d_mode == "day"
                          else tr("planner.nav.week_word", "Mon\u2013Fri")))
            except Exception:
                pass
        subtitle = getattr(self, "_d_subtitle", None)
        if subtitle is not None:
            try:
                subtitle.configure(text=self._d_week_label())
            except Exception:
                pass

    # ---- changes -----------------------------------------------------------------

    def dirty_tasks(self):
        """Cards whose board values differ from the known-good SAP values."""
        return [task for task in self.planner_tasks if task.get("dirty")]

    def export_state(self) -> dict[str, Any]:
        """Everything the window persists: cards, rosters, teams and UI state."""
        return {
            "tasks": model.serialise_tasks(self.planner_tasks),
            "general_workplaces": sorted(self._d_general),
            "technicians": {team: list(names)
                            for team, names in sorted(self._d_roster.items())},
            "ui": {
                "mode": self._d_mode,
                "day_24h": self._d_day_24h,
                "density": self._d_density,
                "week_start": self._d_week.isoformat(),
                "day": self._d_day.isoformat(),
                "panel_collapsed": self._panel_pref,
                "rail_open": self._d_rail_open,
                "backlog_folded": self._d_backlog_folded,
                "collapsed_lanes": sorted(self._d_collapsed),
            },
        }

    def _d_emit(self):
        if self._on_state_change is not None and self._d_alive:
            try:
                self._on_state_change()
            except Exception:
                pass

    def _d_changed(self):
        """Refresh everything after cards changed, and report it for saving."""
        self._d_prune_selection()
        self._d_update_send()
        self._d_detail_refresh()
        self._d_render_rail()
        self._d_redraw()
        self._d_emit()

    def _d_send(self):
        if self._on_send is not None:
            self._on_send()

    def _d_reload(self):
        if self._on_reload is not None:
            self._on_reload()

    def _ask_confirm(self, title: str, message: str) -> bool:
        return messagebox.askyesno(title, message, parent=self)

    def _d_discard_all(self):
        dirty = self.dirty_tasks()
        if not dirty:
            return
        if not self._confirm(
                tr("planner.discard.title", "Discard all changes"),
                tr("planner.discard.confirm",
                   "Put {count} card(s) back to their SAP values? Staged "
                   "changes will be lost.", count=len(dirty))):
            return
        for task in dirty:
            model.revert(task)
        self._d_changed()

    def _d_update_send(self):
        counts = self._d_state_counts()
        dirty = counts["staged"]
        compact = self._d_toolbar_compact
        if self._d_send_btn is not None:
            try:
                base = (tr("planner.send_short", "Send") if compact
                        else tr("planner.send", "Send changes"))
                self._d_send_btn.configure(
                    text=f"{base} ({dirty})" if dirty else base)
                self._d_discard_btn.configure(
                    state="normal" if dirty else "disabled")
            except Exception:
                pass
        try:
            visible = len(self._d_visible()) + len(self._d_rail_tasks())
            total = len(self.planner_tasks)
            self._d_count_label.configure(
                text=tr("planner.count", "{shown} of {total} cards",
                        shown=visible, total=total))
            off = self._d_offview_tasks()
            if off:
                self._d_offview_btn.configure(text=tr(
                    "planner.offview", "{count} outside view", count=len(off)))
                if not self._d_offview_btn.winfo_ismapped():
                    self._d_offview_btn.pack(side="right", padx=4, pady=9)
            else:
                self._d_offview_btn.pack_forget()
            self._d_clear_btn.configure(
                state="normal" if self._filters.active() else "disabled")
            self._d_refresh_filter_menus()
        except Exception:
            pass
        self._d_update_mode_buttons()

    # ---- staging from the panel, menus and keys -------------------------------------

    def _d_place_last(self, task):
        """Rank the card last in its team/day column(s) (or the rail)."""
        if task["team"] in self._d_general:
            ranks = [t.get("rail_rank", 0) for t in self.planner_tasks
                     if t["team"] in self._d_general and t is not task]
            task["rail_rank"] = max(ranks, default=-1) + 1
            return
        start, stop = task.get("start_date"), task.get("stop_date")
        if start is None or stop is None:
            ranks = [t.get("rank", 0) for t in self._d_bucket(
                task["team"], None) if t is not task]
            task["rank"] = max(ranks, default=-1) + 1
            task["day_ranks"] = {}
            return
        ranks: dict[str, int] = {}
        day = start
        while day <= stop:
            bucket = [t for t in self.planner_tasks
                      if t is not task and t["team"] == task["team"]
                      and t.get("start_date") is not None
                      and t["start_date"] <= day <= t.get("stop_date")]
            next_rank = max((model.day_rank(t, day) for t in bucket),
                            default=-1) + 1
            ranks[day.isoformat()] = next_rank
            if day == start:
                task["rank"] = next_rank
            day += timedelta(days=1)
        task["day_ranks"] = ranks

    def _d_keep_team_techs(self, task):
        """Drop assignments that do not exist in the destination team roster."""
        model.keep_roster_techs(task, self._d_roster)

    def _d_set_team_of(self, task, team):
        """Move a card to a team; a general-backlog team means unplanned."""
        result = model.set_value(task, "team", team, self._d_vocab())
        if not result.ok:
            return result
        self._d_keep_team_techs(task)
        if team in self._d_general:
            model.unplan(task)
        self._d_place_last(task)
        return result

    # ---- technician roster CRUD / assignment ---------------------------------

    def _d_roster_add(self, team: str, name: str) -> tuple[bool, str]:
        ok, problem = model.roster_add(self._d_roster, team, name)
        if ok:
            self._d_changed()
        return ok, problem

    def _d_roster_rename(self, team: str, old: str,
                         new: str) -> tuple[bool, str]:
        ok, problem = model.roster_rename(self._d_roster, self.planner_tasks,
                                          team, old, new)
        if ok:
            clean = " ".join(str(new).split())
            if self._d_tech_pin == old:
                self._d_tech_pin = clean
            if self._d_tech_hover == old:
                self._d_tech_hover = None
            self._d_changed()
        return ok, problem

    def _d_roster_remove(self, team: str, name: str) -> bool:
        removed = model.roster_remove(self._d_roster, self.planner_tasks,
                                      team, name)
        if removed:
            if self._d_tech_pin == name:
                self._d_tech_pin = None
            if self._d_tech_hover == name:
                self._d_tech_hover = None
            self._d_changed()
        return removed

    def _d_toggle_tech(self, task, name: str) -> None:
        if task is None:
            return
        if model.toggle_card_tech(task, self._d_roster, name):
            self._d_changed()

    def _d_stage(self, task, attr, raw) -> model.Check:
        """Stage a field edit coming from the detail panel."""
        before = (task["team"], task["start_date"])
        if attr == "team":
            result = self._d_set_team_of(task, raw)
        else:
            result = model.set_value(task, attr, raw, self._d_vocab())
            if result.ok and (task["team"], task["start_date"]) != before:
                self._d_place_last(task)
        if result.ok:
            self._d_changed()
        return result

    def _d_revert(self, task, attrs=None):
        if task is None:
            return
        model.revert(task, attrs)
        self._d_changed()

    def _d_clear_flag(self, task, flag):
        task[flag] = False
        if flag == "sap_conflict":
            task["sap_field"] = task["sap_was"] = task["sap_value"] = ""
        self._d_changed()

    def _d_bulk(self, action, value):
        tasks = self._d_selected_tasks()
        if action == "clear":
            self._d_clear_selection()
            return
        for task in tasks:
            if action == "priority":
                model.set_value(task, "priority", value, self._d_vocab())
            elif action == "team" and value:
                self._d_set_team_of(task, value)
            elif action in ("day-", "day+"):
                self._d_shift_card(task, -1 if action == "day-" else 1)
            elif action == "backlog":
                model.unplan(task)
                self._d_place_last(task)
            elif action == "revert":
                model.revert(task)
        self._d_changed()

    def _d_shift_card(self, task, step):
        """Move a planned card one workday, keeping its duration."""
        start = task.get("start_date")
        if start is None:
            return
        target = model.shift_workdays(start, step)
        model.move_dates(task, (target - start).days)
        self._d_place_last(task)

    # ---- rail ---------------------------------------------------------------------

    def _d_rail_toggle(self, _event=None):
        self._d_rail_open = not self._d_rail_open
        self._d_rail_clear_overlay()
        self._d_render_rail()
        self._d_schedule_redraw()
        self._d_emit()

    def _d_render_rail(self):
        rail = getattr(self, "_d_rail", None)
        canvas = getattr(self, "_d_rail_canvas", None)
        if rail is None or canvas is None:
            return
        try:
            if not rail.winfo_exists() or not canvas.winfo_exists():
                return
        except Exception:
            return
        rail.configure(width=self.D_RAIL_OPEN_W if self._d_rail_open
                       else self.D_RAIL_CLOSED_W)
        scroll = getattr(self, "_d_rail_scroll", None)
        if scroll is not None:
            try:
                if self._d_rail_open:
                    scroll.grid(row=0, column=1, sticky="ns", pady=4,
                                padx=(0, 2))
                else:
                    scroll.grid_remove()
            except Exception:
                pass
        if not self._d_rail_open:
            self._d_rail_offset = 0
        self._d_rail_redraw()

    def _d_rail_redraw(self):
        return board_paint.rail_redraw(self)

    def _d_rail_set_scroll(self, first, last):
        scroll = getattr(self, "_d_rail_scroll", None)
        if scroll is None:
            return
        try:
            scroll.set(first, last)
        except Exception:
            pass

    def _d_round_on(self, canvas, x1, y1, x2, y2, radius, **kw):
        return board_paint.round_on(self, canvas, x1, y1, x2, y2, radius, **kw)

    def _d_card_colors(self, task, selected, rail=False, dragging=False,
                       anchor=False):
        return board_paint.card_colors(self, task, selected, rail,
                                       dragging, anchor)

    def _d_attachment_pill(self, canvas, x, y, task):
        return board_paint.attachment_pill(self, canvas, x, y, task)

    def _d_rail_card(self, x1, y1, width, height, task):
        return board_paint.rail_card(self, x1, y1, width, height, task)

    def _d_rail_hit(self, item):
        self._d_rail_hits.append(item)

    def _d_rail_at(self, x, y):
        return board_input.rail_at(self, x, y)

    def _d_rail_index_at_y(self, y):
        return board_input.rail_index_at_y(self, y)

    def _d_rail_index_from_root(self, y_root):
        return board_input.rail_index_from_root(self, y_root)

    def _d_rail_press(self, event):
        return board_input.rail_press(self, event)

    def _d_rail_motion(self, event):
        return board_input.rail_motion(self, event)

    def _d_rail_release(self, event):
        return board_input.rail_release(self, event)

    def _d_rail_clear_overlay(self):
        return board_paint.rail_clear_overlay(self)

    def _d_rail_draw_overlay(self, x_root, y_root, task):
        return board_paint.rail_draw_overlay(self, x_root, y_root, task)

    def _d_rail_insert(self, task, index):
        """Drop onto the rail: general team, unplanned, at ``index``."""
        was_in_rail = task["team"] in self._d_general
        if not was_in_rail:
            if not self._d_general:
                return
            model.set_value(task, "team", sorted(self._d_general)[0],
                            self._d_vocab())
            self._d_keep_team_techs(task)
        model.unplan(task)
        tasks = self._d_rail_tasks()
        if was_in_rail:
            current = next((i for i, item in enumerate(tasks) if item is task),
                           None)
            if current is not None and current < index:
                index -= 1
        tasks = [item for item in tasks if item is not task]
        index = max(0, min(index, len(tasks)))
        tasks.insert(index, task)
        for rank, item in enumerate(tasks):
            item["rail_rank"] = rank
        self._d_rail_clear_overlay()
        self._d_changed()

    def _d_rail_scroll_cmd(self, *args):
        return board_input.rail_scroll_cmd(self, *args)

    def _d_rail_wheel(self, event):
        return board_input.rail_wheel(self, event)

    def _d_clear_board_ghost(self):
        return board_paint.clear_board_ghost(self)

    def _d_board_ghost(self, x, y, task):
        return board_paint.board_ghost(self, x, y, task)

    def _d_canvas_rel(self, x_root, y_root):
        return board_input.canvas_rel(self, x_root, y_root)

    def _d_over_rail(self, x_root, y_root):
        return board_input.over_rail(self, x_root, y_root)

    def _d_general_settings(self):
        return board_popovers.general_settings(self)

    # ---- lifecycle ---------------------------------------------------------------

    def destroy(self):
        self._d_alive = False
        self._d_close_roster_editor()
        for job in (self._d_redraw_job, self._d_initial_redraw):
            if job is not None:
                try:
                    self.after_cancel(job)
                except Exception:
                    pass
        self._d_redraw_job = None
        self._d_initial_redraw = None
        for win in self._d_popovers:
            try:
                win.destroy()
            except Exception:
                pass
        super().destroy()

    # ---- redraw / geometry ------------------------------------------------------

    def _d_schedule_redraw(self):
        if not self._d_alive:
            return
        if self._d_redraw_job is not None:
            try:
                self.after_cancel(self._d_redraw_job)
            except Exception:
                pass
        self._d_redraw_job = self.after(60, self._d_redraw_queued)

    def _d_redraw_queued(self):
        self._d_redraw_job = None
        self._d_redraw()

    def _d_geom(self):
        width = self._d_canvas.winfo_width() if self._d_canvas else 900
        height = self._d_canvas.winfo_height() if self._d_canvas else 600
        days = self._d_days()
        area = max(0, width - self._d_days_x() - 8)
        if len(days) == 1:
            minimum = float(self.D_DAY_MIN_SINGLE)
        elif self._d_density == "comfort":
            minimum = float(self.D_DAY_MIN_ROOMY)
        else:
            minimum = float(self.D_DAY_MIN_COMPACT if self._d_compact
                            else self.D_DAY_MIN)
        return width, height, max(minimum, area / len(days))

    def _d_cap(self):
        return self.D_DAY_CAP if self._d_mode == "day" else self.D_CAP

    def _d_toggle_day_24h(self):
        if self._d_mode != "day":
            return
        if self._d_day_24h:
            outside = False
            range_start, range_end = 360, 1080
            for task in self.planner_tasks:
                interval = model.card_day_interval(task, self._d_day, 0, 1440)
                if interval is not None and (
                        interval["start_min"] < range_start
                        or interval["stop_min"] > range_end):
                    outside = True
                    break
            if outside:
                return
            self._d_day_24h = False
        else:
            self._d_day_24h = True
        self._d_day_range = (0, 1440) if self._d_day_24h else (360, 1080)
        self._d_clear_day_drag()
        self._d_update_mode_buttons()
        self._d_redraw()
        self._d_emit()

    def _d_day_card_h(self):
        return 56

    def _d_day_row_h(self):
        return 62

    def _d_day_hour_w(self):
        return self._d_geom()[2] / ((self._d_day_range[1] - self._d_day_range[0]) / 60.0)

    def _d_day_minutes_at_x(self, x, snap=True):
        day_w = self._d_geom()[2]
        x_start = self._d_days_x() - self._d_xoffset
        start, end = self._d_day_range
        raw = start + (x - x_start) / day_w * (end - start)
        if snap:
            raw = round(raw / model.TIME_SNAP_MIN) * model.TIME_SNAP_MIN
        return max(start, min(end, int(raw)))

    def _d_day_interval(self, task):
        return model.card_day_interval(task, self._d_day,
                                       *self._d_day_range)

    def _d_day_conflicts_for(self, tasks, task_id, start_min, stop_min,
                             techs=None):
        task = next((t for t in tasks if t["id"] == task_id), None)
        if task is None:
            return []
        wanted = set(task.get("techs") or [] if techs is None else techs)
        if not wanted or stop_min <= start_min:
            return []
        found = []
        for other in tasks:
            if other["id"] == task_id:
                continue
            interval = model.card_day_interval(other, self._d_day, 0, 1440)
            if interval is None:
                continue
            if not (start_min < interval["stop_min"]
                    and interval["start_min"] < stop_min):
                continue
            for name in sorted(wanted & set(other.get("techs") or [])):
                found.append({"tech": name, "other_id": other["id"],
                              "other_order": other["order"],
                              "start": interval["start_min"],
                              "stop": interval["stop_min"]})
        return found

    def _d_day_conflict_map(self, tasks):
        result = {}
        for task in tasks:
            interval = model.card_day_interval(task, self._d_day, 0, 1440)
            if interval is None or not task.get("techs"):
                continue
            conflicts = self._d_day_conflicts_for(
                tasks, task["id"], interval["start_min"], interval["stop_min"])
            if conflicts:
                result[task["id"]] = conflicts
        return result

    def _d_day_drag_update(self, task, drag, kind, event_x):
        orig_start, orig_stop = drag["orig_times"]
        range_start, range_end = self._d_day_range
        hour_w = self._d_day_hour_w()
        raw_delta = (event_x - drag["x"]) / hour_w * 60.0
        snap = model.TIME_SNAP_MIN
        same_day = (task.get("start_date") is not None
                    and task.get("start_date") == task.get("stop_date"))
        if same_day:
            if kind == "body":
                duration = orig_stop - orig_start
                if duration > range_end - range_start:
                    return
                start = int(round((orig_start + raw_delta) / snap) * snap)
                start = max(range_start, min(range_end - duration, start))
                stop = start + duration
            elif kind == "start":
                start = int(round((orig_start + raw_delta) / snap) * snap)
                start = max(range_start,
                            min(max(range_start, orig_stop - model.MIN_DURATION_MIN),
                                start))
                stop = orig_stop
            else:
                stop = int(round((orig_stop + raw_delta) / snap) * snap)
                stop = min(range_end,
                           max(min(range_end, orig_start + model.MIN_DURATION_MIN),
                               stop))
                start = orig_start
            preview = (start, stop)
            span = (start, stop)
            label = f"{model.minutes_time(start)}\u2013{model.minutes_time(stop)}"
        elif kind == "start":
            start = int(round((orig_start + raw_delta) / snap) * snap)
            start = max(range_start, min(range_end - model.MIN_DURATION_MIN, start))
            stop = orig_stop
            preview = (start, range_end)
            span = (start, model.DAY_MINUTES)
            label = tr("planner.card.drag_start", "start {time}",
                       time=model.minutes_time(start))
        elif kind == "stop":
            stop = int(round((orig_stop + raw_delta) / snap) * snap)
            stop = max(range_start + model.MIN_DURATION_MIN,
                       min(range_end, stop))
            start = orig_start
            preview = (range_start, stop)
            span = (0, stop)
            label = tr("planner.card.drag_stop", "stop {time}",
                       time=model.minutes_time(stop))
        else:
            return
        conflicts = self._d_day_conflicts_for(
            self.planner_tasks, task["id"], *span)
        self._d_day_drag = {
            "task_id": task["id"], "kind": kind,
            "orig": (orig_start, orig_stop),
            "times": (start, stop),
            "preview": preview, "label": label,
            "conflicts": conflicts,
            "bubble_x": event_x, "bubble_y": drag["y"],
        }
        self._d_layouts = None
        self._d_redraw()

    def _d_clear_day_drag(self):
        self._d_day_drag = None

    def _d_commit_day_drag(self):
        drag = self._d_day_drag
        self._d_day_drag = None
        if drag is None:
            return False
        task = self._d_task(drag["task_id"])
        if task is None:
            return False
        start, stop = drag["times"]
        if (start, stop) == drag["orig"]:
            self._d_layouts = None
            self._d_redraw()
            return False
        if task.get("start_date") == task.get("stop_date"):
            task["start_time"] = model.minutes_time(start)
            task["stop_time"] = model.minutes_time(stop)
        elif drag["kind"] == "start":
            task["start_time"] = model.minutes_time(start)
        elif drag["kind"] == "stop":
            task["stop_time"] = model.minutes_time(stop)
        model.refresh_state(task)
        self._d_layouts = None
        self._d_changed()
        return True

    def _d_open_tech_menu(self, task, x_root, y_root):
        if task is None:
            return
        self.select_task(task["id"], reveal=False)
        menu = tk.Menu(self, tearoff=0)
        roster = self._d_roster.get(task["team"], [])
        if not roster:
            menu.add_command(label=tr("planner.card.no_tech", "No technicians"),
                             state="disabled")
        for name in roster:
            var = tk.BooleanVar(value=name in (task.get("techs") or []))
            menu.add_checkbutton(
                label=name, variable=var,
                command=lambda n=name: self._d_toggle_tech(task, n))
        self._d_tech_menu = menu
        try:
            menu.tk_popup(int(x_root), int(y_root))
        finally:
            try:
                menu.grab_release()
            except Exception:
                pass

    def _d_tech_color(self, name):
        return ui_styles.planner_tech_color(name)

    def _d_highlight_tech(self):
        """Technician currently highlighted by hover or a pinned roster dot."""
        return self._d_tech_hover or self._d_tech_pin

    def _d_toggle_pin_tech(self, name):
        if self._d_tech_pin == name:
            self._d_tech_pin = None
        else:
            self._d_tech_pin = name
        self._d_tech_hover = None
        self._d_redraw()

    def _d_set_density(self, value):
        if value not in ("compact", "comfort") or self._d_density == value:
            return
        self._d_density = value
        self._d_xoffset = 0
        self._d_offset = 0
        self._d_update_mode_buttons()
        self._d_redraw()
        self._d_emit()

    def _d_card_h(self, task=None, planned=None):
        if self._d_mode == "day":
            if planned is None:
                planned = task is None or task.get("start_date") is not None
            return self.D_DAY_CARD_H if planned else self.D_CARD_H
        return (self.D_CARD_H_COMFORT if self._d_density == "comfort"
                else self.D_CARD_H)

    def _d_row_h(self, task=None, planned=None):
        return self._d_card_h(task, planned) + 6

    def _d_card_h_for_start(self, start):
        return self._d_card_h(planned=start is not None)

    def _d_row_h_for_start(self, start):
        return self._d_card_h_for_start(start) + 6

    def _d_scroll_step(self):
        if self._d_mode == "day":
            return self.D_ROW_DAY
        return self._d_row_h_for_start(None)

    def _d_lane_height(self, placed, hidden):
        """Content height: Week segments stack per day; Day view stacks rich
        planned cards and compact backlog cards independently."""
        if self._d_mode == "day":
            planned_rows = max(
                (row for task, row, col in placed
                 if col is not None), default=-1) + 1
            backlog_rows = max(
                (row for task, row, col in placed
                 if col is None), default=-1) + 1
            planned_hidden = any(bucket != "backlog" for bucket in hidden)
            backlog_hidden = "backlog" in hidden
            if planned_hidden:
                planned_rows = max(planned_rows, self.D_DAY_CAP)
            if backlog_hidden:
                backlog_rows = max(backlog_rows, self.D_DAY_CAP)
            planned_h = max(1, planned_rows) * self._d_day_row_h()
            backlog_h = max(1, backlog_rows) * self.D_ROW
            if backlog_hidden:
                backlog_h += 20
            return self.D_LANE_PAD + max(planned_h, backlog_h) + 8
        rows = max((row for _task, row, _col in placed), default=-1) + 1
        rows = max(2, rows)
        if hidden:
            rows = max(rows, self.D_CAP)
        return (self.D_LANE_PAD + rows * self._d_row_h()
                + (20 if hidden else 0) + 8)

    def _d_build_layouts(self):
        visible = self._d_visible()
        layouts = {}
        self._d_ghost_map = {}
        if self._d_preview_info:
            for ghost in self._d_preview_info.get("ghosts") or []:
                _id, team, day, row, _label = ghost
                if 0 <= row < self.D_CAP:
                    self._d_ghost_map.setdefault((team, day), row)
        gutter_w = self._d_gutter() - 20
        for team in self._d_teams():
            items = [t for t in visible if t["team"] == team]
            if team in self._d_collapsed:
                layouts[team] = (items, [], {}, self.D_LANE_COLLAPSED)
                continue
            placed, hidden = self._d_layout(items, team)
            roster_h = self._d_roster_layout(team, gutter_w)[2]
            header_h = 35 + roster_h + 4 + 24
            height = max(self._d_lane_height(placed, hidden), header_h)
            layouts[team] = (items, placed, hidden, height)
        self._d_layouts = layouts

    def _d_lanes(self):
        if self._d_layouts is None:
            self._d_build_layouts()
        spans = []
        y = self.D_HEADER - self._d_offset
        total = 0
        for team in self._d_teams():
            height = self._d_layouts[team][3]
            spans.append((team, y, height))
            y += height
            total += height
        return spans, total

    def _d_layout(self, tasks, team=None):
        """Per-day segments: each day column has its own ordered row stack.

        Day mode packs timed cards into hour columns; overlap rows use time,
        priority and technician affinity (never manual rank).
        """
        if self._d_mode == "day":
            items = []
            for task in tasks:
                if task.get("start_date") is None:
                    continue
                interval = self._d_day_interval(task)
                if interval is None:
                    continue
                items.append((interval["start_min"], int(task["priority"]),
                              task["order"], interval, task))
            items.sort(key=lambda item: (item[0], item[1], item[2]))
            row_ends: list[int] = []
            tech_rows: dict[str, set[int]] = {}
            placed = []
            for _start, _prio, _order, interval, task in items:
                techs = [name for name in (task.get("techs") or [])
                         if name in self._d_roster.get(team, [])]
                free = [index for index, end in enumerate(row_ends)
                        if end <= interval["start_min"]]
                if not free:
                    row = len(row_ends)
                    row_ends.append(interval["stop_min"])
                else:
                    if len(techs) == 1:
                        prefs = tech_rows.get(techs[0], set())
                        preferred = [index for index in free if index in prefs]
                        row = preferred[0] if preferred else free[-1]
                    elif techs:
                        def affinity(index):
                            return sum(1 for name in techs
                                       if index in tech_rows.get(name, set()))
                        best = max(affinity(index) for index in free)
                        row = max(index for index in free
                                  if affinity(index) == best)
                    else:
                        row = free[-1]
                    row_ends[row] = interval["stop_min"]
                for name in techs:
                    tech_rows.setdefault(name, set()).add(row)
                placed.append((task, row, 0))
            hidden = {}
            cap = self._d_cap()
            backlog = sorted(
                [t for t in tasks if t.get("start_date") is None],
                key=lambda t: (t.get("rank", 0), t["order"]))
            for row, task in enumerate(backlog[:cap]):
                placed.append((task, row, None))
            if backlog[cap:]:
                hidden["backlog"] = backlog[cap:]
            return placed, hidden
        cap = self._d_cap()
        days = self._d_days()
        placed = []
        hidden: dict = {}
        for col, day in enumerate(days):
            bucket = sorted(
                [t for t in tasks if t.get("start_date") is not None
                 and t["start_date"] <= day <= t.get("stop_date")],
                key=lambda t: (model.day_rank(t, day), t["order"]))
            ghost_row = self._d_ghost_map.get((team, day))
            if ghost_row is not None and ghost_row < cap:
                for index, task in enumerate(bucket):
                    row = index if index < ghost_row else index + 1
                    if row < cap:
                        placed.append((task, row, col))
                    else:
                        hidden.setdefault(day, []).append(task)
                continue
            for row, task in enumerate(bucket[:cap]):
                placed.append((task, row, col))
            for task in bucket[cap:]:
                hidden.setdefault(day, []).append(task)
        backlog = sorted(
            [t for t in tasks if t.get("start_date") is None],
            key=lambda t: (t.get("rank", 0), t["order"]))
        for row, task in enumerate(backlog[:cap]):
            placed.append((task, row, None))
        for task in backlog[cap:]:
            hidden.setdefault("backlog", []).append(task)
        return placed, hidden

    def _d_offview_tasks(self):
        days = self._d_days()
        out = [t for t in self._d_visible()
               if model.offview_reason(t, days)]
        return sorted(out, key=lambda t: (t["start_date"], t["order"]))

    def _d_hit(self, item):
        self._d_hits.append(item)

    def _d_round(self, x1, y1, x2, y2, radius, **kw):
        return self._d_round_on(self._d_canvas, x1, y1, x2, y2, radius, **kw)

    def _d_truncate(self, text, width):
        limit = max(8, int(width / 5.4))
        return text if len(text) <= limit else text[:limit - 1].rstrip() + "\u2026"

    def _d_fit(self, text, font, width):
        if width <= 4:
            return ""
        if font.measure(text) <= width:
            return text
        text = text.rstrip()
        while text and font.measure(text + "\u2026") > width:
            text = text[:-1]
        return text.rstrip() + "\u2026"

    def _d_lane_hours(self, items):
        """Rough load of the lane in view: 4 h per day column a card covers,
        plus 4 h per unplanned card (prototype heuristic, not SAP data)."""
        days = self._d_days()
        hours = 0
        for task in items:
            if task.get("start_date") is None:
                hours += 4
                continue
            span = model.view_span(task, days)
            if span is not None:
                hours += (span.last - span.first + 1) * 4
        return hours

    def _d_roster_layout(self, team, width):
        return planner_roster.roster_layout(self, team, width)

    def _d_draw_roster(self, team, x0, y0, width):
        return planner_roster.draw_roster(self, team, x0, y0, width)

    def _d_lane_panel(self, team, y, h, items):
        return board_paint.lane_panel(self, team, y, h, items)

    # ---- inline technician editor ----------------------------------------------

    def _d_close_roster_editor(self):
        return planner_roster.close_roster_editor(self)

    def _d_find_lane_y(self, team):
        return planner_roster.find_lane_y(self, team)

    def _d_open_roster_editor(self, team, old=""):
        return planner_roster.open_roster_editor(self, team, old)

    def _d_roster_editor_error(self, editor, problem):
        return planner_roster.roster_editor_error(self, editor, problem)

    def _d_roster_editor_confirm(self, _event=None):
        return planner_roster.roster_editor_confirm(self, _event)

    def _d_roster_editor_cancel(self, _event=None):
        return planner_roster.roster_editor_cancel(self, _event)

    def _d_roster_editor_focus_out(self, _event=None):
        return planner_roster.roster_editor_focus_out(self, _event)

    def _d_collapsed_strip(self, items, y, h):
        return board_paint.collapsed_strip(self, items, y, h)

    def _d_redraw(self):
        return board_paint.redraw(self)

    def _d_card(self, x1, y1, card_w, task, span=None, **kw):
        return board_paint.card(self, x1, y1, card_w, task, span, **kw)

    def _d_more_chip(self, x1, y1, card_w, team, bucket, hidden):
        return board_paint.more_chip(self, x1, y1, card_w, team, bucket, hidden)

    # ---- hit testing / drop targets --------------------------------------------

    def _d_at(self, x, y):
        for (x1, y1, x2, y2, kind, data) in reversed(self._d_hits):
            if x1 <= x <= x2 and y1 <= y <= y2:
                return kind, data
        return None, None

    def _d_col_at_x(self, x, clamp=False):
        days = self._d_days()
        _width, _height, day_w = self._d_geom()
        content_x = x - self._d_days_x() + self._d_xoffset
        index = int(content_x // day_w)
        if clamp:
            return max(0, min(len(days) - 1, index))
        return index if 0 <= index < len(days) else None

    def _d_day_at_x(self, x):
        col = self._d_col_at_x(x)
        return None if col is None else self._d_days()[col]

    def _d_lane_at_y(self, y):
        for (team, lane_y, lane_h) in self._d_lanes()[0]:
            if lane_y <= y <= lane_y + lane_h:
                return team, lane_y, lane_h
        return None, None, None

    def _d_ranked_bucket(self, tasks, team, day):
        if day is None:
            items = [t for t in tasks
                     if t["team"] == team and t.get("start_date") is None]
            return sorted(items, key=lambda t: (t.get("rank", 0), t["order"]))
        items = [t for t in tasks
                 if t["team"] == team and t.get("start_date") is not None
                 and t["start_date"] <= day <= t.get("stop_date")]
        return sorted(items, key=lambda t: (model.day_rank(t, day), t["order"]))

    def _d_bucket(self, team, start):
        return self._d_ranked_bucket(self.planner_tasks, team, start)

    def _d_clone_tasks(self):
        out = []
        for task in self.planner_tasks:
            clone = dict(task)
            clone["day_ranks"] = dict(task.get("day_ranks") or {})
            clone["known"] = dict(task.get("known") or {})
            out.append(clone)
        return out

    def _d_renumber(self, tasks, team, day, ordered):
        for rank, item in enumerate(ordered):
            if day is None:
                item["rank"] = rank
            else:
                model.set_day_rank(item, day, rank)
                if item.get("start_date") == day:
                    item["rank"] = rank

    def _d_task_ordinal(self, tasks, task, team, day):
        bucket = self._d_ranked_bucket(tasks, team, day)
        for index, item in enumerate(bucket):
            if item["id"] == task["id"]:
                return index
        return None

    def _d_plan_meta(self, task, target_day, grab_day, offset_days=0):
        """Dates, anchor day and delta for moving ``task`` to ``target_day``."""
        old_start, old_stop = task.get("start_date"), task.get("stop_date")
        if target_day is None:
            return None, None, 0, None, None
        if old_start is None or old_stop is None:
            return target_day, target_day, 0, target_day, target_day
        if grab_day is None:
            grab_day = target_day - timedelta(days=offset_days)
        if not (old_start <= grab_day <= old_stop):
            grab_day = old_start + timedelta(
                days=max(0, min(offset_days, (old_stop - old_start).days)))
        raw_delta = (target_day - grab_day).days
        days = self._d_days()
        if days and target_day in days:
            min_delta = (days[0] - old_start).days
            max_delta = (days[-1] - old_stop).days
            delta = 0 if max_delta < min_delta else max(min_delta, min(max_delta, raw_delta))
        else:
            delta = raw_delta
        start = old_start + timedelta(days=delta)
        stop = old_stop + timedelta(days=delta)
        anchor_day = grab_day + timedelta(days=delta)
        return start, stop, delta, anchor_day, grab_day

    def _d_landing(self, task, day, offset_days=0):
        start, stop, _delta, _anchor, _grab = self._d_plan_meta(
            task, day, None, offset_days)
        return start, stop

    def _d_preview_move(self, task, team, day, index, offset_days=0,
                        grab_day=None, already_excluded=True):
        tasks = self._d_clone_tasks()
        worker = next(t for t in tasks if t["id"] == task["id"])
        old_team = task["team"]
        old_start, old_stop = task.get("start_date"), task.get("stop_date")
        old_days = []
        if old_start is not None and old_stop is not None:
            cur = old_start
            while cur <= old_stop:
                old_days.append(cur)
                cur += timedelta(days=1)
        old_rows = {}
        for d in old_days:
            ordinal = self._d_task_ordinal(self.planner_tasks, task, old_team, d)
            old_rows[d] = ordinal if ordinal is not None else 0
        if not already_excluded and day is not None:
            if old_team == team and old_start is not None and old_start <= day <= old_stop:
                bucket_ids = [t["id"] for t in self._d_bucket(team, day)]
                if task["id"] in bucket_ids and bucket_ids.index(task["id"]) < index:
                    index -= 1
        if day is None:
            worker["team"] = team
            worker["start_date"] = worker["stop_date"] = None
            worker["day_ranks"] = {}
            model.refresh_state(worker)
            bucket = [t for t in self._d_ranked_bucket(tasks, team, None)
                      if t["id"] != worker["id"]]
            idx = max(0, min(index, len(bucket)))
            bucket.insert(idx, worker)
            self._d_renumber(tasks, team, None, bucket)
            ghosts = [(task["id"], old_team, d, old_rows[d], "(old)")
                      for d in old_days]
            info = {"kind": "backlog", "task_id": task["id"],
                    "team": team, "day": None, "anchor_day": None,
                    "anchor_row": None, "index": idx, "delta": 0,
                    "grab_day": None, "old_team": old_team, "old_start": old_start,
                    "old_stop": old_stop, "old_rows": old_rows,
                    "ghosts": ghosts, "span_days": 1}
            return tasks, info
        new_start, new_stop, delta, anchor_day, grab_day = self._d_plan_meta(
            task, day, grab_day, offset_days)
        worker["team"] = team
        worker["start_date"], worker["stop_date"] = new_start, new_stop
        if old_start is not None and team == old_team and delta == 0:
            worker["day_ranks"] = dict(task.get("day_ranks") or {})
            model.refresh_state(worker)
            bucket = [t for t in self._d_ranked_bucket(tasks, team, anchor_day)
                      if t["id"] != worker["id"]]
            idx = max(0, min(index, len(bucket)))
            bucket.insert(idx, worker)
            self._d_renumber(tasks, team, anchor_day, bucket)
            info = {"kind": "reorder", "task_id": task["id"], "team": team,
                    "day": anchor_day, "anchor_day": anchor_day,
                    "anchor_row": idx, "index": idx, "delta": 0,
                    "grab_day": grab_day, "old_team": old_team, "old_start": old_start,
                    "old_stop": old_stop, "old_rows": old_rows,
                    "ghosts": [],
                    "span_days": (old_stop - old_start).days + 1}
            return tasks, info
        model.refresh_state(worker)
        if old_start is None or old_stop is None:
            worker["day_ranks"] = {}
            bucket = [t for t in self._d_ranked_bucket(tasks, team, anchor_day)
                      if t["id"] != worker["id"]]
            idx = max(0, min(index, len(bucket)))
            bucket.insert(idx, worker)
            self._d_renumber(tasks, team, anchor_day, bucket)
            info = {"kind": "move" if team == old_team else "move-team",
                    "task_id": task["id"], "team": team, "day": anchor_day,
                    "anchor_day": anchor_day, "anchor_row": idx, "index": idx,
                    "delta": 0, "grab_day": grab_day, "old_team": old_team,
                    "old_start": None, "old_stop": None, "old_rows": {},
                    "ghosts": [], "span_days": 1}
            return tasks, info
        new_days = []
        cur = new_start
        while cur <= new_stop:
            new_days.append(cur)
            cur += timedelta(days=1)
        caps = {}
        old_row_new = {}
        for d in new_days:
            bucket = [t for t in self._d_ranked_bucket(tasks, team, d)
                      if t["id"] != worker["id"]]
            caps[d] = len(bucket)
            source_day = d - timedelta(days=delta)
            old_row_new[d] = old_rows.get(source_day, 0)
        anchor_old = old_rows.get(grab_day, old_row_new.get(anchor_day, 0))
        anchor_drop = max(0, min(index, caps[anchor_day]))
        shift = anchor_drop - anchor_old
        values = {d: max(0, min(old_row_new[d] + shift, caps[d]))
                  for d in new_days}
        values[anchor_day] = anchor_drop
        ranked = sorted(new_days, key=lambda d: (old_row_new[d], d.toordinal()))
        for _ in range(len(ranked) + 1):
            changed = False
            for i in range(1, len(ranked)):
                left, right = ranked[i - 1], ranked[i]
                if right == anchor_day:
                    continue
                target = min(max(values[right], values[left]), caps[right])
                if target != values[right]:
                    values[right] = target
                    changed = True
            for i in range(len(ranked) - 2, -1, -1):
                left, right = ranked[i], ranked[i + 1]
                if left == anchor_day:
                    continue
                target = min(values[left], values[right])
                if target != values[left]:
                    values[left] = target
                    changed = True
            if not changed:
                break
        for d in new_days:
            bucket = [t for t in self._d_ranked_bucket(tasks, team, d)
                      if t["id"] != worker["id"]]
            bucket.insert(values[d], worker)
            self._d_renumber(tasks, team, d, bucket)
        worker["day_ranks"] = {
            key: value for key, value in worker["day_ranks"].items()
            if new_start <= model.coerce_date(key) <= new_stop
        } if worker.get("day_ranks") else {}
        ghosts = []
        for d in old_days:
            if team == old_team and new_start <= d <= new_stop:
                continue
            ghosts.append((task["id"], old_team, d, old_rows[d], "(old)"))
        info = {"kind": "move" if team == old_team else "move-team",
                "task_id": task["id"], "team": team, "day": anchor_day,
                "anchor_day": anchor_day, "anchor_row": values[anchor_day],
                "index": anchor_drop, "delta": delta, "grab_day": grab_day,
                "old_team": old_team,
                "old_start": old_start, "old_stop": old_stop,
                "old_rows": old_rows, "ghosts": ghosts,
                "span_days": (old_stop - old_start).days + 1}
        return tasks, info

    def _d_preview_resize(self, task, edge, target_day):
        tasks = self._d_clone_tasks()
        worker = next(t for t in tasks if t["id"] == task["id"])
        team = task["team"]
        old_start, old_stop = task.get("start_date"), task.get("stop_date")
        dates = model.resized_dates(task, edge, target_day)
        if dates is None or dates == (old_start, old_stop):
            return tasks, {"kind": "resize", "changed": False, "edge": edge,
                           "task_id": task["id"], "team": team,
                           "old_start": old_start, "old_stop": old_stop,
                           "ghosts": []}
        new_start, new_stop = dates
        old_days = []
        cur = old_start
        while cur <= old_stop:
            old_days.append(cur)
            cur += timedelta(days=1)
        old_rows = {}
        for d in old_days:
            ordinal = self._d_task_ordinal(self.planner_tasks, task, team, d)
            old_rows[d] = ordinal if ordinal is not None else 0
        worker["start_date"], worker["stop_date"] = new_start, new_stop
        worker["day_ranks"] = dict(task.get("day_ranks") or {})
        model.refresh_state(worker)
        removed = [d for d in old_days if not (new_start <= d <= new_stop)]
        for d in removed:
            bucket = [t for t in self._d_ranked_bucket(tasks, team, d)
                      if t["id"] != worker["id"]]
            self._d_renumber(tasks, team, d, bucket)
        cur = old_start - timedelta(days=1)
        while cur >= new_start:
            neighbor = cur + timedelta(days=1)
            ref = self._d_task_ordinal(tasks, worker, team, neighbor) or 0
            bucket = [t for t in self._d_ranked_bucket(tasks, team, cur)
                      if t["id"] != worker["id"]]
            bucket.insert(max(0, min(ref, len(bucket))), worker)
            self._d_renumber(tasks, team, cur, bucket)
            cur -= timedelta(days=1)
        cur = old_stop + timedelta(days=1)
        while cur <= new_stop:
            neighbor = cur - timedelta(days=1)
            ref = self._d_task_ordinal(tasks, worker, team, neighbor) or 0
            bucket = [t for t in self._d_ranked_bucket(tasks, team, cur)
                      if t["id"] != worker["id"]]
            bucket.insert(max(0, min(ref, len(bucket))), worker)
            self._d_renumber(tasks, team, cur, bucket)
            cur += timedelta(days=1)
        worker["day_ranks"] = {
            key: value for key, value in (worker.get("day_ranks") or {}).items()
            if new_start <= model.coerce_date(key) <= new_stop
        }
        ghosts = [(task["id"], team, d, old_rows[d], "(removed)")
                  for d in removed]
        info = {"kind": "resize", "changed": True, "edge": edge,
                "task_id": task["id"], "team": team,
                "old_start": old_start, "old_stop": old_stop,
                "anchor_day": None, "ghosts": ghosts}
        return tasks, info

    def _d_commit_preview(self, tasks):
        by_id = {t["id"]: t for t in self.planner_tasks}
        for preview in tasks:
            real = by_id.get(preview["id"])
            if real is None:
                continue
            old_key = (real["team"], real.get("start_date"), real.get("stop_date"))
            new_key = (preview["team"], preview.get("start_date"),
                       preview.get("stop_date"))
            real["team"] = preview["team"]
            real["start_date"] = preview.get("start_date")
            real["stop_date"] = preview.get("stop_date")
            real["rank"] = preview.get("rank", 0)
            real["day_ranks"] = dict(preview.get("day_ranks") or {})
            if old_key != new_key:
                self._d_keep_team_techs(real)
                model.refresh_state(real)

    def _d_clear_preview(self):
        self._d_preview_tasks = None
        self._d_preview_info = None
        self._d_ghost_map = {}
        return board_paint.clear_preview(self)

    def _d_cols_for(self, start, stop):
        return [i for i, d in enumerate(self._d_days()) if start <= d <= stop]

    def _d_drag_hole_row(self, task, grab_day):
        if self._d_preview_info and self._d_preview_info.get("anchor_row") is not None:
            return int(self._d_preview_info["anchor_row"])
        day = grab_day or task.get("start_date")
        bucket = self._d_bucket(task["team"], day)
        for index, item in enumerate(bucket):
            if item["id"] == task["id"]:
                return index
        return 0

    def _d_insertion_index(self, team, day, lane_y, pointer_y, task, grab_day):
        if self._d_layouts is None:
            self._d_build_layouts()
        placed = self._d_layouts.get(team, (None, [], None, 0))[1]
        days = self._d_days()
        col_index = None
        if day is not None and day in days:
            col_index = days.index(day)
        positions = [(row, t) for t, row, col in placed
                     if col == col_index and t["id"] != task["id"]]
        has_card = any(t["id"] == task["id"] for t, row, col in placed
                       if col == col_index)
        if not has_card:
            hole = max(0, self._d_drag_hole_row(task, grab_day))
            positions = [(row + (1 if row >= hole else 0), t)
                         for row, t in positions]
        planned = day is not None
        card_h = self._d_card_h(planned=planned)
        step = self._d_row_h(planned=planned)
        top = lane_y + self.D_LANE_PAD
        index = 0
        for row, _item in sorted(positions, key=lambda pair: pair[0]):
            centre = top + row * step + card_h / 2
            if pointer_y > centre:
                index += 1
        return max(0, min(index, len(positions)))

    def _d_drop_target(self, x, y, task=None, offset_days=0, grab_day=None):
        if y < self.D_HEADER or x < self._d_gutter():
            return None
        team, lane_y, _lane_h = self._d_lane_at_y(y)
        if team is None:
            return None
        if x < self._d_days_x():
            day = None
            index = self._d_insertion_index(team, None, lane_y, y, task, grab_day) \
                if task is not None else 0
            return team, day, index
        day = self._d_day_at_x(x)
        if day is None:
            return None
        anchor_day = day
        if task is not None:
            _s, _e, _d, anchor_day, _g = self._d_plan_meta(
                task, day, grab_day, offset_days)
        index = self._d_insertion_index(team, anchor_day, lane_y, y, task, grab_day) \
            if task is not None else 0
        return team, day, index

    def _d_draw_drop_preview(self, x, y, task, offset_days=0, grab_day=None,
                             already_excluded=True):
        target = self._d_drop_target(x, y, task, offset_days, grab_day)
        if target is None:
            self._d_clear_preview()
            return False
        team, day, index = target
        tasks, info = self._d_preview_move(
            task, team, day, index, offset_days, grab_day, already_excluded)
        self._d_preview_tasks = tasks
        self._d_preview_info = info
        self._d_layouts = None
        self._d_redraw()
        return True

    def _d_draw_resize_preview(self, task, edge, target_day):
        tasks, info = self._d_preview_resize(task, edge, target_day)
        self._d_preview_tasks = tasks
        self._d_preview_info = info
        self._d_layouts = None
        self._d_redraw()
        return info

    def _d_resize_day_at_x(self, x, edge):
        days = self._d_days()
        if not days:
            return None
        if len(days) == 1:
            return days[0]
        x_start = self._d_days_x() - self._d_xoffset
        day_w = self._d_geom()[2]
        rel = (x - x_start - day_w / 2) / day_w
        if abs(rel - round(rel)) < 1e-9:
            rel = float(round(rel))
        index = math.floor(rel) if edge == "stop" else math.ceil(rel)
        index = max(0, min(len(days) - 1, int(index)))
        return days[index]

    # ---- mouse -------------------------------------------------------------------

    def _d_press(self, event):
        return board_input.press(self, event)

    def _d_double_click(self, event):
        return board_input.double_click(self, event)

    def _d_hover(self, event):
        return board_input.hover(self, event)

    def _d_leave(self, _event=None):
        return board_input.leave(self, _event)

    def _d_motion(self, event):
        return board_input.motion(self, event)

    def _d_release(self, event):
        return board_input.release(self, event)

    def _d_apply_drop(self, task, team, day, index, offset_days=0,
                      already_excluded=False, grab_day=None):
        """Drop a card (and the rest of the selection) on a lane/day cell."""
        old_start = task.get("start_date")
        tasks, info = self._d_preview_move(
            task, team, day, index, offset_days, grab_day, already_excluded)
        by_id = {t["id"]: t for t in tasks}
        worker = by_id[task["id"]]
        start = worker.get("start_date")
        delta = (start - old_start).days if start is not None and old_start is not None else None
        others = [t for t in self._d_selected_tasks()
                  if t is not task and task["id"] in self._d_selection]
        self._d_commit_preview(tasks)
        for other in others:
            other["team"] = team
            self._d_keep_team_techs(other)
            if day is None:
                model.unplan(other)
            elif delta is not None and other.get("start_date") is not None:
                model.move_dates(other, delta)
            else:
                model.plan_on(other, day)
            self._d_place_last(other)
            model.refresh_state(other)
        self._d_preview_tasks = None
        self._d_preview_info = None
        self._d_ghost_map = {}
        self._d_layouts = None
        self._d_changed()

    def _d_reorder(self, task, team, start, index, was_in_cell=False):
        bucket = self._d_bucket(team, start)
        if was_in_cell:
            current = next((i for i, item in enumerate(bucket) if item is task),
                           None)
            if current is not None and current < index:
                index -= 1
        bucket = [item for item in bucket if item is not task]
        index = max(0, min(index, len(bucket)))
        bucket.insert(index, task)
        self._d_renumber(self.planner_tasks, team, start, bucket)

    def _d_wheel(self, event):
        return board_input.wheel(self, event)

    def _d_scroll(self, *args):
        return board_input.scroll(self, *args)

    def _d_scroll_x(self, *args):
        return board_input.scroll_x(self, *args)

    def _d_ensure_visible(self, task):
        return board_input.ensure_visible(self, task)

    # ---- context menu / priority menu -------------------------------------------

    def _d_priority_menu(self, task, event):
        return board_input.priority_menu(self, task, event)

    def _d_set_priority_of(self, task, code):
        return board_input.set_priority_of(self, task, code)

    def _d_context_menu(self, event):
        return board_input.context_menu(self, event)

    # ---- keyboard ----------------------------------------------------------------

    SHORTCUTS = (
        ("Arrows", "planner.help.arrows", "Move the selection between cards"),
        ("Enter / double-click", "planner.help.enter",
         "Edit the selected card in the details panel"),
        ("Esc", "planner.help.esc", "Cancel a drag, then clear the selection"),
        ("1 - 4", "planner.help.priority", "Set the priority"),
        ("Alt+Left / Alt+Right", "planner.help.shift",
         "Move the card one workday earlier / later"),
        ("Ctrl+Up / Ctrl+Down", "planner.help.team",
         "Move the card to the previous / next team"),
        ("Delete", "planner.help.backlog", "Move to the team backlog (unplanned)"),
        ("Ctrl+click, Ctrl+A", "planner.help.multi",
         "Select several cards / all visible cards"),
        ("Ctrl+R", "planner.help.revert", "Discard staged changes of the selection"),
        ("Ctrl+Left / Ctrl+Right", "planner.help.week", "Previous / next week"),
        ("T", "planner.help.today", "Go to today"),
        ("Ctrl+F", "planner.help.search", "Search"),
        ("Ctrl+B", "planner.help.panel", "Show / hide the details panel"),
        ("F1", "planner.help.help", "This list"),
    )

    def _d_bind_keys(self, canvas):
        return board_input.bind_keys(self, canvas)

    def _d_key_other(self, event):
        return board_input.key_other(self, event)

    def _d_key_bulk(self, action, value=""):
        return board_input.key_bulk(self, action, value)

    def _d_key_team(self, step):
        return board_input.key_team(self, step)

    def _d_key_open(self):
        return board_input.key_open(self)

    def _d_key_escape(self):
        return board_input.key_escape(self)

    def _d_select_all(self):
        return board_input.select_all(self)

    def _d_nav(self, dx, dy):
        return board_input.nav(self, dx, dy)

    def _d_install_shortcuts(self):
        return board_input.install_shortcuts(self)

    def _d_focus_search(self):
        return board_input.focus_search(self)

    # ---- popovers ----------------------------------------------------------------

    def _d_popover(self, title, size="400x360"):
        return board_popovers.popover(self, title, size)

    def _d_show_popover(self, win):
        return board_popovers.show_popover(self, win)

    def _d_task_row(self, parent, task, extra, command=None):
        return board_popovers.task_row(self, parent, task, extra, command)

    def _d_more_popover(self, team, bucket, hidden):
        return board_popovers.more_popover(self, team, bucket, hidden)

    def _d_offview_popover(self):
        return board_popovers.offview_popover(self)

    def _d_goto_task(self, task):
        return board_popovers.goto_task(self, task)

    def _d_help_popover(self):
        return board_popovers.help_popover(self)
