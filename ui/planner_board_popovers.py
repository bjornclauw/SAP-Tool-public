"""Planner board secondary windows: help, off-view and backlog settings."""

from __future__ import annotations

import tkinter as tk
from datetime import date

import customtkinter as ctk

from tools import planner_model as model
from ui import ui_styles, window_chrome
from ui.planner_detail import (
    card_order,
    field_label,
    sync_time_text,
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
    win.title(tr("planner.general.window", "General backlog filter"))
    win.geometry("360x640")
    win.configure(fg_color=LIGHT_PANEL)
    ctk.CTkLabel(win, text=tr("planner.general.title",
                              "Treat as general backlog"),
                 text_color=LIGHT_TEXT, font=board.font_l
                 ).pack(anchor="w", padx=16, pady=(14, 2))
    ctk.CTkLabel(win, text=tr(
        "planner.general.hint",
        "Cards in a checked workplace AND with a checked user status live in "
        "the rail."),
        text_color=LIGHT_MUTED, font=board.font_s, justify="left",
        wraplength=310).pack(anchor="w", padx=16, pady=(0, 8))
    present_teams = sorted(
        {t["team"] for t in board.planner_tasks}
        | set(board._d_general) | set(board._d_all_teams()))
    vocab = board._d_vocab()
    present_statuses = [str(t.get("ustatus") or "")
                        for t in board.planner_tasks]
    statuses = []
    for value in (list(vocab.ustatus) + sorted(set(present_statuses))
                  + sorted(board._d_general_states)):
        if value and value not in statuses:
            statuses.append(value)
    team_vars = {}
    status_vars = {}
    flow_menus = {}
    none_label = tr("planner.general.flow_none", "No change")
    flow_labels = [none_label] + list(vocab.ustatus)
    for value in board._d_general_flow.values():
        if value and value not in flow_labels:
            flow_labels.append(value)
    scroller = ctk.CTkScrollableFrame(win, fg_color="transparent")
    scroller.pack(fill="both", expand=True, padx=10)
    ctk.CTkLabel(scroller, text=tr("planner.general.workplaces",
                                   "Workplaces"),
                 anchor="w", text_color=P["muted"], font=board.font_xs
                 ).pack(fill="x", padx=8, pady=(6, 2))
    for team in present_teams:
        var = tk.BooleanVar(value=team in board._d_general)
        team_vars[team] = var
        ctk.CTkCheckBox(
            scroller, text=team, variable=var, onvalue=True,
            offvalue=False, font=board.font_s, text_color=LIGHT_TEXT,
            fg_color=P["accent"], hover_color=P["accent_hover"],
        ).pack(anchor="w", padx=8, pady=3)
    ctk.CTkLabel(scroller, text=tr("planner.general.statuses",
                                   "User statuses"),
                 anchor="w", text_color=P["muted"], font=board.font_xs
                 ).pack(fill="x", padx=8, pady=(12, 2))
    for status in statuses:
        var = tk.BooleanVar(value=status in board._d_general_states)
        status_vars[status] = var
        ctk.CTkCheckBox(
            scroller, text=status, variable=var, onvalue=True,
            offvalue=False, font=board.font_s, text_color=LIGHT_TEXT,
            fg_color=P["accent"], hover_color=P["accent_hover"],
        ).pack(anchor="w", padx=8, pady=3)

    ctk.CTkLabel(scroller, text=tr("planner.general.flow_title",
                                   "Status transitions"),
                 anchor="w", text_color=P["muted"], font=board.font_xs
                 ).pack(fill="x", padx=8, pady=(12, 2))
    ctk.CTkLabel(scroller, text=tr(
        "planner.general.flow_hint",
        "Applied when dragging from or back to the general backlog. Changes "
        "are staged and sent to SAP."),
        anchor="w", justify="left", wraplength=310,
        text_color=P["muted"], font=board.font_xs
    ).pack(fill="x", padx=8, pady=(0, 3))
    flow_rows = (
        ("team_backlog", tr("planner.general.flow_team_backlog",
                            "To team backlog")),
        ("day", tr("planner.general.flow_day", "To a day")),
        ("rail", tr("planner.general.flow_rail",
                    "Back to general backlog")),
    )
    for key, label in flow_rows:
        row = ctk.CTkFrame(scroller, fg_color="transparent")
        row.pack(fill="x", padx=8, pady=2)
        ctk.CTkLabel(row, text=label, anchor="w", text_color=LIGHT_TEXT,
                     font=board.font_s).pack(side="left")
        menu = ctk.CTkOptionMenu(
            row, values=flow_labels, width=120, height=26,
            font=board.font_s, fg_color=P["chip"],
            button_color=P["chip_hover"],
            button_hover_color=P["scroll_hover"], text_color=P["text"],
            dropdown_fg_color=P["panel"], dropdown_text_color=P["text"],
            dropdown_font=board.font_s, dynamic_resizing=False,
            command=lambda _value: _update_warning())
        menu.set(board._d_general_flow.get(key, "") or none_label)
        menu.pack(side="right")
        flow_menus[key] = menu
    flow_warn = ctk.CTkLabel(
        scroller, text="", anchor="w", justify="left", wraplength=310,
        text_color=P["conflict"], font=board.font_xs)

    def _update_warning():
        checked = {status for status, var in status_vars.items()
                   if var.get()}
        chosen = {key: (value if value != none_label else "")
                  for key, value in ((k, m.get())
                                     for k, m in flow_menus.items())}
        warnings = []
        if any(chosen[key] and chosen[key] in checked
               for key in ("team_backlog", "day")):
            warnings.append(tr(
                "planner.general.flow_warn_out",
                "A status for leaving the backlog is still checked above; "
                "cards may return to the rail if the team is also checked."))
        if chosen["rail"] and chosen["rail"] not in checked:
            warnings.append(tr(
                "planner.general.flow_warn_rail",
                "The return status is not checked above; returned cards may "
                "not appear in the rail."))
        flow_warn.configure(text=" ".join(warnings))
        if warnings:
            if not flow_warn.winfo_ismapped():
                flow_warn.pack(fill="x", padx=8, pady=(4, 2))
        else:
            flow_warn.pack_forget()

    for child in scroller.winfo_children():
        if isinstance(child, ctk.CTkCheckBox):
            child.configure(command=_update_warning)
    _update_warning()

    def apply():
        board._d_general = {team for team, var in team_vars.items()
                           if var.get()}
        board._d_general_states = {status for status, var in status_vars.items()
                                   if var.get()}
        board._d_general_flow = {
            key: (menu.get() if menu.get() != none_label else "")
            for key, menu in flow_menus.items()}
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


def team_settings(board):
    win = ctk.CTkToplevel(board)
    board._d_popovers.append(win)
    win.withdraw()
    win.title(tr("planner.teams.window", "Teams on the board"))
    win.geometry("380x520")
    win.configure(fg_color=LIGHT_PANEL)
    catalog = list(board._d_all_teams())
    hidden = set(board._d_hidden_teams)
    team_vars: dict[str, tk.BooleanVar] = {}

    ctk.CTkLabel(win, text=tr("planner.teams.title", "Shown teams"),
                 text_color=LIGHT_TEXT, font=board.font_l
                 ).pack(anchor="w", padx=16, pady=(14, 2))
    ctk.CTkLabel(
        win, text=tr(
            "planner.teams.hint",
            "Check the teams that appear as lanes on the board. Every team "
            "loaded from IW38 is kept here; add your own workplace code "
            "below."),
        text_color=LIGHT_MUTED, font=board.font_s, justify="left",
        wraplength=330).pack(anchor="w", padx=16, pady=(0, 8))
    scroller = ctk.CTkScrollableFrame(win, fg_color="transparent")
    scroller.pack(fill="both", expand=True, padx=10)

    def team_count(team):
        return board._d_team_card_count(team)

    def build_rows():
        for child in scroller.winfo_children():
            child.destroy()
        for team in catalog:
            var = team_vars.setdefault(
                team, tk.BooleanVar(value=team not in hidden))
            row = ctk.CTkFrame(scroller, fg_color="transparent")
            row.pack(fill="x", padx=8, pady=2)
            ctk.CTkCheckBox(
                row, text=team, variable=var, onvalue=True,
                offvalue=False, font=board.font_s, text_color=LIGHT_TEXT,
                fg_color=P["accent"], hover_color=P["accent_hover"],
            ).pack(side="left")
            ctk.CTkLabel(
                row, text=tr("planner.teams.cards", "{count} cards",
                             count=team_count(team)),
                text_color=LIGHT_MUTED, font=board.font_xs
            ).pack(side="right", padx=(6, 0))

    build_rows()
    add_row = ctk.CTkFrame(win, fg_color="transparent")
    add_row.pack(fill="x", padx=16, pady=(8, 0))
    entry = ctk.CTkEntry(
        add_row, height=30, font=board.font_s, fg_color=P["panel"],
        border_color=P["border"], text_color=P["text"],
        placeholder_text=tr("planner.teams.add_placeholder",
                            "Add a team code"))
    entry.pack(side="left", fill="x", expand=True)
    error = ctk.CTkLabel(win, text="", anchor="w", text_color=P["conflict"],
                         font=board.font_xs)
    error.pack(fill="x", padx=16, pady=(2, 0))

    def add_team(_event=None):
        text = board._d_clean_team(entry.get())
        if not text:
            error.configure(text=tr("planner.teams.empty",
                                    "Enter a team code"))
            return
        existing = next((team for team in catalog
                         if team.casefold() == text.casefold()), None)
        if existing is not None:
            team_vars[existing].set(True)
            error.configure(text=tr("planner.teams.duplicate",
                                    "That team already exists"))
            return
        catalog.append(text)
        team_vars[text] = tk.BooleanVar(value=True)
        entry.delete(0, "end")
        error.configure(text="")
        build_rows()

    board._btn(add_row, tr("planner.teams.add", "Add"), add_team, 72,
               height=30, primary=True).pack(side="right", padx=(6, 0))
    entry.bind("<Return>", add_team)

    def apply():
        visible = [team for team in catalog if team_vars[team].get()]
        board.configure_teams(catalog, visible)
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

def sap_sync_settings(board):
    win = ctk.CTkToplevel(board)
    board._d_popovers.append(win)
    win.withdraw()
    win.title(tr("planner.sync.window", "SAP sync settings"))
    win.geometry("430x230")
    win.resizable(False, False)
    win.configure(fg_color=LIGHT_PANEL)
    ctk.CTkLabel(win, text=tr("planner.sync.title", "SAP sync"),
                 text_color=LIGHT_TEXT, font=board.font_l
                 ).pack(anchor="w", padx=16, pady=(14, 2))
    ctk.CTkLabel(win, text=tr(
        "planner.sync.hint",
        "When enabled, changes read from SAP update the board automatically. "
        "A planned value replaced by SAP can be restored from the card detail."),
        text_color=LIGHT_MUTED, font=board.font_s, justify="left",
        wraplength=380).pack(anchor="w", padx=16, pady=(0, 10))
    auto_var = tk.BooleanVar(value=board.sap_auto_apply)
    ctk.CTkCheckBox(
        win, text=tr("planner.sync.auto_apply",
                     "Apply SAP changes to the board automatically"),
        variable=auto_var, onvalue=True, offvalue=False,
        font=board.font_s, text_color=LIGHT_TEXT,
        fg_color=P["accent"], hover_color=P["accent_hover"],
    ).pack(anchor="w", padx=16, pady=4)
    ctk.CTkLabel(win, text=tr(
        "planner.sync.off_hint",
        "When disabled, SAP changes stay flagged on the card until you choose "
        "whether to use SAP or keep your value."),
        text_color=LIGHT_MUTED, font=board.font_xs, justify="left",
        wraplength=380).pack(anchor="w", padx=16, pady=(4, 0))
    buttons = ctk.CTkFrame(win, fg_color="transparent")
    buttons.pack(fill="x", padx=12, pady=10, side="bottom")
    board._btn(buttons, tr("planner.cancel", "Cancel"), win.destroy,
               90).pack(side="right", padx=4)

    def apply():
        board.sap_auto_apply = bool(auto_var.get())
        win.destroy()

    board._btn(buttons, tr("planner.apply", "Apply"), apply, 90,
               primary=True).pack(side="right", padx=4)
    win.update_idletasks()
    window_chrome.show_centered(win, ui_styles.SUPPORT_COLOR,
                                board.winfo_toplevel())


def sap_sync_result(board, result):
    win = popover(board, tr("planner.sync.result_window", "SAP sync complete"),
                  "500x420")
    ctk.CTkLabel(win, text=tr("planner.sync.result_title",
                              "Board updated from SAP"),
                 text_color=LIGHT_TEXT, font=board.font_l
                 ).pack(anchor="w", padx=16, pady=(14, 2))
    lines = [
        tr("planner.sync.updated_count",
           "{count} card(s) updated from SAP",
           count=len(result.updated_orders)),
    ]
    if result.overwritten_orders:
        lines.append(tr(
            "planner.sync.overwritten_count",
            "{count} planned edit(s) replaced — restorable",
            count=len(result.overwritten_orders)))
    if result.added:
        lines.append(tr("planner.sync.added_count", "{count} new order(s)",
                        count=len(result.added)))
    if result.missing:
        lines.append(tr("planner.sync.missing_count",
                        "{count} order(s) not in SAP", count=len(result.missing)))
    if result.conflicts:
        lines.append(tr("planner.sync.conflict_count",
                        "{count} card(s) with SAP changes to review",
                        count=len(result.conflicts)))
    for line in lines:
        ctk.CTkLabel(win, text=line, anchor="w", text_color=LIGHT_MUTED,
                     font=board.font_s).pack(fill="x", padx=16, pady=1)
    scroller = ctk.CTkScrollableFrame(win, fg_color="transparent")
    scroller.pack(fill="both", expand=True, padx=10, pady=(6, 4))
    for change in result.applied:
        spec = model.FIELD_BY_ATTR.get(change.attr)
        label = field_label(spec) if spec else change.attr
        now = model.display_value(change.attr, change.sap_now) or "—"
        text = (f"{change.order} · {label}: " + tr(
            "planner.detail.sap_now_short", "SAP {value}", value=now))
        if change.had_local_edit:
            old_board = model.display_value(
                change.attr, change.board_was) or "—"
            text += " · " + tr("planner.sync.replaced_value",
                               "replaced your {value}", value=old_board)
        when = sync_time_text(change.at)
        if when:
            text += f" · {when}"
        ctk.CTkLabel(scroller, text=text, anchor="w", justify="left",
                     wraplength=430, text_color=P["conflict"]
                     if change.had_local_edit else LIGHT_TEXT,
                     font=board.font_xs).pack(fill="x", padx=6, pady=2)
    buttons = ctk.CTkFrame(win, fg_color="transparent")
    buttons.pack(fill="x", padx=12, pady=(4, 10), side="bottom")
    board._btn(buttons, tr("planner.close", "Close"), win.destroy,
               90).pack(side="right", padx=4)
    if result.applied:
        def undo():
            board.undo_sync(result)
            win.destroy()

        board._btn(buttons, tr("planner.sync.undo_all", "Undo this sync"),
                   undo, 130, primary=True).pack(side="right", padx=4)
    win.update_idletasks()
    window_chrome.show_centered(win, ui_styles.SUPPORT_COLOR,
                                board.winfo_toplevel())
    return win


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


def confirm(board, title, message):
    """App-styled modal yes/no confirmation; True only when confirmed."""
    win = ctk.CTkToplevel(board)
    board._d_popovers.append(win)
    win.withdraw()
    win.title(title)
    win.geometry("460x200")
    win.resizable(False, False)
    win.configure(fg_color=LIGHT_PANEL)
    result = {"ok": False}
    box = ctk.CTkFrame(win, fg_color="transparent")
    box.pack(fill="both", expand=True, padx=18, pady=(16, 8))
    ctk.CTkLabel(box, text=title, anchor="w", justify="left",
                 text_color=LIGHT_TEXT, font=board.font_l).pack(fill="x")
    ctk.CTkLabel(box, text=message, anchor="w", justify="left",
                 wraplength=410, text_color=LIGHT_MUTED,
                 font=board.font_s).pack(fill="x", pady=(8, 0))
    buttons = ctk.CTkFrame(win, fg_color="transparent")
    buttons.pack(fill="x", padx=18, pady=(0, 14))

    def choose(ok):
        result["ok"] = bool(ok)
        try:
            win.grab_release()
        except Exception:
            pass
        win.destroy()

    confirm_btn = ctk.CTkButton(
        buttons, text=title, width=230, height=32, corner_radius=8,
        font=board.font_s, fg_color=P["conflict"],
        hover_color="#b82e32", text_color="#ffffff",
        command=lambda: choose(True))
    confirm_btn.pack(side="right", padx=(6, 0))
    cancel_btn = board._btn(
        buttons, tr("planner.cancel", "Cancel"), lambda: choose(False),
        90, height=32)
    cancel_btn.pack(side="right")
    win.protocol("WM_DELETE_WINDOW", lambda: choose(False))
    win.bind("<Escape>", lambda _event: choose(False))
    win.bind("<Return>", lambda _event: choose(True))
    win.bind("<KP_Enter>", lambda _event: choose(True))
    show_popover(board, win)
    try:
        win.grab_set()
    except Exception:
        pass
    cancel_btn.focus_set()
    board.wait_window(win)
    return result["ok"]


def task_row(board, parent, task, extra, command=None):
    row = ctk.CTkFrame(parent, fg_color=P["lane_alt"], corner_radius=7)
    row.pack(fill="x", pady=3)
    ctk.CTkLabel(row, text=card_order(task), text_color=LIGHT_TEXT,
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
               "weekend": tr("planner.offview.weekend", "weekend only"),
               "hidden": tr("planner.offview.hidden", "hidden day")}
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
        board._d_goto_week(week)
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
