"""Planner SAP sync: merge, auto-apply and reversible restore.

Pure data logic; no Tk and no SAP dependencies. Reload comparisons stay here
so the model remains field schema, validation, dirty state and persistence.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from tools import planner_model as model

RELOAD_ATTRS: tuple[str, ...] = tuple(
    attr for attr in model.EDITABLE_ATTRS if attr != "ltext")


@dataclass(frozen=True)
class SyncChange:
    """One field diff between SAP and the board's known baseline."""

    order: str
    attr: str
    key: str
    sap_now: Any
    board_was: Any = None
    had_local_edit: bool = False
    at: str = ""


@dataclass
class SyncResult:
    """Cards after a SAP pull plus what changed in the merge."""

    cards: list[dict] = field(default_factory=list)
    added: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    applied: list[SyncChange] = field(default_factory=list)
    updated_orders: list[str] = field(default_factory=list)
    overwritten_orders: list[str] = field(default_factory=list)


def _coerce(attr: str, value: object) -> Any:
    if attr in model.DATE_ATTRS:
        return model.coerce_date(value)
    if attr in model.TIME_ATTRS:
        default = (model.DAY_START_TIME if attr == "start_time"
                   else model.DAY_END_TIME)
        return model.normalise_time(value, default)
    if attr == "priority":
        return model.normalise_priority(value)
    return model._norm_text(attr, value)


def reload_differences(card: Mapping[str, Any],
                       loaded: Mapping[str, Any],
                       attrs: Sequence[str] = RELOAD_ATTRS) -> list[model.Change]:
    """Fields where fresh SAP data differs from the card's known-good values."""
    known = card.get("known") or {}
    out = []
    for attr in attrs:
        if attr not in known or attr not in loaded:
            continue
        if not model._same(attr, loaded.get(attr), known.get(attr)):
            out.append(model.Change(attr, known.get(attr), loaded.get(attr)))
    return out


def _clear_conflict(card: dict) -> None:
    card["sap_conflict"] = False
    card["sap_field"] = card["sap_was"] = card["sap_value"] = ""
    card["sap_pending"] = {}


def _set_pending_conflict(card: dict, diffs: list[model.Change],
                          attrs: Sequence[str]) -> bool:
    pending = dict(card.get("sap_pending") or {})
    for attr in attrs:
        pending.pop(attr, None)
    for change in diffs:
        pending[change.attr] = {
            "known": _coerce(change.attr, change.was),
            "sap": _coerce(change.attr, change.now),
            "had_local": not model._same(
                change.attr, card.get(change.attr), change.was),
        }
    if not pending:
        _clear_conflict(card)
        return False
    first_attr = next((attr for attr in model.EDITABLE_ATTRS
                       if attr in pending), next(iter(pending)))
    entry = pending[first_attr]
    spec = model.FIELD_BY_ATTR.get(first_attr)
    card["sap_conflict"] = True
    card["sap_field"] = spec.key if spec else first_attr
    card["sap_was"] = model.display_value(first_attr, entry["known"])
    card["sap_value"] = model.display_value(first_attr, entry["sap"])
    card["sap_pending"] = pending
    return True


def _apply_value(card: dict, attr: str, value: object) -> None:
    value = _coerce(attr, value)
    if attr == "start_date":
        card["start_date"] = value
        if card.get("stop_date") is None or (
                value is not None and card.get("stop_date") is not None
                and card["stop_date"] < value):
            card["stop_date"] = value
    elif attr == "stop_date":
        card["stop_date"] = value
        if value is not None and card.get("start_date") is None:
            card["start_date"] = value
    else:
        card[attr] = value
    if attr in ("start_date", "stop_date", "team"):
        card["day_ranks"] = {}
    if attr in ("start_date", "stop_date", "start_time", "stop_time"):
        model._repair_same_day_times(card)


def _record_sync(card: dict, diffs: list[model.Change],
                 sync_at: str) -> list[SyncChange]:
    existing = card.get("sap_sync") or {}
    fields = dict(existing.get("fields") or {})
    known_before = card.get("known") or {}
    recorded: list[SyncChange] = []
    layout_changed = False
    old_day_ranks = existing.get("day_ranks")
    for change in diffs:
        attr = change.attr
        old_board = card.get(attr)
        if (old_day_ranks is None and attr in
                ("start_date", "stop_date", "team")):
            old_day_ranks = dict(card.get("day_ranks") or {})
            layout_changed = True
        had_local = not model._same(attr, old_board, change.was)
        prior = fields.get(attr)
        if prior is not None and model._same(
                attr, old_board, known_before.get(attr)):
            # Keep the earlier restore point while SAP keeps moving the field.
            board_was = prior.get("board")
            had_local = bool(prior.get("had_local")) or had_local
        else:
            board_was = _coerce(attr, old_board)
        at = sync_at or (prior.get("at", "") if prior else "")
        fields[attr] = {
            "board": board_was,
            "had_local": had_local,
            "at": at,
        }
        recorded.append(SyncChange(
            order=str(card.get("order") or "").strip(), attr=attr,
            key=(model.FIELD_BY_ATTR.get(attr).key
                 if model.FIELD_BY_ATTR.get(attr) else attr),
            sap_now=_coerce(attr, change.now), board_was=board_was,
            had_local_edit=had_local, at=at))
    card["sap_sync"] = {
        "fields": fields,
        **({"day_ranks": old_day_ranks} if old_day_ranks is not None else {}),
    }
    if layout_changed:
        card["day_ranks"] = {}
    return recorded


def _apply_sap_changes(card: dict, diffs: list[model.Change],
                       sync_at: str) -> list[SyncChange]:
    recorded = _record_sync(card, diffs, sync_at)
    known = card["known"]
    for change in diffs:
        value = _coerce(change.attr, change.now)
        known[change.attr] = value
        _apply_value(card, change.attr, value)
    _clear_conflict(card)
    model.refresh_state(card)
    return recorded


def resolve_conflict(card: dict, action: str) -> list[str]:
    """Resolve the card's pending SAP changes.

    ``use_sap`` applies every fresh SAP value to the board and baseline;
    ``keep_mine`` keeps the board values, moves the baseline to SAP and leaves
    differing fields staged as normal local edits.
    """
    pending = dict(card.get("sap_pending") or {})
    if not pending or action not in ("use_sap", "keep_mine"):
        return []
    known = card.setdefault("known", model.snapshot(card))
    resolved: list[str] = []
    for attr in model.EDITABLE_ATTRS:
        entry = pending.get(attr)
        if entry is None:
            continue
        sap = _coerce(attr, entry.get("sap"))
        known[attr] = sap
        if action == "use_sap":
            _apply_value(card, attr, sap)
        resolved.append(attr)
    _clear_conflict(card)
    model.refresh_state(card)
    return resolved


def restore(card: dict, attrs: Sequence[str] | None = None, *,
            skip_changed: bool | None = None) -> list[str]:
    """Restore the pre-sync board values saved in a card's ``sap_sync`` record.

    ``known`` stays at the SAP baseline, so every restored field whose old
    value differs from SAP becomes a normal staged edit. Card-wide restore
    skips fields manually changed after the pull; naming an attr explicitly
    restores it unless ``skip_changed=True`` (used by the sync-modal undo).
    """
    sync = card.get("sap_sync") or {}
    fields = dict(sync.get("fields") or {})
    if not fields:
        return []
    if skip_changed is None:
        skip_changed = attrs is None
    wanted = list(fields) if attrs is None else [
        attr for attr in attrs if attr in fields]
    restored: list[str] = []
    layout_touched = False
    times_touched = False
    known = card.get("known") or {}
    for attr in wanted:
        entry = fields[attr]
        if skip_changed and not model._same(
                attr, card.get(attr), known.get(attr)):
            continue
        card[attr] = _coerce(attr, entry["board"])
        del fields[attr]
        restored.append(attr)
        layout_touched = layout_touched or attr in (
            "start_date", "stop_date", "team")
        times_touched = times_touched or attr in (
            "start_date", "stop_date", "start_time", "stop_time")
    if not restored:
        return []
    if layout_touched and fields:
        card["day_ranks"] = {}
    if not fields:
        if layout_touched and "day_ranks" in sync:
            card["day_ranks"] = dict(sync.get("day_ranks") or {})
        card["sap_sync"] = {}
    else:
        updated = dict(sync)
        updated["fields"] = fields
        card["sap_sync"] = updated
    if times_touched:
        start, stop = card.get("start_date"), card.get("stop_date")
        if start is None and stop is not None:
            card["start_date"] = stop
            start = stop
        if stop is None and start is not None:
            card["stop_date"] = start
            stop = start
        if start is not None and stop is not None and stop < start:
            card["stop_date"] = start
        model._repair_same_day_times(card)
    model.refresh_state(card)
    return restored


def _auto_apply_sap_values(card: dict, loaded: Mapping[str, Any],
                           attrs: Sequence[str],
                           sync_at: str) -> tuple[list[SyncChange], bool]:
    """Apply SAP values even when only the board had drifted from the baseline.

    Returns the recorded board changes and whether the card baseline changed.
    """
    known = card.setdefault("known", model.snapshot(card))
    changes: list[model.Change] = []
    baseline_updated = False
    for attr in attrs:
        if attr not in known or attr not in loaded:
            continue
        sap = loaded.get(attr)
        if model._same(attr, card.get(attr), sap):
            if not model._same(attr, known.get(attr), sap):
                known[attr] = _coerce(attr, sap)
                baseline_updated = True
            continue
        changes.append(model.Change(attr, known.get(attr), sap))
    if changes:
        return _apply_sap_changes(card, changes, sync_at), True
    had_conflict = bool(
        card.get("sap_conflict") or card.get("sap_pending")
        or card.get("sap_field") or card.get("sap_was") or card.get("sap_value"))
    if baseline_updated or had_conflict:
        _clear_conflict(card)
        model.refresh_state(card)
    return [], baseline_updated


def merge_reload(existing: Iterable[dict],
                 loaded: Iterable[Mapping[str, Any]],
                 attrs: Sequence[str] = RELOAD_ATTRS,
                 *, initial: bool = False, auto_apply: bool = False,
                 sync_at: str = "") -> SyncResult:
    """Merge a fresh IW38 load into the board by order number."""
    existing_cards = list(existing)
    for card in existing_cards:
        card["is_new"] = False
    by_order = {str(card.get("order") or "").strip(): card
                for card in existing_cards
                if not card.get("is_draft")
                and str(card.get("order") or "").strip()}
    next_rank = max(
        (model._int(card.get("rank", 0), 0) for card in existing_cards),
        default=-1) + 1
    next_rail = max(
        (model._int(card.get("rail_rank", card.get("rank", 0)), 0)
         for card in existing_cards), default=-1) + 1
    cards = list(existing_cards)
    result = SyncResult(cards=cards)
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
            if auto_apply:
                applied, _baseline_updated = _auto_apply_sap_values(
                    card, raw, attrs, sync_at)
                if applied:
                    result.applied.extend(applied)
                    if order not in result.updated_orders:
                        result.updated_orders.append(order)
                    if any(change.had_local_edit for change in applied):
                        if order not in result.overwritten_orders:
                            result.overwritten_orders.append(order)
            else:
                diffs = reload_differences(card, raw, attrs)
                if _set_pending_conflict(card, diffs, attrs):
                    result.conflicts.append(order)
            continue
        new_card = dict(raw)
        new_card["is_new"] = not initial
        new_card["sap_conflict"] = False
        new_card["sap_field"] = new_card["sap_was"] = new_card["sap_value"] = ""
        new_card["sap_pending"] = {}
        new_card["sap_sync"] = {}
        new_card["rank"] = next_rank
        new_card["rail_rank"] = next_rail
        new_card["day_ranks"] = model.normalise_day_ranks(
            {}, new_card.get("start_date"), new_card.get("stop_date"),
            next_rank)
        next_rank += 1
        next_rail += 1
        cards.append(new_card)
        by_order[order] = new_card
        result.added.append(order)
    result.missing = [
        str(card.get("order") or "").strip() for card in existing_cards
        if not card.get("is_draft")
        and str(card.get("order") or "").strip() not in seen_loaded]
    return result
