"""Planner tool window -- hosts the Command Planner board.

The board itself lives in ``ui/planner_board.py`` and the card model in
``tools/planner_model.py``. This module owns the tool window: it loads the
local board from ``data/planner.json`` (seeding it from ``preview_tasks()``
when there is no usable file), saves it after every change, and will later
replace the two placeholder callbacks with the real IW38 load and Send Changes
scripts. SAP, COM and the sync backend are never touched here.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

from core import i18n
from tools import planner_import, planner_store, planner_sync
from tools import planner_model as model
from tools.planner_data import PLANNER_TEAMS, PLANNER_USTATUS
from ui import ui_styles
from ui.custom_widgets import BaseToolWindow
from ui.export_notice import ExportNotice, ExportNoticeBar, column_notice
from ui.monitor import work_area_of

SAVE_DELAY_MS = 600

PREVIEW_TECHS = {
    "WP-M-E": ["Jeffrey", "Dan", "Sofie", "Wim"],
    "WP-M-J": ["Jordan", "Pieter"],
    "WP-M-N": ["Niels", "Bram"],
    "WP-S": ["Sven", "Lars", "Mieke"],
    "EX-BELT": ["Eric", "Tom"],
}
PREVIEW_TITLES = [
    "Vervang pomp ME-01", "ATB aanvragen 4191447", "Controleer voorraad sealings",
    "Print werkorders week 45", "Revisie RR-2026-31", "Order 4001988 inspectie",
    "Leverancierslijst bijwerken", "ME5A export nakijken", "Site visit klant",
    "Lager trekrol vervangen", "Pitband L6 controleren", "Motor M3 uitlijnen",
    "Trillingsmeting wals W4", "Olie verversen tandwielkast", "Filter set bestellen",
    "Veiligheidscheck loopbrug", "Sensor niveau bijstellen", "Koppeling inspecteren",
    "Transportband spannen", "Pomp sealings vervangen",
]
# Sample attachment states for the placeholder UI only (no files exist).
_PREVIEW_ATTACHMENTS = (
    (5, "pomp_voor.jpg", "synced"),
    (10, "pomp_na.jpg", "pending_upload"),
    (15, "lager_detail.jpg", "uploading"),
    (20, "olielek.jpg", "error"),
)


def preview_tasks(week_start: date | None = None) -> list[dict]:
    """Synthetic 60-card board used until the IW38 load is wired.

    Cards get real dates in the workweek starting ``week_start`` (default: the
    current one): most inside the week, a few in the weeks around it so the
    outside-the-view handling is visible. A couple of cards are flagged "SAP
    changed" and some carry sample attachment states, purely to show those
    states; none of this comes from SAP.
    """
    monday = week_start or model.workweek_start(date.today())
    day_pattern = [0, 0, 0, 0, 1, 1, 1, 2, 2, 3, 4, 4]
    priorities = list(model.PRIORITIES)
    tasks = []
    for i in range(60):
        team = PLANNER_TEAMS[i % len(PLANNER_TEAMS)]
        backlog = i % 9 == 0
        start = stop = None
        if not backlog:
            column = day_pattern[(i // len(PLANNER_TEAMS)) % len(day_pattern)]
            span = 1
            if i % 8 == 0:
                span = 3 if i % 16 == 0 else 2
                span = max(1, min(span, 5 - column))
            start = monday + timedelta(days=column)
            stop = model.shift_workdays(start, span - 1)
            if i % 19 == 7:      # planned for next week
                start, stop = start + timedelta(days=7), stop + timedelta(days=7)
            elif i == 22:        # last week
                start, stop = start - timedelta(days=7), stop - timedelta(days=7)
            elif i == 33:        # runs over the weekend into next week
                start = monday + timedelta(days=3)
                stop = monday + timedelta(days=8)
        techs = PREVIEW_TECHS.get(team, ["Alex", "Sam"])
        chosen = [techs[i % len(techs)]]
        if i % 5 == 0:
            chosen.append(techs[(i + 1) % len(techs)])
        title = PREVIEW_TITLES[i % len(PREVIEW_TITLES)]
        attachments = [{"name": name, "state": state, "size_kb": 180 + i * 7}
                       for every, name, state in _PREVIEW_ATTACHMENTS
                       if i % every == 0]
        card = {
            "id": 1000 + i,
            "order": f"400{1200 + i}",
            "title": title,
            "ltext": (f"{title}\nZie werkinstructie WI-{100 + i}." if i % 3 == 0
                      else ""),
            "team": team,
            "start_date": start.isoformat() if start else None,
            "stop_date": stop.isoformat() if stop else None,
            "priority": priorities[(i * 3) % 4],
            "ustatus": PLANNER_USTATUS[i % len(PLANNER_USTATUS)],
            "rev": "2026-W45" if i % 6 else "2026-W45-A",
            "floc": f"CLWA-P0{i % 7 + 1}-{i % 9 + 1:02d}",
            "techs": chosen,
            "rank": i,
            "rail_rank": i,
            "attachments": attachments,
        }
        if i % 17 == 5:
            card.update(sap_conflict=True, sap_field="PRIOR",
                        sap_was=card["priority"], sap_value="1")
        tasks.append(card)
    return tasks


class PlannerWindow(BaseToolWindow):
    """Window hosting the day x team board."""

    def __init__(self, parent, engine, tasks=None, general_workplaces=None,
                 store_path=None):
        super().__init__(
            parent,
            engine,
            titlebar_color=ui_styles.TOOL_COLORS.get("planner", ui_styles.SUPPORT_COLOR),
        )
        self.title(i18n.t("tool.planner.short", "Planner"))
        _, _, work_w, work_h = work_area_of(parent)
        width = min(1500, max(900, int(work_w) - 40))
        height = min(860, max(540, int(work_h) - 40))
        width = min(width, max(640, int(work_w)))
        height = min(height, max(480, int(work_h)))
        self.geometry(f"{width}x{height}")
        self.minsize(min(900, width), min(540, height))
        self._dependency_error = False
        self._store_path: Path | None = None
        self._save_job = None
        self._save_failed = False
        self._sap_loading = False
        self._seeded = False
        self._import_dir = Path(__file__).resolve().parent.parent / "tempexport"
        self._import_file = self._import_dir / "planner_iw38_export.txt"
        self.board = None

        try:
            from ui.planner_board import PlannerBoard
        except ModuleNotFoundError as exc:
            if (exc.name or "").split(".")[0] not in {
                "customtkinter", "darkdetect", "packaging",
            }:
                raise
            self._dependency_error = True
            self._build_missing_dependency()
            self._show()
            return

        notice = None
        ui_state: dict = {}
        seeded = False
        technicians = None
        general_ustatus = None
        general_status_flow = None
        teams = None
        if tasks is None:
            self._store_path = (Path(store_path) if store_path
                                else planner_store.default_path())
            loaded = planner_store.load_state(self._store_path, preview_tasks)
            tasks, general_workplaces = loaded.tasks, loaded.general_workplaces
            ui_state = loaded.ui
            technicians = loaded.technicians
            general_ustatus = loaded.general_ustatus
            general_status_flow = loaded.general_status_flow
            teams = loaded.teams
            seeded = loaded.source == "seed"
            self._seeded = seeded
            notice = self._load_notice(loaded)
            if loaded.problem == "unreadable":
                # Never overwrite a file we could not read; run from memory.
                self._store_path = None
        elif store_path is not None:
            self._store_path = Path(store_path)

        self.board = PlannerBoard(
            self,
            tasks=tasks,
            general_workplaces=general_workplaces,
            on_send=self._send_changes,
            on_reload=self._reload_sap,
            on_state_change=self._schedule_save,
            ui_state=ui_state,
            technicians=technicians,
            general_ustatus=general_ustatus,
            general_status_flow=general_status_flow,
            teams=teams,
        )
        self.board.pack(fill="both", expand=True)
        status_bar, _ = self._build_status_bar(
            i18n.t("planner.status.not_wired",
                   "Reload SAP and Send changes are not wired yet")
        )
        status_bar.pack_configure(side="bottom")
        self._column_notice = ExportNoticeBar(
            self, side="bottom", fill="x",
            padx=ui_styles.SPACING["comfortable"],
            pady=(ui_styles.SPACING["tight"], 0))
        if notice:
            self.report_status(*notice)
        if seeded:
            self._save_now()
        self._show()

    # ---- dependency fallback ---------------------------------------------

    def _build_missing_dependency(self):
        outer = ui_styles.styled_frame(self)
        outer.pack(fill="both", expand=True, padx=ui_styles.SPACING["loose"],
                   pady=ui_styles.SPACING["loose"])
        message = ui_styles.styled_label(
            outer,
            i18n.t(
                "planner.missing_dependency",
                "Planner needs CustomTkinter and its bundled dependencies. "
                "Open Settings → Update to install them.",
            ),
            font=ui_styles.FONTS["header"],
            justify="left", wraplength=620,
        )
        message.pack(anchor="w", pady=ui_styles.SPACING["comfortable"])
        ui_styles.styled_button(
            outer,
            i18n.t("planner.open_update", "Open Settings → Update"),
            command=self._open_update_settings,
        ).pack(anchor="w")

    def _open_update_settings(self):
        toolbar = self._toolbar
        if toolbar is None:
            return
        toolbar._open_dock_settings()
        window = getattr(toolbar, "_dock_settings_win", None)
        if window is not None:
            window.open_update_tab(force_check=False)

    # ---- local persistence --------------------------------------------------

    @staticmethod
    def _load_notice(loaded):
        """(text, kind) for a load problem the planner should hear about."""
        name = loaded.backup.name if loaded.backup else ""
        if loaded.problem == "legacy":
            return (i18n.t(
                "planner.status.file_legacy",
                "The old planner board was backed up as {name}; started from "
                "sample data", name=name), "warning")
        if loaded.problem == "corrupt":
            return (i18n.t(
                "planner.status.file_corrupt",
                "The saved planner board could not be read; started from "
                "sample data (old file kept as {name})", name=name), "warning")
        if loaded.problem == "newer":
            return (i18n.t(
                "planner.status.file_newer",
                "The saved planner board is from a newer version; loaded what "
                "could be read (copy kept as {name})", name=name), "warning")
        if loaded.problem == "unreadable":
            return (i18n.t(
                "planner.status.file_unreadable",
                "The saved planner board could not be opened; changes will "
                "not be saved this session"), "warning")
        return None

    def _schedule_save(self):
        """Debounced save: board edits arrive in bursts while dragging."""
        if self._store_path is None or self.board is None:
            return
        if self._save_job is not None:
            try:
                self.after_cancel(self._save_job)
            except Exception:
                pass
        self._save_job = self.after(SAVE_DELAY_MS, self._save_now)

    def _save_now(self):
        self._save_job = None
        if self._store_path is None or self.board is None:
            return
        try:
            state = self.board.export_state()
            planner_store.save_state(
                self._store_path, state["tasks"], state["general_workplaces"],
                state["ui"], state["technicians"],
                general_ustatus=state.get("general_ustatus"),
                general_status_flow=state.get("general_status_flow"),
                teams=state.get("teams"))
            self._save_failed = False
        except Exception as exc:  # disk full, locked file, bad card data
            if not self._save_failed:
                self.report_status(i18n.t(
                    "planner.status.save_failed",
                    "Could not save the planner board: {error}",
                    error=str(exc)), "warning")
            self._save_failed = True

    def destroy(self):
        if self._save_job is not None:
            try:
                self.after_cancel(self._save_job)
            except Exception:
                pass
            self._save_job = None
            if self.board is not None:
                self._save_now()
        super().destroy()

    # ---- placeholder SAP callbacks ----------------------------------------

    def _send_changes(self):
        pending = (self.board.pending_tasks()
                   if hasattr(self.board, "pending_tasks")
                   else self.board.dirty_tasks())
        if not pending:
            self.report_status(
                i18n.t("planner.status.nothing_staged", "Nothing staged to send"),
                "info")
            return
        self.report_status(
            i18n.t("planner.status.staged_not_wired",
                   "{count} staged card(s); SAP send is not wired yet",
                   count=len(pending)),
            "warning",
        )

    def _reload_sap(self):
        if self.board is None or self._sap_loading:
            return
        if getattr(self.engine, "async_running", False):
            self.report_status(
                "SAP is busy with another action - please wait", "warning")
            return
        self._sap_loading = True
        try:
            self._import_dir.mkdir(parents=True, exist_ok=True)
            if self._import_file.exists():
                self._import_file.unlink()
        except OSError as exc:
            self._sap_loading = False
            self.report_status(
                i18n.t("planner.status.load_failed",
                       "Could not load SAP orders: {error}", error=str(exc)),
                "error")
            return
        self._column_notice.hide()
        self.engine.set_variable("pl_export_done", "0")
        self.engine.set_variable(
            "pl_import_path", str(self._import_dir).replace("\\", "\\\\"))
        self.engine.set_variable("pl_import_file", self._import_file.name)
        self.report_status(
            i18n.t("planner.status.loading_sap", "Loading IW38 orders..."),
            "info")
        self.run_script(
            "pl_load_iw38", title="Load IW38 Orders",
            on_success=self._on_sap_load_done,
            on_error=self._on_sap_load_error,
            background=True,
        )

    def _on_sap_load_error(self, _script_name, message, _line_no, _raw):
        self._sap_loading = False
        self.report_status(
            i18n.t("planner.status.load_failed",
                   "Could not load SAP orders: {error}", error=message),
            "error")

    @staticmethod
    def _as_int(value) -> int:
        try:
            return int(float(str(value or "").strip() or 0))
        except (TypeError, ValueError):
            return 0

    def _on_sap_load_done(self):
        self._sap_loading = False
        if self.engine.get_variable("pl_export_done") != "1":
            self.report_status(
                i18n.t("planner.status.load_failed",
                       "Could not load SAP orders: {error}",
                       error="IW38 export did not finish"), "error")
            return
        if not self._import_file.exists():
            self.report_status(
                i18n.t("planner.status.load_failed",
                       "Could not load SAP orders: {error}",
                       error="IW38 export file not found"), "error")
            return
        grid_columns = self._as_int(
            self.engine.get_variable("pl_grid_columns"))
        positions = {
            tech: self._as_int(self.engine.get_variable(f"pl_col_{tech}"))
            for tech in planner_import.PROBE_COLUMNS
        }
        titles = {
            tech: str(self.engine.get_variable(f"pl_title_{tech}") or "")
            for tech in planner_import.TECHNICAL_IDS
        }
        try:
            result = planner_import.load_export(
                self._import_file, grid_columns, positions, titles)
        except planner_import.PlannerImportError as exc:
            notice = (column_notice(exc.resolution, exc.headers, "IW38")
                      if exc.resolution is not None
                      else ExportNotice("error", str(exc)))
            self._column_notice.show(notice)
            self.report_status(notice.text, "error")
            return
        attrs = tuple(attr for attr in (result.resolution.indices
                                        if result.resolution else {})
                      if attr in model.EDITABLE_ATTRS)
        was_seeded = self._seeded
        existing = [] if was_seeded else self.board.planner_tasks
        initial = was_seeded or not any(
            not card.get("is_draft") for card in existing)
        merged = planner_sync.merge_reload(
            existing, result.cards, attrs, initial=initial,
            auto_apply=self.board.sap_auto_apply,
            sync_id=datetime.now().isoformat(timespec="seconds"))
        self._seeded = False
        self.board.replace_tasks(merged.cards)
        sap_teams = [card.get("team") for card in result.cards]
        if was_seeded:
            self.board.set_teams(sap_teams)
        else:
            self.board.add_teams(sap_teams)
        notice = (column_notice(result.resolution, result.headers, "IW38")
                  if result.resolution is not None else None)
        self._column_notice.show(notice)
        if not result.cards:
            self.report_status(
                i18n.t("planner.status.loaded_none",
                       "IW38 returned no orders"), "warning")
        elif result.skipped:
            self.report_status(
                i18n.t("planner.status.loaded_sap_skipped",
                       "{count} order(s) loaded; {skipped} row(s) skipped",
                       count=len(result.cards), skipped=len(result.skipped)),
                "warning")
        else:
            self.report_status(
                i18n.t("planner.status.loaded_sap",
                       "{count} order(s) loaded from SAP",
                       count=len(result.cards)),
                "success")
        if not initial and (merged.applied or merged.conflicts
                            or merged.added or merged.missing):
            self.board.show_sync_result(merged)
