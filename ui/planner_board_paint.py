"""Planner board painting: Canvas cards, lanes, rail and previews."""

from __future__ import annotations

import math
import tkinter as tk
import tkinter.font as tkfont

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


def round_on(board, canvas, x1, y1, x2, y2, radius, **kw):
    points = [
        x1 + radius, y1, x2 - radius, y1, x2, y1, x2, y1 + radius,
        x2, y2 - radius, x2, y2, x2 - radius, y2, x1 + radius, y2,
        x1, y2, x1, y2 - radius, x1, y1 + radius, x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, **kw)

def card_colors(board, task, selected, rail=False, dragging=False,
                anchor=False):
    """Plain cards; selection is the only card-level colour treatment."""
    if dragging:
        if anchor:
            return P["accent"], P["accent_soft"], 2
        return P["accent"], "#ffffff", 2
    if selected:
        return P["accent"], P["accent_soft"], 2
    return (P["rail_border"] if rail else P["card_border"]), "#ffffff", 1


def state_badges(board, task, short=False):
    """Quiet state pills: (text, fill, text colour, dot colour)."""
    badges = []
    if task.get("sap_conflict"):
        badges.append((
            tr("planner.card.sap_short", "SAP") if short
            else tr("planner.state.sap_changed", "SAP changed"),
            P["conflict_soft"], P["conflict"], P["conflict"]))
    if task.get("dirty"):
        if short:
            text = tr("planner.card.staged_short", "\u2191")
        else:
            text = tr("planner.card.edits", "{count} edits",
                      count=len(model.changes(task)))
        badges.append((text, P["staged_soft"], P["staged_text"], P["staged"]))
    if task.get("is_new"):
        badges.append((tr("planner.card.new", "NEW"), P["new_soft"],
                       P["new"], P["new"]))
    return badges


def badge_width(board, text, measure=None, pad=6, dot_size=0):
    measure = measure or board._d_font_tiny
    dot = (dot_size + 3) if dot_size else 0
    return int(measure.measure(text)) + pad * 2 + dot


def quiet_badge(board, canvas, x, y, text, fill, text_colour, dot_colour,
                *, height=16, measure=None, font=("Segoe UI", 7, "bold"),
                pad=6, dot_size=5):
    measure = measure or board._d_font_tiny
    width = badge_width(board, text, measure, pad, dot_size)
    board._d_round_on(canvas, x, y, x + width, y + height, height / 2,
                      fill=fill, outline="")
    tx = x + pad
    cy = y + height / 2
    if dot_colour:
        canvas.create_oval(tx, cy - dot_size / 2, tx + dot_size,
                           cy + dot_size / 2, fill=dot_colour, outline="")
        tx += dot_size + 3
    canvas.create_text(tx, cy, text=text, anchor="w",
                       fill=text_colour, font=font)
    return width


def attachment_pill(board, canvas, x, y, task):
    """Small clip-count pill with the worst sample attachment state."""
    count, state = model.attachment_summary(task)
    if not count:
        return 0
    colour = ui_styles.PLANNER_ATTACHMENT.get(state, P["soft"])
    width = 26
    board._d_round_on(canvas, x, y, x + width, y + 12, 5, fill=P["chip"],
                     outline=P["card_border"])
    canvas.create_oval(x + 5, y + 3, x + 11, y + 9, fill=colour, outline="")
    canvas.create_text(x + 14, y + 6, text=str(count), anchor="w",
                       fill=P["title"], font=("Segoe UI", 7, "bold"))
    return width + 4

def rail_card(board, x1, y1, width, height, task):
    canvas = board._d_rail_canvas
    selected = task["id"] in board._d_selection
    outline, fill, thick = board._d_card_colors(task, selected, rail=True)
    board._d_round_on(canvas, x1, y1, x1 + width, y1 + height, 8,
                     fill=fill, outline=outline, width=thick)
    canvas.create_rectangle(x1 + 1, y1 + 7, x1 + 5, y1 + height - 7,
                            fill=PRIORITY_BY_CODE.get(
                                task["priority"], P["warn"]),
                            outline="")
    order_w = board._d_font_bold.measure(task["order"]) + 8
    canvas.create_text(x1 + 11, y1 + 6, text=task["order"], anchor="nw",
                       fill=LIGHT_TEXT, font=("Segoe UI", 9, "bold"))
    badges = state_badges(board, task, short=True)
    badge_measure = board._d_font_tiny
    badge_w = sum(badge_width(board, text, badge_measure, 5, 4)
                  for text, _fill, _tc, _dot in badges)
    badge_w += max(0, len(badges) - 1) * 4
    badge_right = x1 + width - 8
    badge_left = badge_right - badge_w
    bx = badge_left
    for text, fill, tcol, dot in badges:
        w = quiet_badge(board, canvas, bx, y1 + 5, text, fill, tcol, dot,
                        height=14, measure=badge_measure, pad=5, dot_size=4,
                        font=("Segoe UI", 7, "bold"))
        bx += w + 4
    floc = board._d_floc(task)
    room = badge_left - 6 - (x1 + 11 + order_w)
    if floc and room > 18:
        canvas.create_text(
            x1 + 11 + order_w, y1 + 7,
            text=board._d_fit(floc, board._d_font_small, room),
            anchor="nw", fill=P["rail_label"], font=("Segoe UI", 6))
    canvas.create_text(x1 + 11, y1 + 23,
                       text=board._d_fit(task["title"],
                                        board._d_font_title, width - 20),
                       anchor="nw", fill=P["title"],
                       font=("Segoe UI", 8))
    canvas.create_text(x1 + 11, y1 + 41,
                       text=f"{task['team']} \u00b7 {board._d_date_text(task)}",
                       anchor="nw", fill=LIGHT_MUTED,
                       font=("Segoe UI", 8))
    board._d_attachment_pill(canvas, x1 + width - 34, y1 + 40, task)
    board._d_rail_hit((x1, y1, x1 + width, y1 + height,
                      "card", task["id"]))

def rail_redraw(board):
    canvas = getattr(board, "_d_rail_canvas", None)
    if canvas is None:
        return
    try:
        if not canvas.winfo_exists():
            return
    except Exception:
        return
    width = max(canvas.winfo_width(), 20)
    height = max(canvas.winfo_height(), 20)
    tasks = board._d_rail_tasks()
    canvas.configure(bg=P["rail"])
    canvas.delete("all")
    board._d_rail_hits = []
    board._d_rail_overlay = []
    if not board._d_rail_open:
        badge_w = 26
        board._d_round_on(canvas, (width - badge_w) / 2, 14,
                         (width + badge_w) / 2, 40, 8,
                         fill=P["rail_count"], outline="")
        canvas.create_text(width / 2, 27, text=str(len(tasks)),
                           anchor="center", fill="#ffffff",
                           font=("Segoe UI", 9, "bold"))
        canvas.create_text(width / 2, height / 2,
                           text=tr("planner.rail.vertical",
                                   "GENERAL BACKLOG"),
                           anchor="center", fill=P["rail_label"], angle=90,
                           font=("Segoe UI", 8, "bold"))
        board._d_rail_hit((0, 0, width, height, "toggle", None))
        board._d_rail_set_scroll(0, 1)
        return

    header_h = board.D_RAIL_HEADER
    canvas.create_rectangle(0, 0, width, header_h,
                            fill=P["rail_head"], outline="")
    canvas.create_line(0, header_h, width, header_h,
                       fill=P["rail_border"])
    canvas.create_text(10, 16, text="\u25c0", anchor="nw",
                       fill=P["rail_label"], font=("Segoe UI", 10, "bold"))
    canvas.create_text(30, 12, text=tr("planner.rail.title",
                                       "General backlog"),
                       anchor="nw", fill=P["rail_text"],
                       font=("Segoe UI", 11, "bold"))
    canvas.create_text(30, 31, text=tr("planner.rail.count", "{count} cards",
                                       count=len(tasks)),
                       anchor="nw", fill=P["rail_count"],
                       font=("Segoe UI", 8))
    canvas.create_text(width - 16, 16, text="\u00b7\u00b7\u00b7",
                       anchor="ne", fill=P["rail_label"],
                       font=("Segoe UI", 12, "bold"))
    board._d_rail_hit((0, 0, 28, header_h, "toggle", None))
    board._d_rail_hit((width - 34, 0, width, header_h, "settings", None))

    slot = board.D_RAIL_SLOT
    card_h = board.D_RAIL_CARD_H
    view = max(1, height - header_h)
    content_h = len(tasks) * slot + 8
    board._d_rail_maxoff = max(0, content_h - view)
    board._d_rail_offset = max(0, min(board._d_rail_offset,
                                     board._d_rail_maxoff))
    if not tasks:
        canvas.create_text(width / 2, header_h + 30,
                           text=tr("planner.rail.empty",
                                   "No cards in the\ngeneral backlog"),
                           anchor="center", fill=P["faint"],
                           justify="center", font=("Segoe UI", 9))
    for index, task in enumerate(tasks):
        y1 = header_h + 6 + index * slot - board._d_rail_offset
        if y1 + card_h < header_h or y1 > height:
            continue
        board._d_rail_card(6, y1, width - 18, card_h, task)
    if board._d_rail_maxoff:
        first = board._d_rail_offset / board._d_rail_maxoff
        last = min(1.0, first + view / max(1, content_h))
    else:
        first, last = 0.0, 1.0
    board._d_rail_set_scroll(first, last)

def rail_clear_overlay(board):
    canvas = getattr(board, "_d_rail_canvas", None)
    for item in getattr(board, "_d_rail_overlay", []):
        try:
            canvas.delete(item)
        except Exception:
            pass
    board._d_rail_overlay = []

def rail_draw_overlay(board, x_root, y_root, task):
    canvas = getattr(board, "_d_rail_canvas", None)
    if canvas is None or not board._d_rail_open:
        return
    board._d_rail_clear_overlay()
    try:
        x = x_root - canvas.winfo_rootx()
        y = y_root - canvas.winfo_rooty()
    except Exception:
        return
    width = max(canvas.winfo_width(), 20)
    index = board._d_rail_index_at_y(y)
    line_y = (board.D_RAIL_HEADER + 6 + index * board.D_RAIL_SLOT
              - board._d_rail_offset - 3)
    board._d_rail_overlay.append(canvas.create_line(
        6, line_y, width - 12, line_y, fill=P["accent"], width=3))
    ghost_w = max(120, width - 24)
    gx = max(4, min(x + 10, width - ghost_w - 4))
    gy = max(board.D_RAIL_HEADER + 2, y + 8)
    board._d_rail_overlay.append(board._d_round_on(
        canvas, gx, gy, gx + ghost_w, gy + 36, 7, fill="#ffffff",
        outline=P["accent"], width=2))
    board._d_rail_overlay.append(canvas.create_text(
        gx + 9, gy + 18,
        text=board._d_truncate(task["order"] + "  " + task["title"],
                              ghost_w - 18),
        anchor="w", fill=LIGHT_TEXT, font=("Segoe UI", 8)))

def clear_board_ghost(board):
    if board._d_canvas is None:
        return
    for item in board._d_ghost:
        board._d_canvas.delete(item)
    board._d_ghost = []

def board_ghost(board, x, y, task):
    board._d_clear_board_ghost()
    count = len(board._d_selection) if task["id"] in board._d_selection else 1
    board._d_ghost.append(board._d_round(
        x + 12, y + 10, x + 162, y + 44, 7, fill="#ffffff",
        outline=P["accent"], width=2))
    label = task["order"] + "  " + task["title"]
    if count > 1:
        label = f"{count} \u00d7  " + label
    board._d_ghost.append(board._d_canvas.create_text(
        x + 21, y + 27, text=board._d_truncate(label, 138),
        anchor="w", fill=LIGHT_TEXT, font=("Segoe UI", 8)))

def lane_panel(board, team, y, h, items):
    canvas = board._d_canvas
    gutter = board._d_gutter()
    top = max(y, board.D_HEADER)
    general = team in board._d_general
    canvas.create_rectangle(0, top, gutter, y + h,
                            fill=LIGHT_PANEL, outline="")
    canvas.create_rectangle(gutter, top, board._d_days_x(), y + h,
                            fill=P["rail"] if general else P["lane"],
                            outline=P["rail_border"] if general else "")
    board._d_hit((0, y, gutter, y + h, "lane", team))
    board._d_hit((gutter, y, board._d_days_x(), y + h, "backlog", team))
    collapsed = team in board._d_collapsed
    chevron = "\u25b8" if collapsed else "\u25be"
    title = (tr("planner.lane.backlog_title", "{team} \u00b7 backlog",
                team=team) if general else team)
    title_font = tkfont.Font(family="Segoe UI", size=10, weight="bold")
    hours = board._d_lane_hours(items)
    backlog = [t for t in items if t.get("start_date") is None]
    folded_x = gutter + board._d_backlog_w() / 2

    if collapsed:
        canvas.create_text(12, y + 14, text=chevron, anchor="nw",
                           fill=LIGHT_MUTED, font=("Segoe UI", 10, "bold"))
        canvas.create_text(28, y + 11, text=board._d_fit(
            title, title_font, gutter - 34), anchor="nw",
            fill=P["rail_label"] if general else LIGHT_TEXT,
            font=("Segoe UI", 10, "bold"))
        canvas.create_text(28, y + 29,
                           text=tr("planner.lane.stats",
                                   "{count} orders \u00b7 {hours}h",
                                   count=len(items), hours=hours),
                           anchor="nw", fill=LIGHT_MUTED,
                           font=("Segoe UI", 8))
        board._d_collapsed_strip(items, y, h)
        if board._d_backlog_folded:
            canvas.create_text(folded_x, y + 20, text=str(len(backlog)),
                               anchor="center",
                               fill=P["rail_count"] if backlog else LIGHT_MUTED,
                               font=("Segoe UI", 10, "bold"))
        return

    canvas.create_text(12, y + 9, text=chevron, anchor="nw",
                       fill=LIGHT_MUTED, font=("Segoe UI", 10, "bold"))
    canvas.create_text(28, y + 6, text=board._d_fit(
        title, title_font, gutter - 34), anchor="nw",
        fill=P["rail_label"] if general else LIGHT_TEXT,
        font=("Segoe UI", 10, "bold"))
    canvas.create_text(10, y + 23,
                       text=tr("planner.lane.technicians",
                               "TECHNICIANS").upper(),
                       anchor="nw", fill=LIGHT_MUTED,
                       font=("Segoe UI", 6, "bold"))
    roster_h = board._d_draw_roster(team, 10, y + 35, gutter - 20)
    stats_y = y + 35 + roster_h + 4
    canvas.create_text(28, stats_y,
                       text=tr("planner.lane.stats",
                               "{count} orders \u00b7 {hours}h",
                               count=len(items), hours=hours),
                       anchor="nw", fill=LIGHT_MUTED,
                       font=("Segoe UI", 8))
    bar_y = stats_y + 14
    bar_w = gutter - 44
    frac = min(1.0, hours / 120.0)
    canvas.create_rectangle(28, bar_y, 28 + bar_w, bar_y + 4,
                            fill=P["chip"], outline="")
    canvas.create_rectangle(28, bar_y, 28 + bar_w * frac, bar_y + 4,
                            fill=P["warn"] if hours > 90 else P["ok"],
                            outline="")
    if board._d_backlog_folded:
        canvas.create_text(folded_x, y + 24, text=str(len(backlog)),
                           anchor="center",
                           fill=P["rail_count"] if backlog else LIGHT_MUTED,
                           font=("Segoe UI", 11, "bold"))
        canvas.create_text(folded_x, y + 40, text="\u25b8", anchor="center",
                           fill=LIGHT_MUTED, font=("Segoe UI", 9))

def collapsed_strip(board, items, y, h):
    """Use a collapsed lane's row to show what is hidden."""
    canvas = board._d_canvas
    _width, _height, day_w = board._d_geom()
    days = board._d_days()
    x_start = board._d_days_x() - board._d_xoffset
    backlog = [t for t in items if t.get("start_date") is None]
    if not board._d_backlog_folded:
        canvas.create_text(board._d_gutter() + 10, y + 18,
                           text=tr("planner.lane.unplanned",
                                   "{count} unplanned", count=len(backlog)),
                           anchor="nw",
                           fill=P["rail_count"] if backlog else LIGHT_MUTED,
                           font=("Segoe UI", 8, "bold"))
    for index, day in enumerate(days):
        x = x_start + index * day_w
        covering = [t for t in items
                    if t.get("start_date") is not None
                    and t["start_date"] <= day <= t["stop_date"]]
        if not covering:
            continue
        canvas.create_text(x + 10, y + 10, text=f"{len(covering)}",
                           anchor="nw", fill=LIGHT_TEXT,
                           font=("Segoe UI", 10, "bold"))
        for offset, task in enumerate(sorted(
                covering, key=lambda t: t["priority"])[:3]):
            colour = PRIORITY_BY_CODE.get(task["priority"], P["warn"])
            cx = x + 12 + offset * 12
            canvas.create_oval(cx - 3, y + 29, cx + 3, y + 35,
                               fill=colour, outline="")
    high = sum(1 for task in items if task["priority"] == "1")
    canvas.create_text(28, y + 38,
                       text=tr("planner.lane.high", "{count} high priority",
                               count=high),
                       anchor="nw",
                       fill=P["rail_count"] if high else P["faint"],
                       font=("Segoe UI", 8))

DIM_CONNECTOR = "#cfd6e2"


def _rounded_polyline(nodes, radius=5, steps=4):
    if len(nodes) < 3:
        out = []
        for point in nodes:
            out.extend(point)
        return out
    out = [nodes[0][0], nodes[0][1]]
    for index in range(1, len(nodes) - 1):
        point, prev, nxt = nodes[index], nodes[index - 1], nodes[index + 1]
        da = (prev[0] - point[0], prev[1] - point[1])
        db = (nxt[0] - point[0], nxt[1] - point[1])
        la, lb = max(1.0, math.hypot(*da)), max(1.0, math.hypot(*db))
        trim = min(radius, la / 2, lb / 2)
        a2 = (point[0] + da[0] / la * trim, point[1] + da[1] / la * trim)
        b2 = (point[0] + db[0] / lb * trim, point[1] + db[1] / lb * trim)
        for step in range(steps + 1):
            t = step / steps
            u = 1 - t
            out.extend((u * u * a2[0] + 2 * u * t * point[0] + t * t * b2[0],
                        u * u * a2[1] + 2 * u * t * point[1] + t * t * b2[1]))
    out.extend(nodes[-1])
    return out


def _draw_connector_layer(board, canvas, records):
    if not records:
        return
    for rec in records:
        board._d_canvas.create_line(
            *_rounded_polyline(rec["points"]), fill=rec["draw_color"], width=2,
            capstyle="round", joinstyle="round")
    gaps = [(rec, gap) for rec in records for gap in rec.get("gaps", [])]
    half = 2.4
    for rec, gap in gaps:
        x, y = gap["x"], gap["y"]
        if gap["seg"]["orient"] == "h":
            canvas.create_line(x - half, y, x + half, y,
                               fill=rec["lane_bg"], width=5, capstyle="butt")
        else:
            canvas.create_line(x, y - half, x, y + half,
                               fill=rec["lane_bg"], width=5, capstyle="butt")
    for owner, gap in gaps:
        x, y = gap["x"], gap["y"]
        for rec in records:
            if rec is owner:
                continue
            for seg in rec["segs"]:
                if seg["orient"] == "h":
                    if abs(seg["const"] - y) < 0.6 and seg["lo"] <= x <= seg["hi"]:
                        canvas.create_line(x - half - 1.2, y, x + half + 1.2, y,
                                           fill=rec["draw_color"], width=2,
                                           capstyle="butt")
                else:
                    if abs(seg["const"] - x) < 0.6 and seg["lo"] <= y <= seg["hi"]:
                        canvas.create_line(x, y - half - 1.2, x, y + half + 1.2,
                                           fill=rec["draw_color"], width=2,
                                           capstyle="butt")
    for rec in records:
        for px, py in (rec["points"][0], rec["points"][-1]):
            canvas.create_oval(px - 2.5, py - 2.5, px + 2.5, py + 2.5,
                               fill=rec["draw_color"], outline=rec["lane_bg"],
                               width=1)


def draw_connectors(board, team, placed, days, lane_y, x_start, day_w, lane_bg):
    rows = {}
    tasks = {}
    for task, row, col in placed:
        if col is None:
            continue
        rows.setdefault(task["id"], {})[col] = row
        tasks[task["id"]] = task
    card_h = board._d_card_h(planned=True)
    step = board._d_row_h(planned=True)
    top = lane_y + board.D_LANE_PAD
    port = min(4.0, card_h * 0.12)
    track = 3.0
    records = []
    for boundary_col in range(1, len(days)):
        boundary = x_start + boundary_col * day_w
        left_x, right_x = boundary - 4, boundary + 4
        group = []
        for task_id, cols in rows.items():
            if boundary_col - 1 not in cols or boundary_col not in cols:
                continue
            task = tasks[task_id]
            if task["team"] != team:
                continue
            yl = top + cols[boundary_col - 1] * step + card_h / 2
            yr = top + cols[boundary_col] * step + card_h / 2
            direction = 1 if yr > yl else (-1 if yr < yl else 0)
            group.append({
                "order": task["id"], "prio": task["priority"],
                "color": PRIORITY_BY_CODE.get(task["priority"], P["warn"]),
                "yl": yl + direction * port, "yr": yr + direction * port,
                "left_x": left_x, "right_x": right_x,
                "lane_bg": lane_bg,
            })
        if not group:
            continue
        count = len(group)
        if count == 1:
            offsets = [0.0]
        elif count == 2:
            offsets = [-2.2, 2.2]
        elif count == 3:
            offsets = [-3.0, 0.0, 3.0]
        else:
            offsets = [-track + 2 * track * i / (count - 1)
                       for i in range(count)]
        group.sort(key=lambda rec: rec["order"])
        for rec, offset in zip(group, offsets):
            rec["tx"] = boundary + offset
            rec["segs"] = []
            points = [(rec["left_x"], rec["yl"]), (rec["tx"], rec["yl"]),
                      (rec["tx"], rec["yr"]), (rec["right_x"], rec["yr"])]
            rec["points"] = points
            for index, (a, b) in enumerate(zip(points, points[1:])):
                if abs(a[0] - b[0]) < 0.5 and abs(a[1] - b[1]) < 0.5:
                    continue
                if abs(a[1] - b[1]) < 0.5:
                    rec["segs"].append({"idx": index, "orient": "h",
                                        "const": a[1],
                                        "lo": min(a[0], b[0]),
                                        "hi": max(a[0], b[0])})
                else:
                    rec["segs"].append({"idx": index, "orient": "v",
                                        "const": a[0],
                                        "lo": min(a[1], b[1]),
                                        "hi": max(a[1], b[1])})
            records.append(rec)
        crossings = []
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                a, b = group[i], group[j]
                if a["color"] != b["color"]:
                    continue
                for sa in a["segs"]:
                    for sb in b["segs"]:
                        if sa["orient"] == sb["orient"]:
                            continue
                        hseg, vseg = (sa, sb) if sa["orient"] == "h" else (sb, sa)
                        x, y = vseg["const"], hseg["const"]
                        if (hseg["lo"] + 2 <= x <= hseg["hi"] - 2
                                and vseg["lo"] + 2 <= y <= vseg["hi"] - 2):
                            crossings.append((a, sa, b, sb, x, y))
        if crossings:
            gap_counts, rec_counts = {}, {}
            for a, sa, b, sb, x, y in sorted(crossings, key=lambda c: (c[5], c[4])):
                options = []
                for rec, seg in ((a, sa), (b, sb)):
                    score = (gap_counts.get((id(rec), seg["idx"]), 0),
                             rec_counts.get(id(rec), 0),
                             0 if seg["orient"] == "h" else 1)
                    options.append((score, rec, seg))
                options.sort(key=lambda option: option[0])
                _score, owner, oseg = options[0]
                gap_counts[(id(owner), oseg["idx"])] = (
                    gap_counts.get((id(owner), oseg["idx"]), 0) + 1)
                rec_counts[id(owner)] = rec_counts.get(id(owner), 0) + 1
                owner.setdefault("gaps", []).append(
                    {"seg": oseg, "x": x, "y": y})
    selected = board._d_selected
    dim_records, hot_records = [], []
    for rec in records:
        is_hot = selected is not None and rec["order"] == selected
        rec["draw_color"] = rec["color"] if is_hot else DIM_CONNECTOR
        (hot_records if is_hot else dim_records).append(rec)
    canvas = board._d_canvas
    _draw_connector_layer(board, canvas, dim_records)
    for rec in hot_records:
        canvas.create_line(*_rounded_polyline(rec["points"]),
                           fill=rec["draw_color"], width=2,
                           capstyle="round", joinstyle="round")
    for rec in hot_records:
        for px, py in (rec["points"][0], rec["points"][-1]):
            canvas.create_oval(px - 2.5, py - 2.5, px + 2.5, py + 2.5,
                               fill=rec["draw_color"], outline=rec["lane_bg"],
                               width=1)


def day_x(board, x_start, day_w, minutes):
    start, end = board._d_day_range
    return x_start + (minutes - start) / (end - start) * day_w


def day_timeline_card(board, x1, y1, x2, y2, task, interval, *,
                      selected=False, dragging=False, conflict=False,
                      ghost=False, show_tech=True, halo_color=None):
    """Compact hour-timeline card used by the production Day view."""
    canvas = board._d_canvas
    w = x2 - x1
    col = PRIORITY_BY_CODE.get(task["priority"], P["warn"])
    if ghost:
        board._d_round(x1, y1, x2, y2, 6, fill=P["lane_alt"],
                       outline=P["soft"], width=1, dash=(4, 3))
        canvas.create_text((x1 + x2) / 2, (y1 + y2) / 2,
                           text=f"{task['order']}  (old)", anchor="center",
                           fill=P["faint"], font=("Segoe UI", 7))
        return
    if dragging and conflict:
        fill, outline, width = P["conflict_soft"], P["conflict"], 2
    elif dragging:
        fill, outline, width = P["accent_soft"], P["accent"], 2
    elif conflict:
        fill, outline, width = P["conflict_soft"], P["conflict"], 2
    elif selected:
        fill, outline, width = P["accent_soft"], P["accent"], 2
    else:
        fill, outline, width = "#ffffff", P["card_border"], 1
    if halo_color:
        board._d_round(x1 - 3, y1 - 3, x2 + 3, y2 + 3, 8, fill="",
                       outline=halo_color, width=3)
    board._d_round(x1, y1, x2, y2, 6, fill=fill, outline=outline, width=width)
    board._d_hit((x1, y1, x2, y2, "card", task["id"]))
    clipped_left = interval["clipped_left"]
    clipped_right = interval["clipped_right"]
    inner_left = x1 + (19 if clipped_left else 10)
    if not clipped_left:
        canvas.create_rectangle(x1 + 1, y1 + 7, x1 + 5, y2 - 7,
                                fill=col, outline="")
    if w >= 42:
        canvas.create_text(inner_left, y1 + 4, text=task["order"], anchor="nw",
                           fill=LIGHT_TEXT, font=("Segoe UI", 8, "bold"))
        tags = []
        if clipped_left:
            tags.append(tr("planner.card.started_earlier", "started earlier"))
        if clipped_right:
            tags.append(tr("planner.card.continues", "continues"))
        if tags and w >= 96:
            tag_text = "  \u00b7  ".join(tags)
            tag_x = inner_left + board._d_font_order_compact.measure(task["order"]) + 8
            pill_limit = (x2 - 38) if w >= 68 else (x2 - 6)
            if tag_x + board._d_font_tiny.measure(tag_text) <= pill_limit:
                canvas.create_text(tag_x, y1 + 7, text=tag_text, anchor="nw",
                                   fill=LIGHT_MUTED, font=("Segoe UI", 6))
    else:
        canvas.create_text(inner_left, y1 + 13,
                           text=board._d_fit(task["order"],
                                             board._d_font_order_compact,
                                             x2 - inner_left - 4),
                           anchor="nw", fill=LIGHT_TEXT,
                           font=("Segoe UI", 8, "bold"))
    if w >= 68:
        pw, ph = 24, 13
        px1 = x2 - 7 - pw
        board._d_round(px1, y1 + 4, px1 + pw, y1 + 4 + ph, 4,
                       fill=col, outline="")
        canvas.create_text(px1 + pw / 2, y1 + 4 + ph / 2,
                           text=f"P{task['priority']}", anchor="center",
                           fill="#ffffff", font=("Segoe UI", 6, "bold"))
    if w >= 62:
        title_w = max(12, x2 - inner_left - 12)
        if w >= 68:
            title_w = max(12, x2 - 7 - 27 - inner_left)
        canvas.create_text(inner_left, y1 + 19,
                           text=board._d_fit(task["title"],
                                             board._d_font_title, title_w),
                           anchor="nw", fill=P["title"], font=("Segoe UI", 7))
    if w >= 54:
        techs = list(task.get("techs") or [])
        label = (", ".join(techs)
                 or tr("planner.card.add_tech", "+ tech")) + " \u25be"
        dots = techs[:3]
        dot_span = len(dots) * 7
        chip_base = w - (21 if clipped_left else 14)
        max_chip = max(24, chip_base)
        if conflict:
            state_text = tr("planner.card.conflict", "conflict")
        else:
            state_text = {"staged": tr("planner.card.staged_tag", "staged"),
                          "sap": tr("planner.card.sap_short", "SAP"),
                          "new": tr("planner.card.new_tag", "new")}.get(
                "staged" if task.get("dirty") else
                "sap" if task.get("sap_conflict") else
                "new" if task.get("is_new") else "", "")
        state_w = (board._d_font_tiny.measure(state_text) + 10
                   if state_text and w >= 126 else 0)
        if state_w:
            max_chip = max(24, chip_base - 8 - state_w)
        text_room = max(8, max_chip - 16 - dot_span)
        chip_text = board._d_fit(label, board._d_font_tiny, text_room)
        chip_w = min(max_chip, board._d_font_tiny.measure(chip_text) + 17 + dot_span)
        cx1 = x1 + (17 if clipped_left else 8)
        cy1 = y2 - 15
        cx2 = cx1 + chip_w
        cy2 = y2 - 3
        chip_mid = (cy1 + cy2) / 2
        board._d_round(cx1, cy1, cx2, cy2, 4,
                       fill=P["conflict_soft"] if conflict else P["chip"],
                       outline=P["conflict"] if conflict else P["card_border"])
        for index, name in enumerate(dots):
            dx = cx1 + 6 + index * 7
            canvas.create_oval(dx - 2.5, chip_mid - 2.5, dx + 2.5, chip_mid + 2.5,
                               fill=board._d_tech_color(name), outline="")
        canvas.create_text(cx1 + 8 + dot_span, chip_mid, text=chip_text,
                           anchor="w", fill=P["title"], font=("Segoe UI", 7))
        if show_tech and not dragging:
            board._d_hit((cx1, cy1, cx2, cy2, "tech", task["id"]))
        if state_text and state_w:
            state_col = (P["conflict"] if conflict else
                         P["staged_text"] if task.get("dirty") else
                         P["conflict"] if task.get("sap_conflict") else
                         P["new"] if task.get("is_new") else P["muted"])
            canvas.create_text(x2 - (18 if clipped_right else 7), chip_mid,
                               text=state_text, anchor="e",
                               fill=state_col, font=("Segoe UI", 6, "bold"))
    if clipped_left:
        canvas.create_polygon(x1 + 3, y1 + 8, x1 + 11, y1 + 3,
                              x1 + 11, y1 + 13, fill=col, outline="")
    if clipped_right:
        canvas.create_polygon(x2 - 3, y2 - 8, x2 - 11, y2 - 13,
                              x2 - 11, y2 - 3, fill=col, outline="")
    if interval["can_start"]:
        board._d_hit((x1, y1, x1 + 7, y2, "resize-l", task["id"]))
    if interval["can_stop"]:
        board._d_hit((x2 - 7, y1, x2, y2, "resize-r", task["id"]))


def redraw(board):
    canvas = board._d_canvas
    if canvas is None or not board._d_alive:
        return
    board._d_close_roster_editor()
    if board._d_redraw_job is not None:
        try:
            board.after_cancel(board._d_redraw_job)
        except Exception:
            pass
        board._d_redraw_job = None
    try:
        if not canvas.winfo_exists():
            return
    except Exception:
        return
    board._d_layouts = None
    width, height, day_w = board._d_geom()
    days = board._d_days()
    gutter = board._d_gutter()
    content_w = board._d_days_x() + day_w * len(days)
    board._d_maxxoff = max(0, int(content_w - width))
    board._d_xoffset = max(0, min(board._d_xoffset, board._d_maxxoff))
    x_start = board._d_days_x() - board._d_xoffset

    visible = board._d_visible()
    _spans, content_h = board._d_lanes()
    view = max(1, height - board.D_HEADER)
    board._d_maxoff = max(0, content_h - view)
    board._d_offset = max(0, min(board._d_offset, board._d_maxoff))

    spans, content_h = board._d_lanes()
    canvas.delete("all")
    board._d_hits = []
    board._d_preview = []
    planned_row_h = board._d_row_h(planned=True)
    planned_card_h = board._d_card_h(planned=True)
    backlog_row_h = board._d_row_h(planned=False)
    pad = board.D_LANE_PAD
    day_mode = board._d_mode == "day"
    day_drag = getattr(board, "_d_day_drag", None)
    day_conflicts = board._d_day_conflict_map(board.planner_tasks) if day_mode else {}
    drag_conflict_ids = ({item["other_id"] for item in day_drag.get("conflicts", [])}
                         if day_drag else set())
    active_tech = board._d_highlight_tech() if day_mode else None

    info = None if day_mode else board._d_preview_info
    for index, (team, y, h) in enumerate(spans):
        if y + h < board.D_HEADER or y > height:
            continue
        general = team in board._d_general
        fill = (P["rail_lane"] if general else
                (P["panel"] if index % 2 == 0 else P["lane_alt"]))
        canvas.create_rectangle(gutter, max(y, board.D_HEADER),
                                width, y + h, fill=fill, outline="")
        for day_index in range(len(days)):
            x = x_start + day_index * day_w
            if x + day_w < board._d_days_x() or x > width:
                continue
            if day_index:
                canvas.create_line(x, board.D_HEADER, x, height,
                                   fill=P["grid"])
        if day_mode:
            start_min, end_min = board._d_day_range
            for hour in range(start_min // 60, end_min // 60):
                hx = day_x(board, x_start, day_w, hour * 60)
                canvas.create_line(hx, max(y, board.D_HEADER), hx, y + h,
                                   fill=P["grid"])
                half = day_x(board, x_start, day_w, hour * 60 + 30)
                canvas.create_line(half, max(y, board.D_HEADER), half, y + h,
                                   fill=P["lane_alt"] if index % 2 else P["lane_alt"])

        items, placed, hidden, _lane_h = board._d_layouts[team]
        if not day_mode:
            draw_connectors(board, team, placed, days, y, x_start, day_w, fill)

        if info and not day_mode:
            for ghost_id, gteam, gday, grow, glabel in info.get("ghosts") or []:
                if gteam != team or gday not in days or grow >= board._d_cap():
                    continue
                gtask = board._d_task(ghost_id)
                if gtask is None:
                    continue
                gcol = days.index(gday)
                gx = x_start + gcol * day_w + 4
                gy = y + pad + grow * planned_row_h
                board._d_round(gx, gy, gx + day_w - 8, gy + planned_card_h,
                               7, fill=P["lane_alt"], outline=P["soft"],
                               width=1, dash=(4, 3))
                canvas.create_text(
                    gx + (day_w - 8) / 2, gy + planned_card_h / 2,
                    text=f"{gtask['order']}  {glabel}",
                    anchor="center", fill=P["faint"], font=("Segoe UI", 7))
            if (info.get("kind") in ("move", "move-team", "reorder")
                    and board._d_mode == "week"):
                grab_day = info.get("grab_day")
                old_team = info.get("old_team")
                old_rows = info.get("old_rows") or {}
                worker = next((t for t in (board._d_preview_tasks or [])
                               if t["id"] == info.get("task_id")), None)
                if (worker is not None and old_team == team
                        and grab_day in days and grab_day in old_rows
                        and worker["team"] == team
                        and worker["start_date"] <= grab_day <= worker["stop_date"]):
                    new_row = board._d_task_ordinal(
                        board._d_preview_tasks, worker, team, grab_day)
                    old_row = old_rows[grab_day]
                    if new_row is not None and new_row != old_row:
                        gap = old_row + (1 if new_row < old_row else 0)
                        gx1 = x_start + days.index(grab_day) * day_w + 8
                        bar_y = y + pad + gap * planned_row_h - 3
                        canvas.create_line(gx1, bar_y, gx1 + day_w - 16, bar_y,
                                           fill=P["accent"], width=3,
                                           capstyle="round")

        for task, row, col in placed:
            if task.get("start_date") is None or col is None:
                continue
            if day_mode:
                interval = board._d_day_interval(task)
                if interval is None:
                    continue
                x1 = day_x(board, x_start, day_w, interval["start_min"])
                x2 = max(x1 + 44, day_x(board, x_start, day_w, interval["stop_min"]))
                y1 = y + pad + row * board._d_day_row_h()
                y2 = y1 + board._d_day_card_h()
                if day_drag is not None and day_drag["task_id"] == task["id"]:
                    day_timeline_card(board, x1, y1, x2, y2, task, interval,
                                      ghost=True)
                    continue
                halo = (board._d_tech_color(active_tech)
                        if active_tech and active_tech in (task.get("techs") or [])
                        else None)
                day_timeline_card(
                    board, x1, y1, x2, y2, task, interval,
                    selected=task["id"] in board._d_selection,
                    conflict=(task["id"] in day_conflicts
                              or task["id"] in drag_conflict_ids),
                    halo_color=halo)
                continue
            x1 = x_start + col * day_w + 4
            card_w = day_w - 8
            if x1 + card_w < board._d_days_x() or x1 > width:
                continue
            day = days[col] if col < len(days) else None
            dragging = bool(info and info.get("task_id") == task["id"])
            anchor = (dragging and info.get("kind") != "resize"
                      and info.get("anchor_day") == day
                      and task.get("start_date") != task.get("stop_date")
                      and board._d_mode == "week")
            span = model.view_span(task, days)
            board._d_card(x1, y + pad + row * planned_row_h, card_w, task,
                          span, day=day, dragging=dragging, anchor=anchor)

        if day_mode and day_drag is not None:
            source = next((entry for entry in placed
                           if entry[0]["id"] == day_drag["task_id"]
                           and entry[2] is not None), None)
            task = board._d_task(day_drag["task_id"])
            if source is not None and task is not None and task["team"] == team:
                row = source[1]
                start_min, stop_min = day_drag["preview"]
                ox1 = day_x(board, x_start, day_w, start_min)
                ox2 = max(ox1 + 44, day_x(board, x_start, day_w, stop_min))
                oy1 = y + pad + row * board._d_day_row_h()
                oy2 = oy1 + board._d_day_card_h()
                interval = dict(board._d_day_interval(task) or {})
                interval.update({
                    "clipped_left": False, "clipped_right": False,
                    "can_start": False, "can_stop": False,
                })
                conflict = bool(day_drag.get("conflicts"))
                halo = (board._d_tech_color(active_tech)
                        if active_tech and active_tech in (task.get("techs") or [])
                        else None)
                day_timeline_card(board, ox1, oy1, ox2, oy2, task, interval,
                                  dragging=True, conflict=conflict,
                                  show_tech=False, halo_color=halo)
                label = day_drag.get("label") or (
                    f"{model.minutes_time(start_min)}\u2013"
                    f"{model.minutes_time(stop_min)}")
                if conflict:
                    label += "  " + tr("planner.card.conflict", "conflict")
                bub_w = board._d_font_tiny.measure(label) + 16
                bx = max(board._d_days_x() + 4,
                         min(width - bub_w - 4,
                             day_drag.get("bubble_x", ox1) - bub_w / 2))
                by = max(board.D_HEADER + 4, oy1 - 20)
                bubble_col = P["conflict"] if conflict else P["accent"]
                board._d_round(bx, by, bx + bub_w, by + 18, 6,
                               fill=bubble_col, outline="")
                canvas.create_text(bx + bub_w / 2, by + 9, text=label,
                                   anchor="center", fill="#ffffff",
                                   font=("Segoe UI", 7, "bold"))

        for bucket, hidden_tasks in hidden.items():
            if bucket == "backlog" or bucket not in days:
                continue
            col = days.index(bucket)
            x1 = x_start + col * day_w + 4
            if x1 + day_w < board._d_days_x() or x1 > width:
                continue
            board._d_more_chip(x1, y + pad + board._d_cap() * planned_row_h + 2,
                              day_w - 8, team, bucket, hidden_tasks)

        # pinned gutter + backlog, over any day card bleed
        board._d_lane_panel(team, y, h, items)
        if team in board._d_collapsed or board._d_backlog_folded:
            continue

        for task, row, col in placed:
            if col is not None or task.get("start_date") is not None:
                continue
            dragging = bool(info and info.get("task_id") == task["id"])
            board._d_card(gutter + 7, y + pad + row * backlog_row_h,
                         board._d_backlog_w() - 14, task,
                         dragging=dragging, anchor=False)
        if "backlog" in hidden:
            board._d_more_chip(gutter + 7,
                              y + pad + board._d_cap() * backlog_row_h + 2,
                              board._d_backlog_w() - 14, team, "backlog",
                              hidden["backlog"])

    # pinned header row
    canvas.create_rectangle(0, 0, width, board.D_HEADER,
                            fill=LIGHT_PANEL, outline="")
    canvas.create_line(0, board.D_HEADER, width, board.D_HEADER,
                       fill=LIGHT_BORDER)
    board._d_hit((0, 0, width, board.D_HEADER, "header", None))
    for index, day in enumerate(days):
        x = x_start + index * day_w
        if x + day_w < board._d_days_x() or x > width:
            continue
        if day_mode:
            canvas.create_text(x + 10, 7, text=board._d_day_text(day),
                               anchor="nw",
                               fill=P["accent"] if day == board._today else LIGHT_TEXT,
                               font=("Segoe UI", 10, "bold"))
            start_min, end_min = board._d_day_range
            for hour in range(start_min // 60, end_min // 60 + 1):
                hx = day_x(board, x, day_w, hour * 60)
                if hx > x + day_w - 16:
                    continue
                canvas.create_text(hx + 3, 30, text=f"{hour:02d}:00",
                                   anchor="nw", fill=LIGHT_MUTED,
                                   font=("Segoe UI", 8, "bold"))
            continue
        count = sum(1 for t in visible
                    if t.get("start_date") is not None
                    and t["start_date"] <= day <= t["stop_date"])
        is_today = day == board._today
        suffix = (tr("planner.header.single", " \u00b7 single day")
                  if len(days) == 1 else "")
        if is_today:
            canvas.create_rectangle(x + 1, board.D_HEADER - 3, x + day_w - 1,
                                    board.D_HEADER, fill=P["accent"],
                                    outline="")
        canvas.create_text(x + 10, 11, text=board._d_day_text(day) + suffix,
                           anchor="nw",
                           fill=P["accent"] if is_today else LIGHT_TEXT,
                           font=("Segoe UI", 10, "bold"))
        canvas.create_text(x + 10, 30,
                           text=tr("planner.header.cards", "{count} cards",
                                   count=count),
                           anchor="nw", fill=LIGHT_MUTED,
                           font=("Segoe UI", 8))

    canvas.create_rectangle(0, 0, board._d_days_x(), board.D_HEADER,
                            fill=LIGHT_PANEL, outline="")
    canvas.create_text(12, 12, text=tr("planner.header.team", "TEAM"),
                       anchor="nw", fill=LIGHT_MUTED,
                       font=("Segoe UI", 8, "bold"))
    canvas.create_text(12, 30, text=tr("planner.header.collapse",
                                       "click to collapse"),
                       anchor="nw", fill=P["faint"], font=("Segoe UI", 8))
    backlog_count = sum(1 for t in visible if t.get("start_date") is None)
    if board._d_backlog_folded:
        cx = gutter + board._d_backlog_w() / 2
        canvas.create_text(cx, 18, text="\u25b8", anchor="center",
                           fill=LIGHT_MUTED, font=("Segoe UI", 9))
        canvas.create_text(cx, 38, text=f"{backlog_count}", anchor="center",
                           fill=P["rail_count"] if backlog_count else LIGHT_MUTED,
                           font=("Segoe UI", 10, "bold"))
    else:
        canvas.create_text(gutter + 10, 12,
                           text=tr("planner.header.backlog", "BACKLOG"),
                           anchor="nw", fill=LIGHT_MUTED,
                           font=("Segoe UI", 8, "bold"))
        canvas.create_text(gutter + 10, 30,
                           text=tr("planner.header.unplanned",
                                   "{count} unplanned", count=backlog_count),
                           anchor="nw", fill=P["faint"],
                           font=("Segoe UI", 8))
    board._d_hit((gutter, 0, board._d_days_x(), board.D_HEADER,
                 "backlog-toggle", None))
    canvas.create_line(gutter, 0, gutter, height, fill=LIGHT_BORDER)
    canvas.create_line(board._d_days_x(), 0, board._d_days_x(), height,
                       fill=LIGHT_BORDER)
    if not spans:
        canvas.create_text(
            (width + board._d_days_x()) / 2, board.D_HEADER + 60,
            text=tr("planner.board.no_match", "No cards match the filters"),
            fill=P["faint"], font=("Segoe UI", 10))

    if board._d_maxoff:
        first = board._d_offset / board._d_maxoff
        last = min(1.0, first + view / max(1, content_h))
    else:
        first, last = 0.0, 1.0
    try:
        board._d_sb.set(first, last)
    except Exception:
        pass
    if board._d_maxxoff:
        first_x = board._d_xoffset / board._d_maxxoff
        last_x = min(1.0, first_x + width / max(1.0, content_w))
    else:
        first_x, last_x = 0.0, 1.0
    try:
        board._d_hsb.set(first_x, last_x)
    except Exception:
        pass

def card(board, x1, y1, card_w, task, span=None, day=None,
         dragging=False, anchor=False):
    if board._d_mode == "day" and task.get("start_date") is not None:
        return day_card(board, x1, y1, card_w, task, span, dragging=dragging,
                        anchor=anchor)
    return week_card(board, x1, y1, card_w, task, span, day=day,
                     dragging=dragging, anchor=anchor)


def week_card(board, x1, y1, card_w, task, span=None, day=None,
              dragging=False, anchor=False):
    canvas = board._d_canvas
    height = board._d_card_h(task)
    tall = height > board.D_CARD_H
    selected = task["id"] in board._d_selection and not dragging
    outline, fill, thick = board._d_card_colors(
        task, selected, dragging=dragging, anchor=anchor)
    board._d_round(x1, y1, x1 + card_w, y1 + height, 7,
                   fill=fill, outline=outline, width=thick)
    canvas.create_rectangle(
        x1 + 1, y1 + 7, x1 + 5, y1 + height - 7,
        fill=PRIORITY_BY_CODE.get(task["priority"], P["warn"]), outline="")
    right = x1 + card_w - 10

    pill_w = 28 if tall else 22
    pill_h = 16 if tall else 13
    pill_top = y1 + (5 if tall else 3)
    px1 = right - pill_w
    board._d_round(px1, pill_top, right, pill_top + pill_h, 5,
                   fill=PRIORITY_BY_CODE.get(task["priority"], P["warn"]),
                   outline="")
    canvas.create_text((px1 + right) / 2, pill_top + pill_h / 2,
                       text=f"P{task['priority']}", anchor="center",
                       fill="#ffffff",
                       font=("Segoe UI", 8 if tall else 7, "bold"))
    prio_box = (px1 - 3, pill_top - 2, right + 3, pill_top + pill_h + 3)

    order_y = y1 + (4 if tall else 2)
    canvas.create_text(
        x1 + 11, order_y, text=task["order"], anchor="nw",
        fill=LIGHT_TEXT, font=("Segoe UI", 10 if tall else 8, "bold"))
    floc_y = order_y + (17 if tall else 13)
    floc = board._d_floc(task)
    if floc:
        floc_font = board._d_font_floc_comfort if tall else board._d_font_floc_compact
        canvas.create_text(
            x1 + 11, floc_y,
            text=board._d_fit(floc, floc_font, card_w - 22), anchor="nw",
            fill=P["floc"], font=("Segoe UI", 7 if tall else 6))
    title_y = floc_y + (12 if tall else 11)
    title_font = board._d_font_week_title_comfort if tall else board._d_font_title
    canvas.create_text(
        x1 + 11, title_y,
        text=board._d_fit(task["title"], title_font, card_w - 22),
        anchor="nw", fill=P["title"], font=("Segoe UI", 9 if tall else 8))

    footer_h = 14 if tall else 12
    cy = y1 + height - 3 - footer_h / 2
    radius = 6 if tall else 4
    chip_left = right
    names = task.get("techs") or []
    if tall:
        # Roomy week cards carry the full technician names on their own line.
        tech_text = ", ".join(names) or tr("planner.card.no_tech",
                                           "No technicians")
        canvas.create_text(
            x1 + 11, title_y + 16,
            text=board._d_fit(tech_text, board._d_font_floc_comfort,
                              card_w - 22),
            anchor="nw",
            fill=P["title"] if names else P["faint"],
            font=("Segoe UI", 7))
    else:
        shown = names[:3]
        for name in reversed(shown):
            cx = chip_left - radius
            canvas.create_oval(cx - radius, cy - radius, cx + radius, cy + radius,
                               fill=P["scroll"], outline=P["card_border"])
            canvas.create_text(cx, cy, text=name[:1].upper(), fill=P["title"],
                               font=("Segoe UI", 5, "bold"))
            chip_left -= 2 * radius + 2
        if len(names) > len(shown):
            canvas.create_text(chip_left - 2, cy,
                               text=f"+{len(names) - len(shown)}", anchor="e",
                               fill=P["muted"],
                               font=("Segoe UI", 5, "bold"))
            chip_left -= 16
    x = x1 + 11
    limit = chip_left - 6
    badge_measure = board._d_font_tiny if tall else board._d_font_badge_small
    badge_font = "Segoe UI", 7 if tall else 6
    badge_h = footer_h
    badge_pad = 5 if tall else 4
    badge_dot = 5 if tall else 4
    for text, fill, tcol, dot in state_badges(board, task, short=True):
        width = badge_width(board, text, badge_measure, badge_pad, badge_dot)
        if x + width <= limit:
            quiet_badge(
                board, canvas, x, cy - badge_h / 2, text, fill, tcol, dot,
                height=badge_h, measure=badge_measure,
                font=(badge_font[0], badge_font[1], "bold"),
                pad=badge_pad, dot_size=badge_dot)
            x += width + 4
    if x + 30 <= limit:
        x += board._d_attachment_pill(canvas, x, cy - 6, task)

    if selected:
        canvas.create_rectangle(x1 + 1, y1 + 8, x1 + 3, y1 + height - 8,
                                fill=P["accent"], outline="")
        canvas.create_rectangle(x1 + card_w - 3, y1 + 8, x1 + card_w - 1,
                                y1 + height - 8, fill=P["accent"], outline="")
    if span is not None:
        if span.clipped_left:
            canvas.create_polygon(x1 + 8, cy - 4, x1 + 8, cy + 4,
                                  x1 + 3, cy, fill=P["soft"], outline="")
        if span.clipped_right:
            canvas.create_polygon(x1 + card_w - 8, cy - 4,
                                  x1 + card_w - 8, cy + 4,
                                  x1 + card_w - 3, cy,
                                  fill=P["soft"], outline="")
    board._d_hit((x1, y1, x1 + card_w, y1 + height, "card", task["id"]))
    if (span is not None and board._d_mode == "week" and day is not None
            and task.get("start_date") is not None):
        if day == task["start_date"] and not span.clipped_left:
            board._d_hit((x1, y1, x1 + 7, y1 + height, "resize-l",
                          task["id"]))
        if day == task["stop_date"] and not span.clipped_right:
            board._d_hit((x1 + card_w - 7, y1, x1 + card_w, y1 + height,
                          "resize-r", task["id"]))
    board._d_hit((*prio_box, "prio", task["id"]))


def day_card(board, x1, y1, card_w, task, span=None,
             dragging=False, anchor=False):
    canvas = board._d_canvas
    height = board.D_DAY_CARD_H
    selected = task["id"] in board._d_selection and not dragging
    outline, fill, thick = board._d_card_colors(
        task, selected, dragging=dragging, anchor=anchor)
    board._d_round(x1, y1, x1 + card_w, y1 + height, 9,
                   fill=fill, outline=outline, width=thick)
    canvas.create_rectangle(
        x1 + 1, y1 + 10, x1 + 5, y1 + height - 10,
        fill=PRIORITY_BY_CODE.get(task["priority"], P["warn"]), outline="")

    pad = 12
    thumb_w, thumb_h = 88, 88
    tx1 = x1 + pad
    ty1 = y1 + (height - thumb_h) // 2
    _draw_day_thumbnail(board, canvas, tx1, ty1, thumb_w, thumb_h, task)
    x_text = tx1 + thumb_w + 14
    right = x1 + card_w - 14

    canvas.create_text(x_text, y1 + 10, text=task["order"], anchor="nw",
                       fill=LIGHT_TEXT, font=("Segoe UI", 12, "bold"))
    pill_w, pill_h = 34, 22
    p_top = y1 + 10
    px1 = right - pill_w
    board._d_round(px1, p_top, right, p_top + pill_h, 6,
                   fill=PRIORITY_BY_CODE.get(task["priority"], P["warn"]),
                   outline="")
    canvas.create_text((px1 + right) / 2, p_top + pill_h / 2,
                       text=f"P{task['priority']}", anchor="center",
                       fill="#ffffff", font=("Segoe UI", 8, "bold"))
    prio_box = (px1 - 3, p_top - 2, right + 3, p_top + pill_h + 2)

    line2_y = y1 + 32
    span_text = board._d_date_text(task)
    span_w = board._d_font_day_meta.measure(span_text)
    max_span = max(0, int((right - x_text) * 0.55))
    if span_w > max_span:
        span_text = board._d_fit(span_text, board._d_font_day_meta, max_span)
        span_w = board._d_font_day_meta.measure(span_text)
    canvas.create_text(right, line2_y, text=span_text, anchor="ne",
                       fill=P["muted"], font=("Segoe UI", 8))
    floc = board._d_floc(task)
    floc_room = right - span_w - 10 - x_text
    if floc and floc_room > 20:
        canvas.create_text(
            x_text, line2_y,
            text=board._d_fit(floc, board._d_font_day_floc, floc_room),
            anchor="nw", fill=P["floc"], font=("Segoe UI", 8))

    text_w = right - x_text
    canvas.create_text(
        x_text, y1 + 50,
        text=board._d_fit(task["title"], board._d_font_day_title, text_w),
        anchor="nw", fill=P["title"], font=("Segoe UI", 11, "bold"))

    cy = y1 + 85
    right_x = right

    def state_badge(text, fill, tcol, dot):
        nonlocal right_x
        width = badge_width(board, text, board._d_font_tiny, 8, 5)
        badge_h = 18
        if right_x - width < x_text:
            return
        bx = right_x - width
        quiet_badge(board, canvas, bx, cy - badge_h / 2, text, fill, tcol,
                    dot, height=badge_h, measure=board._d_font_tiny, pad=8,
                    dot_size=5, font=("Segoe UI", 7, "bold"))
        right_x = bx - 5

    for text, fill, tcol, dot in state_badges(board, task, short=False):
        state_badge(text, fill, tcol, dot)
    count, state = model.attachment_summary(task)
    if count:
        badge_w, badge_h = 36, 18
        if right_x - badge_w >= x_text:
            colour = ui_styles.PLANNER_ATTACHMENT.get(state, P["soft"])
            bx = right_x - badge_w
            board._d_round_on(canvas, bx, cy - badge_h / 2, right_x,
                              cy + badge_h / 2, 6, fill=P["lane_alt"],
                              outline=P["card_border"], width=1)
            canvas.create_oval(bx + 7, cy - 4, bx + 13, cy + 2,
                               fill=colour, outline="")
            canvas.create_text(bx + 19, cy, text=str(count), anchor="w",
                               fill=P["title"], font=("Segoe UI", 7, "bold"))
            right_x = bx - 5
    tech_names = ", ".join(task.get("techs") or [])
    available = max(0, int(right_x - x_text - 8))
    if tech_names:
        canvas.create_text(
            x_text, cy,
            text=board._d_fit(tech_names, board._d_font_day_meta, available),
            anchor="w", fill=P["title"], font=("Segoe UI", 8))
    else:
        canvas.create_text(
            x_text, cy, text=tr("planner.card.no_tech", "No technicians"),
            anchor="w", fill=P["faint"], font=("Segoe UI", 8))

    if selected:
        canvas.create_rectangle(x1 + 1, y1 + 10, x1 + 3, y1 + height - 10,
                                fill=P["accent"], outline="")
        canvas.create_rectangle(x1 + card_w - 3, y1 + 10, x1 + card_w - 1,
                                y1 + height - 10, fill=P["accent"], outline="")
    board._d_hit((x1, y1, x1 + card_w, y1 + height, "card", task["id"]))
    board._d_hit((*prio_box, "prio", task["id"]))


def _draw_day_thumbnail(board, canvas, x, y, w, h, task):
    item = model.first_image_attachment(task)
    if item is None:
        board._d_round_on(canvas, x, y, x + w, y + h, 8,
                          fill=P["lane_alt"], outline=P["card_border"])
        _draw_picture_icon(canvas, x, y, w, h - 16,
                           P["chip_hover"], P["scroll"])
        canvas.create_text(
            x + w / 2, y + h - 10,
            text=tr("planner.card.no_image", "No image"),
            anchor="center", fill=P["faint"], font=("Segoe UI", 6))
        return
    state = str(item.get("state") or "synced")
    colour = ui_styles.PLANNER_ATTACHMENT.get(state, P["soft"])
    board._d_round_on(canvas, x, y, x + w, y + h, 8,
                      fill=P["lane_alt"], outline=P["card_border"])
    _draw_picture_icon(canvas, x, y, w, h - 16, P["scroll"], P["warn"])
    canvas.create_oval(x + w - 17, y + 8, x + w - 8, y + 17,
                       fill=colour, outline=P["panel"])
    board._d_round_on(canvas, x + 3, y + h - 18, x + w - 3, y + h - 3, 4,
                      fill=P["panel"], outline="")
    name = str(item.get("name") or "image")
    canvas.create_text(
        x + w / 2, y + h - 10,
        text=board._d_fit(name, board._d_font_small, w - 14),
        anchor="center", fill=P["muted"], font=("Segoe UI", 6))


def _draw_picture_icon(canvas, x, y, w, h, mountains, sun):
    left = x + 18
    right = x + w - 18
    top = y + 14
    bottom = y + h - 6
    if right <= left or bottom <= top:
        return
    span_w = right - left
    span_h = bottom - top
    canvas.create_polygon(
        left, bottom,
        left + span_w * 0.34, top + span_h * 0.46,
        left + span_w * 0.52, top + span_h * 0.70,
        left + span_w * 0.67, top + span_h * 0.34,
        right, bottom,
        fill=mountains, outline="")
    sun_r = 4.5
    sx = left + span_w * 0.72
    sy = top + span_h * 0.22
    canvas.create_oval(sx - sun_r, sy - sun_r, sx + sun_r, sy + sun_r,
                       fill=sun, outline="")

def more_chip(board, x1, y1, card_w, team, bucket, hidden):
    board._d_round(x1, y1, x1 + card_w, y1 + 18, 6, fill=P["more"],
                  outline=P["card_border"])
    board._d_canvas.create_text(
        x1 + 8, y1 + 9, text=tr("planner.card.more", "+{count} more",
                                count=len(hidden)),
        anchor="w", fill=P["more_text"], font=("Segoe UI", 8, "bold"))
    board._d_hit((x1, y1, x1 + card_w, y1 + 18, "more",
                 (team, bucket, hidden)))

def clear_preview(board):
    for item in board._d_preview:
        board._d_canvas.delete(item)
    board._d_preview = []

def draw_drop_preview(board, x, y, task, offset_days=0):
    return board._d_draw_drop_preview(x, y, task, offset_days)


def draw_resize_preview(board, task, start, stop):
    edge = "start" if start != task.get("start_date") else "stop"
    target = start if edge == "start" else stop
    if target is not None:
        return board._d_draw_resize_preview(task, edge, target)

def draw_bar(board):
    canvas = board._d_bar_canvas
    try:
        canvas.delete("all")
        width, height = max(canvas.winfo_width(), 20), canvas.winfo_height()
    except tk.TclError:
        return
    task = board._d_task(board._d_selected)
    text = tr("planner.panel.vertical", "DETAILS")
    if task is not None:
        text += f"  \u00b7  {task['order']}"
    canvas.create_text(width / 2, 12, text=text, anchor="w",
                       angle=270, fill=P["muted"],
                       font=("Segoe UI", 9, "bold"))
    if task is not None and task.get("dirty"):
        canvas.create_oval(width / 2 - 4, height - 18, width / 2 + 4,
                           height - 10, fill=P["staged"], outline="")
