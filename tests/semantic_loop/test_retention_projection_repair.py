"""Retention reuses the raw State view, never an already compacted repair projection."""

import copy
from datetime import UTC, datetime

from fyralis.foundation import EvidenceId, HandleKind, ObjectId, PrincipalContext
from fyralis.retrieval import CanonicalExposure, ContextObject, ExposedEvidence, ExposedObject
from fyralis.retrieval.types import make_run_handle
from fyralis.semantic_loop import (
    RunCapability,
    RunMode,
    SemanticLoop,
    SemanticRunRequest,
    StateEntryAdd,
    StateEntryKeep,
    UpdateObjectStateCall,
    runtime,
)
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateSnapshot,
    render_object_local_state_entries,
)
from fyralis.semantic_loop.runtime import _ExecutionState, _repair_needed_for_issues
from fyralis.semantic_loop.types import SemanticPhase, SemanticToolName
from tests.support.providers_native_belief_search import native_turn
from tests.support.semantic_loop_runtime_state_entry_routing import _target


def _repair_case():
    base = native_turn().context
    snapshot, tenant = base.snapshot, base.tenant_id
    owners = (ObjectId("atlas"), ObjectId("boreal"), ObjectId("dara"))
    handles = {
        owner: make_run_handle(tenant, snapshot, HandleKind.OBJECT, str(owner)) for owner in owners
    }
    sources = (EvidenceId("atlas-change"), EvidenceId("boreal-original"))
    evidence_handles = tuple(
        make_run_handle(tenant, snapshot, HandleKind.EVIDENCE, str(source)) for source in sources
    )
    original = base.visible_evidence[0]
    evidence = (
        original.model_copy(
            update={
                "handle": evidence_handles[0],
                "content": "Atlas approval remains pending.",
                "bound_object_handles": (handles[owners[0]],),
            }
        ),
        original.model_copy(
            update={
                "handle": evidence_handles[1],
                "content": "Dara reviewed Boreal approval.",
                "source_locator": "synthetic://boreal/original",
                "bound_object_handles": (handles[owners[1]], handles[owners[2]]),
            }
        ),
    )
    context = base.model_copy(
        update={
            "trigger": base.trigger.model_copy(
                update={
                    "evidence_handle": evidence_handles[0],
                    "evidence_handles": (evidence_handles[0],),
                }
            ),
            "visible_evidence": evidence,
            "resolved_objects": tuple(
                ContextObject(
                    handle=handles[owner],
                    kind="person" if i == 2 else "project",
                    canonical_name=("Atlas", "Boreal", "Dara")[i],
                )
                for i, owner in enumerate(owners)
            ),
            "why_retrieved": (),
        }
    )
    targets = tuple(
        _target(
            object_id=owner,
            canonical_name=("Atlas", "Boreal")[i],
            evidence_id=sources[i],
            ordinal=i,
            instant=datetime(2026, 9, 1, tzinfo=UTC),
            write_scope="direct",
            synthesized=False,
        )
        for i, owner in enumerate(owners[:2])
    )
    targets = tuple(
        target.model_copy(
            update={
                "current": target.current.model_copy(
                    update={
                        "active_entries": (
                            target.current.active_entries[0].model_copy(
                                update={
                                    "dimension": "Approval status",
                                    "statement": "Approval remains pending.",
                                }
                            ),
                        ),
                        "summary": render_object_local_state_entries(
                            (
                                target.current.active_entries[0].model_copy(
                                    update={
                                        "dimension": "Approval status",
                                        "statement": "Approval remains pending.",
                                    }
                                ),
                            )
                        ),
                    }
                ),
            }
        )
        for target in targets
    )
    invalid = UpdateObjectStateCall(
        object=handles[owners[0]],
        add=(
            StateEntryAdd(
                dimension="Approval",
                statement="Atlas is approved.",
                basis_evidence_handles=(evidence_handles[0],),
            ),
        ),
    )
    sibling = UpdateObjectStateCall(
        object=handles[owners[1]],
        keep=(
            StateEntryKeep(
                entry=targets[1].current.active_entries[0].handle,
                reason="Boreal remains pending.",
            ),
        ),
    )
    pending = _repair_needed_for_issues(
        (invalid, sibling),
        [(1, "attribution_requires:" + handles[owners[2]].token)],
        (SemanticToolName.UPDATE_OBJECT_STATE, SemanticToolName.ABSTAIN),
    ).pending
    state = _ExecutionState(
        exposure=CanonicalExposure(
            snapshot=snapshot,
            evidence=tuple(
                ExposedEvidence(
                    handle=evidence_handles[i],
                    evidence_id=source,
                    bound_object_ids=(owners[0],) if i == 0 else owners[1:],
                )
                for i, source in enumerate(sources)
            ),
            objects=tuple(
                ExposedObject(handle=handle, object_id=owner) for owner, handle in handles.items()
            ),
            propositions=(),
        ),
        context=context,
        object_state_snapshot=ObjectLocalStateSnapshot(
            access_scope_digest=snapshot.access_scope_digest,
            targets=targets,
        ),
        pending_repair=pending,
    )
    request = SemanticRunRequest(
        tenant_id=tenant,
        semantic_run_id=snapshot.scope_id,
        principal=PrincipalContext(tenant_id=tenant, principal_id="reader", policy_version=1),
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.OBJECT_STATE}),
        context=context,
    )
    loop = object.__new__(SemanticLoop)
    loop._investigation_store = None
    return loop, request, state, evidence_handles[1], handles[owners[1]]


def _reference_retention_loop(loop, request, state):
    for _ in range(4):
        turn = loop._turn_request(request, state)
        retained = tuple(
            dict.fromkeys(
                (
                    *request.retained_state_entry_handles,
                    *(entry.entry for owner in turn.object_local_states for entry in owner.entries),
                )
            )
        )
        if retained == request.retained_state_entry_handles:
            return request, turn
        request = request.model_copy(update={"retained_state_entry_handles": retained})
    raise AssertionError("reference retention did not settle")


def test_retention_reuses_raw_view_without_losing_compacted_repair_diagnostic_evidence(monkeypatch):
    loop, request, state, diagnostic_basis, sibling_owner = _repair_case()
    expected_request, expected_turn = _reference_retention_loop(loop, request, copy.deepcopy(state))
    assert expected_turn.phase == SemanticPhase.SEMANTIC_REPAIR
    assert sibling_owner not in {owner.object_handle for owner in expected_turn.object_local_states}
    assert diagnostic_basis in expected_turn.model_evidence_handles
    assert diagnostic_basis in {item.handle for item in expected_turn.context.visible_evidence}
    assert expected_turn.repair_scope.frozen_siblings == state.pending_repair.scope.frozen_siblings

    projections = []
    project = runtime._object_local_state_contexts

    def counted(*args):
        projections.append(True)
        return project(*args)

    monkeypatch.setattr(runtime, "_object_local_state_contexts", counted)
    actual = loop._identity_turn(request, copy.deepcopy(state))
    assert actual == (expected_request, expected_turn)
    assert len(projections) == 1

    # A faulty handoff of already compacted views loses the sibling's original,
    # which the diagnostic needs even though its State write is frozen.
    broken = loop._turn_request(
        expected_request,
        copy.deepcopy(state),
        object_local_states=expected_turn.object_local_states,
    )
    assert diagnostic_basis not in broken.model_evidence_handles
    assert broken != expected_turn


def test_identity_retention_updates_bookkeeping_without_rendering_turn_again(monkeypatch):
    loop, request, state, _, _ = _repair_case()
    expected = _reference_retention_loop(loop, request, copy.deepcopy(state))
    render, calls = loop._turn_request, []

    def counted(*args, **kwargs):
        calls.append(True)
        return render(*args, **kwargs)

    monkeypatch.setattr(loop, "_turn_request", counted)
    actual = loop._identity_turn(request, copy.deepcopy(state))
    assert actual == expected
    assert actual[0].retained_state_entry_handles
    assert calls == [True]
