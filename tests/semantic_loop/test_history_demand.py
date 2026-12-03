"""Current-State reads do not turn unrelated batch text into historical demand."""

from dataclasses import replace
from types import SimpleNamespace

import pytest

from fyralis.semantic_loop import runtime
from fyralis.semantic_loop.investigations import (
    InvestigationActivation,
    InvestigationActivationRecord,
)
from fyralis.semantic_loop.types import InvestigationActivationRoute, InvestigationHandle
from tests.semantic_loop.test_retention_projection_repair import _repair_case


def _inquiry(owner, evidence):
    return InvestigationActivationRecord(
        investigation_id="history-demand",
        handle=InvestigationHandle(token="history-demand"),
        focus_object_ids=(owner.object_id,),
        question="Why did ceramic approval delay delivery?",
        materiality="Delivery was blocked.",
        resolution_need="Find the earlier approval constraint.",
        created_at=evidence.recorded_at,
        created_evidence_sequence=1,
        last_evaluated_evidence_sequence=1,
        matching_evidence_sequence=1,
        matching_evidence_ids=("atlas-change",),
        activation_routes=(InvestigationActivationRoute.EXACT_FOCUS,),
    )


def test_current_state_read_has_no_history_work_until_a_grounded_need_arrives(monkeypatch):
    _, request, state, original, _ = _repair_case()
    target = state.object_state_snapshot.targets[1]
    request = request.model_copy(
        update={
            "direct_state_object_ids": (target.object_id,),
            "state_read_selections": ((state.exposure.evidence[0].evidence_id, target.object_id),),
        }
    )
    current = target.current.model_copy(
        update={
            "state_version": 3,
            "summary": "Boreal delivery is complete.",
        }
    )
    historical = current.model_copy(
        update={
            "state_version": 1,
            "summary": "Boreal ceramic approval blocked delivery.",
        }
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
        reads.append(args[-1].object_id)
        return (historical,)

    def counted(**kwargs):
        selections.append(kwargs["trigger"])
        return select(**kwargs)

    monkeypatch.setattr(runtime, "_select_prepared_state_history", counted)
    store = SimpleNamespace(load_history=load)
    empty = runtime._select_object_state_history(
        request,
        state.exposure,
        InvestigationActivation(),
        snapshot,
        store,
        preparation_state=state,
    )
    assert empty.history_windows == ()
    assert reads == selections == []
    assert empty.targets == snapshot.targets  # Current facts and admission inputs remain intact.

    # Reading the actual Boreal original introduces a source-specific need once.
    changed = request.model_copy(update={"document_read_evidence_handles": (original,)})
    result = runtime._select_object_state_history(
        changed,
        state.exposure,
        InvestigationActivation(),
        snapshot,
        store,
        preparation_state=state,
    )
    assert reads == [target.object_id]
    assert selections == [state.context.visible_evidence[1].content]
    assert result.history_windows[0].versions[0].summary == historical.summary
    assert runtime._historical_state_inputs(result)[0].state_version == 1
    assert result == runtime._select_object_state_history(
        changed,
        state.exposure,
        InvestigationActivation(),
        snapshot,
        store,
        preparation_state=state,
    )
    assert len(reads) == len(selections) == 1
    assert result == runtime._select_object_state_history(
        changed,
        state.exposure,
        InvestigationActivation(),
        snapshot,
        store,
    )


@pytest.mark.parametrize("need", ["current", "previous", "original", "binding", "inquiry"])
def test_history_query_follows_actual_owner_sources_and_inquiry_focus(need):
    _, request, state, original, _ = _repair_case()
    atlas, boreal = state.object_state_snapshot.targets
    first, second = state.context.visible_evidence
    activation = InvestigationActivation()
    exposure = state.exposure
    if need == "current":
        request = request.model_copy(
            update={
                "context": request.context.model_copy(
                    update={
                        "trigger": request.context.trigger.model_copy(
                            update={
                                "evidence_handles": (first.handle, second.handle),
                            }
                        ),
                    }
                )
            }
        )
    elif need == "previous":
        request = request.model_copy(
            update={
                "context": request.context.model_copy(
                    update={
                        "trigger": request.context.trigger.model_copy(
                            update={
                                "previous_evidence_handle": original,
                            }
                        ),
                    }
                )
            }
        )
    elif need == "original":
        request = request.model_copy(update={"document_read_evidence_handles": (original,)})
    elif need == "binding":
        exposure = exposure.model_copy(
            update={
                "evidence": (
                    exposure.evidence[0].model_copy(
                        update={
                            "bound_object_ids": (atlas.object_id, boreal.object_id),
                        }
                    ),
                    exposure.evidence[1],
                )
            }
        )
    else:
        activation = InvestigationActivation(records=(_inquiry(boreal, second),))
    expected = (
        first.content
        if need == "binding"
        else activation.records[0].question
        if need == "inquiry"
        else second.content
    )
    assert runtime._state_history_query(request, exposure, boreal, activation) == expected
    # Boreal's original/question is never injected into Atlas's history query.
    assert runtime._state_history_query(request, exposure, atlas, activation) == first.content


def test_company_fallback_keeps_batch_wide_history_need():
    _, request, state, original, _ = _repair_case()
    target = state.object_state_snapshot.targets[1]
    request = request.model_copy(
        update={
            "document_read_evidence_handles": (original,),
            "config": request.config.model_copy(
                update={
                    "company_state_owner_object_id": target.object_id,
                }
            ),
        }
    )
    assert runtime._state_history_query(
        request,
        state.exposure,
        target,
        InvestigationActivation(),
    ) == " ".join(item.content for item in state.context.visible_evidence)


def test_changed_original_reselects_only_its_owner_history(monkeypatch):
    _, request, state, _, _ = _repair_case()
    evidence = state.context.visible_evidence
    request = request.model_copy(
        update={
            "context": request.context.model_copy(
                update={
                    "trigger": request.context.trigger.model_copy(
                        update={
                            "evidence_handles": tuple(item.handle for item in evidence),
                        }
                    ),
                }
            )
        }
    )
    targets = tuple(
        target.model_copy(
            update={
                "current": target.current.model_copy(
                    update={
                        "state_version": 3,
                        "summary": f"{target.object_id} delivery is complete.",
                    }
                )
            }
        )
        for target in state.object_state_snapshot.targets
    )
    snapshot = state.object_state_snapshot.model_copy(update={"targets": targets})
    state = replace(state, object_state_snapshot=snapshot)
    reads, selections = [], []
    select = runtime._select_prepared_state_history

    def load(*args):
        current = args[-1]
        reads.append(current.object_id)
        return (
            current.model_copy(
                update={
                    "state_version": 1,
                    "summary": f"{current.object_id} ceramic approval blocked delivery.",
                }
            ),
        )

    def counted(**kwargs):
        selections.append(kwargs["object_id"])
        return select(**kwargs)

    monkeypatch.setattr(runtime, "_select_prepared_state_history", counted)
    store = SimpleNamespace(load_history=load)
    first = runtime._select_object_state_history(
        request,
        state.exposure,
        InvestigationActivation(),
        snapshot,
        store,
        preparation_state=state,
    )
    assert len(first.history_windows) == 2
    assert reads == selections == [target.object_id for target in targets]
    changed = request.model_copy(
        update={
            "context": request.context.model_copy(
                update={
                    "visible_evidence": (
                        evidence[0],
                        evidence[1].model_copy(
                            update={
                                "content": "Boreal ceramic approval still blocks delivery.",
                            }
                        ),
                    ),
                }
            )
        }
    )
    actual = runtime._select_object_state_history(
        changed,
        state.exposure,
        InvestigationActivation(),
        snapshot,
        store,
        preparation_state=state,
    )
    assert reads == [target.object_id for target in targets]
    assert selections == [targets[0].object_id, targets[1].object_id, targets[1].object_id]
    assert actual == runtime._select_object_state_history(
        changed,
        state.exposure,
        InvestigationActivation(),
        snapshot,
        store,
    )
