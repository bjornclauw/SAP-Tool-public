"""Planner header timeline: compact 5-week strip, chevrons and density toggle.

The strip is a single Canvas row with no native scrollbar: five weeks around
the selected week share the available width (month labels drop first on narrow
windows), and real chevron buttons page the window.  Clicking a week selects
Week mode; clicking a day letter selects Day mode; Ctrl+click a day letter
toggles that weekday in the hybrid week view.  Bottom bars inside the week and
day cells mark planned work without adding height.
"""

from __future__ import annotations

import math
import tkinter as tk
import tkinter.font as tkfont
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

import customtkinter as ctk

from tools import planner_model as model
from ui import ui_styles
from ui.planner_detail import tr

P = ui_styles.PLANNER_COLORS
MONTH_SHORT = (
    "jan", "feb", "mar", "apr", "may", "jun",
    "jul", "aug", "sep", "oct", "nov", "dec",
)
MONTH_LONG = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)
DAY_FALLBACK = ("M", "T", "W", "T", "F", "S", "S")
WEEKDAY_FALLBACK = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def _month_short(month: int) -> str:
    index = max(0, min(11, int(month) - 1))
    return tr(f"planner.month.short.{index}", MONTH_SHORT[index])


def _month_long(month: int) -> str:
    index = max(0, min(11, int(month) - 1))
    return tr(f"planner.month.long.{index}", MONTH_LONG[index])


def _day_letter(index: int) -> str:
    return tr(f"planner.day_letter.{index}", DAY_FALLBACK[index])


def _weekday_short(day: date) -> str:
    idx = day.weekday()
    return tr(f"planner.day.{idx}", WEEKDAY_FALLBACK[idx])


def _week_range_text(monday: date) -> str:
    end = monday + timedelta(days=6)
    if monday.month == end.month and monday.year == end.year:
        return (f"{monday.day}\u2013{end.day} "
                f"{_month_short(monday.month)}")
    if monday.year == end.year:
        return (f"{monday.day} {_month_short(monday.month)} \u2013 "
                f"{end.day} {_month_short(end.month)}")
    return (f"{monday.day} {_month_short(monday.month)} {monday.year} \u2013 "
            f"{end.day} {_month_short(end.month)} {end.year}")


def _month_edge_text(day: date) -> str:
    return f"{_month_short(day.month)} {day.year}".upper()


def _rounded(canvas: tk.Canvas, x1: float, y1: float, x2: float, y2: float,
             radius: float, **kw) -> int:
    radius = max(0.0, min(float(radius),
                          (x2 - x1) / 2 - 0.5,
                          (y2 - y1) / 2 - 0.5))
    if radius <= 0.5:
        return canvas.create_rectangle(x1, y1, x2, y2, **kw)
    points: list[float] = []
    for cx, cy, start in ((x2 - radius, y1 + radius, -90),
                          (x2 - radius, y2 - radius, 0),
                          (x1 + radius, y2 - radius, 90),
                          (x1 + radius, y1 + radius, 180)):
        for step in range(5):
            angle = math.radians(start + 90 * step / 4)
            points.extend((cx + radius * math.cos(angle),
                           cy + radius * math.sin(angle)))
    return canvas.create_polygon(points, **kw)


class _TipWindow:
    """One small borderless tooltip shared by a widget."""

    def __init__(self, master: tk.Misc):
        self.master = master
        self.win: tk.Toplevel | None = None
        self.label: tk.Label | None = None
        self.text = ""

    def show(self, text: str, x_root: int, y_root: int) -> None:
        if not text:
            self.hide()
            return
        self.text = text
        if self.win is None or not self.win.winfo_exists():
            self.win = tk.Toplevel(self.master)
            self.win.withdraw()
            self.win.overrideredirect(True)
            try:
                self.win.attributes("-topmost", True)
            except Exception:
                pass
            self.label = tk.Label(
                self.win, text=text, bg=P["panel"], fg=P["text"],
                font=("Segoe UI", 9), padx=8, pady=4, justify="left",
                relief="solid", bd=1)
            self.label.pack()
        elif self.label is not None:
            self.label.configure(text=text)
        if self.win is None:
            return
        self.win.update_idletasks()
        width = self.win.winfo_reqwidth()
        height = self.win.winfo_reqheight()
        x = int(x_root) + 12
        y = int(y_root) + 18
        try:
            screen_w = self.win.winfo_screenwidth()
            screen_h = self.win.winfo_screenheight()
            x = min(x, max(0, screen_w - width - 6))
            y = min(y, max(0, screen_h - height - 6))
        except Exception:
            pass
        self.win.geometry(f"+{x}+{y}")
        self.win.deiconify()
        try:
            self.win.lift()
        except Exception:
            pass

    def move(self, x_root: int, y_root: int) -> None:
        if self.win is not None and self.win.winfo_exists():
            self.show(self.text, x_root, y_root)

    def hide(self) -> None:
        if self.win is not None:
            try:
                self.win.withdraw()
            except Exception:
                pass

    def destroy(self) -> None:
        if self.win is not None:
            try:
                self.win.destroy()
            except Exception:
                pass
            self.win = None
            self.label = None


def bind_tooltip(widget: tk.Misc, text_fn: Callable[[], str]) -> None:
    """Attach a hover tooltip to a normal button."""
    tip = _TipWindow(widget)

    def show(_event=None):
        try:
            text = text_fn()
            tip.show(text, widget.winfo_rootx() + 8,
                     widget.winfo_rooty() + widget.winfo_height() + 4)
        except Exception:
            pass

    def hide(_event=None):
        tip.hide()

    widget.bind("<Enter>", show, add="+")
    widget.bind("<Leave>", hide, add="+")
    widget.bind("<ButtonPress>", hide, add="+")
    try:
        widget._planner_tip = tip  # type: ignore[attr-defined]
    except Exception:
        pass


class PlannerTimeline(ctk.CTkFrame):
    """Five-week single-row navigator for the Planner header."""

    def __init__(self, master,
                 on_step: Callable[[int], None],
                 on_today: Callable[[], None],
                 on_select_week: Callable[[date], None],
                 on_select_day: Callable[[date], None],
                 on_toggle_day: Callable[[date], None],
                 get_week: Callable[[], date],
                 get_mode: Callable[[], str],
                 get_selected_day: Callable[[], date],
                 get_visible_weekdays: Callable[[], set[int]],
                 get_planned_ranges: Callable[[], list[tuple[date, date]]],
                 on_reset_days: Callable[[], None] | None = None):
        super().__init__(master, fg_color=P["panel"], border_width=1,
                         border_color=P["faint"], corner_radius=10,
                         height=40)
        self.grid_propagate(False)
        self._on_step = on_step
        self._on_today = on_today
        self._on_select_week = on_select_week
        self._on_select_day = on_select_day
        self._on_toggle_day = on_toggle_day
        self._on_reset_days = on_reset_days
        self._get_week = get_week
        self._get_mode = get_mode
        self._get_selected_day = get_selected_day
        self._get_visible_weekdays = get_visible_weekdays
        self._get_planned_ranges = get_planned_ranges
        self._hits: list[dict[str, Any]] = []
        self._tip = _TipWindow(self)
        self._hover_hit: tuple | None = None

        self._font_week = tkfont.Font(family="Segoe UI", size=10, weight="bold")
        self._font_day = tkfont.Font(family="Segoe UI", size=8, weight="bold")
        self._font_month = tkfont.Font(family="Segoe UI", size=8, weight="bold")
        self._font_other = tkfont.Font(family="Segoe UI", size=9, weight="bold")

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._prev_btn = self._chevron("\u2039", -1)
        self._prev_btn.grid(row=0, column=0, padx=(4, 0), pady=4, sticky="ns")
        self._canvas = tk.Canvas(self, height=32, bg=P["panel"],
                                 highlightthickness=0, bd=0)
        self._canvas.grid(row=0, column=1, sticky="nsew", pady=3)
        self._next_btn = self._chevron("\u203a", 1)
        self._next_btn.grid(row=0, column=2, padx=(0, 2), pady=4, sticky="ns")
        self._today_btn = ctk.CTkButton(
            self, text="\u25cf", width=28, height=30, corner_radius=8,
            fg_color="transparent", hover_color=P["chip"],
            text_color=P["conflict"], font=("Segoe UI", 9, "bold"),
            command=self._on_today)
        self._today_btn.grid(row=0, column=3, padx=(0, 4), pady=4, sticky="ns")
        bind_tooltip(self._today_btn,
                     lambda: tr("planner.timeline.today", "Go to today"))
        self._prev_tip = _TipWindow(self)
        self._next_tip = _TipWindow(self)
        self._bind_chevron_tip(self._prev_btn, self._prev_tip, -1)
        self._bind_chevron_tip(self._next_btn, self._next_tip, 1)

        self._canvas.bind("<Configure>", lambda _e: self._redraw())
        self._canvas.bind("<Button-1>", self._click)
        self._canvas.bind("<Double-Button-1>", self._double_click)
        self._canvas.bind("<Motion>", self._motion)
        self._canvas.bind("<Leave>", self._leave)

    def _chevron(self, text: str, step: int) -> ctk.CTkButton:
        return ctk.CTkButton(
            self, text=text, width=28, height=30, corner_radius=8,
            fg_color="transparent", hover_color=P["chip"],
            text_color=P["muted"], font=("Segoe UI", 16),
            command=lambda: self._on_step(step))

    def _bind_chevron_tip(self, widget, tip: _TipWindow, step: int) -> None:
        def show(_event=None):
            mode = self._get_mode()
            if mode == "day":
                key, default = (("planner.timeline.prev_day", "Previous day")
                                if step < 0 else
                                ("planner.timeline.next_day", "Next day"))
            else:
                key, default = (("planner.timeline.prev_week", "Previous week")
                                if step < 0 else
                                ("planner.timeline.next_week", "Next week"))
            tip.show(tr(key, default), widget.winfo_rootx() + 6,
                     widget.winfo_rooty() + widget.winfo_height() + 4)

        widget.bind("<Enter>", show, add="+")
        widget.bind("<Leave>", lambda _e: tip.hide(), add="+")
        widget.bind("<ButtonPress>", lambda _e: tip.hide(), add="+")

    def refresh(self) -> None:
        self._redraw()

    def destroy(self) -> None:
        for tip in (self._tip, self._prev_tip, self._next_tip):
            tip.destroy()
        super().destroy()

    # ---- data helpers ------------------------------------------------------------

    def _counts_for_week(self, monday: date) -> tuple[int, list[int]]:
        end = monday + timedelta(days=6)
        ranges = []
        try:
            ranges = list(self._get_planned_ranges())
        except Exception:
            pass
        day_counts = []
        for offset in range(7):
            day = monday + timedelta(days=offset)
            day_counts.append(sum(1 for start, stop in ranges
                                  if start <= day <= stop))
        week_count = sum(1 for start, stop in ranges
                         if start <= end and stop >= monday)
        return week_count, day_counts

    def _week_tip(self, monday: date, count: int) -> str:
        return tr("planner.timeline.week_tip",
                  "Week {week} · {range} · {count} cards",
                  week=model.iso_week(monday),
                  range=_week_range_text(monday), count=count)

    def _day_tip(self, day: date, count: int) -> str:
        text = tr("planner.timeline.day_tip",
                  "{day} {date} · {count} cards",
                  day=_weekday_short(day),
                  date=f"{day.day} {_month_short(day.month)}", count=count)
        if self._get_mode() == "day":
            if day == self._get_selected_day():
                hint = tr("planner.timeline.ctrl_add_other",
                          "Ctrl+click another day to add it to the week view")
            else:
                hint = tr("planner.timeline.ctrl_add",
                          "Ctrl+click to add this day to the week view")
        else:
            hint = tr("planner.timeline.ctrl_hint",
                      "Ctrl+click to show/hide this day")
        return f"{text}\n{hint}"

    # ---- drawing -----------------------------------------------------------------

    def _redraw(self) -> None:
        canvas = self._canvas
        try:
            if not canvas.winfo_exists():
                return
        except Exception:
            return
        canvas.delete("all")
        self._hits = []
        self._hover_hit = None
        width = canvas.winfo_width()
        height = canvas.winfo_height()
        if width < 60:
            return
        cy = height / 2
        mode = self._get_mode()
        selected_monday = model.monday_of(self._get_week())
        selected_day = self._get_selected_day()
        visible_weekdays = set(self._get_visible_weekdays())
        week_prefix = tr("planner.timeline.week_short", "W")
        weeks = [selected_monday + timedelta(days=7 * offset)
                 for offset in range(-2, 3)]
        week_counts = [self._counts_for_week(day) for day in weeks]
        labels = [f"{week_prefix}{model.iso_week(day):02d}" for day in weeks]
        day_letters = [_day_letter(index) for index in range(7)]
        day_measure = max(self._font_day.measure(letter)
                          for letter in day_letters)
        other_measure = max(self._font_other.measure(label)
                            for index, label in enumerate(labels)
                            if index != 2)
        selected_label_w = self._font_week.measure(labels[2])
        day_slot = max(14.0, min(24.0, day_measure + 6.0))
        compact_w = max(30.0, other_measure + 12.0)
        gap = 4.0
        sel_pad_l = 8.0
        sel_pad_r = 7.0
        sep_w = 8.0
        selected_w = (sel_pad_l + selected_label_w + sep_w
                      + day_slot * 7 + sel_pad_r)

        first_edge = weeks[0]
        last_edge = weeks[-1] + timedelta(days=6)
        left_month = _month_edge_text(first_edge)
        right_month = _month_edge_text(last_edge)
        if right_month == left_month:
            right_month = ""
        month_l_w = self._font_month.measure(left_month) if left_month else 0
        month_r_w = self._font_month.measure(right_month) if right_month else 0
        month_pad = (max(month_l_w, month_r_w) + 16) if (left_month or right_month) else 4
        min_total = selected_w + compact_w * 4
        show_months = width >= min_total + month_pad * 2 + gap * 6 + 24
        if not show_months:
            month_pad = 4

        available = max(40, width - month_pad * 2)
        # Shrink paddings / day slots before ever clipping the row.
        while (selected_w + compact_w * 4 + gap * 6) > available:
            if day_slot > 14.0:
                day_slot -= 1.0
                selected_w -= 7.0
            elif gap > 2.0:
                gap -= 1.0
            elif compact_w > 24.0:
                compact_w -= 2.0
            else:
                break
        total_cells = selected_w + compact_w * 4
        spread_gap = max(gap, (available - total_cells) / 6)
        region_x1 = month_pad
        region_x2 = width - month_pad
        if show_months:
            if left_month:
                canvas.create_text(4, cy, text=left_month, anchor="w",
                                   fill=P["muted"], font=self._font_month)
            if right_month:
                canvas.create_text(width - 4, cy, text=right_month,
                                   anchor="e", fill=P["muted"],
                                   font=self._font_month)
        else:
            region_x1 = 4
            region_x2 = width - 4
            spread_gap = max(gap, (region_x2 - region_x1 - total_cells) / 6)

        x = region_x1 + spread_gap
        for index, monday in enumerate(weeks):
            if index == 2:
                self._draw_selected_pill(
                    canvas, x, cy, selected_w, height, monday, mode,
                    selected_day, visible_weekdays, week_counts[2],
                    labels[2], day_letters, day_slot)
                x += selected_w + spread_gap
                continue
            count, _days = week_counts[index]
            x1, x2 = x, x + compact_w
            y1, y2 = cy - 15, cy + 15
            text_item = canvas.create_text(
                (x1 + x2) / 2, cy - 2, text=labels[index],
                anchor="center", fill=P["title"], font=self._font_other)
            if count:
                bbox = canvas.bbox(text_item)
                if bbox:
                    centre = (bbox[0] + bbox[2]) / 2
                    ink_w = bbox[2] - bbox[0]
                    bar_w = max(5.0, min(10.0, ink_w * 0.65))
                    canvas.create_rectangle(
                        centre - bar_w / 2, y2 - 5, centre + bar_w / 2,
                        y2 - 3, fill=P["accent"], outline="")
            self._hits.append({
                "x1": x1, "y1": y1, "x2": x2, "y2": y2,
                "kind": "week", "date": monday,
                "tip": self._week_tip(monday, count),
            })
            x += compact_w + spread_gap

    def _draw_selected_pill(self, canvas, x, cy, width, height,
                            monday, mode, selected_day, visible_weekdays,
                            week_data, label, day_letters, day_slot):
        count, day_counts = week_data
        y1 = cy - 17
        y2 = cy + 17
        x1 = x
        x2 = x + width
        if mode == "week":
            _rounded(canvas, x1, y1, x2, y2, 9, fill=P["accent"], outline="")
        else:
            _rounded(canvas, x1, y1, x2, y2, 9,
                     fill=P["accent_soft"], outline="")
        self._hits.append({
            "x1": x1, "y1": y1, "x2": x2, "y2": y2,
            "kind": "week", "date": monday,
            "tip": self._week_tip(monday, count),
        })
        code_color = P["accent_ink"] if mode == "week" else P["text"]
        cursor = x1 + 8
        canvas.create_text(cursor, cy - 1, text=label, anchor="w",
                           fill=code_color, font=self._font_week)
        cursor += self._font_week.measure(label) + 4
        canvas.create_text(cursor, cy - 2, text="\u00b7", anchor="w",
                           fill=code_color, font=self._font_week)
        cursor += 8
        for index, letter in enumerate(day_letters):
            day = monday + timedelta(days=index)
            slot_center = cursor + day_slot * (index + 0.5)
            included = index in visible_weekdays
            active = mode == "day" and day == selected_day
            weekend = index >= 5
            if active:
                _rounded(canvas, slot_center - day_slot / 2 + 1, y1 + 4,
                         slot_center + day_slot / 2 - 2, y2 - 4, 4,
                         fill=P["accent"], outline="")
            if active:
                color = P["accent_ink"]
            elif not included:
                color = P["soft"] if mode == "week" else P["faint"]
            elif mode == "week":
                color = P["weekend_on_accent"] if weekend else P["accent_ink"]
            else:
                color = P["weekend"] if weekend else P["title"]
            text_item = canvas.create_text(slot_center, cy - 1, text=letter,
                                           anchor="center", fill=color,
                                           font=self._font_day)
            work_count = day_counts[index]
            if work_count:
                bbox = canvas.bbox(text_item)
                if active:
                    bar_color = P["accent_ink"]
                elif mode == "week":
                    bar_color = P["accent_ink"] if included else P["soft"]
                else:
                    bar_color = P["accent"] if included else P["soft"]
                if bbox:
                    centre = (bbox[0] + bbox[2]) / 2
                    ink_w = bbox[2] - bbox[0]
                    bar_w = max(4.0, min(7.0, ink_w * 0.65))
                    canvas.create_rectangle(
                        centre - bar_w / 2, y2 - 6.5, centre + bar_w / 2,
                        y2 - 4.5, fill=bar_color, outline="")
            self._hits.append({
                "x1": slot_center - day_slot / 2,
                "y1": y1, "x2": slot_center + day_slot / 2, "y2": y2,
                "kind": "day", "date": day,
                "tip": self._day_tip(day, work_count),
            })

    # ---- input -------------------------------------------------------------------

    def _hit_at(self, x: float, y: float) -> dict[str, Any] | None:
        for hit in reversed(self._hits):
            if hit["x1"] <= x <= hit["x2"] and hit["y1"] <= y <= hit["y2"]:
                return hit
        return None

    def _motion(self, event) -> None:
        hit = self._hit_at(event.x, event.y)
        self._canvas.configure(cursor="hand2" if hit else "")
        if hit is None:
            self._tip.hide()
            self._hover_hit = None
            return
        key = (hit["kind"], hit["date"])
        if self._hover_hit != key:
            self._hover_hit = key
            self._tip.show(hit["tip"], event.x_root, event.y_root)
        else:
            self._tip.move(event.x_root, event.y_root)

    def _leave(self, _event=None) -> None:
        self._tip.hide()
        self._hover_hit = None
        self._canvas.configure(cursor="")

    def _click(self, event) -> None:
        self._tip.hide()
        hit = self._hit_at(event.x, event.y)
        if hit is None:
            return
        if hit["kind"] == "week":
            self._on_select_week(hit["date"])
        elif event.state & 0x0004:
            self._on_toggle_day(hit["date"])
        else:
            self._on_select_day(hit["date"])

    def _double_click(self, event) -> None:
        self._tip.hide()
        hit = self._hit_at(event.x, event.y)
        if (hit is None or hit["kind"] != "week"
                or self._on_reset_days is None):
            return
        if hit["date"] == model.monday_of(self._get_week()):
            self._on_reset_days()


class DensityToggle(ctk.CTkFrame):
    """Two-icon compact/comfortable density switch."""

    def __init__(self, master, on_change: Callable[[str], None]):
        super().__init__(master, fg_color=P["panel"], border_width=1,
                         border_color=P["border"], corner_radius=8, height=30)
        self._on_change = on_change
        self._value = "compact"
        self._enabled = True
        self._buttons: dict[str, tk.Canvas] = {}
        for column, value in enumerate(("compact", "comfort")):
            canvas = tk.Canvas(self, width=27, height=28, bg=P["panel"],
                               highlightthickness=0, bd=0, takefocus=1)
            canvas.grid(row=0, column=column, padx=(1 if column == 0 else 0, 1),
                        pady=1)
            canvas.bind("<Button-1>", lambda _e, v=value: self._choose(v))
            canvas.bind("<space>", lambda _e, v=value: self._choose(v))
            canvas.bind("<Return>", lambda _e, v=value: self._choose(v))
            bind_tooltip(
                canvas,
                lambda v=value: tr(
                    "planner.timeline.density_compact" if v == "compact"
                    else "planner.timeline.density_comfort",
                    "Compact view" if v == "compact" else "Comfortable view"))
            self._buttons[value] = canvas
        self._draw_icons()

    def set_value(self, value: str, enabled: bool = True) -> None:
        if value not in self._buttons:
            value = "compact"
        if value == self._value and enabled == self._enabled:
            return
        self._value = value
        self._enabled = enabled
        self._draw_icons()

    def _choose(self, value: str) -> None:
        if not self._enabled or value == self._value:
            return
        self._value = value
        self._draw_icons()
        self._on_change(value)

    def _draw_icons(self) -> None:
        for value, canvas in self._buttons.items():
            canvas.delete("all")
            active = self._enabled and value == self._value
            bg = P["accent_soft"] if active else P["panel"]
            canvas.configure(bg=bg)
            if value == "compact":
                ys = (6, 10, 14, 18, 22)
            else:
                ys = (8, 14, 20)
            color = (P["accent"] if active else
                     (P["muted"] if self._enabled else P["faint"]))
            for y in ys:
                canvas.create_line(6, y, 21, y, fill=color, width=2,
                                   capstyle="round")
