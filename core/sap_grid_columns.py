"""Map SAP ALV grid columns onto SAP tab-delimited export columns.

Pure logic shared by tool loaders. The live grid is queried by SAP technical
field id (``AUFNR``, ``GSTRP``, ...) for its 1-based column positions and its
displayed titles; SAP's export still carries translated/abbreviated headers.
Matching the live titles first and using position arithmetic as fallback keeps
the mapping independent of SAP language, column order, width, and the
monitor/status columns SAP omits from the text export.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from core.sap_fields import normalise_header


@dataclass(frozen=True)
class FieldMap:
    """One caller-owned field: local name -> SAP technical column id."""

    attr: str
    technical: str
    required: bool = True
    label: str = ""


@dataclass(frozen=True)
class GridProbe:
    """Values read from the live ALV grid before the export runs."""

    column_count: int = 0
    positions: Mapping[str, int] = field(default_factory=dict)
    titles: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class ColumnResolution:
    """Result of matching fields against exported headers."""

    indices: Mapping[str, int] = field(default_factory=dict)
    missing_required: tuple[FieldMap, ...] = ()
    missing_optional: tuple[FieldMap, ...] = ()
    error: str = ""
    matched_by_titles: bool = False
    notes: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return not self.error and not self.missing_required

    def index(self, attr: str) -> int | None:
        return self.indices.get(attr)


def _header_key(value: object) -> str:
    text = re.sub(r"\s+\(\d+\)$", "", str(value or "").strip())
    return normalise_header(text)


def _position(probe: GridProbe, technical: str) -> int:
    try:
        return int(probe.positions.get(technical, 0) or 0)
    except (TypeError, ValueError):
        return 0


def _title_key(probe: GridProbe, technical: str) -> str:
    title = str(probe.titles.get(technical) or "").strip()
    return _header_key(title) if title else ""


def _map_by_titles(
    headers: list[str],
    present: list[tuple[FieldMap, int]],
    probe: GridProbe,
) -> dict[str, int] | None:
    """Match present fields by their live displayed titles.

    Repeated titles are assigned in grid-position order, matching SAP's export
    order. Returns None when titles cannot resolve every present field.
    """
    header_keys = [_header_key(header) for header in headers]
    ordered = sorted(present, key=lambda item: item[1])
    used: set[int] = set()
    mapping: dict[str, int] = {}
    for spec, _pos in ordered:
        key = _title_key(probe, spec.technical)
        if not key:
            return None
        match = next((index for index, header_key in enumerate(header_keys)
                      if header_key == key and index not in used), None)
        if match is None:
            return None
        mapping[spec.attr] = match
        used.add(match)
    indices = [mapping[spec.attr] for spec, _pos in ordered]
    if indices != sorted(indices):
        return None
    return mapping


def _map_by_positions(
    headers: list[str],
    present: list[tuple[FieldMap, int]],
    probe: GridProbe,
) -> tuple[dict[str, int] | None, str]:
    """Fallback mapping from technical grid positions."""
    grid_columns = int(probe.column_count or 0)
    if grid_columns <= 0:
        return None, "grid column count was not readable"
    skipped = grid_columns - len(headers)
    if skipped < 0:
        return None, (
            f"export has {len(headers)} columns but the grid shows "
            f"{grid_columns}")
    ordered = sorted(present, key=lambda item: item[1])
    if skipped == 0:
        excluded: list[int] = []
    elif skipped == 1:
        # One monitor/status column SAP omits can sit anywhere. Try every
        # non-field position and prefer the best live-title match; ties favour
        # the leading monitor column (or a known LIGHTS position).
        present_positions = {position for _spec, position in ordered}
        lights = _position(probe, "LIGHTS")
        header_keys = [_header_key(header) for header in headers]
        best_rank: tuple[int, int, int] | None = None
        best_mapping: dict[str, int] | None = None
        for omitted in range(1, grid_columns + 1):
            if omitted in present_positions:
                continue
            candidate: dict[str, int] = {}
            score = 0
            valid = True
            for spec, position in ordered:
                index = position - 1 - (1 if omitted < position else 0)
                if not 0 <= index < len(headers):
                    valid = False
                    break
                candidate[spec.attr] = index
                title_key = _title_key(probe, spec.technical)
                if title_key and header_keys[index] == title_key:
                    score += 1
            if not valid:
                continue
            rank = (score, 1 if lights and omitted == lights else 0, -omitted)
            if best_rank is None or rank > best_rank:
                best_rank, best_mapping = rank, candidate
        if best_mapping is not None:
            return best_mapping, ""
        return None, (
            f"cannot align {len(headers)} exported columns with "
            f"{grid_columns} grid columns")
    else:
        # Multiple non-exported monitor/status columns: SAP places them before
        # the data columns when titles could not resolve the mapping.
        excluded = list(range(1, skipped + 1))
    mapping: dict[str, int] = {}
    used: set[int] = set()
    for spec, position in ordered:
        if not 1 <= position <= grid_columns:
            return None, (
                f"column {spec.technical} position {position} is outside "
                f"the grid")
        index = position - 1 - sum(1 for excluded_pos in excluded
                                   if excluded_pos < position)
        if not 0 <= index < len(headers):
            return None, (
                f"column {spec.technical} maps outside the exported columns")
        if index in used:
            return None, (
                f"two fields map to export column {index} "
                f"({spec.technical})")
        used.add(index)
        mapping[spec.attr] = index
    return mapping, ""


def resolve_export_columns(headers: Iterable[str], probe: GridProbe,
                           fields: Iterable[FieldMap]) -> ColumnResolution:
    """Map ``fields`` to export column indices using live grid metadata."""
    header_list = [str(header) for header in headers]
    specs = list(fields)
    grid_columns = int(probe.column_count or 0)
    if grid_columns < 0:
        return ColumnResolution(error="grid column count was not readable")
    if grid_columns and len(header_list) > grid_columns:
        return ColumnResolution(
            error=(f"export has {len(header_list)} columns but the grid "
                   f"shows {grid_columns}"))

    present: list[tuple[FieldMap, int]] = []
    missing_required: list[FieldMap] = []
    missing_optional: list[FieldMap] = []
    for spec in specs:
        position = _position(probe, spec.technical)
        if position <= 0:
            (missing_required if spec.required else missing_optional).append(spec)
        else:
            present.append((spec, position))
    if missing_required:
        return ColumnResolution(
            missing_required=tuple(missing_required),
            missing_optional=tuple(missing_optional),
        )
    if not present:
        return ColumnResolution(missing_optional=tuple(missing_optional))

    by_titles = _map_by_titles(header_list, present, probe)
    if by_titles is not None:
        return ColumnResolution(
            indices=by_titles,
            missing_optional=tuple(missing_optional),
            matched_by_titles=True,
        )
    by_positions, error = _map_by_positions(header_list, present, probe)
    if by_positions is None:
        return ColumnResolution(
            missing_optional=tuple(missing_optional), error=error)
    return ColumnResolution(
        indices=by_positions,
        missing_optional=tuple(missing_optional),
        matched_by_titles=False,
    )


__all__ = [
    "ColumnResolution",
    "FieldMap",
    "GridProbe",
    "resolve_export_columns",
]
