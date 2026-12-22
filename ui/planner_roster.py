"""Planner technician roster: Canvas layout, chips and inline editor."""

from __future__ import annotations

import tkinter as tk

from tools import planner_model as model
from ui import ui_styles
from ui.planner_board_paint import LANE_ROSTER_Y, lane_header_top
from ui.planner_detail import (
    message_text,
)

P = ui_styles.PLANNER_COLORS
PRIORITY_BY_CODE = ui_styles.PLANNER_PRIORITY
LIGHT_BG = P["bg"]
LIGHT_PANEL = P["panel"]
LIGHT_BORDER = P["border"]
LIGHT_TEXT = P["text"]
LIGHT_MUTED = P["muted"]

ROSTER_CHIP_H = 18
ROSTER_ROW_STEP = 21
ROSTER_GAP = 4
ROSTER_ADD_W = 20


def roster_layout(board, team, width):
    """Wrap the team's technician chips inside ``width``.

    Returns ``(chips, add_rect, height)`` with lane-relative coordinates;
    each chip is ``(name, label, x, y, w)`` and ``add_rect`` is
    ``(x, y, w)`` for the inline "+" button.
    """
    names = list(board._d_roster.get(team, ()))
    width = max(40, width)
    gap = ROSTER_GAP
    x = 0
    y = 0
    chips = []
    for name in names:
        label = board._d_fit(name, board._d_font_roster, max(12, width - 34))
        w = min(width, max(52, int(board._d_font_roster.measure(label)) + 32))
        if x and x + w > width:
            x = 0
            y += ROSTER_ROW_STEP
        chips.append((name, label, x, y, w))
        x += w + gap
    add_w = ROSTER_ADD_W
    if x and x + add_w > width:
        x = 0
        y += ROSTER_ROW_STEP
    return chips, (x, y, add_w), y + ROSTER_CHIP_H

def draw_roster(board, team, x0, y0, width):
    """Draw the technician subheader and register its inline hit targets."""
    canvas = board._d_canvas
    chips, add, height = board._d_roster_layout(team, width)
    active_techs = board._d_highlight_techs()
    for name, label, cx, cy, w in chips:
        x1, y1 = x0 + cx, y0 + cy
        x2, y2 = x1 + w, y1 + ROSTER_CHIP_H
        colour = board._d_tech_color(name)
        marked = name in active_techs
        board._d_round_on(canvas, x1, y1, x2, y2, 6,
                         fill=colour if marked else P["chip"],
                         outline=colour if marked else P["card_border"])
        dot_x = x1 + 8
        canvas.create_oval(dot_x - 2.5, y1 + 6.5, dot_x + 2.5, y1 + 11.5,
                           fill="#ffffff" if marked else colour, outline="")
        canvas.create_text(x1 + 15, y1 + 9, text=label, anchor="w",
                           fill="#ffffff" if marked else P["title"],
                           font=board._d_font_roster)
        canvas.create_text(x2 - 7, y1 + 9, text="\u00d7", anchor="center",
                           fill="#ffffff" if marked else P["soft"],
                           font=("Segoe UI", 8, "bold"))
        board._d_hit((x1, y1, x1 + 13, y2, "tech-hi", (team, name)))
        board._d_hit((x1 + 13, y1, x2 - 13, y2, "tech-name", (team, name)))
        board._d_hit((x2 - 13, y1, x2, y2, "tech-del", (team, name)))
    ax, ay = x0 + add[0], y0 + add[1]
    board._d_round_on(canvas, ax, ay, ax + add[2], ay + ROSTER_CHIP_H, 6,
                     fill=P["panel"], outline=P["accent"])
    canvas.create_text(ax + add[2] / 2, ay + ROSTER_CHIP_H / 2, text="+",
                       anchor="center", fill=P["accent"],
                       font=("Segoe UI", 10, "bold"))
    board._d_hit((ax, ay, ax + add[2], ay + ROSTER_CHIP_H, "tech-add", team))
    return height

def close_roster_editor(board):
    editor = board._d_roster_editor
    if editor is None:
        return
    board._d_roster_editor = None
    for key in ("widget", "msg"):
        widget = editor.get(key)
        if widget is not None:
            try:
                widget.destroy()
            except Exception:
                pass

def open_roster_editor(board, team, old=""):
    board._d_close_roster_editor()
    lane = next(((ly, lh) for name, ly, lh in board._d_lanes()[0]
                 if name == team), None)
    if lane is None:
        return
    lane_y, lane_h = lane
    chips, add, _height = board._d_roster_layout(team,
                                                 board._d_gutter() - 20)
    row_y = add[1]
    if old:
        chip = next((c for c in chips if c[0] == old), None)
        if chip is not None:
            row_y = chip[3]
    header_y = lane_header_top(board, team, lane_y, lane_h)
    y = header_y + LANE_ROSTER_Y + row_y
    entry = tk.Entry(
        board._d_canvas, font=("Segoe UI", 9), bg=P["panel"],
        fg=LIGHT_TEXT, insertbackground=LIGHT_TEXT, relief="flat",
        highlightthickness=1, highlightbackground=P["accent"],
        highlightcolor=P["accent"],
    )
    entry.place(x=10, y=max(board.D_HEADER, y - 1),
                width=max(88, board._d_gutter() - 24),
                height=ROSTER_CHIP_H + 2)
    entry.insert(0, old)
    entry.select_range(0, "end")
    entry.focus_set()
    msg = tk.Label(board._d_canvas, text="", bg=LIGHT_PANEL,
                   fg=P["invalid"], font=("Segoe UI", 7), anchor="w")
    msg.place(x=10, y=max(board.D_HEADER, y - 1) + 20)
    entry.bind("<Return>", board._d_roster_editor_confirm)
    entry.bind("<KP_Enter>", board._d_roster_editor_confirm)
    entry.bind("<Escape>", board._d_roster_editor_cancel)
    entry.bind("<FocusOut>", board._d_roster_editor_focus_out)
    board._d_roster_editor = {"team": team, "old": old, "widget": entry,
                             "msg": msg}

def roster_editor_error(board, editor, problem):
    msg = editor.get("msg")
    if msg is None:
        return
    text = message_text(model.Message(problem, {"max": model.TECH_MAX}))
    try:
        msg.configure(text=text)
        editor["widget"].configure(highlightbackground=P["invalid"],
                                   highlightcolor=P["invalid"])
    except Exception:
        pass

def roster_editor_confirm(board, _event=None):
    editor = board._d_roster_editor
    if editor is None:
        return "break"
    team, old = editor["team"], editor["old"]
    widget = editor["widget"]
    try:
        text = widget.get()
    except Exception:
        return "break"
    board._d_close_roster_editor()
    if old:
        ok, problem = board._d_roster_rename(team, old, text)
    else:
        ok, problem = board._d_roster_add(team, text)
    if not ok:
        board._d_open_roster_editor(team, old)
        new_editor = board._d_roster_editor
        if new_editor is not None:
            new_widget = new_editor["widget"]
            new_widget.delete(0, "end")
            new_widget.insert(0, text)
            board._d_roster_editor_error(new_editor, problem)
    return "break"

def roster_editor_cancel(board, _event=None):
    board._d_close_roster_editor()
    board._d_focus_canvas()
    return "break"

def roster_editor_focus_out(board, _event=None):
    editor = board._d_roster_editor
    if editor is None:
        return
    team, old = editor["team"], editor["old"]
    try:
        text = editor["widget"].get()
    except Exception:
        text = old
    board._d_close_roster_editor()
    if text.strip() == old:
        return
    if old:
        board._d_roster_rename(team, old, text)
    else:
        board._d_roster_add(team, text)

def find_lane_y(board, team):
    lane_y = next((y for name, y, _h in board._d_lanes()[0]
                   if name == team), None)
    return lane_y
