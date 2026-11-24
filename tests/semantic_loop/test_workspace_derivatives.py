"""Pure workspace derivations preserve complete outputs while unchanged inputs do no work."""

import copy
from dataclasses import replace
from types import SimpleNamespace

import pytest

from fyralis.semantic_loop import runtime
from fyralis.semantic_loop import state_entry_routing as routing
from fyralis.semantic_loop import state_history as history
from fyralis.semantic_loop.investigations import InvestigationActivation
from tests.semantic_loop.test_retention_projection_repair import _repair_case


def test_workspace_routing_reuses_features_and_only_revisits_changed_bound_identity(monkeypatch):
    _, request, state, _, _ = _repair_case()
    calls = []
    score = routing._score_state_signal

    def counted(*args, **kwargs):
        calls.append(args[0].signal_id)
        return score(*args, **kwargs)

    monkeypatch.setattr(routing, "_score_state_signal", counted)
    first = runtime._object_local_state_contexts(request, state)
    assert calls
    original = copy.deepcopy(state)
    advanced = replace(state)
    calls.clear()
    retained = request.model_copy(
        update={
            "retained_state_entry_handles": tuple(
                entry.entry for owner in first for entry in owner.entries
            ),
        }
    )
    assert runtime._object_local_state_contexts(retained, advanced) == first
    assert calls == []
    assert state == original  # Derived maps in the previous handoff remain immutable.
    fresh = replace(state, state_routing=None)
    assert runtime._object_local_state_contexts(retained, fresh) == first
    assert calls

    # Renaming the structurally bound Atlas identity revisits only its signal.
    # Raw entry tokenization is unchanged (covered by the primitive routing tests).
    changed = replace(
        state,
        context=state.context.model_copy(
            update={
                "resolved_objects": tuple(
                    obj.model_copy(update={"canonical_name": "Approval"}) if i == 0 else obj
                    for i, obj in enumerate(state.context.resolved_objects)
                ),
            }
        ),
    )
    calls.clear()
    actual = runtime._object_local_state_contexts(request, changed)
    assert calls == ["atlas-change"]
    assert actual == runtime._object_local_state_contexts(
        request,
        replace(changed, state_routing=None),
    )


def test_workspace_history_reuses_unchanged_read_and_selection_but_reselects_changed_trigger(
    monkeypatch,
):
    _, request, state, _, _ = _repair_case()
    target = state.object_state_snapshot.targets[0]
    current = target.current.model_copy(
        update={
            "state_version": 3,
            "summary": "Atlas passed approval and started delivery.",
        }
    )
    candidates = tuple(
        current.model_copy(update={"state_version": version, "summary": text})
        for version, text in (
            (1, "Atlas waits for ceramic approval."),
            (2, "Atlas completed ceramic approval; delivery remains blocked."),
        )
    )
    snapshot = state.object_state_snapshot.model_copy(
        update={
            "targets": (target.model_copy(update={"current": current}),),
        }
    )
    state = replace(state, object_state_snapshot=snapshot)
    reads, selections = [], []
    select = runtime._select_prepared_state_history

    def load(*args):
        reads.append(args[-1])
        return candidates

    def counted(**kwargs):
        selections.append(kwargs["trigger"])
        return select(**kwargs)

    monkeypatch.setattr(runtime, "_select_prepared_state_history", counted)
    store = SimpleNamespace(load_history=load)
    activation = InvestigationActivation()
    first = runtime._select_object_state_history(
        request,
        state.exposure,
        activation,
        snapshot,
        store,
        preparation_state=state,
    )
    before = copy.deepcopy(state.state_history)
    second = runtime._select_object_state_history(
        request,
        state.exposure,
        activation,
        snapshot,
        store,
        preparation_state=state,
    )
    assert first == second
    assert len(reads) == len(selections) == 1
    assert state.state_history == before

    changed = request.model_copy(
        update={
            "context": request.context.model_copy(
                update={
                    "visible_evidence": tuple(
                        item.model_copy(
                            update={"content": "Atlas ceramic delivery remains blocked."}
                        )
                        if item.handle in request.context.trigger.evidence_handles
                        else item
                        for item in request.context.visible_evidence
                    ),
                }
            )
        }
    )
    actual = runtime._select_object_state_history(
        changed,
        state.exposure,
        activation,
        snapshot,
        store,
        preparation_state=state,
    )
    assert len(reads) == 1  # Same current owner and governing snapshot, new query only.
    assert len(selections) == 2
    expected = runtime._select_object_state_history(
        changed,
        state.exposure,
        activation,
        snapshot,
        store,
    )
    assert actual == expected

    # Same-cardinality current-State changes cannot inherit the old history result.
    changed_snapshot = snapshot.model_copy(
        update={
            "targets": (
                target.model_copy(
                    update={
                        "current": current.model_copy(
                            update={
                                "effect_digest": "9" * 64,
                            }
                        )
                    }
                ),
            )
        }
    )
    runtime._select_object_state_history(
        changed,
        state.exposure,
        activation,
        changed_snapshot,
        store,
        preparation_state=state,
    )
    assert len(reads) == 3  # One uncached parity oracle and one changed-current read.


def test_history_content_features_survive_query_budget_changes_and_replace_only_changed_text(
    monkeypatch,
):
    candidates = tuple(
        history.StateHistoryCandidate(
            object_id="atlas",
            state_version=i,
            summary=summary,
            effect_digest=str(i) * 64,
        )
        for i, summary in (
            (1, "Atlas awaits ceramic approval."),
            (2, "Atlas received approval but delivery remains blocked."),
        )
    )
    current = "Atlas completed delivery."
    tokens, normalize = [], []
    tokenize, normalized = history._tokens, history._normalized

    def counted(text):
        tokens.append(text)
        return tokenize(text)

    def counted_normalize(text):
        normalize.append(text)
        return normalized(text)

    monkeypatch.setattr(history, "_tokens", counted)
    monkeypatch.setattr(history, "_normalized", counted_normalize)
    prepared = history._prepare_state_history_text(current, candidates)
    assert len(tokens) == len(normalize) == 3
    for trigger, budget in (("ceramic approval", 8000), ("blocked delivery", 80)):
        tokens.clear()
        normalize.clear()
        config = history.StateHistorySelectorConfig(max_characters=budget)
        actual = history._select_prepared_state_history(
            object_id="atlas",
            trigger=trigger,
            current_state=current,
            candidates=candidates,
            config=config,
            prepared=prepared,
        )
        assert tokens == [trigger]
        assert normalize == []
        expected = history.select_same_object_state_history(
            object_id="atlas",
            trigger=trigger,
            current_state=current,
            candidates=candidates,
            config=config,
        )
        assert actual == expected
    tokens.clear()
    normalize.clear()
    changed = (
        candidates[0],
        candidates[1].model_copy(
            update={
                "summary": "Atlas received approval; crane capacity blocks delivery.",
            }
        ),
    )
    updated = history._prepare_state_history_text(current, changed, prepared)
    assert tokens == normalize == [changed[1].summary]
    assert prepared.candidate_tokens[1] is updated.candidate_tokens[1]
    assert updated.current_tokens is prepared.current_tokens
    assert updated.candidate_set_digest != prepared.candidate_set_digest
    assert history._prepare_state_history_text(current, changed, updated) is updated


def test_invalid_history_preparation_keeps_native_feedback_and_allows_corrected_completion():
    _, request, state, _, _ = _repair_case()
    target = state.object_state_snapshot.targets[0]
    current = target.current.model_copy(
        update={
            "state_version": 3,
            "summary": "Atlas completed its approval.",
        }
    )
    snapshot = state.object_state_snapshot.model_copy(
        update={
            "targets": (target.model_copy(update={"current": current}),),
        }
    )
    candidates = [current.model_copy(update={"state_version": 1, "summary": ""})]
    store = SimpleNamespace(load_history=lambda *args: tuple(candidates))
    with pytest.raises(runtime.ObjectLocalStateConflict, match="history selection failed"):
        runtime._select_object_state_history(
            request,
            state.exposure,
            InvestigationActivation(),
            snapshot,
            store,
            preparation_state=state,
        )
    assert state.state_history == {}
    candidates[0] = candidates[0].model_copy(update={"summary": "Atlas awaits approval."})
    actual = runtime._select_object_state_history(
        request,
        state.exposure,
        InvestigationActivation(),
        snapshot,
        store,
        preparation_state=state,
    )
    assert actual == runtime._select_object_state_history(
        request,
        state.exposure,
        InvestigationActivation(),
        snapshot,
        store,
    )
    assert target.object_id in state.state_history


def test_partial_direct_target_is_reloaded_before_complete_promotion():
    loop, request, state, _, _ = _repair_case()
    target = state.object_state_snapshot.targets[0]
    from fyralis.semantic_loop import ObjectLocalStateEntryHandle

    second = target.current.active_entries[0].model_copy(
        update={
            "handle": ObjectLocalStateEntryHandle(token="second"),
            "entry_id": "second",
            "entry_version_id": "second-v1",
        }
    )
    complete = target.model_copy(
        update={
            "state_complete": True,
            "current": target.current.model_copy(
                update={
                    "active_entries": (
                        *target.current.active_entries,
                        second,
                    ),
                    "active_entry_version_ids": (
                        *target.current.active_entry_version_ids,
                        second.entry_version_id,
                    ),
                }
            ),
        }
    )
    partial = complete.model_copy(
        update={
            "state_complete": False,
            "current": complete.current.model_copy(
                update={
                    "active_entries": complete.current.active_entries[:1],
                }
            ),
        }
    )
    before = state.object_state_snapshot.model_copy(update={"targets": (partial,)})
    loads = []

    def load(tenant, principal, snapshot, owners):
        loads.append(owners)
        from fyralis.objects import ObjectKind
        from fyralis.semantic_loop.object_states import ObjectLocalStateContextObject

        return before.model_copy(
            update={
                "targets": (complete,),
                "context_objects": (
                    ObjectLocalStateContextObject(
                        object_id=target.object_id,
                        object_kind=ObjectKind.PROJECT,
                        canonical_name="Atlas",
                    ),
                ),
            }
        )

    loop._object_state_store = SimpleNamespace(load=load)
    actual = loop._load_prepared_state_targets(request, (target.object_id,), before)
    assert loads == [(target.object_id,)]
    assert actual.targets == (complete,)
    assert len(actual.targets[0].current.active_entries) == 2


def test_history_query_keeps_late_source_beyond_unrelated_prefix():
    _, request, state, _, _ = _repair_case()
    first, second = state.context.visible_evidence
    context = state.context.model_copy(
        update={
            "trigger": state.context.trigger.model_copy(
                update={
                    "evidence_handles": (first.handle, second.handle),
                }
            ),
            "visible_evidence": (
                first.model_copy(update={"content": "unrelated material " * 600}),
                second.model_copy(update={"content": "Ceramic crane capacity blocks delivery."}),
            ),
        }
    )
    query = runtime._state_history_query(
        request.model_copy(
            update={
                "context": context,
                "config": request.config.model_copy(
                    update={
                        "company_state_owner_object_id": state.object_state_snapshot.targets[
                            0
                        ].object_id,
                    }
                ),
            }
        ),
        state.exposure,
        state.object_state_snapshot.targets[0],
        InvestigationActivation(),
    )
    assert len(query) > 8_000
    assert query.endswith("Ceramic crane capacity blocks delivery.")


def test_explicit_read_reuses_raw_features_across_presentation_change(monkeypatch):
    from fyralis.foundation import EvidenceId, ObjectId

    _, request, state, _, _ = _repair_case()
    request = request.model_copy(
        update={
            "state_read_selections": ((EvidenceId("atlas-change"), ObjectId("atlas")),),
        }
    )
    route, calls = runtime.route_active_state_entries, []

    def counted(*args, **kwargs):
        calls.append(True)
        return route(*args, **kwargs)

    monkeypatch.setattr(runtime, "route_active_state_entries", counted)
    first = runtime._object_local_state_contexts(request, state)
    assert calls == [True]
    target = state.object_state_snapshot.targets[0]
    entry = target.current.active_entries[0]
    state.object_state_snapshot = state.object_state_snapshot.model_copy(
        update={
            "targets": (
                target.model_copy(
                    update={
                        "current": target.current.model_copy(
                            update={
                                "active_entries": (
                                    entry.model_copy(update={"effective_at": entry.created_at}),
                                ),
                            }
                        )
                    }
                ),
                *state.object_state_snapshot.targets[1:],
            )
        }
    )
    current = runtime._object_local_state_contexts(request, state)
    assert calls == [True]
    assert [item.entry for owner in current for item in owner.entries] == [
        item.entry for owner in first for item in owner.entries
    ]
    assert current[0].entries[0].effective_at == entry.created_at
