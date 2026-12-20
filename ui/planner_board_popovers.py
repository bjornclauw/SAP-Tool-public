"""Planner board secondary windows: help, off-view and backlog settings."""

from __future__ import annotations

import tkinter as tk
from datetime import date

import customtkinter as ctk

from tools import planner_model as model
from ui import ui_styles, window_chrome
from ui.planner_detail import (
    tr,
)

P = ui_styles.PLANNER_COLORS
PRIORITY_BY_CODE = ui_styles.PLANNER_PRIORITY
LIGHT_BG = P["bg"]
LIGHT_PANEL = P["panel"]
LIGHT_BORDER = P["border"]
LIGHT_TEXT = P["text"]
LIGHT_MUTED = P["muted"]


def general_settings(board):
    win = ctk.CTkToplevel(board)
    board._d_popovers.append(win)
    win.withdraw()
    win.title(tr("planner.general.window", "General backlog workplaces"))
    win.geometry("340x420")
    win.configure(fg_color=LIGHT_PANEL)
    ctk.CTkLabel(win, text=tr("planner.general.title",
                              "Treat as general backlog"),
                 text_color=LIGHT_TEXT, font=board.font_l
                 ).pack(anchor="w", padx=16, pady=(14, 2))
    ctk.CTkLabel(win, text=tr("planner.general.hint",
                              "Cards from these workplaces live in the rail."),
                 text_color=LIGHT_MUTED, font=board.font_s
                 ).pack(anchor="w", padx=16, pady=(0, 8))
    present = sorted({t["team"] for t in board.planner_tasks})
    variables = {}
    scroller = ctk.CTkScrollableFrame(win, fg_color="transparent")
    scroller.pack(fill="both", expand=True, padx=10)
    for team in present:
        var = tk.BooleanVar(value=team in board._d_general)
        variables[team] = var
        ctk.CTkCheckBox(
            scroller, text=team, variable=var, onvalue=True,
            offvalue=False, font=board.font_s, text_color=LIGHT_TEXT,
            fg_color=P["accent"], hover_color=P["accent_hover"],
        ).pack(anchor="w", padx=8, pady=4)

    def apply():
        board._d_general = {team for team, var in variables.items()
                           if var.get()}
        board._d_refresh_filter_menus()
        board._d_changed()
        win.destroy()

    buttons = ctk.CTkFrame(win, fg_color="transparent")
    buttons.pack(fill="x", padx=12, pady=10)
    board._btn(buttons, tr("planner.cancel", "Cancel"), win.destroy,
              90).pack(side="right", padx=4)
    board._btn(buttons, tr("planner.apply", "Apply"), apply, 90,
              primary=True).pack(side="right", padx=4)
    win.update_idletasks()
    window_chrome.show_centered(win, ui_styles.SUPPORT_COLOR,
                                board.winfo_toplevel())

def popover(board, title, size="400x360"):
    win = ctk.CTkToplevel(board)
    board._d_popovers.append(win)
    win.withdraw()
    win.title(title)
    win.geometry(size)
    win.configure(fg_color=LIGHT_PANEL)
    return win

def show_popover(board, win):
    try:
        win.update_idletasks()
    except Exception:
        return
    window_chrome.show_centered(win, ui_styles.SUPPORT_COLOR,
                                board.winfo_toplevel())

def task_row(board, parent, task, extra, command=None):
    row = ctk.CTkFrame(parent, fg_color=P["lane_alt"], corner_radius=7)
    row.pack(fill="x", pady=3)
    ctk.CTkLabel(row, text=task["order"], text_color=LIGHT_TEXT,
                 font=board.font_s).pack(side="left", padx=(10, 6), pady=6)
    ctk.CTkLabel(row, text=board._d_truncate(task["title"], 140),
                 text_color=LIGHT_MUTED, font=board.font_s
                 ).pack(side="left", padx=(0, 6))
    if command is not None:
        board._btn(row, extra, command, 54, height=24).pack(
            side="right", padx=6, pady=4)
    else:
        ctk.CTkLabel(row, text=extra, text_color=LIGHT_MUTED,
                     font=board.font_xs).pack(side="right", padx=8)

def more_popover(board, team, bucket, hidden):
    win = board._d_popover(tr("planner.more.window", "{count} hidden in {team}",
                             count=len(hidden), team=team), "400x360")
    if bucket == "backlog":
        where = tr("planner.board.backlog_word", "Backlog")
    elif isinstance(bucket, date):
        where = board._d_day_text(bucket)
    else:
        where = board._d_day_text(board._d_days()[bucket])
    ctk.CTkLabel(win, text=f"{team} \u00b7 {where}", text_color=LIGHT_TEXT,
                 font=board.font_l).pack(anchor="w", padx=16, pady=(14, 2))
    ctk.CTkLabel(win, text=tr("planner.more.hint",
                              "{count} cards hidden by the {cap}-card cap",
                              count=len(hidden), cap=board._d_cap()),
                 text_color=LIGHT_MUTED, font=board.font_s
                 ).pack(anchor="w", padx=16, pady=(0, 8))
    scroller = ctk.CTkScrollableFrame(win, fg_color="transparent")
    scroller.pack(fill="both", expand=True, padx=10, pady=(0, 12))
    for task in hidden:
        board._d_task_row(scroller, task, tr("planner.open", "Open"),
                         lambda t=task: (board.select_task(t["id"]),
                                         win.destroy()))
    board._d_show_popover(win)

def offview_popover(board):
    tasks = board._d_offview_tasks()
    win = board._d_popover(tr("planner.offview.window", "Outside this view"),
                          "460x380")
    ctk.CTkLabel(win, text=tr("planner.offview.title",
                              "Planned outside this view"),
                 text_color=LIGHT_TEXT, font=board.font_l
                 ).pack(anchor="w", padx=16, pady=(14, 2))
    ctk.CTkLabel(win, text=tr("planner.offview.hint",
                              "These cards keep their dates; use Go to show "
                              "their week."),
                 text_color=LIGHT_MUTED, font=board.font_s
                 ).pack(anchor="w", padx=16, pady=(0, 8))
    scroller = ctk.CTkScrollableFrame(win, fg_color="transparent")
    scroller.pack(fill="both", expand=True, padx=10, pady=(0, 12))
    days = board._d_days()
    reasons = {"earlier": tr("planner.offview.earlier", "earlier"),
               "later": tr("planner.offview.later", "later"),
               "weekend": tr("planner.offview.weekend", "weekend only")}
    for task in tasks:
        reason = reasons[model.offview_reason(task, days)]

        def go(t=task):
            board._d_goto_task(t)
            win.destroy()
        board._d_task_row(
            scroller, task,
            tr("planner.offview.go", "Go to"), go)
        ctk.CTkLabel(scroller, anchor="w", text_color=P["soft"],
                     font=board.font_xs,
                     text=f"   {board._d_date_text(task)} \u00b7 {reason}"
                     ).pack(fill="x", pady=(0, 2))
    board._d_show_popover(win)

def goto_task(board, task):
    """Show the week of a card that is outside the view and select it."""
    week = model.card_week(task)
    if week is not None:
        board._d_week = week
        if board._d_mode == "day":
            board._d_day = week
    board._d_view_changed()
    board.select_task(task["id"])

def help_popover(board):
    win = board._d_popover(tr("planner.help.window", "Planner shortcuts"),
                          "440x440")
    ctk.CTkLabel(win, text=tr("planner.help.title", "Keyboard shortcuts"),
                 text_color=LIGHT_TEXT, font=board.font_l
                 ).pack(anchor="w", padx=16, pady=(14, 8))
    scroller = ctk.CTkScrollableFrame(win, fg_color="transparent")
    scroller.pack(fill="both", expand=True, padx=10, pady=(0, 12))
    for keys, key, text in board.SHORTCUTS:
        row = ctk.CTkFrame(scroller, fg_color="transparent")
        row.pack(fill="x", pady=2)
        ctk.CTkLabel(row, text=keys, width=150, anchor="w",
                     text_color=P["accent"], font=board.font_xs
                     ).pack(side="left", padx=(6, 8))
        ctk.CTkLabel(row, text=tr(key, text), anchor="w", justify="left",
                     wraplength=240, text_color=LIGHT_TEXT, font=board.font_s
                     ).pack(side="left", fill="x", expand=True)
    board._d_show_popover(win)
