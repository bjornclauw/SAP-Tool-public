"""Local Planner board persistence: ``data/planner.json`` (gitignored).

Versioned and tolerant: unknown keys are ignored, missing keys get defaults, a
file written by a newer build is loaded best-effort after a one-time backup, and
a corrupt file is moved aside instead of crashing the window. Saves are atomic
(temp file + ``os.replace``) so a crash mid-save never leaves half a file.

No SAP, no Tk: the Planner window owns when to load and save.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from tools import planner_model as model
from tools.planner_data import (
    DEFAULT_GENERAL_STATUS_FLOW,
    GENERAL_STATUS_FLOW_KEYS,
)

STORE_VERSION = model.SCHEMA_VERSION
DEFAULT_GENERAL = ("WP-G",)
DEFAULT_GENERAL_USTATUS = tuple(model.PLANNER_USTATUS)
_REPLACE_RETRIES = 4


def default_path() -> Path:
    return Path(__file__).resolve().parent.parent / "data" / "planner.json"


@dataclass
class LoadResult:
    tasks: list[dict]
    general_workplaces: list[str]
    ui: dict[str, Any] = field(default_factory=dict)
    source: str = "seed"        # "file" or "seed"
    problem: str = ""           # "", "legacy", "corrupt", "unreadable", "newer"
    backup: Path | None = None  # where a legacy/corrupt/newer file was kept
    technicians: dict[str, list[str]] = field(default_factory=dict)
    general_ustatus: list[str] = field(default_factory=list)
    general_status_flow: dict[str, str] = field(default_factory=dict)
    teams: list[str] = field(default_factory=list)


def _normalise_teams(raw: object, tasks: Iterable[Mapping[str, Any]] = (),
                     technicians: Mapping[str, Iterable[str]] | None = None) -> list[str]:
    values: list[str] = []
    if isinstance(raw, list):
        for value in raw:
            text = " ".join(str(value or "").split())
            if text and text not in values:
                values.append(text)
    for task in tasks:
        text = " ".join(str(task.get("team") or "").split())
        if text and text not in values:
            values.append(text)
    for team in (technicians or {}):
        text = " ".join(str(team or "").split())
        if text and text not in values:
            values.append(text)
    return values


def _normalise_flow(raw: object) -> dict[str, str]:
    flow = dict(DEFAULT_GENERAL_STATUS_FLOW)
    if isinstance(raw, Mapping):
        for key in GENERAL_STATUS_FLOW_KEYS:
            if key in raw:
                flow[key] = str(raw.get(key) or "")
    return flow


def _seed(seed_factory: Callable[[], Iterable[object]],
          problem: str = "", backup: Path | None = None) -> LoadResult:
    tasks = model.normalise_tasks(seed_factory())
    technicians = model.roster_for_cards(tasks)
    return LoadResult(tasks, list(DEFAULT_GENERAL), {}, "seed", problem,
                      backup, technicians,
                      list(DEFAULT_GENERAL_USTATUS),
                      _normalise_flow(None),
                      _normalise_teams(None, tasks, technicians))


def _move_aside(path: Path, label: str) -> Path | None:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = path.with_name(f"{path.stem}.{label}-{stamp}{path.suffix}")
    try:
        os.replace(path, target)
    except OSError:
        return None
    return target


def _backup_copy(path: Path, label: str) -> Path | None:
    target = path.with_name(f"{path.stem}.{label}{path.suffix}")
    if target.exists():
        return target
    try:
        shutil.copy2(path, target)
    except OSError:
        return None
    return target


def load_state(path: Path | str,
               seed_factory: Callable[[], Iterable[object]]) -> LoadResult:
    """Load the saved board, or seed it from ``seed_factory`` when there is no
    usable file (missing, unreadable, corrupt, or holding no cards)."""
    path = Path(path)
    if not path.exists():
        return _seed(seed_factory)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return _seed(seed_factory, "unreadable")
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if not isinstance(data, dict):
        return _seed(seed_factory, "corrupt", _move_aside(path, "corrupt"))

    problem = ""
    backup = None
    raw_version = data.get("version")
    if raw_version is None:
        # Old kanban scaffold or pre-version file: never guess at its cards.
        return _seed(seed_factory, "legacy", _move_aside(path, "legacy"))
    try:
        version = int(raw_version)
    except (TypeError, ValueError):
        return _seed(seed_factory, "corrupt", _move_aside(path, "corrupt"))
    if version > STORE_VERSION:
        problem = "newer"
        backup = _backup_copy(path, f"v{version}.bak")

    tasks = model.normalise_tasks(data.get("tasks"))
    general = data.get("general_workplaces")
    if not isinstance(general, list):
        general = list(DEFAULT_GENERAL)
    general_statuses = data.get("general_ustatus")
    if not isinstance(general_statuses, list):
        general_statuses = list(DEFAULT_GENERAL_USTATUS)
    general_status_flow = _normalise_flow(data.get("general_status_flow"))
    ui = data.get("ui")
    technicians = model.roster_for_cards(tasks, data.get("technicians"))
    raw_teams = data.get("teams")
    teams = _normalise_teams(
        raw_teams, tasks, None if isinstance(raw_teams, list) else technicians)
    if not tasks:
        if data.get("cleared") is True:
            return LoadResult([], [str(team) for team in general],
                              ui if isinstance(ui, dict) else {}, "file",
                              problem, backup, technicians,
                              [str(value) for value in general_statuses],
                              general_status_flow, teams)
        return _seed(seed_factory, problem, backup)
    return LoadResult(tasks, [str(team) for team in general],
                      ui if isinstance(ui, dict) else {}, "file", problem, backup,
                      technicians,
                      [str(value) for value in general_statuses],
                      general_status_flow, teams)


def save_state(path: Path | str, tasks: Iterable[dict],
               general_workplaces: Iterable[str],
               ui: dict[str, Any] | None = None,
               technicians: Mapping[str, Iterable[str]] | None = None,
               general_ustatus: Iterable[str] | None = None,
               general_status_flow: Mapping[str, str] | None = None,
               teams: Iterable[str] | None = None) -> None:
    """Atomically write the board. Raises ``OSError``/``ValueError`` on failure;
    the previous file is left intact in that case."""
    path = Path(path)
    task_list = list(tasks)
    statuses = (DEFAULT_GENERAL_USTATUS if general_ustatus is None
                else general_ustatus)
    flow = _normalise_flow(general_status_flow)
    team_list = (_normalise_teams(teams, task_list, None)
                 if teams is not None else
                 _normalise_teams(None, task_list, technicians))
    payload = {
        "version": STORE_VERSION,
        "saved_at": datetime.now().isoformat(timespec="seconds"),
        "cleared": not task_list,
        "general_workplaces": sorted(str(team) for team in general_workplaces),
        "general_ustatus": sorted(str(value) for value in statuses),
        "general_status_flow": flow,
        "teams": team_list,
        "ui": ui or {},
        "technicians": model.roster_for_cards(task_list, technicians),
        "tasks": model.serialise_tasks(task_list),
    }
    text = json.dumps(payload, indent=1, ensure_ascii=False)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f"{path.stem}.",
                                        suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as tmp:
            tmp.write(text)
            tmp.flush()
            os.fsync(tmp.fileno())
        for attempt in range(_REPLACE_RETRIES):
            try:
                os.replace(tmp_name, path)
                break
            except PermissionError:
                # Windows: a virus scanner or indexer briefly holds the target.
                if attempt == _REPLACE_RETRIES - 1:
                    raise
                time.sleep(0.05 * (attempt + 1))
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
