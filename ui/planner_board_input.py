"""Planner board input: mouse, drag/drop, keyboard shortcuts and menus."""

from __future__ import annotations

import tkinter as tk

from tools import planner_model as model
from ui import ui_styles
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


def rail_at(board, x, y):
    for (x1, y1, x2, y2, kind, data) in reversed(board._d_rail_hits):
        if x1 <= x <= x2 and y1 <= y <= y2:
            return kind, data
    return None, None

def rail_index_at_y(board, y):
    if not board._d_rail_open:
        return 0
    tasks = board._d_rail_tasks()
    header_h = board.D_RAIL_HEADER
    slot = board.D_RAIL_SLOT
    for index in range(len(tasks)):
        centre = (header_h + 6 + index * slot - board._d_rail_offset
                  + board.D_RAIL_CARD_H / 2)
        if y < centre:
            return index
    return len(tasks)

def rail_index_from_root(board, y_root):
    canvas = getattr(board, "_d_rail_canvas", None)
    if canvas is None:
        return 0
    try:
        return board._d_rail_index_at_y(y_root - canvas.winfo_rooty())
    except Exception:
        return 0

def rail_press(board, event):
    kind, data = board._d_rail_at(event.x, event.y)
    if kind == "toggle":
        board._d_rail_toggle()
        return
    if kind == "settings":
        board._d_general_settings()
        return
    if kind != "card":
        return
    task = board._d_task(data)
    if task is None:
        return
    board.select_task(data, additive=bool(event.state & 0x4), reveal=False)
    board._d_drag = {"kind": "rail", "id": data,
                    "x": event.x_root, "y": event.y_root,
                    "moved": False}

def rail_motion(board, event):
    drag = board._d_drag
    if not drag or drag.get("kind") != "rail":
        return
    if abs(event.x_root - drag["x"]) + abs(event.y_root - drag["y"]) > 6:
        drag["moved"] = True
    task = board._d_task(drag["id"])
    if task is None:
        return
    rel = board._d_canvas_rel(event.x_root, event.y_root)
    if rel is not None:
        board._d_rail_clear_overlay()
        board._d_board_ghost(rel[0], rel[1], task)
        board._d_draw_drop_preview(rel[0], rel[1], task)
        return
    board._d_clear_board_ghost()
    board._d_clear_preview()
    if (board._d_rail_open
            and board._d_over_rail(event.x_root, event.y_root)):
        board._d_rail_draw_overlay(event.x_root, event.y_root, task)
    else:
        board._d_rail_clear_overlay()

def rail_release(board, event):
    drag = board._d_drag
    if not drag or drag.get("kind") != "rail":
        return
    board._d_drag = None
    board._d_rail_clear_overlay()
    board._d_clear_board_ghost()
    board._d_clear_preview()
    task = board._d_task(drag["id"])
    if task is None or not drag["moved"]:
        return
    if board._d_over_rail(event.x_root, event.y_root):
        board._d_rail_insert(task, board._d_rail_index_from_root(
            event.y_root))
        return
    rel = board._d_canvas_rel(event.x_root, event.y_root)
    if rel is not None:
        target = board._d_drop_target(rel[0], rel[1], task)
        if target is not None:
            board._d_apply_drop(task, *target)
            return
    board._d_redraw()

def rail_scroll_cmd(board, *args):
    if not args:
        return
    if args[0] == "moveto":
        board._d_rail_offset = int(float(args[1]) * board._d_rail_maxoff)
    elif args[0] == "scroll":
        amount = int(args[1])
        step = 50 if (len(args) < 3 or args[2] != "pages") else 300
        board._d_rail_offset += amount * step
    board._d_rail_redraw()

def rail_wheel(board, event):
    if not board._d_rail_open:
        return
    board._d_rail_offset -= int(event.delta / 120) * 50
    board._d_rail_redraw()

def canvas_rel(board, x_root, y_root):
    canvas = board._d_canvas
    if canvas is None:
        return None
    try:
        x = x_root - canvas.winfo_rootx()
        y = y_root - canvas.winfo_rooty()
        if 0 <= x < canvas.winfo_width() and 0 <= y < canvas.winfo_height():
            return x, y
    except Exception:
        return None
    return None

def over_rail(board, x_root, y_root):
    rail = getattr(board, "_d_rail", None)
    if rail is None:
        return False
    try:
        return (rail.winfo_rootx() <= x_root
                <= rail.winfo_rootx() + rail.winfo_width()
                and rail.winfo_rooty() <= y_root
                <= rail.winfo_rooty() + rail.winfo_height())
    except Exception:
        return False

def wheel(board, event):
    board._d_offset -= int(event.delta / 120) * board._d_scroll_step()
    board._d_redraw()

def scroll(board, *args):
    if not args:
        return
    if args[0] == "moveto":
        board._d_offset = int(float(args[1]) * board._d_maxoff)
    elif args[0] == "scroll":
        amount = int(args[1])
        step = board._d_scroll_step()
        if len(args) > 2 and args[2] == "pages":
            step = max(step, int(
                (board._d_canvas.winfo_height() - board.D_HEADER) * 0.9))
        board._d_offset += amount * step
    board._d_redraw()

def scroll_x(board, *args):
    if not args:
        return
    if args[0] == "moveto":
        board._d_xoffset = int(float(args[1]) * board._d_maxxoff)
    elif args[0] == "scroll":
        amount = int(args[1])
        step = 80 if (len(args) < 3 or args[2] != "pages") else 400
        board._d_xoffset += amount * step
    board._d_redraw()

def ensure_visible(board, task):
    """Scroll the board so ``task``'s bar is on screen (and its week shown)."""
    if task is None or task["team"] in board._d_general:
        return
    if task.get("start_date") is not None and board._d_span(task) is None:
        return
    board._d_redraw()
    rect = next(((x1, y1, x2, y2) for (x1, y1, x2, y2, kind, data)
                 in board._d_hits if kind == "card" and data == task["id"]),
                None)
    if rect is None:
        return
    x1, y1, x2, y2 = rect
    height = board._d_canvas.winfo_height()
    moved = False
    if y1 < board.D_HEADER:
        board._d_offset -= int(board.D_HEADER - y1 + 8)
        moved = True
    elif y2 > height:
        board._d_offset += int(y2 - height + 8)
        moved = True
    if task.get("start_date") is not None:
        if x1 < board._d_days_x():
            board._d_xoffset -= int(board._d_days_x() - x1 + 8)
            moved = True
        elif x2 > board._d_canvas.winfo_width():
            board._d_xoffset += int(x2 - board._d_canvas.winfo_width() + 8)
            moved = True
    if moved:
        board._d_redraw()

def priority_menu(board, task, event):
    if task is None:
        return
    menu = tk.Menu(board, tearoff=0)
    for code in board._d_vocab().prior:
        menu.add_command(
            label=tr("planner.menu.priority_item", "Priority {code}", code=code),
            command=lambda c=code: board._d_set_priority_of(task, c))
    try:
        menu.tk_popup(event.x_root, event.y_root)
    finally:
        menu.grab_release()

def set_priority_of(board, task, code):
    tasks = (board._d_selected_tasks() if task["id"] in board._d_selection
             else [task])
    for item in tasks:
        model.set_value(item, "priority", code, board._d_vocab())
    board._d_changed()

def context_menu(board, event):
    kind, data = board._d_at(event.x, event.y)
    if kind not in ("card", "resize-l", "resize-r", "prio"):
        return
    if data not in board._d_selection:
        board.select_task(data, reveal=False)
    task = board._d_task(data)
    menu = tk.Menu(board, tearoff=0)
    menu.add_command(label=tr("planner.menu.edit", "Edit details"),
                     command=board._d_open_detail)
    prio = tk.Menu(menu, tearoff=0)
    for code in board._d_vocab().prior:
        prio.add_command(
            label=tr("planner.menu.priority_item", "Priority {code}", code=code),
            command=lambda c=code: board._d_set_priority_of(task, c))
    menu.add_cascade(label=tr("planner.menu.priority", "Priority"), menu=prio)
    teams = tk.Menu(menu, tearoff=0)
    for team in board._d_all_teams():
        teams.add_command(label=team,
                          command=lambda t=team: board._d_bulk("team", t))
    menu.add_cascade(label=tr("planner.menu.team", "Move to team"), menu=teams)
    menu.add_command(label=tr("planner.menu.backlog", "Move to backlog"),
                     command=lambda: board._d_bulk("backlog", ""))
    menu.add_separator()
    menu.add_command(
        label=tr("planner.menu.revert", "Discard changes"),
        state="normal" if any(t.get("dirty")
                              for t in board._d_selected_tasks())
        else "disabled",
        command=lambda: board._d_bulk("revert", ""))
    try:
        menu.tk_popup(event.x_root, event.y_root)
    finally:
        menu.grab_release()

def bind_keys(board, canvas):
    binds = {
        "<Left>": lambda e: board._d_nav(-1, 0),
        "<Right>": lambda e: board._d_nav(1, 0),
        "<Up>": lambda e: board._d_nav(0, -1),
        "<Down>": lambda e: board._d_nav(0, 1),
        "<Return>": lambda e: board._d_key_open(),
        "<KP_Enter>": lambda e: board._d_key_open(),
        "<Escape>": lambda e: board._d_key_escape(),
        "<Delete>": lambda e: board._d_key_bulk("backlog"),
        "<Control-a>": lambda e: board._d_select_all(),
        "<Control-r>": lambda e: board._d_key_bulk("revert"),
        "<Alt-Left>": lambda e: board._d_key_bulk("day-"),
        "<Alt-Right>": lambda e: board._d_key_bulk("day+"),
        "<Control-Up>": lambda e: board._d_key_team(-1),
        "<Control-Down>": lambda e: board._d_key_team(1),
        "<Control-Left>": lambda e: (board._d_shift_week(-1), "break")[-1],
        "<Control-Right>": lambda e: (board._d_shift_week(1), "break")[-1],
        "<Key>": board._d_key_other,
    }
    for sequence, handler in binds.items():
        canvas.bind(sequence, handler)

def key_other(board, event):
    char = (event.char or "").lower()
    if char in tuple(board._d_vocab().prior):
        return board._d_key_bulk("priority", char)
    if char == "t":
        board._d_go_today()
        return "break"
    return None

def key_bulk(board, action, value=""):
    if not board._d_selection:
        return "break"
    board._d_bulk(action, value)
    return "break"

def key_team(board, step):
    teams = board._d_teams()
    for task in board._d_selected_tasks():
        if task["team"] not in teams:
            continue
        target = teams[(teams.index(task["team"]) + step) % len(teams)]
        board._d_set_team_of(task, target)
    board._d_changed()
    return "break"

def key_open(board):
    if board._d_selected is None:
        board._d_nav(1, 0)
    board._d_open_detail()
    return "break"

def key_escape(board):
    if getattr(board, "_d_day_drag", None) is not None:
        board._d_clear_day_drag()
        board._d_layouts = None
        board._d_redraw()
        return "break"
    if board._d_tech_pin is not None or board._d_tech_hover is not None:
        board._d_tech_pin = None
        board._d_tech_hover = None
        board._d_redraw()
        return "break"
    if board._d_drag:
        board._d_drag = None
        board._d_clear_preview()
        board._d_clear_board_ghost()
        board._d_rail_clear_overlay()
        board._d_redraw()
    else:
        board._d_clear_selection()
    return "break"

def select_all(board):
    ids = [t["id"] for t in board._d_visible()
           if t.get("start_date") is None or board._d_span(t) is not None]
    if ids:
        board._d_selection = ids
        board._d_selected = ids[-1]
        board._d_render_detail()
        board._d_redraw()
    return "break"

def nav(board, dx, dy):
    """Move the selection to the nearest card in a direction."""
    cards = {}
    for (x1, y1, x2, y2, kind, data) in board._d_hits:
        if kind == "card" and y2 > board.D_HEADER and x2 > board._d_gutter():
            cards[data] = ((x1 + x2) / 2, (y1 + y2) / 2)
    if not cards:
        return "break"
    if board._d_selected not in cards:
        first = min(cards, key=lambda i: (cards[i][1], cards[i][0]))
        board.select_task(first)
        return "break"
    cx, cy = cards[board._d_selected]
    best, best_score = None, None
    for task_id, (x, y) in cards.items():
        if task_id == board._d_selected:
            continue
        along = (x - cx) * dx + (y - cy) * dy
        across = abs((y - cy) * dx) + abs((x - cx) * dy)
        if along <= 4:
            continue
        score = along + 2.5 * across
        if best_score is None or score < best_score:
            best, best_score = task_id, score
    if best is not None:
        board.select_task(best)
    return "break"

def install_shortcuts(board):
    """Window-level shortcuts (work from any field of the planner)."""
    top = board.winfo_toplevel()

    def guard(action):
        def handler(_event):
            if not board._d_alive:
                return None
            try:
                action()
            except tk.TclError:
                return None
            return "break"
        return handler

    top.bind("<Control-f>", guard(board._d_focus_search), add="+")
    top.bind("<Control-b>", guard(lambda: board._d_toggle_panel()), add="+")
    top.bind("<F1>", guard(board._d_help_popover), add="+")

def focus_search(board):
    board._d_search.focus_set()
    try:
        board._d_search.select_range(0, "end")
    except Exception:
        pass

def press(board, event):
    board._d_canvas.focus_set()
    kind, data = board._d_at(event.x, event.y)
    ctrl = bool(event.state & 0x4) or bool(event.state & 0x1)
    if kind in ("card", "resize-l", "resize-r"):
        task = board._d_task(data)
        if task is None:
            return
        if ctrl:
            board.select_task(data, additive=True, reveal=False)
            if data not in board._d_selection:
                return
        elif data not in board._d_selection:
            board.select_task(data, reveal=False)
        else:
            board._d_selected = data
            board._d_render_detail()
            board._d_redraw()
        offset = 0
        span = board._d_span(task)
        col = board._d_col_at_x(event.x)
        if span is not None and col is not None:
            offset = max(0, col - span.first)
        grab_day = (board._d_day_at_x(event.x)
                    if task.get("start_date") is not None else None)
        board._d_drag = {
            "kind": "resize" if kind.startswith("resize") else "card",
            "edge": "start" if kind == "resize-l" else "stop",
            "id": data, "x": event.x, "y": event.y, "moved": False,
            "offset": offset, "ctrl": ctrl, "grab_day": grab_day,
            "orig_times": (
                model.time_minutes(task.get("start_time"), model.time_minutes(model.DAY_START_TIME)),
                model.time_minutes(task.get("stop_time"), model.time_minutes(model.DAY_END_TIME))),
        }
    elif kind == "tech":
        task = board._d_task(data)
        board._d_open_tech_menu(task, event.x_root, event.y_root)
    elif kind == "tech-hi":
        _team, name = data
        board._d_toggle_pin_tech(name)
    elif kind == "prio":
        board.select_task(data, reveal=False)
        board._d_priority_menu(board._d_task(data), event)
    elif kind == "tech-name":
        team, name = data
        board._d_open_roster_editor(team, old=name)
    elif kind == "tech-del":
        team, name = data
        board._d_roster_remove(team, name)
    elif kind == "tech-add":
        board._d_open_roster_editor(data, old="")
    elif kind == "lane":
        if data in board._d_collapsed:
            board._d_collapsed.remove(data)
        else:
            board._d_collapsed.add(data)
        board._d_redraw()
        board._d_emit()
    elif kind == "backlog-toggle":
        board._d_backlog_folded = not board._d_backlog_folded
        board._d_redraw()
        board._d_emit()
    elif kind == "more":
        team, bucket, hidden = data
        board._d_more_popover(team, bucket, hidden)
    elif kind != "header" and not ctrl:
        board._d_clear_selection()

def double_click(board, event):
    kind, data = board._d_at(event.x, event.y)
    if kind in ("card", "resize-l", "resize-r"):
        board._d_drag = None
        board.select_task(data, reveal=False)
        board._d_open_detail()

def hover(board, event):
    if board._d_drag:
        return
    kind, data = board._d_at(event.x, event.y)
    hover_tech = (data[1] if kind == "tech-hi" else None)
    if hover_tech != board._d_tech_hover:
        board._d_tech_hover = hover_tech
        if board._d_roster_editor is None:
            board._d_redraw()
    cursor = {
        "resize-l": "sb_h_double_arrow",
        "resize-r": "sb_h_double_arrow",
        "card": "fleur",
        "lane": "hand2",
        "more": "hand2",
        "prio": "hand2",
        "tech": "hand2",
        "tech-hi": "hand2",
        "tech-name": "xterm",
        "tech-del": "hand2",
        "tech-add": "hand2",
    }.get(kind, "")
    if kind == "card" and board._d_mode == "day":
        task = board._d_task(data)
        interval = board._d_day_interval(task) if task is not None else None
        if interval is None or not interval["can_drag"]:
            cursor = "hand2"
    board._d_canvas.configure(cursor=cursor)


def leave(board, _event=None):
    if board._d_tech_hover is None:
        return
    board._d_tech_hover = None
    if board._d_roster_editor is None:
        board._d_redraw()

def motion(board, event):
    drag = board._d_drag
    if not drag or drag["kind"] == "rail":
        return
    if abs(event.x - drag["x"]) + abs(event.y - drag["y"]) > 6:
        drag["moved"] = True
    if not drag["moved"]:
        return
    task = board._d_task(drag["id"])
    if task is None:
        return
    if board._d_mode == "day" and task.get("start_date") is not None:
        if drag["kind"] == "resize":
            board._d_day_drag_update(task, drag, drag["edge"], event.x)
        elif drag["kind"] == "card":
            interval = board._d_day_interval(task)
            if interval is not None and interval["can_drag"]:
                board._d_day_drag_update(task, drag, "body", event.x)
        return
    if drag["kind"] == "resize":
        target_day = board._d_resize_day_at_x(event.x, drag["edge"])
        board._d_draw_resize_preview(task, drag["edge"], target_day)
        return
    board._d_clear_board_ghost()
    if board._d_over_rail(event.x_root, event.y_root):
        board._d_clear_preview()
        board._d_redraw()
        board._d_rail_draw_overlay(event.x_root, event.y_root, task)
        return
    board._d_rail_clear_overlay()
    board._d_draw_drop_preview(event.x, event.y, task, drag["offset"],
                               grab_day=drag.get("grab_day"))

def release(board, event):
    drag = board._d_drag
    if not drag or drag["kind"] == "rail":
        return
    board._d_clear_preview()
    board._d_rail_clear_overlay()
    board._d_clear_board_ghost()
    board._d_drag = None
    task = board._d_task(drag["id"])
    if task is None:
        return
    if not drag["moved"]:
        if not drag["ctrl"] and len(board._d_selection) > 1:
            board.select_task(drag["id"], reveal=False)
        return
    if board._d_mode == "day" and task.get("start_date") is not None:
        if board._d_day_drag is not None:
            board._d_commit_day_drag()
        else:
            board._d_redraw()
        return
    if drag["kind"] == "resize":
        target_day = board._d_resize_day_at_x(event.x, drag["edge"])
        tasks, info = board._d_preview_resize(task, drag["edge"], target_day)
        if info.get("changed"):
            board._d_commit_preview(tasks)
            board._d_preview_tasks = None
            board._d_preview_info = None
            board._d_ghost_map = {}
            board._d_layouts = None
            board._d_changed()
        else:
            board._d_preview_tasks = None
            board._d_preview_info = None
            board._d_ghost_map = {}
            board._d_layouts = None
            board._d_redraw()
        return
    if board._d_over_rail(event.x_root, event.y_root):
        board._d_preview_tasks = None
        board._d_preview_info = None
        board._d_ghost_map = {}
        board._d_rail_insert(task,
                             board._d_rail_index_from_root(event.y_root))
        return
    target = board._d_drop_target(event.x, event.y, task, drag["offset"],
                                  drag.get("grab_day"))
    if target is None:
        board._d_preview_tasks = None
        board._d_preview_info = None
        board._d_ghost_map = {}
        board._d_redraw()
        return
    board._d_apply_drop(task, *target, offset_days=drag["offset"],
                        already_excluded=True, grab_day=drag.get("grab_day"))
