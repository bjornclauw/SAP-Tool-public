"""Planner card model: field schema, real dates, validation and dirty state.

Pure Python -- no Tk, no SAP, no file access beyond the two optional SAP Import
vocabulary files -- so everything here is unit-testable without a display.

A card is a plain ``dict`` (the board has always used dicts):

    editable (staged, written on Send):
        start_date / stop_date  ``datetime.date`` or ``None`` (unplanned)
        team (WP) priority (PRIOR) title (STEXT) ltext (LTEXT)
        rev (REV) floc (FLOC) ustatus (USTATUS)
    known-good:
        known       {attr: value} -- the values the card was loaded with / last
                    sent. ``dirty`` is derived: any editable value != known.
    board-only:
        techs rank rail_rank day_ranks team_backlog attachments is_new
        day_ranks maps ISO date -> per-day board order position for a
        multi-day card's segment in that day's team column; scalar rank stays
        for backlog/legacy use and is never staged to SAP. team_backlog parks
        a card in its team's backlog column while keeping its SAP dates.
    SAP-change flag (set by a reload, shown only):
        sap_conflict sap_field sap_was sap_value

The editable fields, their SAP keys and their option sources live in
``FIELDS``; labels and option lists come from SAP Import (decision 0016), so
the Planner keeps no second value list.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Any

from tools.planner_data import PLANNER_TEAMS, PLANNER_USTATUS

SCHEMA_VERSION = 4

# --- SAP date/time mapping ---------------------------------------------------
# Planned start/stop are two date + time pairs on the IW32 header:
# GSTRP + GSUZP (basic start date/time) and GLTRP + GLUZP (basic finish
# date/time). The controls were verified live on 2026-12-20 at
# .../subTERM:SAPLCOIH:7300/ctxtCAUFVD-GSTRP, -GSUZP and -GLUZP; the GUI
# accepts HH:MM text. This is the one place that mapping lives.
DAY_START_TIME = "06:00"
DAY_END_TIME = "18:00"
DAY_MINUTES = 1440
TIME_SNAP_MIN = 30
MIN_DURATION_MIN = 30

MIN_YEAR = 2000
MAX_YEAR = 2100
CALENDAR_DAYS = 7
WORKDAYS = 5
PRIORITIES = ("1", "2", "3", "4", "5", "6", "7", "8")
FALLBACK_PRIOR = PRIORITIES
_PRIORITY_NAMES = {"High": "1", "Medium": "2", "Low": "4"}

ATTACHMENT_STATES = ("synced", "downloading", "pending_upload", "uploading",
                     "missing", "error")
IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp",
                    ".tif", ".tiff")
# Worst state wins when a card shows a single indicator.
_ATTACHMENT_SEVERITY = {"error": 5, "missing": 4, "pending_upload": 3,
                        "uploading": 3, "downloading": 2, "synced": 1}

FLOC_MAX = 40   # SAP TPLNR
STEXT_MAX = 40  # SAP order short text (KTEXT)
TECH_MAX = 24   # board-only technician name
_FLOC_RE = re.compile(r"^[A-Za-z0-9._/\-]+$")


# --- field schema ------------------------------------------------------------

@dataclass(frozen=True)
class FieldSpec:
    """One editable card field tied to its SAP key, type and option source."""

    key: str            # SAP field key (SAP Import keys; GSTRP/GLTRP for dates)
    attr: str           # key in the card dict
    kind: str           # "date" | "time" | "text" | "multiline" | "select" | "combo"
    label: str          # English fallback; SAP Import's FIELD_LABELS wins
    options: str = ""   # Vocabulary list name for select/combo ("WP", ...)
    required: bool = False
    max_length: int = 0


# Order = order in the detail panel and in a future Send.
FIELDS: tuple[FieldSpec, ...] = (
    FieldSpec("GSTRP", "start_date", "date", "Planned start"),
    FieldSpec("GSUZP", "start_time", "time", "Planned start time"),
    FieldSpec("GLTRP", "stop_date", "date", "Planned stop"),
    FieldSpec("GLUZP", "stop_time", "time", "Planned stop time"),
    FieldSpec("WP", "team", "select", "Work center", options="WP",
              required=True),
    FieldSpec("PRIOR", "priority", "select", "Priority", options="PRIOR",
              required=True),
    FieldSpec("USTATUS", "ustatus", "select", "User status",
              options="USTATUS", required=True),
    FieldSpec("REV", "rev", "combo", "Revision", options="REV"),
    FieldSpec("FLOC", "floc", "text", "Functional location",
              max_length=FLOC_MAX),
    FieldSpec("STEXT", "title", "text", "Short text", required=True,
              max_length=STEXT_MAX),
    FieldSpec("LTEXT", "ltext", "multiline", "Long text"),
)
FIELD_BY_ATTR: dict[str, FieldSpec] = {spec.attr: spec for spec in FIELDS}
FIELD_BY_KEY: dict[str, FieldSpec] = {spec.key: spec for spec in FIELDS}
EDITABLE_ATTRS: tuple[str, ...] = tuple(spec.attr for spec in FIELDS)
DATE_ATTRS = ("start_date", "stop_date")
TIME_ATTRS = ("start_time", "stop_time")


def field_label(spec: FieldSpec) -> str:
    """SAP Import's label for the field, or the schema's English fallback."""
    if not spec.key:
        return spec.label
    try:
        from tools.sap_import.models import FIELD_LABELS
    except Exception:
        return spec.label
    return FIELD_LABELS.get(spec.key, spec.label)


# --- SAP vocabulary ----------------------------------------------------------

@dataclass(frozen=True)
class Vocabulary:
    """The option lists the detail panel offers, taken from SAP Import."""

    wp: tuple[str, ...] = tuple(PLANNER_TEAMS)
    prior: tuple[str, ...] = FALLBACK_PRIOR
    ustatus: tuple[str, ...] = tuple(PLANNER_USTATUS)
    rev: tuple[str, ...] = ()
    rev_from_register: bool = False

    def options(self, name: str) -> tuple[str, ...]:
        return {"WP": self.wp, "PRIOR": self.prior, "USTATUS": self.ustatus,
                "REV": self.rev}.get(name, ())


def load_vocabulary() -> Vocabulary:
    """Option lists from SAP Import; degrades to the Planner's own minimum.

    ``options.load_options`` already seeds defaults when ``data/si_options.json``
    is absent, so a missing file is handled upstream; an import problem, a
    corrupt file or an emptied list falls back to ``planner_data``. The revision
    register (``data/revisions.json``) is simply empty when absent -- the
    revision field then accepts any valid revision code.
    """
    wp = prior = ustatus = ()
    try:
        from tools.sap_import import options as si_options

        loaded = si_options.load_options()
        wp = tuple(loaded.get("WP") or ())
        prior = tuple(loaded.get("PRIOR") or ())
        ustatus = tuple(loaded.get("USTATUS") or ())
    except Exception:
        pass
    rev: tuple[str, ...] = ()
    try:
        from tools.sap_import import revisions as si_revisions

        rev = tuple(si_revisions.get_revisions())
    except Exception:
        pass
    return Vocabulary(
        wp=wp or tuple(PLANNER_TEAMS),
        prior=prior or FALLBACK_PRIOR,
        ustatus=ustatus or tuple(PLANNER_USTATUS),
        rev=rev,
        rev_from_register=bool(rev),
    )


# --- dates -------------------------------------------------------------------

def monday_of(day: date) -> date:
    return day - timedelta(days=day.weekday())


def workweek_start(day: date) -> date:
    """Monday of the workweek to show for ``day`` (weekend -> next Monday)."""
    if day.weekday() >= WORKDAYS:
        return monday_of(day) + timedelta(days=7)
    return monday_of(day)


def week_dates(monday: date) -> list[date]:
    return [monday + timedelta(days=n) for n in range(WORKDAYS)]


def calendar_week_dates(monday: date) -> list[date]:
    """All seven calendar days Mon-Sun for the board's full week view."""
    return [monday + timedelta(days=n) for n in range(CALENDAR_DAYS)]


def is_workday(day: date) -> bool:
    return day.weekday() < WORKDAYS


def shift_workdays(day: date, count: int) -> date:
    """Move ``count`` workdays (skipping Sat/Sun); a weekend start snaps first."""
    step = 1 if count >= 0 else -1
    if not is_workday(day):
        # Snap onto the nearest workday in the direction of travel.
        while not is_workday(day):
            day += timedelta(days=step)
        count -= step
    remaining = abs(count)
    while remaining:
        day += timedelta(days=step)
        if is_workday(day):
            remaining -= 1
    return day


def default_day(today: date) -> date:
    """The day Day mode opens on: today, or Monday when today is a weekend."""
    return today if is_workday(today) else workweek_start(today)


def iso_week(day: date) -> int:
    return day.isocalendar()[1]


def format_date(day: date | None) -> str:
    return "" if day is None else f"{day.day:02d}-{day.month:02d}-{day.year}"


def iso(day: date | str | None) -> str | None:
    """ISO text for a date; already-serialised values pass through."""
    if day is None:
        return None
    if isinstance(day, str):
        parsed = coerce_date(day)
        return parsed.isoformat() if parsed else None
    return day.isoformat()


_DATE_RE = re.compile(r"^\s*(\d{1,4})\s*[-/.]\s*(\d{1,2})\s*[-/.]\s*(\d{1,4})\s*$")


def parse_date(text: str) -> date:
    """Parse ``YYYY-MM-DD`` or day-first ``DD-MM-YYYY`` (also ``/`` and ``.``).

    A four-digit year first is ISO; otherwise the date is day-first (the
    Planner's users are Belgian), so ``02-03-2026`` is the 2nd of March.
    Raises ``ValueError`` for anything else, including impossible dates.
    """
    match = _DATE_RE.match(text or "")
    if match is None:
        raise ValueError("format")
    first, second, third = match.groups()
    if len(first) == 4:
        year, month, day = int(first), int(second), int(third)
    elif len(third) in (2, 4):
        day, month, year = int(first), int(second), int(third)
        if len(third) == 2:
            year += 2000
    else:
        raise ValueError("format")
    return date(year, month, day)


def coerce_date(value: object) -> date | None:
    """Best-effort conversion for loading; anything unusable becomes None."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return parse_date(str(value))
    except (ValueError, OverflowError):
        pass
    try:
        return datetime.fromisoformat(str(value)).date()
    except ValueError:
        return None


def _sap_clock_minutes(value: object, default: str) -> int:
    minutes = _parse_clock(value) if value is not None else None
    return time_minutes(default) if minutes is None else minutes


def sap_datetimes(start: date, stop: date, start_time: object = None,
                  stop_time: object = None) -> tuple[datetime, datetime]:
    """Canonical planned start/stop datetimes from both date and time fields.

    Mirrors the IW32 basic start/finish pair (GSTRP+GSUZP, GLTRP+GLUZP).
    Without explicit times the board defaults 06:00/18:00 apply. A start date
    after the stop date, or a same-day window that does not end after it
    starts, is a programming error. ``24:00`` finish maps to next midnight.
    """
    if stop < start:
        raise ValueError("planned start is after planned stop")
    start_min = _sap_clock_minutes(start_time, DAY_START_TIME)
    stop_min = _sap_clock_minutes(stop_time, DAY_END_TIME)
    if start_min >= DAY_MINUTES:
        raise ValueError("planned start time is 24:00")
    start_dt = datetime.combine(start, time(0, 0)) + timedelta(minutes=start_min)
    stop_dt = datetime.combine(stop, time(0, 0)) + timedelta(minutes=stop_min)
    if stop_dt <= start_dt:
        raise ValueError("planned start is after planned stop")
    return start_dt, stop_dt


def card_sap_datetimes(card: Mapping[str, Any]) -> tuple[datetime, datetime] | None:
    """``sap_datetimes`` for a card, or None while it is unplanned."""
    start, stop = card.get("start_date"), card.get("stop_date")
    if start is None or stop is None:
        return None
    return sap_datetimes(start, stop, card.get("start_time"),
                         card.get("stop_time"))


def count_workdays(start: date, stop: date) -> int:
    """Workdays (Mon-Fri) from ``start`` to ``stop`` inclusive."""
    if stop < start:
        return 0
    return sum(1 for n in range((stop - start).days + 1)
               if is_workday(start + timedelta(days=n)))


def duration_days(card: Mapping[str, Any]) -> int:
    start, stop = card.get("start_date"), card.get("stop_date")
    if start is None or stop is None:
        return 1
    return max(1, (stop - start).days + 1)


# --- validation --------------------------------------------------------------

# English fallbacks; the UI looks up ``planner.err.<code>`` in the i18n packs.
MESSAGE_TEXT = {
    "required": "Required",
    "too_long": "At most {max} characters",
    "bad_date": "Use DD-MM-YYYY or YYYY-MM-DD",
    "date_range": "Year must be {lo}-{hi}",
    "stop_before_start": "Stop is before start",
    "stop_needed": "A planned start needs a stop date",
    "not_in_list": "Not in the SAP list for this field",
    "bad_floc": "Letters, digits and - . / _ only",
    "bad_rev": "Not in this week's register or a valid revision",
    "weekend": "Weekend date: not shown on the Mon-Fri board",
    "outside_list": "Current value is not in the SAP list",
    "tech_empty": "Enter a name",
    "tech_too_long": "At most {max} characters",
    "tech_duplicate": "That name already exists",
    "tech_missing": "Technician not found",
    "bad_time": "Use HH:MM (24-hour)",
    "time_step": "Use 30-minute steps",
    "time_order": "Start time must be before stop time",
    "min_duration": "At least {min} minutes",
}


@dataclass(frozen=True)
class Message:
    code: str
    params: dict[str, Any] = field(default_factory=dict)

    @property
    def text(self) -> str:
        template = MESSAGE_TEXT.get(self.code, self.code)
        try:
            return template.format(**self.params)
        except (KeyError, IndexError, ValueError):
            return template


@dataclass(frozen=True)
class Check:
    """Result of validating a raw input: the typed value, an error, a warning."""

    value: Any = None
    error: Message | None = None
    warning: Message | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


def _norm_text(attr: str, value: object) -> str:
    text = "" if value is None else str(value)
    if attr == "ltext":
        return text.replace("\r\n", "\n").replace("\r", "\n").rstrip()
    text = " ".join(text.split()) if attr == "title" else text.strip()
    if attr == "floc":
        text = text.upper()
    return text


def normalise_priority(value: object) -> str:
    text = str(value if value is not None else "").strip()
    text = _PRIORITY_NAMES.get(text, text)
    return text if text in PRIORITIES else "2"


def _in_list(value: str, listed: Sequence[str], known: object) -> bool:
    return value in listed or (known is not None and value == known)


def _revision_valid(value: str, vocab: Vocabulary, known: object) -> bool:
    if not value or value == known or value in vocab.rev:
        return True
    try:
        from tools.sap_import import revisions as si_revisions

        return (si_revisions.parse_backlog_revision(value) is not None
                or si_revisions.parse_downtime_revision(value) is not None)
    except Exception:
        # Without the revision grammar only a code that looks like one passes.
        return bool(re.match(r"^[A-Za-z0-9\-_.]{2,20}$", value))


def check_value(card: Mapping[str, Any], attr: str, raw: object,
                vocab: Vocabulary | None = None) -> Check:
    """Validate ``raw`` for ``attr`` against the field's rules and the card.

    Never mutates the card. ``value`` is the canonical typed value (a ``date``
    for date fields). A card's own known-good value is always acceptable even
    when it is not in the current option list, so opening an old order never
    shows an error the planner did not cause.
    """
    spec = FIELD_BY_ATTR[attr]
    vocab = vocab or Vocabulary()
    known = (card.get("known") or {}).get(attr)

    if spec.kind == "date":
        return _check_date(card, attr, raw)
    if attr in TIME_ATTRS:
        return _check_time(card, attr, raw)

    value = _norm_text(attr, raw)
    if spec.required and not value:
        return Check(value, Message("required"))
    if spec.max_length and len(value) > spec.max_length:
        return Check(value, Message("too_long", {"max": spec.max_length}))
    if attr == "priority":
        if value not in vocab.prior and value != known:
            return Check(value, Message("not_in_list"))
    elif spec.kind == "select":
        if not _in_list(value, vocab.options(spec.options), known):
            return Check(value, Message("not_in_list"))
    elif attr == "rev":
        if not _revision_valid(value, vocab, known):
            return Check(value, Message("bad_rev"))
    elif attr == "floc":
        if value and not _FLOC_RE.match(value):
            return Check(value, Message("bad_floc"))
    return Check(value)


_CLOCK_RE = re.compile(r"^(\d{1,2}):(\d{2})$")


def _parse_clock(raw: object) -> int | None:
    text = str(raw or "").strip()
    match = _CLOCK_RE.match(text)
    if not match:
        return None
    hours, minutes = int(match.group(1)), int(match.group(2))
    if minutes > 59 or hours > 24 or (hours == 24 and minutes):
        return None
    return hours * 60 + minutes


def _check_time(card: Mapping[str, Any], attr: str, raw: object) -> Check:
    total = _parse_clock(raw)
    if total is None or (attr == "start_time" and total >= DAY_MINUTES):
        return Check(None, Message("bad_time"))
    if total % TIME_SNAP_MIN:
        return Check(None, Message("time_step"))
    start, stop = card.get("start_date"), card.get("stop_date")
    if start is not None and stop == start:
        start_min = total if attr == "start_time" else time_minutes(
            card.get("start_time"), time_minutes(DAY_START_TIME))
        stop_min = total if attr == "stop_time" else time_minutes(
            card.get("stop_time"), time_minutes(DAY_END_TIME))
        if start_min >= stop_min:
            return Check(None, Message("time_order"))
        if stop_min - start_min < MIN_DURATION_MIN:
            return Check(None, Message("min_duration", {"min": MIN_DURATION_MIN}))
    return Check(minutes_time(total))


def _check_date(card: Mapping[str, Any], attr: str, raw: object) -> Check:
    if isinstance(raw, datetime):
        raw = raw.date()
    if isinstance(raw, date):
        day: date | None = raw
    elif raw is None or not str(raw).strip():
        day = None
    else:
        try:
            day = parse_date(str(raw))
        except ValueError:
            return Check(None, Message("bad_date"))
    if day is not None and not MIN_YEAR <= day.year <= MAX_YEAR:
        return Check(None, Message("date_range",
                                   {"lo": MIN_YEAR, "hi": MAX_YEAR}))
    if attr == "stop_date":
        start = card.get("start_date")
        if day is None and start is not None:
            return Check(None, Message("stop_needed"))
        if day is not None and start is not None and day < start:
            return Check(day, Message("stop_before_start"))
    warning = Message("weekend") if day is not None and not is_workday(day) else None
    return Check(day, None, warning)


def _repair_same_day_times(card: dict) -> None:
    """Keep a same-day card's stop at least 30 minutes after its start."""
    start, stop = card.get("start_date"), card.get("stop_date")
    if start is None or stop != start:
        return
    start_min = time_minutes(card.get("start_time"),
                             time_minutes(DAY_START_TIME))
    if start_min >= DAY_MINUTES:
        start_min = DAY_MINUTES - MIN_DURATION_MIN
        card["start_time"] = minutes_time(start_min)
    stop_min = time_minutes(card.get("stop_time"),
                            time_minutes(DAY_END_TIME))
    if stop_min < start_min + MIN_DURATION_MIN:
        card["stop_time"] = minutes_time(
            min(DAY_MINUTES, start_min + MIN_DURATION_MIN))


def set_value(card: dict, attr: str, raw: object,
              vocab: Vocabulary | None = None) -> Check:
    """Validate and stage ``raw`` on the card; the card is untouched on error.

    Date rules (agreed in the plan): changing the start shifts the stop by the
    same number of days so the duration is kept; changing the stop changes only
    the stop, which may never precede the start; clearing the start unplans the
    card; a date entered on an unplanned card plans it for that single day.
    When a same-day card's start and stop times become equal, the stop time is
    moved 30 minutes later so the card stays visible on the Day timeline.
    """
    result = check_value(card, attr, raw, vocab)
    if not result.ok:
        same_day = (card.get("start_date") is not None
                    and card.get("stop_date") == card.get("start_date"))
        if (same_day and attr in TIME_ATTRS
                and result.error is not None
                and result.error.code in ("time_order", "min_duration")):
            proposed = _parse_clock(raw)
            other_attr = "stop_time" if attr == "start_time" else "start_time"
            other_default = (DAY_START_TIME if other_attr == "start_time"
                             else DAY_END_TIME)
            other = time_minutes(card.get(other_attr),
                                 time_minutes(other_default))
            if proposed is not None and proposed == other:
                result = Check(minutes_time(proposed))
        if not result.ok:
            return result
    value = result.value
    if attr == "start_date":
        start, stop = card.get("start_date"), card.get("stop_date")
        if value is None:
            card["start_date"] = card["stop_date"] = None
        elif start is None or stop is None:
            card["start_date"] = card["stop_date"] = value
        else:
            card["stop_date"] = stop + (value - start)
            card["start_date"] = value
    elif attr == "stop_date":
        if card.get("start_date") is None:
            card["start_date"] = value
        card["stop_date"] = value
    else:
        card[attr] = value
    if attr in ("start_date", "stop_date", "start_time", "stop_time"):
        _repair_same_day_times(card)
    if attr in ("start_date", "stop_date", "team"):
        card["day_ranks"] = {}
    refresh_state(card)
    return result


def move_dates(card: dict, delta_days: int) -> None:
    """Shift both dates by the same number of calendar days (duration kept)."""
    start, stop = card.get("start_date"), card.get("stop_date")
    if start is None or stop is None or not delta_days:
        return
    delta = timedelta(days=delta_days)
    card["start_date"], card["stop_date"] = start + delta, stop + delta
    card["day_ranks"] = {}
    refresh_state(card)


def plan_on(card: dict, day: date) -> None:
    """Plan an unplanned card on ``day`` for one day, or move a planned card's
    start to ``day`` keeping its duration."""
    length = duration_days(card)
    card["start_date"] = day
    card["stop_date"] = day + timedelta(days=length - 1)
    card["day_ranks"] = {}
    refresh_state(card)


def resized_dates(card: Mapping[str, Any], edge: str,
                  day: date) -> tuple[date, date] | None:
    """The dates after dragging ``edge`` ("start"/"stop") to ``day``: start never
    passes stop and stop never precedes start. None for an unplanned card."""
    start, stop = card.get("start_date"), card.get("stop_date")
    if start is None or stop is None:
        return None
    if edge == "start":
        return min(day, stop), stop
    return start, max(day, start)


def resize_edge(card: dict, edge: str, day: date) -> None:
    """Drag one edge to ``day`` (see ``resized_dates``)."""
    dates = resized_dates(card, edge, day)
    if dates is None:
        return
    card["start_date"], card["stop_date"] = dates
    card["day_ranks"] = {}
    refresh_state(card)


def unplan(card: dict) -> None:
    """Back to one unplanned day (no dates)."""
    card["start_date"] = card["stop_date"] = None
    card["day_ranks"] = {}
    refresh_state(card)


def in_team_backlog(card: Mapping[str, Any]) -> bool:
    """True while a card is parked in its team's backlog column."""
    return bool(card.get("team_backlog")) or card.get("start_date") is None


def restore_original_plan(card: dict) -> bool:
    """Restore the known-good SAP dates/times after temporary planning."""
    known = card.get("known") or {}
    changed = False
    for attr in ("start_date", "start_time", "stop_date", "stop_time"):
        if attr in known and card.get(attr) != known[attr]:
            card[attr] = known[attr]
            changed = True
    if changed:
        card["day_ranks"] = {}
        refresh_state(card)
    return changed


def normalise_day_ranks(raw: object, start: date | None,
                        stop: date | None, fallback: int) -> dict[str, int]:
    """Board-only per-day rank map, keyed by ISO date, filled for the span."""
    ranks: dict[str, int] = {}
    if isinstance(raw, Mapping):
        for key, value in raw.items():
            day = coerce_date(key)
            if day is None:
                continue
            ranks[day.isoformat()] = _int(value, fallback)
    if start is not None and stop is not None:
        day = start
        while day <= stop:
            ranks.setdefault(day.isoformat(), fallback)
            day += timedelta(days=1)
    return ranks


def day_rank(card: Mapping[str, Any], day: date) -> int:
    """Order position of a card's segment in ``day``'s team column."""
    ranks = card.get("day_ranks")
    if isinstance(ranks, Mapping):
        value = ranks.get(day.isoformat())
        if value is not None:
            return _int(value, _int(card.get("rank", 0), 0))
    return _int(card.get("rank", 0), 0)


def set_day_rank(card: dict, day: date, rank: int) -> None:
    ranks = card.get("day_ranks")
    if not isinstance(ranks, dict):
        ranks = {}
        card["day_ranks"] = ranks
    ranks[day.isoformat()] = int(rank)


# --- dirty / known-good ------------------------------------------------------

@dataclass(frozen=True)
class Change:
    attr: str
    was: Any
    now: Any


def _same(attr: str, left: object, right: object) -> bool:
    if attr in DATE_ATTRS:
        return left == right
    return _norm_text(attr, left) == _norm_text(attr, right)


def changes(card: Mapping[str, Any]) -> list[Change]:
    """Editable fields whose board value differs from the known-good value."""
    known = card.get("known") or {}
    out = []
    for attr in EDITABLE_ATTRS:
        if attr in known and not _same(attr, card.get(attr), known[attr]):
            out.append(Change(attr, known[attr], card.get(attr)))
    return out


def is_dirty(card: Mapping[str, Any]) -> bool:
    return bool(changes(card))


def needs_send(card: Mapping[str, Any]) -> bool:
    """A draft gets created on Send; a dirty card gets its fields written."""
    return bool(card.get("is_draft") or card.get("dirty"))


def refresh_state(card: dict) -> bool:
    """Recompute ``dirty``; it clears when every value is back to known-good."""
    card["dirty"] = is_dirty(card)
    return card["dirty"]


def snapshot(card: Mapping[str, Any]) -> dict[str, Any]:
    return {attr: card.get(attr) for attr in EDITABLE_ATTRS}


def revert(card: dict, attrs: Iterable[str] | None = None) -> list[str]:
    """Put the given fields (default: all changed) back to known-good values."""
    known = card.get("known") or {}
    wanted = set(attrs) if attrs is not None else None
    reverted = []
    for change in changes(card):
        if wanted is None or change.attr in wanted:
            card[change.attr] = known[change.attr]
            reverted.append(change.attr)
    refresh_state(card)
    return reverted


def accept_as_known(card: dict) -> None:
    """Make the board values the known-good ones (for the future Send step)."""
    card["known"] = snapshot(card)
    refresh_state(card)


def clone_draft(source: Mapping[str, Any], new_id: int) -> dict[str, Any]:
    """A local unsent copy of ``source``; Send will create a new SAP order.

    Copies the editable card values and the board-only technicians/ranks.
    Attachments are not copied because they belong to the source SAP order.
    """
    start = coerce_date(source.get("start_date"))
    stop = coerce_date(source.get("stop_date"))
    if start is not None and stop is not None and stop < start:
        stop = start
    card: dict[str, Any] = {
        "id": int(new_id),
        "order": "",
        "is_draft": True,
        "source_order": str(source.get("order") or source.get("source_order") or ""),
        "title": _norm_text("title", source.get("title")) or "Draft",
        "ltext": _norm_text("ltext", source.get("ltext")),
        "team": str(source.get("team") or PLANNER_TEAMS[0]),
        "priority": normalise_priority(source.get("priority") or "2"),
        "ustatus": str(source.get("ustatus") or PLANNER_USTATUS[0]),
        "rev": _norm_text("rev", source.get("rev")),
        "floc": _norm_text("floc", source.get("floc")),
        "start_date": start,
        "stop_date": stop,
        "start_time": normalise_time(source.get("start_time"), DAY_START_TIME),
        "stop_time": normalise_time(source.get("stop_time"), DAY_END_TIME),
        "techs": _clean_tech_names(source.get("techs")),
        "rank": _int(source.get("rank", 0), 0),
        "day_ranks": {},
        "rail_rank": _int(source.get("rail_rank", source.get("rank", 0)), 0),
        "is_new": False,
        "sap_conflict": False,
        "sap_field": "",
        "sap_was": "",
        "sap_value": "",
        "attachments": [],
    }
    card["known"] = snapshot(card)
    refresh_state(card)
    return card


# --- reload merge ------------------------------------------------------------

# LTEXT is not part of the IW38 export yet, so a reload cannot compare it.
RELOAD_ATTRS: tuple[str, ...] = tuple(
    attr for attr in EDITABLE_ATTRS if attr != "ltext")


@dataclass
class ReloadResult:
    """Cards after merging a fresh SAP load, plus what changed in the merge."""

    cards: list[dict]
    added: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)


def reload_differences(card: Mapping[str, Any],
                       loaded: Mapping[str, Any],
                       attrs: Sequence[str] = RELOAD_ATTRS) -> list[Change]:
    """Fields where fresh SAP data differs from the card's known-good values."""
    known = card.get("known") or {}
    out = []
    for attr in attrs:
        if attr not in known or attr not in loaded:
            continue
        if not _same(attr, loaded.get(attr), known.get(attr)):
            out.append(Change(attr, known.get(attr), loaded.get(attr)))
    return out


def _set_sap_conflict(card: dict, diffs: list[Change], attrs: Sequence[str]) -> bool:
    """Record the first SAP difference, or clear an obsolete conflict flag."""
    if diffs:
        first = diffs[0]
        spec = FIELD_BY_ATTR.get(first.attr)
        card["sap_conflict"] = True
        card["sap_field"] = spec.key if spec else first.attr
        card["sap_was"] = display_value(first.attr, first.was)
        card["sap_value"] = display_value(first.attr, first.now)
        return True
    if card.get("sap_conflict"):
        previous_attr = next(
            (attr for attr, spec in FIELD_BY_ATTR.items()
             if spec.key == card.get("sap_field")), None)
        if previous_attr is not None and previous_attr not in attrs:
            return True
    card["sap_conflict"] = False
    card["sap_field"] = card["sap_was"] = card["sap_value"] = ""
    return False


def merge_reload(existing: Iterable[dict],
                 loaded: Iterable[Mapping[str, Any]],
                 attrs: Sequence[str] = RELOAD_ATTRS) -> ReloadResult:
    """Merge a fresh IW38 load into the board by order number.

    Existing cards keep their board values, layout, technicians and staged
    state; a differing SAP value only sets the visible SAP-changed flag (the
    board wins on Send). New orders are appended and marked ``is_new``. Cards
    whose order is absent from the fresh load are never deleted.
    """
    existing_cards = list(existing)
    by_order = {str(card.get("order") or "").strip(): card
                for card in existing_cards
                if not card.get("is_draft")
                and str(card.get("order") or "").strip()}
    next_rank = max((_int(card.get("rank", 0), 0)
                     for card in existing_cards), default=-1) + 1
    next_rail = max((_int(card.get("rail_rank", card.get("rank", 0)), 0)
                     for card in existing_cards), default=-1) + 1
    cards = list(existing_cards)
    added: list[str] = []
    conflicts: list[str] = []
    seen_loaded: set[str] = set()

    for raw in loaded or []:
        if not isinstance(raw, Mapping):
            continue
        order = str(raw.get("order") or "").strip()
        if not order or order in seen_loaded:
            continue
        seen_loaded.add(order)
        card = by_order.get(order)
        if card is not None:
            diffs = reload_differences(card, raw, attrs)
            if _set_sap_conflict(card, diffs, attrs):
                conflicts.append(order)
            continue
        new_card = dict(raw)
        new_card["is_new"] = True
        new_card["sap_conflict"] = False
        new_card["sap_field"] = new_card["sap_was"] = new_card["sap_value"] = ""
        new_card["rank"] = next_rank
        new_card["rail_rank"] = next_rail
        new_card["day_ranks"] = normalise_day_ranks(
            {}, new_card.get("start_date"), new_card.get("stop_date"),
            next_rank)
        next_rank += 1
        next_rail += 1
        cards.append(new_card)
        by_order[order] = new_card
        added.append(order)

    missing = [str(card.get("order") or "").strip() for card in existing_cards
               if not card.get("is_draft")
               and str(card.get("order") or "").strip() not in seen_loaded]
    return ReloadResult(cards, added, conflicts, missing)


def display_value(attr: str, value: object) -> str:
    if attr in DATE_ATTRS:
        return format_date(value) if isinstance(value, date) else ""
    return "" if value is None else str(value)


# --- technician rosters (board-only, per team) -------------------------------

def _clean_tech_names(values: object) -> list[str]:
    """Tidied, unique technician names from a JSON-ish value."""
    if isinstance(values, str):
        values = [values]
    if not isinstance(values, (list, tuple, set)):
        return []
    out: list[str] = []
    seen: set[str] = set()
    for item in values:
        text = " ".join(str(item or "").split())
        if not text or text.casefold() in seen:
            continue
        seen.add(text.casefold())
        out.append(text)
    return out


def normalise_roster(raw: object) -> dict[str, list[str]]:
    """Tolerant team -> technician names mapping from saved JSON."""
    if not isinstance(raw, Mapping):
        return {}
    out: dict[str, list[str]] = {}
    for team, names in raw.items():
        clean = _clean_tech_names(names)
        if clean:
            out[str(team)] = clean
    return out


def roster_for_cards(cards: Iterable[Mapping[str, Any]],
                     saved: object = None) -> dict[str, list[str]]:
    """The team rosters, seeded from saved state and any card assignments."""
    roster = normalise_roster(saved)
    for card in cards or []:
        if not isinstance(card, Mapping):
            continue
        team = str(card.get("team") or "")
        names = roster.setdefault(team, [])
        seen = {name.casefold() for name in names}
        for name in _clean_tech_names(card.get("techs")):
            if name.casefold() not in seen:
                names.append(name)
                seen.add(name.casefold())
    return {team: names for team, names in roster.items() if names}


def tech_problem(roster: Mapping[str, Sequence[str]], team: str,
                 name: object, old: str | None = None) -> str:
    """Validation code for a new/renamed technician name, or ``""``."""
    clean = " ".join(str(name or "").split())
    if not clean:
        return "tech_empty"
    if len(clean) > TECH_MAX:
        return "tech_too_long"
    for existing in roster.get(team, ()):
        if old is not None and existing == old:
            continue
        if existing.casefold() == clean.casefold():
            return "tech_duplicate"
    return ""


def roster_add(roster: dict[str, list[str]], team: str,
               name: object) -> tuple[bool, str]:
    problem = tech_problem(roster, team, name)
    if problem:
        return False, problem
    roster.setdefault(team, []).append(" ".join(str(name).split()))
    return True, ""


def roster_rename(roster: dict[str, list[str]], cards: Iterable[dict],
                  team: str, old: str, new: object) -> tuple[bool, str]:
    """Rename a technician in the roster and cascade to that team's cards."""
    names = roster.get(team, [])
    if old not in names:
        return False, "tech_missing"
    problem = tech_problem(roster, team, new, old=old)
    if problem:
        return False, problem
    clean = " ".join(str(new).split())
    names[names.index(old)] = clean
    for card in cards:
        if card.get("team") != team:
            continue
        techs = card.get("techs") or []
        if old in techs:
            card["techs"] = [clean if name == old else name for name in techs]
    return True, ""


def roster_remove(roster: dict[str, list[str]], cards: Iterable[dict],
                  team: str, name: str) -> bool:
    """Remove a technician from the roster and all of that team's cards."""
    names = roster.get(team, [])
    if name not in names:
        return False
    names.remove(name)
    if not names:
        roster.pop(team, None)
    for card in cards:
        if card.get("team") == team:
            card["techs"] = [n for n in card.get("techs") or [] if n != name]
    return True


def keep_roster_techs(card: dict, roster: Mapping[str, Sequence[str]]) -> None:
    """Drop card assignments that are not in the card's current team roster."""
    allowed = {name.casefold(): name for name in roster.get(card.get("team") or "", ())}
    card["techs"] = [allowed[n.casefold()] for n in card.get("techs") or []
                     if n.casefold() in allowed]


def toggle_card_tech(card: dict, roster: Mapping[str, Sequence[str]],
                     name: str) -> bool:
    """Toggle one roster technician on a card; False when not in the roster."""
    names = list(roster.get(card.get("team") or "", ()))
    chosen = next((n for n in names if n.casefold() == name.casefold()), None)
    if chosen is None:
        return False
    current = {n.casefold() for n in card.get("techs") or []}
    if chosen.casefold() in current:
        current.discard(chosen.casefold())
    else:
        current.add(chosen.casefold())
    card["techs"] = [n for n in names if n.casefold() in current]
    return True


# --- attachments (sample states only) ----------------------------------------

def normalise_attachments(raw: object) -> list[dict[str, Any]]:
    out = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, Mapping):
            continue
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        state = str(item.get("state") or "synced")
        if state not in ATTACHMENT_STATES:
            state = "error"
        try:
            size_kb = max(0, int(item.get("size_kb", 0)))
        except (TypeError, ValueError):
            size_kb = 0
        out.append({"name": name, "state": state, "size_kb": size_kb,
                    "source": "local" if item.get("source") == "local" else "sap"})
    return out


def first_image_attachment(card: Mapping[str, Any]) -> dict[str, Any] | None:
    """First image attachment on a card (or None when it has only documents)."""
    for item in card.get("attachments") or []:
        if not isinstance(item, Mapping):
            continue
        if str(item.get("name") or "").lower().endswith(IMAGE_EXTENSIONS):
            return dict(item)
    return None


def attachment_summary(card: Mapping[str, Any]) -> tuple[int, str]:
    """(count, worst state) for the card's attachment indicator."""
    items = card.get("attachments") or []
    if not items:
        return 0, ""
    worst = max((item["state"] for item in items),
                key=lambda state: _ATTACHMENT_SEVERITY.get(state, 0))
    return len(items), worst


# --- card normalisation / serialisation -------------------------------------

def _int(value: object, default: int) -> int:
    try:
        return int(value)  # type: ignore[call-overload]
    except (TypeError, ValueError):
        return default


def time_minutes(value: object, default: int = 360) -> int:
    """Board time as a 00:00-24:00 minute count; tolerant of HH:MM/int."""
    if isinstance(value, (int, float)):
        minutes = int(value)
    else:
        text = str(value or "").strip()
        if not text:
            return default
        if ":" in text:
            parts = text.split(":")
            if len(parts) not in (2, 3):
                return default
            try:
                minutes = int(parts[0]) * 60 + int(parts[1])
            except ValueError:
                return default
        else:
            minutes = _int(text, default)
    return max(0, min(DAY_MINUTES, (minutes // TIME_SNAP_MIN) * TIME_SNAP_MIN))


def minutes_time(minutes: int) -> str:
    minutes = max(0, min(DAY_MINUTES, int(minutes)))
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def normalise_time(value: object, default: str) -> str:
    return minutes_time(time_minutes(value, time_minutes(default)))


def card_day_interval(card: Mapping[str, Any], day: date,
                      range_start: int = 360, range_end: int = 1080) -> dict | None:
    """Visible timeline interval for ``card`` on ``day`` (production Day view)."""
    start, stop = card.get("start_date"), card.get("stop_date")
    if start is None or stop is None or not (start <= day <= stop):
        return None
    start_min = time_minutes(card.get("start_time"), 360)
    stop_min = time_minutes(card.get("stop_time"), 1080)
    if stop > start:
        if day == start:
            end = DAY_MINUTES
        elif day == stop:
            start_min, end = 0, stop_min
        else:
            start_min, end = 0, DAY_MINUTES
    else:
        end = stop_min
    clipped_left = start_min < range_start
    clipped_right = end > range_end
    visible_start = max(start_min, range_start)
    visible_stop = min(end, range_end)
    if visible_stop <= range_start or visible_start >= range_end:
        return None
    visible_start = max(visible_start, range_start)
    visible_stop = min(visible_stop, range_end)
    if visible_stop <= visible_start:
        return None
    return {
        "start_min": visible_start, "stop_min": visible_stop,
        "clipped_left": clipped_left or start < day,
        "clipped_right": clipped_right or stop > day,
        "can_start": day == start and start_min >= range_start,
        "can_stop": day == stop and end <= range_end,
        "can_drag": (start == stop
                     and stop_min - start_min <= range_end - range_start),
        "actual_start": start_min, "actual_stop": end,
    }


def _legacy_dates(raw: Mapping[str, Any], week_start: date) -> tuple[date | None, date | None]:
    """Week-relative ``start`` (0-4, -1 backlog) + ``span`` -> real dates."""
    start = _int(raw.get("start", -1), -1)
    if not 0 <= start < WORKDAYS:
        return None, None
    span = max(1, min(_int(raw.get("span", 1), 1), WORKDAYS - start))
    first = week_start + timedelta(days=start)
    return first, shift_workdays(first, span - 1)


def normalise_tasks(tasks: Iterable[object] | None,
                    week_start: date | None = None) -> list[dict]:
    """Return cards with every field the board draws, tolerating bad input.

    Accepts live cards, JSON-loaded cards (ISO date strings) and the older
    week-relative ``start``/``span`` cards (anchored on ``week_start``, default
    this week's Monday). Blank cards are dropped, duplicate ids repaired.
    """
    anchor = week_start or monday_of(date.today())
    result: list[dict] = []
    used_ids: set[int] = set()
    for index, raw in enumerate(tasks or []):
        if not isinstance(raw, Mapping):
            continue
        order = str(raw.get("order") or "").strip()
        title = _norm_text("title", raw.get("title"))
        is_draft = bool(raw.get("is_draft"))
        if not order and not title:
            continue
        if is_draft:
            title = title or order or "Draft"
        else:
            order = order or title

        task_id = _int(raw.get("id") or 0, 0)
        if task_id <= 0 or task_id in used_ids:
            task_id = max(used_ids, default=0) + 1
        used_ids.add(task_id)

        if "start_date" in raw or "stop_date" in raw:
            start = coerce_date(raw.get("start_date"))
            stop = coerce_date(raw.get("stop_date"))
        else:
            start, stop = _legacy_dates(raw, anchor)
        if start is None and stop is not None:
            start = stop
        if stop is None and start is not None:
            stop = start
        if start is not None and stop is not None and stop < start:
            stop = start
        start_time = normalise_time(raw.get("start_time"), DAY_START_TIME)
        stop_time = normalise_time(raw.get("stop_time"), DAY_END_TIME)
        if start_time == minutes_time(DAY_MINUTES):
            start_time = minutes_time(DAY_MINUTES - MIN_DURATION_MIN)
        if start is not None and stop == start:
            if time_minutes(stop_time) < time_minutes(start_time) + MIN_DURATION_MIN:
                stop_time = minutes_time(
                    min(DAY_MINUTES, time_minutes(start_time) + MIN_DURATION_MIN))

        rank = _int(raw.get("rank", index), index)
        card: dict[str, Any] = {
            "id": task_id,
            "order": order,
            "title": title or order,
            "ltext": _norm_text("ltext", raw.get("ltext")),
            "team": str(raw.get("team") or PLANNER_TEAMS[0]),
            "priority": normalise_priority(raw.get("priority") or "2"),
            "ustatus": str(raw.get("ustatus") or PLANNER_USTATUS[0]),
            "rev": _norm_text("rev", raw.get("rev")),
            "floc": _norm_text("floc", raw.get("floc")),
            "start_date": start,
            "stop_date": stop,
            "start_time": start_time,
            "stop_time": stop_time,
            "techs": _clean_tech_names(raw.get("techs")),
            "rank": rank,
            "day_ranks": normalise_day_ranks(raw.get("day_ranks"), start, stop, rank),
            "rail_rank": _int(raw.get("rail_rank", rank), rank),
            "team_backlog": bool(raw.get("team_backlog")),
            "is_new": bool(raw.get("is_new")),
            "is_draft": is_draft,
            "source_order": str(raw.get("source_order") or ""),
            "sap_conflict": bool(raw.get("sap_conflict")),
            "sap_field": str(raw.get("sap_field") or ""),
            "sap_was": str(raw.get("sap_was") or ""),
            "sap_value": str(raw.get("sap_value") or ""),
            "attachments": normalise_attachments(raw.get("attachments")),
        }
        card["known"] = _known_from(raw.get("known"), card)
        refresh_state(card)
        result.append(card)
    return result


def _known_from(raw_known: object, card: Mapping[str, Any]) -> dict[str, Any]:
    """Known-good values: the stored ones where usable, else the current ones."""
    known = snapshot(card)
    if not isinstance(raw_known, Mapping):
        return known
    for attr in EDITABLE_ATTRS:
        if attr not in raw_known:
            continue
        value = raw_known[attr]
        if attr in DATE_ATTRS:
            known[attr] = coerce_date(value)
        elif attr in TIME_ATTRS:
            known[attr] = normalise_time(value, known[attr])
        elif attr == "priority":
            known[attr] = normalise_priority(value)
        else:
            known[attr] = _norm_text(attr, value)
    return known


def serialise_tasks(cards: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """JSON-safe copies of the cards (dates as ISO strings)."""
    out = []
    for card in cards:
        item = {key: value for key, value in card.items()
                if key not in {"known", "dirty"}}
        item["start_date"] = iso(card.get("start_date"))
        item["stop_date"] = iso(card.get("stop_date"))
        item["start_time"] = normalise_time(card.get("start_time"), DAY_START_TIME)
        item["stop_time"] = normalise_time(card.get("stop_time"), DAY_END_TIME)
        item["techs"] = list(card.get("techs") or [])
        item["day_ranks"] = {str(key): _int(value, 0)
                             for key, value in (card.get("day_ranks") or {}).items()}
        item["attachments"] = [dict(a) for a in card.get("attachments") or []]
        known = card.get("known") or {}
        item["known"] = {attr: (iso(known[attr]) if attr in DATE_ATTRS
                                else known[attr])
                         for attr in EDITABLE_ATTRS if attr in known}
        out.append(item)
    return out


# --- filters -----------------------------------------------------------------

STATE_FILTERS = ("staged", "sap_changed", "new", "draft")


@dataclass
class Filters:
    """Board filters; an empty string means "any"."""

    text: str = ""
    team: str = ""
    priority: str = ""
    ustatus: str = ""
    state: str = ""
    tech: str = ""

    def active(self) -> bool:
        return any((self.text.strip(), self.team, self.priority, self.ustatus,
                    self.state, self.tech))

    def clear(self) -> None:
        self.text = self.team = self.priority = ""
        self.ustatus = self.state = self.tech = ""


def search_haystack(card: Mapping[str, Any]) -> str:
    parts = [card.get("order"), card.get("source_order"), card.get("title"),
             card.get("ltext"), card.get("floc"), card.get("team"),
             card.get("rev"), card.get("ustatus"),
             " ".join(card.get("techs") or [])]
    return " ".join(str(part) for part in parts if part).lower()


def matches(card: Mapping[str, Any], filters: Filters,
            skip: Iterable[str] = ()) -> bool:
    """Whether the card passes every active filter (except those in ``skip``)."""
    skip = set(skip)
    if "team" not in skip and filters.team and card.get("team") != filters.team:
        return False
    if (filters.priority and "priority" not in skip
            and card.get("priority") != filters.priority):
        return False
    if (filters.ustatus and "ustatus" not in skip
            and card.get("ustatus") != filters.ustatus):
        return False
    if filters.tech and "tech" not in skip and filters.tech not in (card.get("techs") or []):
        return False
    if filters.state and "state" not in skip:
        flag = {"staged": bool(card.get("dirty")),
                "sap_changed": bool(card.get("sap_conflict")),
                "new": bool(card.get("is_new")),
                "draft": bool(card.get("is_draft"))}.get(filters.state, True)
        if not flag:
            return False
    if filters.text.strip() and "text" not in skip:
        haystack = search_haystack(card)
        if not all(token in haystack for token in filters.text.lower().split()):
            return False
    return True


# --- visibility in a week/day view -------------------------------------------

@dataclass(frozen=True)
class ViewSpan:
    """Columns a planned card covers in the visible days."""

    first: int
    last: int
    clipped_left: bool    # the card starts before what is shown
    clipped_right: bool   # the card continues after what is shown


def view_range(days: Sequence[date]) -> tuple[date, date]:
    """Dates used for off-view classification.

    A classic Mon-Fri week still treats its missing weekends as part of the
    week; a calendar week that already includes Sat/Sun uses its real edges.
    """
    low, high = days[0], days[-1]
    if len(days) > 1 and all(day.weekday() < WORKDAYS for day in days):
        if low.weekday() == 0:
            low -= timedelta(days=2)
        if high.weekday() == 4:
            high += timedelta(days=2)
    return low, high


def view_span(card: Mapping[str, Any], days: Sequence[date]) -> ViewSpan | None:
    start, stop = card.get("start_date"), card.get("stop_date")
    if start is None or stop is None or not days:
        return None
    covered = [index for index, day in enumerate(days) if start <= day <= stop]
    if not covered:
        return None
    # Continuation markers follow the visible columns, not the hidden weekend:
    # a card ending Saturday after a Mon-Fri board still continues to the right.
    return ViewSpan(covered[0], covered[-1], start < days[0], stop > days[-1])


def offview_reason(card: Mapping[str, Any], days: Sequence[date]) -> str:
    """Why a planned card is not in the columns: ``earlier``, ``later``,
    ``weekend`` or ``hidden``; ``""`` when it is shown (or unplanned)."""
    start, stop = card.get("start_date"), card.get("stop_date")
    if start is None or stop is None or view_span(card, days) is not None:
        return ""
    low, high = view_range(days)
    if stop < low:
        return "earlier"
    if start > high:
        return "later"
    if start.weekday() >= WORKDAYS:
        return "weekend"
    return "hidden"


def card_week(card: Mapping[str, Any]) -> date | None:
    """Monday of the week to show to reveal the card."""
    start = card.get("start_date")
    if start is None:
        return None
    return monday_of(start)
