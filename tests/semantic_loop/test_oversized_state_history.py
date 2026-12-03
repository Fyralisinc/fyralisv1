"""An impossible history window needs authorized raw reads, not text derivation."""

import copy
from dataclasses import replace
from types import SimpleNamespace

import pytest

from fyralis.semantic_loop import runtime
from fyralis.semantic_loop.investigations import InvestigationActivation
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateHistoricalVersion,
    ObjectLocalStateHistoryWindow,
    ObjectLocalStateRecord,
    object_local_state_active_entry_set_digest,
    render_object_local_state_entries,
)
from fyralis.semantic_loop.state_history import (
    StateHistoryCandidate,
    StateHistorySelectorConfig,
    select_same_object_state_history,
)
from tests.semantic_loop.test_retention_projection_repair import _repair_case


def _record(target, version, summary):
    if target.current.state_contract_version == 2:
        entry = target.current.active_entries[0].model_copy(
            update={
                "statement": summary,
                "entry_version": version,
                "entry_version_id": f"{target.object_id}-history-entry-{version}",
                "predecessor_version_id": (
                    None if version == 1 else f"{target.object_id}-history-entry-{version - 1}"
                ),
                "entry_version_digest": f"{version:064x}",
            }
        )
        ids = (entry.entry_version_id,)
        return ObjectLocalStateRecord(
            object_id=target.object_id,
            object_version=target.object_version,
            state_version=version,
            state_contract_version=2,
            summary=render_object_local_state_entries((entry,)),
            supporting_evidence_ids=target.current.supporting_evidence_ids,
            active_entry_version_ids=ids,
            active_entry_set_digest=object_local_state_active_entry_set_digest(ids),
            active_entries=(entry,),
            effect_digest=f"{version:064x}",
            created_at=target.current.created_at,
        )
    return ObjectLocalStateRecord(
        object_id=target.object_id,
        object_version=target.object_version,
        state_version=version,
        state_contract_version=1,
        summary=summary,
        supporting_evidence_ids=target.current.supporting_evidence_ids,
        effect_digest=f"{version:064x}",
        created_at=target.current.created_at,
    )


def _text(size, prefix="Atlas ceramic approval remains pending."):
    assert len(prefix) < size
    return prefix + " " + "x" * (size - len(prefix) - 1)


def _case(*, two_owners=False, contract=1):
    _, request, state, _, _ = _repair_case()
    targets = state.object_state_snapshot.targets[: 2 if two_owners else 1]
    if contract == 1:
        targets = tuple(
            target.model_copy(
                update={
                    "current": ObjectLocalStateRecord(
                        object_id=target.object_id,
                        object_version=target.object_version,
                        state_version=20,
                        state_contract_version=1,
                        summary=f"{target.canonical_name} current delivery is complete.",
                        supporting_evidence_ids=target.current.supporting_evidence_ids,
                        effect_digest=f"{20:064x}",
                        created_at=target.current.created_at,
                    )
                }
            )
            for target in targets
        )
    else:
        targets = tuple(
            target.model_copy(
                update={
                    "current": _record(
                        target,
                        20,
                        f"{target.canonical_name} current delivery is complete.",
                    )
                }
            )
            for target in targets
        )
    snapshot = state.object_state_snapshot.model_copy(update={"targets": targets})
    state = replace(state, object_state_snapshot=snapshot)
    if two_owners:
        request = request.model_copy(
            update={
                "context": request.context.model_copy(
                    update={
                        "trigger": request.context.trigger.model_copy(
                            update={
                                "evidence_handles": tuple(
                                    x.handle for x in request.context.visible_evidence
                                ),
                            }
                        ),
                    }
                )
            }
        )
    return request, state, snapshot


def _store(rows):
    reads = []

    def load(*args):
        reads.append(args[-1].object_id)
        value = rows[args[-1].object_id]
        if isinstance(value, Exception):
            raise value
        return value

    return SimpleNamespace(load_history=load), reads


def _select(request, state, snapshot, store, **kwargs):
    return runtime._select_object_state_history(
        request,
        state.exposure,
        InvestigationActivation(),
        snapshot,
        store,
        preparation_state=state,
        **kwargs,
    )


def _unoptimized_snapshot(request, state, snapshot, rows):
    """Independent public-selector oracle: always derive every eligible owner's text."""
    windows = []
    max_windows, max_versions, max_characters = 2, 8, 8_000
    for target in snapshot.targets:
        if (
            target.current is None
            or target.write_scope != "direct"
            or not max_windows
            or not max_versions
            or not max_characters
        ):
            continue
        query = runtime._state_history_query(
            request,
            state.exposure,
            target,
            InvestigationActivation(),
        )
        if not query:
            continue
        candidates = rows[target.object_id]
        if not candidates:
            continue
        receipt = select_same_object_state_history(
            object_id=target.object_id,
            trigger=query,
            current_state=runtime.sanitize_object_local_state(target.current.summary),
            candidates=tuple(
                StateHistoryCandidate(
                    object_id=item.object_id,
                    state_version=item.state_version,
                    summary=runtime.sanitize_object_local_state(item.summary),
                    effect_digest=item.effect_digest,
                )
                for item in candidates
            ),
            config=StateHistorySelectorConfig(
                max_anchors=max_windows,
                max_versions=max_versions,
                max_characters=max_characters,
            ),
        )
        by_version = {item.state_version: item for item in candidates}
        selected = {item.state_version: item for item in receipt.selected_states}
        for window in receipt.selected_windows:
            versions = tuple(
                ObjectLocalStateHistoricalVersion(
                    object_id=target.object_id,
                    state_version=version,
                    summary=selected[version].summary,
                    effect_digest=by_version[version].effect_digest,
                    created_at=by_version[version].created_at,
                )
                for version in window.state_versions
            )
            windows.append(
                ObjectLocalStateHistoryWindow(
                    object_id=target.object_id,
                    anchor_versions=window.anchor_versions,
                    versions=versions,
                    selection_receipt_digest=receipt.receipt_digest,
                )
            )
            max_windows -= 1
            max_versions -= len(versions)
            max_characters -= sum(len(item.summary) for item in versions)
    return snapshot.model_copy(update={"history_windows": tuple(windows)})


@pytest.mark.parametrize("contract", [1, 2])
def test_all_oversized_candidates_keep_raw_cache_and_skip_all_text_work(monkeypatch, contract):
    request, state, snapshot = _case(contract=contract)
    target = snapshot.targets[0]
    rows = {target.object_id: tuple(_record(target, i, _text(8_100 + i)) for i in (1, 2))}
    expected = _unoptimized_snapshot(request, state, snapshot, rows)
    assert expected.history_windows == ()
    store, reads = _store(rows)

    def forbidden(*args, **kwargs):
        raise AssertionError("Impossible windows must not derive or select text")

    for name in (
        "sanitize_object_local_state",
        "_prepare_state_history_text",
        "_select_prepared_state_history",
    ):
        monkeypatch.setattr(runtime, name, forbidden)
    actual = _select(request, state, snapshot, store)
    assert actual == expected
    before = copy.deepcopy(state.state_history)
    assert _select(request, state, snapshot, store) == expected
    assert reads == [target.object_id]
    assert state.state_history == before
    assert _select(request, state, snapshot, store, refresh_history=True) == expected
    assert reads == [target.object_id, target.object_id]  # Fresh authorization still executes.
    assert state.state_history[target.object_id].candidates == rows[target.object_id]
    assert actual.targets == snapshot.targets


def test_mixed_history_preserves_oversized_anchor_and_neighbor_competition(monkeypatch):
    request, state, snapshot = _case()
    target = snapshot.targets[0]
    rows = {
        target.object_id: (
            _record(target, 1, _text(8_001)),
            _record(target, 2, "Atlas approval remains pending."),
            _record(target, 10, "Atlas approval."),
        )
    }
    expected = _unoptimized_snapshot(request, state, snapshot, rows)
    # The top anchors' adjacent window contains oversized v1. Dropping v1 first
    # would incorrectly let another small historical version win the budget.
    assert expected.history_windows == ()
    calls = []
    select = runtime._select_prepared_state_history

    def counted(**kwargs):
        calls.append(kwargs)
        return select(**kwargs)

    monkeypatch.setattr(runtime, "_select_prepared_state_history", counted)
    store, _ = _store(rows)
    assert _select(request, state, snapshot, store) == expected
    assert len(calls) == 1
    assert [item.state_version for item in calls[0]["candidates"]] == [1, 2, 10]


@pytest.mark.parametrize(
    "size,citation,selected",
    [
        (7_999, False, True),
        (8_000, False, True),
        (8_001, False, False),
        (7_999, True, True),
        (8_000, True, False),
    ],
)
def test_exact_character_boundary_and_reserved_citation_expansion(size, citation, selected):
    request, state, snapshot = _case()
    target = snapshot.targets[0]
    prefix = "Atlas approval remains pending. Ω東京" + (" ⟦S1⟧" if citation else "")
    summary = _text(size, prefix)
    assert len(summary) == size
    rows = {target.object_id: (_record(target, 1, summary),)}
    store, _ = _store(rows)
    actual = _select(request, state, snapshot, store)
    assert actual == _unoptimized_snapshot(request, state, snapshot, rows)
    assert bool(actual.history_windows) is selected
    if selected:
        assert len(actual.history_windows[0].versions[0].summary) <= 8_000
        if citation:
            assert "\\⟦S1⟧" in actual.history_windows[0].versions[0].summary


def test_cached_owner_can_use_larger_remaining_budget_on_later_turn():
    request, state, snapshot = _case(two_owners=True)
    first, second = snapshot.targets
    rows = {
        first.object_id: (_record(first, 1, _text(4_000)),),
        second.object_id: (_record(second, 1, _text(6_000, "Boreal approval reviewed.")),),
    }
    store, reads = _store(rows)
    actual = _select(request, state, snapshot, store)
    assert actual == _unoptimized_snapshot(request, state, snapshot, rows)
    assert [window.object_id for window in actual.history_windows] == [first.object_id]
    changed = request.model_copy(
        update={
            "context": request.context.model_copy(
                update={
                    "trigger": request.context.trigger.model_copy(
                        update={
                            "evidence_handles": (request.context.visible_evidence[1].handle,),
                        }
                    ),
                }
            )
        }
    )
    grown = _select(changed, state, snapshot, store)
    assert grown == _unoptimized_snapshot(changed, state, snapshot, rows)
    assert [window.object_id for window in grown.history_windows] == [second.object_id]
    # Cached derivation can use the newly available budget.
    assert reads == [first.object_id, second.object_id]


def test_fresh_history_mutation_and_visibility_changes_override_oversize_cache():
    request, state, snapshot = _case()
    target = snapshot.targets[0]
    rows = {target.object_id: (_record(target, 1, _text(8_001)),)}
    store, reads = _store(rows)
    assert _select(request, state, snapshot, store).history_windows == ()
    # Same owner/head/candidate cardinality; changed historical body now fits.
    rows[target.object_id] = (_record(target, 1, "Atlas approval remains pending."),)
    assert _select(request, state, snapshot, store, refresh_history=True) == (
        _unoptimized_snapshot(request, state, snapshot, rows)
    )
    assert state.state_history[target.object_id].current_text is not None
    checkpoint = copy.deepcopy(state.state_history)
    rows[target.object_id] = runtime.ObjectLocalStateConflict("support no longer authorized")
    with pytest.raises(runtime.ObjectLocalStateConflict, match="support no longer authorized"):
        _select(request, state, snapshot, store, refresh_history=True)
    assert state.state_history == checkpoint
    rows[target.object_id] = ()  # An authorized read with no visible historical candidates.
    assert _select(request, state, snapshot, store, refresh_history=True).history_windows == ()
    rows[target.object_id] = (_record(target, 1, "Atlas approval remains pending."),)
    restored = _select(request, state, snapshot, store, refresh_history=True)
    assert restored == _unoptimized_snapshot(request, state, snapshot, rows)
    assert restored.history_windows
    assert len(reads) == 5


@pytest.mark.parametrize(
    "invalid",
    [
        "wrong_owner",
        "duplicates",
        "too_many",
        "blank_current",
        "invalid_digest",
    ],
)
def test_oversize_shortcut_does_not_mask_canonical_input_errors(invalid):
    request, state, snapshot = _case()
    target = snapshot.targets[0]
    candidates = (_record(target, 1, _text(8_001)),)
    if invalid == "wrong_owner":
        candidates = (candidates[0].model_copy(update={"object_id": "foreign-owner"}),)
    elif invalid == "duplicates":
        candidates = (candidates[0], candidates[0])
    elif invalid == "too_many":
        candidates = tuple(_record(target, i, _text(8_001)) for i in range(1, 258))
    elif invalid == "invalid_digest":
        candidates = (candidates[0].model_copy(update={"effect_digest": "malformed"}),)
    else:
        snapshot = snapshot.model_copy(
            update={
                "targets": (
                    target.model_copy(
                        update={
                            "current": target.current.model_copy(
                                update={
                                    "summary": "   ",
                                }
                            )
                        }
                    ),
                )
            }
        )
    store, reads = _store({target.object_id: candidates})
    with pytest.raises(runtime.ObjectLocalStateConflict, match="history selection failed"):
        _select(request, state, snapshot, store)
    assert reads == [target.object_id]
    assert all(prepared.selection is None for prepared in state.state_history.values())
