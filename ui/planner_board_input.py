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

def rail_display_order(board, tasks=None):
    """Rail cards as currently previewed during an internal reorder drag."""
    source = list(tasks if tasks is not None else board._d_rail_tasks())
    preview_id = getattr(board, "_d_rail_preview_id", None)
    if preview_id is None:
        return source
    current = next((index for index, task in enumerate(source)
                    if task["id"] == preview_id), None)
    if current is None:
        return source
    dragged = source[current]
    rest = source[:current] + source[current + 1:]
    target = getattr(board, "_d_rail_preview_index", current)
    target = max(0, min(int(target if target is not None else current),
                       len(rest)))
    return rest[:target] + [dragged] + rest[target:]


def rail_drop_index(board, y, task_id):
    """Insertion index in the rail using displayed neighbour card centres."""
    if not board._d_rail_open:
        return 0
    display = rail_display_order(board)
    positions = [(row, task) for row, task in enumerate(display)
                 if task["id"] != task_id]
    header_h = board.D_RAIL_HEADER
    slot = board.D_RAIL_SLOT
    card_h = board.D_RAIL_CARD_H
    index = 0
    for row, _task in positions:
        centre = (header_h + 6 + row * slot - board._d_rail_offset
                  + card_h / 2)
        if y > centre:
            index += 1
    return max(0, min(index, len(positions)))


def rail_group_drop_index(board, y, exclude_ids):
    """Insertion index among the rail cards that will remain after the move.

    Uses each remaining card's original row so moving one card down one slot
    lands between its neighbours instead of jumping two slots.
    """
    if not board._d_rail_open:
        return 0
    exclude = set(exclude_ids)
    tasks = board._d_rail_tasks()
    header_h = board.D_RAIL_HEADER
    slot = board.D_RAIL_SLOT
    card_h = board.D_RAIL_CARD_H
    index = 0
    remaining_count = 0
    for row, task in enumerate(tasks):
        if task["id"] in exclude:
            continue
        remaining_count += 1
        centre = (header_h + 6 + row * slot - board._d_rail_offset
                  + card_h / 2)
        if y > centre:
            index += 1
    return max(0, min(index, remaining_count))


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

RAIL_SCROLL_TICK_MS = 30
RAIL_SCROLL_ZONE = 32
RAIL_SCROLL_STEP = 24


def cancel_rail_scroll(board):
    job = getattr(board, "_d_rail_scroll_job", None)
    if job is not None:
        try:
            board.after_cancel(job)
        except Exception:
            pass
    board._d_rail_scroll_job = None
    board._d_rail_scroll_state = None


def _canvas_xy(board, x_root, y_root):
    canvas = getattr(board, "_d_canvas", None)
    if canvas is None:
        return None
    try:
        return x_root - canvas.winfo_rootx(), y_root - canvas.winfo_rooty()
    except Exception:
        return None


def _board_left(board):
    canvas = getattr(board, "_d_canvas", None)
    if canvas is None:
        return None
    try:
        return canvas.winfo_rootx()
    except Exception:
        return None


def _rail_scroll_direction(board, y_root):
    canvas = getattr(board, "_d_rail_canvas", None)
    if canvas is None or not getattr(board, "_d_rail_open", False):
        return 0
    try:
        top = canvas.winfo_rooty() + board.D_RAIL_HEADER
        bottom = canvas.winfo_rooty() + canvas.winfo_height()
    except Exception:
        return 0
    if y_root <= top + RAIL_SCROLL_ZONE:
        return -1
    if y_root >= bottom - RAIL_SCROLL_ZONE:
        return 1
    return 0


def _schedule_rail_scroll(board, task, y_root, direction, x_root=None):
    board._d_rail_scroll_state = {
        "task_id": task["id"], "y_root": y_root, "x_root": x_root,
        "dir": direction}
    if not direction:
        job = getattr(board, "_d_rail_scroll_job", None)
        if job is not None:
            try:
                board.after_cancel(job)
            except Exception:
                pass
        board._d_rail_scroll_job = None
        return
    if getattr(board, "_d_rail_scroll_job", None) is None:
        board._d_rail_scroll_job = board.after(
            RAIL_SCROLL_TICK_MS, lambda: _rail_scroll_tick(board))


def _rail_scroll_tick(board):
    board._d_rail_scroll_job = None
    state = getattr(board, "_d_rail_scroll_state", None)
    drag = board._d_drag
    if not state or not drag or drag.get("kind") not in ("rail", "card"):
        board._d_rail_scroll_state = None
        return
    direction = int(state.get("dir") or 0)
    if not direction:
        board._d_rail_scroll_state = None
        return
    before = board._d_rail_offset
    board._d_rail_offset = max(
        0, min(board._d_rail_maxoff, before + direction * RAIL_SCROLL_STEP))
    if board._d_rail_offset == before:
        board._d_rail_scroll_state = None
        return
    task = board._d_task(state.get("task_id"))
    if drag.get("kind") == "rail":
        if task is not None:
            target = _rail_preview_target(board, task, state.get("y_root"))
            board._d_rail_preview_id = task["id"]
            board._d_rail_preview_index = target
            board._d_rail_preview_hidden = False
        board._d_rail_redraw()
    else:
        board._d_rail_redraw()
        if task is not None and state.get("x_root") is not None:
            board._d_rail_draw_overlay(
                state["x_root"], state["y_root"], task)
    board._d_rail_scroll_job = board.after(
        RAIL_SCROLL_TICK_MS, lambda: _rail_scroll_tick(board))


def rail_press(board, event):
    cancel_rail_scroll(board)
    _clear_rail_preview(board)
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
    ctrl = bool(event.state & 0x4) or bool(event.state & 0x1)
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
        board._d_render_rail()
    board._d_drag = {"kind": "rail", "id": data,
                    "x": event.x_root, "y": event.y_root,
                    "moved": False}

def _set_rail_preview(board, task_id, index, hidden=False):
    if (getattr(board, "_d_rail_preview_id", None) == task_id
            and getattr(board, "_d_rail_preview_index", None) == index
            and getattr(board, "_d_rail_preview_hidden", False) == hidden):
        return
    board._d_rail_preview_id = task_id
    board._d_rail_preview_index = index
    board._d_rail_preview_hidden = hidden
    board._d_rail_redraw()


def _clear_rail_preview(board, redraw=True):
    if getattr(board, "_d_rail_preview_id", None) is None:
        return
    board._d_rail_preview_id = None
    board._d_rail_preview_index = None
    board._d_rail_preview_hidden = False
    if redraw:
        board._d_rail_redraw()


def _rail_preview_target(board, task, y_root):
    canvas = getattr(board, "_d_rail_canvas", None)
    if canvas is None:
        return 0
    try:
        y = y_root - canvas.winfo_rooty()
    except Exception:
        return 0
    return rail_drop_index(board, y, task["id"])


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
        drag["zone"] = "board"
        cancel_rail_scroll(board)
        rail_tasks = board._d_rail_tasks()
        current = next((i for i, item in enumerate(rail_tasks)
                        if item["id"] == task["id"]), None)
        if current is not None:
            _set_rail_preview(board, task["id"], current, hidden=True)
        else:
            _clear_rail_preview(board)
        board._d_rail_clear_overlay()
        cx, cy = _board_point(board, rel[0], rel[1])
        shown = board._d_draw_drop_preview(cx, cy, task,
                                           from_general=True)
        if not shown:
            board._d_redraw()
        _update_board_scroll(board, drag, rel[0], rel[1])
        return
    board._d_clear_board_ghost()
    board_left = _board_left(board)
    if (board._d_rail_open
            and (board_left is None or event.x_root < board_left)):
        drag["zone"] = "rail"
        cancel_board_scroll(board)
    elif drag.get("zone", "rail") == "board":
        # Outside the app while dragging over the board: keep scrolling the
        # board toward the edge and keep the last preview visible.
        cancel_rail_scroll(board)
        board._d_rail_clear_overlay()
        raw = _canvas_xy(board, event.x_root, event.y_root)
        if raw is not None:
            _update_board_scroll(board, drag, raw[0], raw[1])
        return
    else:
        drag["zone"] = "rail"
        cancel_board_scroll(board)
    had_preview = (board._d_preview_tasks is not None
                   or board._d_preview_info is not None)
    board._d_clear_preview()
    if had_preview:
        board._d_redraw()
    target = _rail_preview_target(board, task, event.y_root)
    _set_rail_preview(board, task["id"], target, hidden=False)
    board._d_rail_clear_overlay()
    direction = _rail_scroll_direction(board, event.y_root)
    _schedule_rail_scroll(board, task, event.y_root, direction)

def rail_double_click(board, event):
    kind, data = board._d_rail_at(event.x, event.y)
    if kind != "card":
        return
    board._d_drag = None
    board._d_toggle_detail(data)


def rail_release(board, event):
    drag = board._d_drag
    if not drag or drag.get("kind") != "rail":
        return
    task = board._d_task(drag["id"])
    rel = board._d_canvas_rel(event.x_root, event.y_root)
    board_left = _board_left(board)
    over_rail = bool(task is not None and drag["moved"] and rel is None
                     and board._d_rail_open
                     and (board_left is None or event.x_root < board_left))
    if (rel is None and not over_rail and drag.get("zone") == "board"
            and (board_left is None or event.x_root >= board_left)):
        rel = _canvas_xy(board, event.x_root, event.y_root)
    moving = [task] if task is not None else []
    if (task is not None and task["id"] in board._d_selection
            and len(board._d_selection) > 1):
        selected = set(board._d_selection)
        moving = [item for item in board._d_rail_tasks()
                  if item["id"] in selected]
        if task not in moving:
            moving.insert(0, task)
    drop_index = None
    if over_rail and moving:
        canvas = getattr(board, "_d_rail_canvas", None)
        if canvas is not None:
            try:
                drop_index = rail_group_drop_index(
                    board, event.y_root - canvas.winfo_rooty(),
                    {item["id"] for item in moving})
            except Exception:
                drop_index = 0
    cancel_board_scroll(board)
    cancel_rail_scroll(board)
    board._d_drag = None
    # Clear the preview state without painting the old order first; the
    # reorder below redraws the rail once with the new ranks.
    _clear_rail_preview(board, redraw=False)
    board._d_rail_clear_overlay()
    board._d_clear_board_ghost()
    board._d_clear_preview()
    if task is None or not drag["moved"]:
        board._d_rail_redraw()
        return
    if over_rail and drop_index is not None:
        board._d_rail_insert_many(moving, drop_index)
        return
    if rel is not None:
        cx, cy = _board_point(board, rel[0], rel[1])
        target = board._d_drop_target(cx, cy, task)
        if target is not None:
            board._d_apply_drop(task, *target, from_general=True,
                                drop_x=cx)
            return
    board._d_rail_redraw()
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
        right = rail.winfo_rootx() + rail.winfo_width()
        top = rail.winfo_rooty()
        bottom = top + rail.winfo_height()
        return (x_root <= right + 12
                and top - 200 <= y_root <= bottom + 200)
    except Exception:
        return False

def _wheel_steps(delta) -> int:
    if not delta:
        return 0
    if abs(delta) >= 120:
        return int(delta / 120)
    return 1 if delta > 0 else -1

def wheel(board, event):
    if getattr(event, "state", 0) & 0x1:
        return wheel_x(board, event)
    board._d_offset -= _wheel_steps(event.delta) * board._d_scroll_step()
    board._d_redraw()

def wheel_x(board, event):
    if not board._d_maxxoff:
        return
    board._d_xoffset -= _wheel_steps(getattr(event, "delta", 0)) * 80
    board._d_redraw()

def scroll(board, *args):
    if not args:
        return
    if args[0] == "moveto":
        view = max(1, board._d_canvas.winfo_height() - board.D_HEADER)
        board._d_offset = int(float(args[1]) * (board._d_maxoff + view))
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
        view = max(1, board._d_canvas.winfo_width())
        board._d_xoffset = int(float(args[1]) * (board._d_maxxoff + view))
    elif args[0] == "scroll":
        amount = int(args[1])
        step = 80 if (len(args) < 3 or args[2] != "pages") else 400
        board._d_xoffset += amount * step
    board._d_redraw()

DAY_PAN_TICK_MS = 20


def cancel_day_pan(board):
    job = getattr(board, "_d_day_pan_job", None)
    if job is not None:
        try:
            board.after_cancel(job)
        except Exception:
            pass
    board._d_day_pan_job = None
    board._d_day_pan = None


def _day_pan_edge(board, x):
    if board._d_mode != "day":
        return 0
    width = board._d_canvas.winfo_width()
    days_x = board._d_days_x()
    zone = board.D_DAY_PAN_ZONE
    if x <= days_x + zone:
        return -1
    if x >= width - zone:
        return 1
    return 0


def _update_day_pan(board, task, drag, kind, x):
    direction = _day_pan_edge(board, x)
    if not direction:
        cancel_day_pan(board)
        return
    state = getattr(board, "_d_day_pan", None)
    if state is None:
        board._d_day_pan = {
            "task_id": task["id"], "drag": drag, "kind": kind,
            "x": x, "dir": direction,
        }
    else:
        state.update(x=x, dir=direction)
    if getattr(board, "_d_day_pan_job", None) is None:
        board._d_day_pan_job = board.after(
            DAY_PAN_TICK_MS, lambda: _day_pan_tick(board))


def _day_pan_tick(board):
    board._d_day_pan_job = None
    state = getattr(board, "_d_day_pan", None)
    if (state is None or board._d_mode != "day"
            or getattr(board, "_d_day_drag", None) is None
            or board._d_drag is None):
        board._d_day_pan = None
        return
    x = state["x"]
    direction = state["dir"]
    width = board._d_canvas.winfo_width()
    days_x = board._d_days_x()
    zone = board.D_DAY_PAN_ZONE
    if direction < 0:
        depth = max(0.0, min(float(zone * 2), (days_x + zone) - x))
        step = 2 + int(min(1.0, depth / zone) * 10)
        new_offset = max(0, board._d_xoffset - step)
    else:
        depth = max(0.0, min(float(zone * 2), x - (width - zone)))
        step = 2 + int(min(1.0, depth / zone) * 10)
        new_offset = min(board._d_maxxoff, board._d_xoffset + step)
    if new_offset == board._d_xoffset:
        board._d_day_pan = None
        return
    board._d_xoffset = new_offset
    task = board._d_task(state["task_id"])
    if task is not None:
        board._d_day_drag_update(task, state["drag"], state["kind"], x)
    board._d_day_pan_job = board.after(
        DAY_PAN_TICK_MS, lambda: _day_pan_tick(board))


BOARD_SCROLL_TICK_MS = 30
BOARD_SCROLL_ZONE = 30
BOARD_SCROLL_STEP = 24
DAY_BACKLOG_SNAP = 24


def cancel_board_scroll(board):
    job = getattr(board, "_d_board_scroll_job", None)
    if job is not None:
        try:
            board.after_cancel(job)
        except Exception:
            pass
    board._d_board_scroll_job = None
    board._d_board_scroll_state = None


def _board_point(board, x, y):
    """Clamp a pointer to the visible drop area so leaving the app keeps a target."""
    canvas = getattr(board, "_d_canvas", None)
    if canvas is None:
        return x, y
    try:
        width = max(1, canvas.winfo_width())
        height = max(1, canvas.winfo_height())
    except Exception:
        return x, y
    gutter = board._d_gutter()
    days = board._d_days()
    day_w = board._d_geom()[2]
    right = board._d_days_x() - board._d_xoffset + day_w * len(days) - 1
    cx = max(gutter + 1, min(width - 1, int(right),
                             int(round(x))))
    top = board.D_HEADER + 1
    bottom = height - 1
    spans = board._d_lanes()[0]
    if spans:
        min_y = max(top, int(spans[0][1]) + 1)
        max_y = min(bottom, int(spans[-1][1] + spans[-1][2]) - 1)
        if min_y <= max_y:
            cy = max(min_y, min(max_y, int(round(y))))
        else:
            cy = max(top, min(bottom, int(round(y))))
    else:
        cy = max(top, min(bottom, int(round(y))))
    return cx, cy


def _day_team_backlog_zone(board, x):
    """True once a drag is a little way into the team-backlog column."""
    return x < board._d_days_x() - DAY_BACKLOG_SNAP


def _board_scroll_dirs(board, x, y):
    canvas = getattr(board, "_d_canvas", None)
    if canvas is None:
        return 0, 0
    try:
        width = max(1, canvas.winfo_width())
        height = max(1, canvas.winfo_height())
    except Exception:
        return 0, 0
    dx = dy = 0
    if getattr(board, "_d_maxoff", 0) > 0:
        if y <= board.D_HEADER + BOARD_SCROLL_ZONE:
            dy = -1
        elif y >= height - BOARD_SCROLL_ZONE:
            dy = 1
    if (board._d_mode != "day"
            and getattr(board, "_d_maxxoff", 0) > 0):
        if (x <= board._d_days_x() + BOARD_SCROLL_ZONE
                and not _day_team_backlog_zone(board, x)):
            dx = -1
        elif x >= width - BOARD_SCROLL_ZONE:
            dx = 1
    return dx, dy


def _update_board_scroll(board, drag, x, y):
    dx, dy = _board_scroll_dirs(board, x, y)
    if not dx and not dy:
        cancel_board_scroll(board)
        return
    state = getattr(board, "_d_board_scroll_state", None)
    if state is None:
        board._d_board_scroll_state = {
            "x": x, "y": y, "dx": dx, "dy": dy}
    else:
        state.update(x=x, y=y, dx=dx, dy=dy)
    if getattr(board, "_d_board_scroll_job", None) is None:
        board._d_board_scroll_job = board.after(
            BOARD_SCROLL_TICK_MS, lambda: _board_scroll_tick(board))


def _board_scroll_tick(board):
    board._d_board_scroll_job = None
    state = getattr(board, "_d_board_scroll_state", None)
    drag = board._d_drag
    if (not state or not drag
            or (drag.get("kind") == "rail"
                and drag.get("zone") != "board")):
        board._d_board_scroll_state = None
        return
    dx = int(state.get("dx") or 0)
    dy = int(state.get("dy") or 0)
    if not dx and not dy:
        board._d_board_scroll_state = None
        return
    before_x, before_y = board._d_xoffset, board._d_offset
    if dy:
        board._d_offset = max(
            0, min(board._d_maxoff, before_y + dy * BOARD_SCROLL_STEP))
    if dx:
        board._d_xoffset = max(
            0, min(board._d_maxxoff, before_x + dx * BOARD_SCROLL_STEP))
    if board._d_offset == before_y and board._d_xoffset == before_x:
        board._d_board_scroll_state = None
        return
    task = board._d_task(drag["id"])
    if drag.get("kind") == "rail":
        if task is not None and drag.get("zone") == "board":
            cx, cy = _board_point(board, state["x"], state["y"])
            board._d_draw_drop_preview(cx, cy, task, from_general=True)
    elif task is not None:
        keep = _board_drag_preview(board, drag, task, state["x"], state["y"])
        if not keep:
            board._d_board_scroll_state = None
            return
    board._d_board_scroll_job = board.after(
        BOARD_SCROLL_TICK_MS, lambda: _board_scroll_tick(board))


def ensure_visible(board, task):
    """Scroll the board so ``task``'s bar is on screen (and its week shown)."""
    if task is None or board._d_is_general_task(task):
        return
    if (task.get("start_date") is not None
            and not model.in_team_backlog(task)
            and board._d_span(task) is None):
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
    if (board._d_drag is not None
            or getattr(board, "_d_day_drag", None) is not None):
        return
    if getattr(board, "_d_rail_preview_id", None) is not None:
        _clear_rail_preview(board)
    kind, data = board._d_at(event.x, event.y)
    if kind not in ("card", "resize-l", "resize-r", "prio"):
        return
    if data not in board._d_selection:
        board.select_task(data, reveal=False)
    task = board._d_task(data)
    menu = tk.Menu(board, tearoff=0)
    menu.add_command(label=tr("planner.menu.edit", "Edit details"),
                     command=board._d_open_detail)
    menu.add_command(label=tr("planner.menu.clone", "Clone card"),
                     command=lambda: board._d_clone_task(task["id"]))
    if task.get("is_draft"):
        menu.add_command(
            label=tr("planner.menu.delete_draft", "Delete draft"),
            command=lambda: board._d_delete_draft(task["id"]))
    prio = tk.Menu(menu, tearoff=0)
    for code in board._d_vocab().prior:
        prio.add_command(
            label=tr("planner.menu.priority_item", "Priority {code}", code=code),
            command=lambda c=code: board._d_set_priority_of(task, c))
    menu.add_cascade(label=tr("planner.menu.priority", "Priority"), menu=prio)
    teams = tk.Menu(menu, tearoff=0)
    for team in board._d_shown_teams():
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
    cancel_day_pan(board)
    cancel_board_scroll(board)
    cancel_rail_scroll(board)
    _clear_rail_preview(board)
    if getattr(board, "_d_day_drag", None) is not None:
        board._d_clear_day_drag()
        board._d_drag = None
        board._d_clear_preview()
        board._d_clear_board_ghost()
        board._d_rail_clear_overlay()
        board._d_layouts = None
        board._d_redraw()
        return "break"
    if board._d_tech_pins or board._d_tech_hover is not None:
        board._d_tech_pins.clear()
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
           if model.in_team_backlog(t) or board._d_span(t) is not None]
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

def _clipped_multiday(board, task) -> bool:
    """Week-view multi-day card whose start and/or stop is outside the week."""
    if board._d_mode != "week" or task is None:
        return False
    start, stop = task.get("start_date"), task.get("stop_date")
    if start is None or stop is None or start == stop:
        return False
    span = board._d_span(task)
    return span is None or span.clipped_left or span.clipped_right


def press(board, event):
    cancel_day_pan(board)
    cancel_board_scroll(board)
    cancel_rail_scroll(board)
    _clear_rail_preview(board)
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
        from_backlog = (kind == "card"
                        and not board._d_is_general_task(task)
                        and model.in_team_backlog(task))
        team_only = (kind == "card" and not from_backlog
                     and _clipped_multiday(board, task))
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
            "team_only": team_only, "team_target": None,
            "from_backlog": from_backlog,
            "orig_times": (
                model.time_minutes(task.get("start_time"), model.time_minutes(model.DAY_START_TIME)),
                model.time_minutes(task.get("stop_time"), model.time_minutes(model.DAY_END_TIME))),
            "xoffset": board._d_xoffset,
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
    elif kind in ("lane", "lane-title"):
        if data in board._d_collapsed:
            board._d_collapsed.remove(data)
        else:
            board._d_collapsed.add(data)
        board._d_redraw()
        board._d_emit()
    elif kind == "team-col-toggle":
        board._d_toggle_team_col()
    elif kind == "backlog-toggle":
        board._d_backlog_folded = not board._d_backlog_folded
        board._d_redraw()
        board._d_emit()
    elif kind == "more":
        team, bucket, _hidden = data
        key = (team, bucket)
        if key in board._d_more_open:
            board._d_more_open.discard(key)
        else:
            board._d_more_open.add(key)
        board._d_layouts = None
        board._d_redraw()
    elif kind == "team-settings":
        board._d_team_settings()
    elif kind == "day-header":
        board._d_timeline_select_day(data)
    elif kind != "header" and not ctrl:
        board._d_clear_selection()

def double_click(board, event):
    kind, data = board._d_at(event.x, event.y)
    if kind in ("card", "resize-l", "resize-r"):
        board._d_drag = None
        board._d_toggle_detail(data)

def hover(board, event):
    if board._d_drag:
        return
    kind, data = board._d_at(event.x, event.y)
    hover_tech = (data[1] if kind in ("tech-hi", "tech-name", "tech-del")
                  else None)
    hover_day = data if kind == "day-header" else None
    hover_lane = data if kind == "lane-title" else None
    changed = False
    if hover_tech != board._d_tech_hover:
        board._d_tech_hover = hover_tech
        changed = True
    if hover_day != getattr(board, "_d_hover_day", None):
        board._d_hover_day = hover_day
        changed = True
    if hover_lane != getattr(board, "_d_hover_lane", None):
        board._d_hover_lane = hover_lane
        changed = True
    if changed and board._d_roster_editor is None:
        board._d_redraw()
    cursor = {
        "resize-l": "sb_h_double_arrow",
        "resize-r": "sb_h_double_arrow",
        "card": "fleur",
        "lane": "hand2",
        "lane-title": "hand2",
        "team-col-toggle": "hand2",
        "day-header": "hand2",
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
            cursor = "sb_v_double_arrow"
    elif kind == "card" and board._d_mode == "week":
        task = board._d_task(data)
        if _clipped_multiday(board, task):
            cursor = "sb_v_double_arrow"
    board._d_canvas.configure(cursor=cursor)


def leave(board, _event=None):
    if (board._d_tech_hover is None
            and getattr(board, "_d_hover_day", None) is None
            and getattr(board, "_d_hover_lane", None) is None):
        return
    board._d_tech_hover = None
    board._d_hover_day = None
    board._d_hover_lane = None
    if board._d_roster_editor is None:
        board._d_redraw()

def _board_drag_preview(board, drag, task, x, y):
    """Refresh the board drag preview; False when hovering the rail."""
    canvas = getattr(board, "_d_canvas", None)
    if canvas is not None:
        try:
            x_root = canvas.winfo_rootx() + x
            y_root = canvas.winfo_rooty() + y
        except Exception:
            x_root, y_root = x, y
    else:
        x_root, y_root = x, y
    if drag["kind"] == "card" and board._d_over_rail(x_root, y_root):
        board._d_clear_day_drag()
        cancel_day_pan(board)
        drag["team_target"] = None
        board._d_clear_board_ghost()
        board._d_clear_preview()
        board._d_redraw()
        board._d_rail_draw_overlay(x_root, y_root, task)
        direction = _rail_scroll_direction(board, y_root)
        _schedule_rail_scroll(board, task, y_root, direction, x_root)
        return False
    cancel_rail_scroll(board)
    board._d_rail_clear_overlay()
    if board._d_mode == "day" and task.get("start_date") is not None:
        if drag.get("from_backlog") and drag["kind"] == "card":
            cx, cy = _board_point(board, x, y)
            board._d_draw_drop_preview(
                cx, cy, task, drag["offset"],
                grab_day=drag.get("grab_day"), start_on_drop_day=True)
            return True
        if drag["kind"] == "resize":
            board._d_day_drag_update(task, drag, drag["edge"], x)
            _update_day_pan(board, task, drag, drag["edge"], x)
            return True
        if drag["kind"] == "card":
            _cx, cy = _board_point(board, x, y)
            lane_team = board._d_lane_at_y(cy)[0]
            if (_day_team_backlog_zone(board, _cx)
                    and lane_team is not None):
                board._d_clear_day_drag()
                cancel_day_pan(board)
                drag["team_target"] = None
                board._d_rail_clear_overlay()
                board._d_draw_drop_preview(
                    _cx, cy, task, drag["offset"],
                    grab_day=drag.get("grab_day"))
                return True
            if (lane_team is not None and lane_team != task["team"]
                    and abs(cy - drag["y"]) > 6):
                board._d_clear_day_drag()
                cancel_day_pan(board)
                tasks, info = board._d_preview_team_change(task, lane_team)
                board._d_preview_tasks = tasks
                board._d_preview_info = info
                board._d_layouts = None
                drag["team_target"] = lane_team
                board._d_redraw()
                return True
            if (drag.get("team_target") is not None
                    or board._d_preview_info is not None):
                drag["team_target"] = None
                board._d_clear_preview()
                board._d_layouts = None
                board._d_redraw()
            interval = board._d_day_interval(task)
            if interval is not None and interval["can_drag"]:
                board._d_day_drag_update(task, drag, "body", x)
                _update_day_pan(board, task, drag, "body", x)
            return True
        return True
    if drag.get("team_only"):
        if drag["kind"] == "card":
            _cx, cy = _board_point(board, x, y)
            lane_team = board._d_lane_at_y(cy)[0]
            if lane_team is None:
                return True
            if _day_team_backlog_zone(board, _cx):
                drag["team_target"] = None
                board._d_draw_drop_preview(
                    _cx, cy, task, drag["offset"],
                    grab_day=drag.get("grab_day"))
                return True
            if lane_team != task["team"] and abs(cy - drag["y"]) > 6:
                tasks, info = board._d_preview_team_change(task, lane_team)
                board._d_preview_tasks = tasks
                board._d_preview_info = info
                board._d_layouts = None
                drag["team_target"] = lane_team
                board._d_redraw()
                return True
            if lane_team == task["team"]:
                if drag.get("team_target") is not None:
                    drag["team_target"] = None
                    board._d_clear_preview()
                    board._d_layouts = None
                grab_day = drag.get("grab_day")
                days = board._d_days()
                if grab_day is not None and grab_day in days:
                    col = days.index(grab_day)
                    day_w = board._d_geom()[2]
                    target_x = (board._d_days_x() - board._d_xoffset
                                + col * day_w + day_w / 2)
                    board._d_draw_drop_preview(
                        target_x, cy, task, drag["offset"],
                        grab_day=grab_day)
        return True
    if drag["kind"] == "resize":
        target_day = board._d_resize_day_at_x(x, drag["edge"])
        board._d_draw_resize_preview(task, drag["edge"], target_day)
        return True
    board._d_clear_board_ghost()
    board._d_rail_clear_overlay()
    cx, cy = _board_point(board, x, y)
    if board._d_mode == "week" and not _day_team_backlog_zone(board, cx):
        # Near the left edge the pointer may dip into the backlog column while
        # horizontal auto-scroll is ramping up; keep the drop on the first day.
        cx = max(cx, board._d_days_x())
    board._d_draw_drop_preview(
        cx, cy, task, drag["offset"],
        grab_day=drag.get("grab_day"),
        start_on_drop_day=drag.get("from_backlog", False))
    return True


def motion(board, event):
    drag = board._d_drag
    if not drag:
        return
    if drag["kind"] == "rail":
        return rail_motion(board, event)
    if abs(event.x - drag["x"]) + abs(event.y - drag["y"]) > 6:
        drag["moved"] = True
    drag["last_x"] = event.x
    drag["last_y"] = event.y
    if not drag["moved"]:
        return
    task = board._d_task(drag["id"])
    if task is None:
        return
    if _board_drag_preview(board, drag, task, event.x, event.y):
        _update_board_scroll(board, drag, event.x, event.y)
    else:
        cancel_board_scroll(board)


def release(board, event):
    cancel_day_pan(board)
    cancel_board_scroll(board)
    cancel_rail_scroll(board)
    drag = board._d_drag
    if not drag:
        return
    if drag["kind"] == "rail":
        return rail_release(board, event)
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
    if drag["kind"] == "card" and board._d_over_rail(event.x_root, event.y_root):
        board._d_day_drag = None
        drag["team_target"] = None
        index = board._d_rail_index_from_root(event.y_root)
        others = [t for t in board._d_selected_tasks()
                  if t is not task and t["id"] in board._d_selection
                  and not board._d_is_general_task(t)]
        board._d_rail_insert(task, index)
        for offset, other in enumerate(others, start=1):
            board._d_rail_insert(other, index + offset)
        return
    if board._d_mode == "day" and task.get("start_date") is not None:
        if drag.get("from_backlog") and drag["kind"] == "card":
            cx, cy = _board_point(board, event.x, event.y)
            target = board._d_drop_target(
                cx, cy, task, drag["offset"], drag.get("grab_day"))
            if target is not None:
                board._d_apply_drop(
                    task, *target, offset_days=drag["offset"],
                    already_excluded=True, grab_day=drag.get("grab_day"),
                    start_on_drop_day=True, drop_x=cx)
            else:
                board._d_redraw()
            return
        if drag["kind"] == "card":
            cx, cy = _board_point(board, event.x, event.y)
            if _day_team_backlog_zone(board, cx):
                target = board._d_drop_target(
                    cx, cy, task, drag["offset"], drag.get("grab_day"))
                if target is not None:
                    board._d_apply_drop(
                        task, *target, offset_days=drag["offset"],
                        already_excluded=True, grab_day=drag.get("grab_day"))
                else:
                    board._d_redraw()
                return
        if drag.get("team_target"):
            board._d_apply_team_move(task, drag["team_target"])
        elif board._d_day_drag is not None:
            board._d_commit_day_drag()
        else:
            board._d_redraw()
        return
    if drag.get("team_only"):
        if drag.get("team_target"):
            board._d_apply_team_move(task, drag["team_target"])
        else:
            grab_day = drag.get("grab_day")
            days = board._d_days()
            target = None
            cx, cy = _board_point(board, event.x, event.y)
            if _day_team_backlog_zone(board, cx):
                target = board._d_drop_target(
                    cx, cy, task, drag["offset"], grab_day)
            elif grab_day is not None and grab_day in days:
                col = days.index(grab_day)
                day_w = board._d_geom()[2]
                target_x = (board._d_days_x() - board._d_xoffset
                            + col * day_w + day_w / 2)
                target = board._d_drop_target(
                    target_x, cy, task, drag["offset"],
                    grab_day=grab_day)
            if target is not None:
                board._d_apply_drop(task, *target,
                                    offset_days=drag["offset"],
                                    already_excluded=True,
                                    grab_day=grab_day)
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
    cx, cy = _board_point(board, event.x, event.y)
    if board._d_mode == "week" and not _day_team_backlog_zone(board, cx):
        cx = max(cx, board._d_days_x())
    target = board._d_drop_target(cx, cy, task, drag["offset"],
                                  drag.get("grab_day"))
    if target is None:
        board._d_preview_tasks = None
        board._d_preview_info = None
        board._d_ghost_map = {}
        board._d_redraw()
        return
    board._d_apply_drop(task, *target, offset_days=drag["offset"],
                        already_excluded=True, grab_day=drag.get("grab_day"),
                        start_on_drop_day=drag.get("from_backlog", False),
                        drop_x=cx)
