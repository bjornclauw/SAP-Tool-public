"""Shared IW38 live-grid column mapping for list-reading tools.

IW38 text exports carry translated/abbreviated display titles, so callers pass
the live grid's technical column positions and displayed titles read by their
SAP script. ``FieldMap`` lists only the fields the Python side actually reads;
the grid still shows and exports every other layout column untouched.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from core.sap_grid_columns import (
    ColumnResolution,
    FieldMap,
    GridProbe,
    resolve_export_columns,
)

# Required: order number (identity/actions). Optional: supporting details that
# degrade to blank when the user removes them from the IW38 layout.
IW38_LIST_FIELDS: tuple[FieldMap, ...] = (
    FieldMap("order", "AUFNR", label="Order"),
    FieldMap("short_text", "KTEXT", required=False, label="Short text"),
    FieldMap("system_status", "STTXT", required=False, label="System status"),
    FieldMap("user_status", "USTXT", required=False, label="User status"),
    FieldMap("work_center", "GEWRK", required=False, label="Work center"),
    FieldMap("revision", "REVNR", required=False, label="Revision"),
)
TECHNICAL_IDS = tuple(spec.technical for spec in IW38_LIST_FIELDS)
# Include the status-light/monitor column: SAP omits it from text exports, so
# probing it helps place every other exported column.
PROBE_COLUMNS = tuple(dict.fromkeys(("LIGHTS", *TECHNICAL_IDS)))


def _as_int(value: object) -> int:
    try:
        return int(float(str(value or "").strip() or 0))
    except (TypeError, ValueError):
        return 0


def resolve_list_columns(
    headers: Iterable[str],
    grid_columns: int | str,
    positions: Mapping[str, int],
    titles: Mapping[str, str] | None = None,
) -> ColumnResolution:
    """Map IW38 list fields onto ``headers`` from live grid metadata."""
    header_list = [str(header) for header in headers]
    column_count = _as_int(grid_columns)
    if header_list and column_count <= 0:
        return ColumnResolution(
            error="The live SAP grid column count could not be read")
    probe = GridProbe(
        column_count=column_count,
        positions=dict(positions or {}),
        titles=dict(titles or {}),
    )
    return resolve_export_columns(header_list, probe, IW38_LIST_FIELDS)


__all__ = [
    "IW38_LIST_FIELDS",
    "PROBE_COLUMNS",
    "TECHNICAL_IDS",
    "resolve_list_columns",
]
