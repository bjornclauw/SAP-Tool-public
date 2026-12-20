"""Parse an IW38 grid export into Planner cards.

Pure data logic: no Tk, no SAP COM and no file writes. The export file is the
full IW38 list produced by SAP's local-file export (so long lists do not need
grid scrolling). Column names in that file are translated/abbreviated by SAP,
so callers pass the live grid's technical column positions
(``ColumnCount`` + ``getColumnPosition(technical_id)``); the mapping is then
made from SAP's own technical identifiers, never from a header spelling.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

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


def map_export_columns(headers: list[str], positions: Mapping[str, int],
                       grid_columns: int) -> dict[str, int]:
    """Map Planner fields to 0-based export column indices.

    ``positions`` are the live grid's 1-based ``getColumnPosition`` results.
    SAP's text export omits the status-light column; when present, account for
    it by its live position instead of guessing from translated headers.
    """
    if grid_columns <= 0:
        raise PlannerImportError("IW38 grid column count was not readable")
    missing = [tech for _attr, tech in TECHNICAL_COLUMNS
               if int(positions.get(tech, 0) or 0) <= 0]
    if missing:
        raise PlannerImportError(
            "IW38 layout is missing column(s): " + ", ".join(missing))
    skipped = grid_columns - len(headers)
    excluded: list[int] = []
    lights = int(positions.get("LIGHTS", 0) or 0)
    if skipped < 0:
        raise PlannerImportError(
            f"IW38 export has {len(headers)} columns but the grid shows "
            f"{grid_columns}")
    if lights > 0 and skipped == 1:
        excluded = [lights]
    elif skipped != 0:
        raise PlannerImportError(
            f"IW38 export has {len(headers)} columns but the grid shows "
            f"{grid_columns}; cannot align the columns safely")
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


def _optional_date(raw: str, label: str):
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        return model.parse_date(text)
    except ValueError as exc:
        raise ValueError(f"bad {label} date '{text}'") from exc


def load_export(filepath: Path | str, grid_columns: int,
                positions: Mapping[str, int]) -> ImportResult:
    """Read an IW38 export and return normalised Planner cards."""
    try:
        headers, rows, warnings = SapExportParser().parse_with_warnings(
            str(filepath))
    except (FileNotFoundError, ValueError) as exc:
        raise PlannerImportError(str(exc)) from exc
    mapping = map_export_columns(headers, positions, grid_columns)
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
