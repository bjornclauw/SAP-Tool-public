"""Parse an IW38 grid export into Planner cards.

Pure data logic: no Tk, no SAP COM and no file writes. The export file is the
full IW38 list produced by SAP's local-file export (so long lists do not need
grid scrolling). Column names in that file are translated/abbreviated by SAP,
so callers pass the live grid's technical column positions
(``ColumnCount`` + ``getColumnPosition(technical_id)``); the mapping is then
made from SAP's own technical identifiers, never from a header spelling.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from core.sap_fields import normalise_header
from tools import planner_model as model
from tools.sap_export_parser import SapExportParser

# Planner field -> IW38 ALV technical column id.
TECHNICAL_COLUMNS: tuple[tuple[str, str], ...] = (
    ("order", "AUFNR"),
    ("title", "KTEXT"),
    ("start_date", "GSTRP"),
    ("start_time", "GSUZP"),
    ("stop_date", "GLTRP"),
    ("stop_time", "GLUZP"),
    ("team", "GEWRK"),
    ("priority", "PRIOK"),
    ("ustatus", "USTXT"),
    ("rev", "REVNR"),
    ("floc", "TPLNR"),
)
TECHNICAL_IDS = tuple(tech for _attr, tech in TECHNICAL_COLUMNS)
# The IW38 grid has a leading status-light column that SAP's text export omits.
PROBE_COLUMNS: tuple[str, ...] = ("LIGHTS",) + TECHNICAL_IDS


class PlannerImportError(ValueError):
    """Structural export error (missing columns, mismatch, unreadable file)."""


@dataclass
class ImportResult:
    cards: list[dict]
    row_count: int
    skipped: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _header_key(value: object) -> str:
    text = re.sub(r"\s+\(\d+\)$", "", str(value or "").strip())
    return normalise_header(text)


def _map_by_titles(headers: list[str], positions: Mapping[str, int],
                   titles: Mapping[str, str] | None) -> dict[str, int] | None:
    """Map required fields by the live grid's displayed column titles.

    Both `/planner` and SAP's export take the title from the same live grid,
    so this works regardless of which monitor/status column SAP omits from the
    export. Repeated titles (e.g. two `Basiseinde` columns) are assigned in
    grid-position order. Returns None to fall back to position arithmetic.
    """
    if not titles:
        return None
    header_keys = [_header_key(header) for header in headers]
    required = sorted(
        [(attr, tech, int(positions.get(tech, 0) or 0))
         for attr, tech in TECHNICAL_COLUMNS],
        key=lambda item: item[2],
    )
    used: set[int] = set()
    mapping: dict[str, int] = {}
    for attr, tech, position in required:
        title = str(titles.get(tech) or "").strip()
        if position <= 0 or not title:
            return None
        key = _header_key(title)
        match = next((index for index, header_key in enumerate(header_keys)
                      if header_key == key and index not in used), None)
        if match is None:
            return None
        mapping[attr] = match
        used.add(match)
    indices = [mapping[attr] for attr, _tech, _position in required]
    if indices != sorted(indices):
        return None
    return mapping


def _mapped_titles(headers: list[str], positions: Mapping[str, int],
                   titles: Mapping[str, str] | None) -> dict[str, str]:
    """Normalised live displayed titles keyed by technical column id."""
    out: dict[str, str] = {}
    for _attr, tech in TECHNICAL_COLUMNS:
        title = str((titles or {}).get(tech) or "").strip()
        if title and int(positions.get(tech, 0) or 0) > 0:
            out[tech] = _header_key(title)
    return out


def _fallback_mapping(headers: list[str], positions: Mapping[str, int],
                      grid_columns: int,
                      titles: Mapping[str, str] | None) -> dict[str, int]:
    """Position-based mapping when live titles are absent/renamed."""
    required = sorted(
        [(attr, tech, int(positions.get(tech, 0) or 0))
         for attr, tech in TECHNICAL_COLUMNS],
        key=lambda item: item[2],
    )
    header_keys = [_header_key(header) for header in headers]
    title_keys = _mapped_titles(headers, positions, titles)
    skipped = grid_columns - len(headers)
    if skipped < 0:
        raise PlannerImportError(
            f"IW38 export has {len(headers)} columns but the grid shows "
            f"{grid_columns}")
    if skipped == 0:
        excluded = []
    elif skipped == 1:
        # One non-exported monitor/status column can sit anywhere in the grid.
        # Try each position and pick the one whose resulting export columns
        # best match the live titles; ties favour LIGHTS, then the leading
        # monitor column. This works even when the probe could not identify
        # LIGHTS by name.
        required_positions = {position for _attr, _tech, position in required}
        lights = int(positions.get("LIGHTS", 0) or 0)
        best_score: tuple[int, int, int] | None = None
        best_mapping: dict[str, int] | None = None
        for omitted in range(1, grid_columns + 1):
            if omitted in required_positions:
                continue
            candidate: dict[str, int] = {}
            score = 0
            valid = True
            for attr, tech, position in required:
                index = position - 1 - (1 if omitted < position else 0)
                if not 0 <= index < len(headers):
                    valid = False
                    break
                candidate[attr] = index
                title_key = title_keys.get(tech)
                if title_key and header_keys[index] == title_key:
                    score += 1
            if not valid:
                continue
            rank = (score, 1 if lights and omitted == lights else 0, -omitted)
            if best_score is None or rank > best_score:
                best_score, best_mapping = rank, candidate
        if best_mapping is not None:
            return best_mapping
        excluded = list(range(1, skipped + 1))
    else:
        # Multiple non-exported monitor/status columns: SAP puts them before
        # the data columns. Title matching already handled every other layout.
        excluded = list(range(1, skipped + 1))
    mapping: dict[str, int] = {}
    used: set[int] = set()
    for attr, tech in TECHNICAL_COLUMNS:
        pos = int(positions.get(tech, 0) or 0)
        if not 1 <= pos <= grid_columns:
            raise PlannerImportError(
                f"IW38 column {tech} position {pos} is outside the grid")
        index = pos - 1 - sum(1 for excluded_pos in excluded
                              if excluded_pos < pos)
        if not 0 <= index < len(headers):
            raise PlannerImportError(
                f"IW38 column {tech} maps outside the exported columns")
        if index in used:
            raise PlannerImportError(
                f"two Planner fields map to IW38 export column {index}")
        used.add(index)
        mapping[attr] = index
    return mapping


def map_export_columns(headers: list[str], positions: Mapping[str, int],
                       grid_columns: int,
                       titles: Mapping[str, str] | None = None) -> dict[str, int]:
    """Map Planner fields to 0-based export column indices.

    ``positions`` are the live grid's 1-based ``getColumnPosition`` results and
    ``titles`` its ``getDisplayedColumnTitle`` values for the same fields.
    SAP's text export can omit monitor/status columns and changes header
    labels by language/width. Prefer live titles (ignores which column SAP
    omitted); otherwise use position arithmetic, locating a single omitted
    column by title scoring or assuming leading monitor columns.
    """
    if grid_columns < 0:
        raise PlannerImportError("IW38 grid column count was not readable")
    if grid_columns and len(headers) > grid_columns:
        raise PlannerImportError(
            f"IW38 export has {len(headers)} columns but the grid shows "
            f"{grid_columns}")
    missing = [tech for _attr, tech in TECHNICAL_COLUMNS
               if int(positions.get(tech, 0) or 0) <= 0]
    if missing:
        raise PlannerImportError(
            "IW38 layout is missing column(s): " + ", ".join(missing))
    by_title = _map_by_titles(headers, positions, titles)
    if by_title is not None:
        return by_title
    if grid_columns <= 0:
        raise PlannerImportError("IW38 grid column count was not readable")
    return _fallback_mapping(headers, positions, grid_columns, titles)


def _optional_date(raw: str, label: str):
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        return model.parse_date(text)
    except ValueError as exc:
        raise ValueError(f"bad {label} date '{text}'") from exc


def load_export(filepath: Path | str, grid_columns: int,
                positions: Mapping[str, int],
                titles: Mapping[str, str] | None = None) -> ImportResult:
    """Read an IW38 export and return normalised Planner cards."""
    try:
        headers, rows, warnings = SapExportParser().parse_with_warnings(
            str(filepath))
    except (FileNotFoundError, ValueError) as exc:
        raise PlannerImportError(str(exc)) from exc
    mapping = map_export_columns(headers, positions, grid_columns, titles)
    cards: list[dict] = []
    skipped: list[str] = []
    for index, cells in enumerate(rows):
        def value(attr: str) -> str:
            col = mapping[attr]
            return str(cells[col]).strip() if col < len(cells) else ""

        order = value("order")
        if not order:
            skipped.append(f"row {index + 1}: no order number")
            continue
        try:
            start_date = _optional_date(value("start_date"), "start")
            stop_date = _optional_date(value("stop_date"), "stop")
        except ValueError as exc:
            skipped.append(f"{order}: {exc}")
            continue
        if start_date and stop_date and stop_date < start_date:
            skipped.append(f"{order}: stop date before start date")
            continue
        title = value("title")
        priority = model.normalise_priority(value("priority") or "2")
        cards.append({
            "id": int(order) if order.isdigit() and int(order) > 0 else 0,
            "order": order,
            "title": title or order,
            "ltext": "",
            "team": value("team"),
            "priority": priority,
            "ustatus": value("ustatus"),
            "rev": value("rev"),
            "floc": value("floc"),
            "start_date": start_date,
            "stop_date": stop_date,
            "start_time": model.normalise_time(value("start_time"),
                                               model.DAY_START_TIME),
            "stop_time": model.normalise_time(value("stop_time"),
                                              model.DAY_END_TIME),
            "techs": [],
            "rank": index,
            "rail_rank": index,
            "attachments": [],
        })
    normalised = model.normalise_tasks(cards)
    return ImportResult(cards=normalised, row_count=len(rows),
                        skipped=skipped, warnings=list(warnings))
