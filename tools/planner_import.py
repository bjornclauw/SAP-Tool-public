"""Parse an IW38 grid export into Planner cards.

Pure data logic: no Tk, no SAP COM and no file writes. The export file is the
full IW38 list produced by SAP's local-file export (so long lists do not need
grid scrolling). Column names in that file are translated/abbreviated by SAP,
so callers pass the live grid's technical column positions and displayed
titles; ``core.sap_grid_columns`` resolves the export columns from SAP's own
technical identifiers, never from a header spelling.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from core.sap_grid_columns import (
    ColumnResolution,
    FieldMap,
    GridProbe,
    resolve_export_columns,
)
from tools import planner_model as model
from tools.sap_export_parser import SapExportParser

# Planner field -> IW38 ALV technical column id. Only the order number is
# required; every other card detail degrades to blank when absent.
PLANNER_FIELDS: tuple[FieldMap, ...] = (
    FieldMap("order", "AUFNR", label="Order"),
    FieldMap("title", "KTEXT", required=False, label="Short text"),
    FieldMap("start_date", "GSTRP", required=False, label="Planned start"),
    FieldMap("start_time", "GSUZP", required=False,
             label="Planned start time"),
    FieldMap("stop_date", "GLTRP", required=False, label="Planned stop"),
    FieldMap("stop_time", "GLUZP", required=False, label="Planned stop time"),
    FieldMap("team", "GEWRK", required=False, label="Work center"),
    FieldMap("priority", "PRIOK", required=False, label="Priority"),
    FieldMap("ustatus", "USTXT", required=False, label="User status"),
    FieldMap("rev", "REVNR", required=False, label="Revision"),
    FieldMap("floc", "TPLNR", required=False, label="Functional location"),
)
TECHNICAL_COLUMNS = tuple((spec.attr, spec.technical)
                          for spec in PLANNER_FIELDS)
TECHNICAL_IDS = tuple(spec.technical for spec in PLANNER_FIELDS)
# The IW38 grid can have a leading status-light/monitor column that SAP's
# text export omits; probing it helps locate the omitted column.
PROBE_COLUMNS: tuple[str, ...] = ("LIGHTS",) + TECHNICAL_IDS


class PlannerImportError(ValueError):
    """Structural export error (missing columns, mismatch, unreadable file)."""

    def __init__(self, message: str,
                 resolution: ColumnResolution | None = None,
                 headers: list[str] | None = None):
        super().__init__(message)
        self.resolution = resolution
        self.headers = list(headers or [])


@dataclass
class ImportResult:
    cards: list[dict]
    row_count: int
    skipped: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    resolution: ColumnResolution | None = None
    headers: tuple[str, ...] = ()


def _field_name(spec: FieldMap) -> str:
    return f"{spec.technical} ({spec.label})" if spec.label else spec.technical


def resolve_planner_columns(
    headers: list[str],
    grid_columns: int,
    positions: Mapping[str, int],
    titles: Mapping[str, str] | None = None,
) -> ColumnResolution:
    """Resolve Planner fields from the live IW38 grid metadata."""
    column_count = int(grid_columns or 0)
    if headers and column_count <= 0:
        return ColumnResolution(
            error="The live SAP grid column count could not be read")
    probe = GridProbe(column_count=column_count, positions=positions,
                      titles=titles or {})
    return resolve_export_columns(headers, probe, PLANNER_FIELDS)


def _resolution_error(result: ColumnResolution) -> str:
    if result.missing_required:
        return ("IW38 layout is missing column(s): "
                + ", ".join(_field_name(spec)
                            for spec in result.missing_required))
    return f"IW38 columns could not be mapped: {result.error}"


def map_export_columns(headers: list[str], positions: Mapping[str, int],
                       grid_columns: int,
                       titles: Mapping[str, str] | None = None) -> dict[str, int]:
    """Map Planner fields to 0-based export column indices."""
    result = resolve_planner_columns(headers, grid_columns, positions, titles)
    if not result.ok:
        raise PlannerImportError(_resolution_error(result), result, headers)
    return dict(result.indices)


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
    resolution = resolve_planner_columns(
        headers, grid_columns, positions, titles)
    if not resolution.ok:
        raise PlannerImportError(
            _resolution_error(resolution), resolution, headers)
    mapping = dict(resolution.indices)
    cards: list[dict] = []
    skipped: list[str] = []
    for index, cells in enumerate(rows):
        def value(attr: str) -> str:
            col = mapping.get(attr)
            if col is None or col >= len(cells):
                return ""
            return str(cells[col]).strip()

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
                        skipped=skipped, warnings=list(warnings),
                        resolution=resolution, headers=tuple(headers))
