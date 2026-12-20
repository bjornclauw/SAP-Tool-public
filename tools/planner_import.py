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

from core.sap_grid_columns import FieldMap, GridProbe, resolve_export_columns
from tools import planner_model as model
from tools.sap_export_parser import SapExportParser

# Planner field -> IW38 ALV technical column id.
PLANNER_FIELDS: tuple[FieldMap, ...] = (
    FieldMap("order", "AUFNR", label="Order"),
    FieldMap("title", "KTEXT", label="Short text"),
    FieldMap("start_date", "GSTRP", label="Planned start"),
    FieldMap("start_time", "GSUZP", label="Planned start time"),
    FieldMap("stop_date", "GLTRP", label="Planned stop"),
    FieldMap("stop_time", "GLUZP", label="Planned stop time"),
    FieldMap("team", "GEWRK", label="Work center"),
    FieldMap("priority", "PRIOK", label="Priority"),
    FieldMap("ustatus", "USTXT", label="User status"),
    FieldMap("rev", "REVNR", label="Revision"),
    FieldMap("floc", "TPLNR", label="Functional location"),
)
TECHNICAL_COLUMNS = tuple((spec.attr, spec.technical)
                          for spec in PLANNER_FIELDS)
TECHNICAL_IDS = tuple(spec.technical for spec in PLANNER_FIELDS)
# The IW38 grid can have a leading status-light/monitor column that SAP's
# text export omits; probing it helps locate the omitted column.
PROBE_COLUMNS: tuple[str, ...] = ("LIGHTS",) + TECHNICAL_IDS


class PlannerImportError(ValueError):
    """Structural export error (missing columns, mismatch, unreadable file)."""


@dataclass
class ImportResult:
    cards: list[dict]
    row_count: int
    skipped: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _field_name(spec: FieldMap) -> str:
    return f"{spec.technical} ({spec.label})" if spec.label else spec.technical


def map_export_columns(headers: list[str], positions: Mapping[str, int],
                       grid_columns: int,
                       titles: Mapping[str, str] | None = None) -> dict[str, int]:
    """Map Planner fields to 0-based export column indices."""
    probe = GridProbe(column_count=grid_columns, positions=positions,
                      titles=titles or {})
    result = resolve_export_columns(headers, probe, PLANNER_FIELDS)
    if result.missing_required:
        raise PlannerImportError(
            "IW38 layout is missing column(s): "
            + ", ".join(_field_name(spec) for spec in result.missing_required))
    if result.error:
        raise PlannerImportError(
            f"IW38 columns could not be mapped: {result.error}")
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
