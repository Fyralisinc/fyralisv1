"""Exact lookup intent must survive a saturated global State route selectively."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from fyralis.foundation import EvidenceId, HandleKind, ObjectId, PrincipalContext
from fyralis.providers.codex_cli import _native_joint_payload
from fyralis.retrieval import (
    CanonicalExposure,
    ContextObject,
    ExposedEvidence,
    ExposedObject,
    make_run_handle,
)
from fyralis.semantic_loop import RunCapability, RunMode, SemanticRunRequest, reconciliation_request
from fyralis.semantic_loop.belief_reconciliation import (
    JointResponsePathError,
    resolve_initial_state,
)
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateSnapshot,
    object_local_state_active_entry_set_digest,
)
from fyralis.semantic_loop.runtime import _ExecutionState, _object_local_state_contexts
from tests.semantic_loop.test_state_entry_routing import _candidate
from tests.support.providers_native_belief_search import native_turn
from tests.support.semantic_loop_runtime_state_entry_routing import _target


def read_case(*, oversized=False, empty=False, target_override=None):
    turn = native_turn()
    snapshot = turn.context.snapshot
    tenant = turn.context.tenant_id
    target_id = ObjectId("testnet") if target_override is None else target_override.object_id
    protected_id = ObjectId("protected")
    source_id = EvidenceId("source")
    source_handle = make_run_handle(tenant, snapshot, HandleKind.EVIDENCE, str(source_id))
    handles = {
        oid: make_run_handle(tenant, snapshot, HandleKind.OBJECT, str(oid))
        for oid in (target_id, protected_id)
    }
    source = turn.context.visible_evidence[0].model_copy(
        update={
            "handle": source_handle,
            "content": "The fullnode seems down; incident recovery is unknown.",
            "bound_object_handles": (handles[protected_id],),
        }
    )
    context = turn.context.model_copy(
        update={
            "visible_evidence": (source,),
            "trigger": turn.context.trigger.model_copy(
                update={"evidence_handle": source_handle, "evidence_handles": (source_handle,)}
            ),
            "resolved_objects": tuple(
                ContextObject(
                    handle=h,
                    kind="system",
                    canonical_name="Testnet III" if oid == target_id else "Protected",
                )
                for oid, h in handles.items()
            ),
        }
    )
    target = _target(
        object_id=target_id,
        canonical_name="Testnet III",
        evidence_id=source_id,
        ordinal=0,
        instant=datetime(2026, 9, 1, tzinfo=UTC),
        write_scope="direct",
        synthesized=False,
    )
    entries = tuple(
        _candidate(
            f"read-{n:03}",
            owner=str(target_id),
            dimension=f"Fullnode incident {n}",
            statement=("Fullnode incident pending. " * (400 if oversized else 12)),
        ).entry
        for n in range(40)
    )
    if empty:
        target = target.model_copy(update={"current": None})
    elif target_override is not None:
        target = target_override
    else:
        target = target.model_copy(
            update={
                "current": target.current.model_copy(
                    update={
                        "active_entries": entries,
                        "active_entry_version_ids": tuple(e.entry_version_id for e in entries),
                        "active_entry_set_digest": object_local_state_active_entry_set_digest(
                            tuple(e.entry_version_id for e in entries)
                        ),
                    }
                )
            }
        )
    protected = _target(
        object_id=protected_id,
        canonical_name="Protected",
        evidence_id=source_id,
        ordinal=99,
        instant=datetime(2026, 9, 1, tzinfo=UTC),
        write_scope="direct",
        synthesized=True,
    )
    protected_entry = protected.current.active_entries[0].model_copy(
        update={"statement": "Protected governing input. " * 400}
    )
    protected = protected.model_copy(
        update={
            "current": protected.current.model_copy(update={"active_entries": (protected_entry,)})
        }
    )
    exposure = CanonicalExposure(
        snapshot=snapshot,
        evidence=(
            ExposedEvidence(
                handle=source_handle, evidence_id=source_id, bound_object_ids=(protected_id,)
            ),
        ),
        objects=tuple(ExposedObject(handle=h, object_id=oid) for oid, h in handles.items()),
        propositions=(),
    )
    request = SemanticRunRequest(
        tenant_id=tenant,
        semantic_run_id=snapshot.scope_id,
        principal=PrincipalContext(tenant_id=tenant, principal_id="viewer", policy_version=1),
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.OBJECT_STATE}),
        context=context,
        direct_state_object_ids=(target_id, protected_id),
    )
    state = _ExecutionState(
        exposure=exposure,
        context=context,
        object_state_snapshot=ObjectLocalStateSnapshot(
            access_scope_digest=snapshot.access_scope_digest, targets=(target, protected)
        ),
    )
    return turn, request, state, target, handles


def test_explicit_read_survives_protected_overflow_and_repeats_without_growth():
    turn, request, state, target, handles = read_case()
    before = _object_local_state_contexts(request, state)
    assert all(o.object_handle != handles[target.object_id] for o in before)
    source_id = state.exposure.evidence[0].evidence_id
    request = request.model_copy(update={"state_read_selections": ((source_id, target.object_id),)})
    contexts = _object_local_state_contexts(request, state)
    selected = next(o for o in contexts if o.object_handle == handles[target.object_id])
    assert 0 < len(selected.entries) < 40
    assert len(selected.entries) <= 32
    assert sum(len(e.dimension or "") + len(e.statement) for e in selected.entries) <= 8000
    assert selected.state_entry_count == 40
    protected = next(o for o in contexts if o.object_handle != handles[target.object_id])
    assert len(protected.entries) == 1 and len(protected.entries[0].statement) > 8000
    retained = request.model_copy(
        update={"retained_state_entry_handles": tuple(e.entry for o in contexts for e in o.entries)}
    )
    assert _object_local_state_contexts(retained, state) == contexts
    current = turn.model_copy(
        update={
            "context": request.context,
            "object_state_target_handles": tuple(handles.values()),
            "object_local_states": contexts,
            "model_evidence_handles": request.context.trigger.evidence_handles,
        }
    )
    payload = _native_joint_payload(reconciliation_request(current, identity_pending=True))
    row = next(o for o in payload["objects"] if o["object"] == handles[target.object_id].token)
    assert row["state_read"] == {
        "status": "nonempty",
        "total_entries": 40,
        "selected_entries": len(selected.entries),
        "complete": False,
    }


@pytest.mark.parametrize("empty", [False, True])
def test_explicit_zero_detail_read_distinguishes_nonempty_and_empty_owner(empty):
    turn, request, state, target, handles = read_case(oversized=True, empty=empty)
    request = request.model_copy(
        update={
            "state_read_selections": ((state.exposure.evidence[0].evidence_id, target.object_id),)
        }
    )
    contexts = _object_local_state_contexts(request, state)
    owner = next(o for o in contexts if o.object_handle == handles[target.object_id])
    assert owner.entries == () and owner.state_entry_count == (0 if empty else 40)
    current = turn.model_copy(
        update={
            "context": request.context,
            "object_state_target_handles": tuple(handles.values()),
            "object_local_states": contexts,
            "model_evidence_handles": request.context.trigger.evidence_handles,
        }
    )
    payload = _native_joint_payload(reconciliation_request(current, identity_pending=True))
    row = next(o for o in payload["objects"] if o["object"] == handles[target.object_id].token)
    assert row["state_read"] == {
        "status": "empty" if empty else "nonempty",
        "total_entries": 0 if empty else 40,
        "selected_entries": 0,
        "complete": empty,
    }


def test_read_selections_require_issued_sources_and_direct_authorized_roots():
    _, request, state, target, _ = read_case()
    pair = (state.exposure.evidence[0].evidence_id, target.object_id)
    for pairs in (
        (pair, pair),
        ((EvidenceId("unissued"), target.object_id),),
        ((pair[0], ObjectId("unissued")),),
    ):
        changed = request.model_copy(update={"state_read_selections": pairs})
        with pytest.raises(ValidationError, match="State read selections"):
            SemanticRunRequest.model_validate_json(changed.model_dump_json())


def test_catalog_only_owner_feedback_is_distinct_from_unknown_or_local_creation():
    turn, request, _, target, handles = read_case()
    current = turn.model_copy(
        update={
            "context": request.context,
            "object_state_target_handles": (handles[ObjectId("protected")],),
            "object_local_states": (),
            "model_evidence_handles": request.context.trigger.evidence_handles,
        }
    )
    payload = {
        "response": {
            "objects": [{"object": handles[target.object_id].token, "beliefs": [], "remove": []}],
            "open_investigations": [],
        }
    }
    with pytest.raises(JointResponsePathError, match=r"Existing Object reference.*lookup_objects"):
        resolve_initial_state(payload, {"local_to_object_ids": {}}, current)
    payload["response"]["objects"][0]["object"] = "unknown-owner"
    with pytest.raises(JointResponsePathError, match="accepted new Object"):
        resolve_initial_state(payload, {"local_to_object_ids": {}}, current)


def test_read_router_reuses_exact_material_and_invalidates_only_changed_inputs(monkeypatch):
    import fyralis.semantic_loop.runtime as runtime
    import fyralis.semantic_loop.state_entry_routing as routing

    _, request, state, target, _ = read_case()
    source_id = state.exposure.evidence[0].evidence_id
    requested = request.model_copy(
        update={"state_read_selections": ((source_id, target.object_id),)}
    )
    original = routing._score_active_state_entries
    work = []

    def counted(candidates, **options):
        work.append((len(candidates), bool(options.get("requested_owner_scopes"))))
        return original(candidates, **options)

    monkeypatch.setattr(runtime, "_score_active_state_entries", counted)
    monkeypatch.setattr(routing, "_score_active_state_entries", counted)
    _object_local_state_contexts(request, state)
    assert len(work) == 1  # Baseline/retained packing share one relevance computation.
    first = _object_local_state_contexts(requested, state)
    assert len(work) == 3  # One focused read and one shared ordinary score.
    assert _object_local_state_contexts(requested, state) == first
    assert len(work) == 4  # Focused routing is reused; ordinary scores stay fresh per call.
    retained = requested.model_copy(
        update={"retained_state_entry_handles": tuple(e.entry for o in first for e in o.entries)}
    )
    assert _object_local_state_contexts(retained, state) == first
    assert len(work) == 5
    source = state.context.visible_evidence[0]
    changed_context = state.context.model_copy(
        update={
            "visible_evidence": (
                source.model_copy(update={"content": "Incident recovery is still unknown."}),
            )
        }
    )
    state.context = changed_context
    requested = requested.model_copy(update={"context": changed_context})
    _object_local_state_contexts(requested, state)
    assert len(work) == 7
    target = target.model_copy(update={"canonical_name": "Renamed Testnet"})
    changed_context = changed_context.model_copy(
        update={
            "resolved_objects": tuple(
                o.model_copy(update={"canonical_name": "Renamed Testnet"})
                if o.handle == state.exposure.objects[0].handle
                else o
                for o in changed_context.resolved_objects
            )
        }
    )
    state.context = changed_context
    requested = requested.model_copy(update={"context": changed_context})
    state.object_state_snapshot = state.object_state_snapshot.model_copy(
        update={"targets": (target, state.object_state_snapshot.targets[1])}
    )
    _object_local_state_contexts(requested, state)
    assert len(work) == 9
    old = target.current.active_entries[0]
    target = target.model_copy(
        update={
            "current": target.current.model_copy(
                update={
                    "active_entries": (
                        old.model_copy(update={"statement": "Changed material."}),
                        *target.current.active_entries[1:],
                    )
                }
            )
        }
    )
    state.object_state_snapshot = state.object_state_snapshot.model_copy(
        update={"targets": (target, state.object_state_snapshot.targets[1])}
    )
    _object_local_state_contexts(requested, state)
    assert len(work) == 11
    changed_intent = requested.model_copy(
        update={"state_read_selections": ((source_id, ObjectId("protected")),)}
    )
    _object_local_state_contexts(changed_intent, state)
    assert len(work) == 13
    empty = requested.model_copy(update={"state_read_selections": ()})
    _object_local_state_contexts(empty, state)
    assert len(work) == 14


def test_explicit_reads_share_one_allowance_across_requested_owners():
    _, request, state, target, _ = read_case()
    other = ObjectId("another-testnet")
    entries = tuple(
        _candidate(
            f"other-{n:03}",
            owner=str(other),
            dimension=f"Fullnode review {n}",
            statement="Fullnode review unknown. " * 12,
        ).entry
        for n in range(40)
    )
    extra = target.model_copy(
        update={
            "object_id": other,
            "canonical_name": "Another Testnet",
            "current": target.current.model_copy(
                update={"object_id": other, "active_entries": entries}
            ),
        }
    )
    state.object_state_snapshot = state.object_state_snapshot.model_copy(
        update={"targets": (*state.object_state_snapshot.targets, extra)}
    )
    selected = request.model_copy(
        update={
            "state_read_selections": (
                (state.exposure.evidence[0].evidence_id, target.object_id),
                (state.exposure.evidence[0].evidence_id, other),
            )
        }
    )
    contexts = _object_local_state_contexts(selected, state)
    requested_contexts = [o for o in contexts if o.state_entry_count is not None]
    assert len(requested_contexts) == 2
    assert all(owner.entries for owner in requested_contexts)
    assert 0 < sum(len(o.entries) for o in requested_contexts) <= 32
    assert (
        sum(
            len(e.dimension or "") + len(e.statement) for o in requested_contexts for e in o.entries
        )
        <= 8000
    )


@pytest.mark.parametrize("reverse", [False, True])
def test_requested_subject_survives_long_broad_company_accounts(reverse):
    _, request, state, target, _ = read_case()
    company_id = ObjectId("a-company")
    company_entries = tuple(
        _candidate(
            f"broad-{n:03}",
            owner=str(company_id),
            dimension="Fullnode incident recovery report",
            statement="The fullnode incident recovery is unknown. " * (80 if n < 2 else 10),
        ).entry
        for n in range(40)
    )
    company = target.model_copy(
        update={
            "object_id": company_id,
            "canonical_name": "Company",
            "current": target.current.model_copy(
                update={
                    "object_id": company_id,
                    "active_entries": company_entries,
                }
            ),
        }
    )
    state.object_state_snapshot = state.object_state_snapshot.model_copy(
        update={
            "targets": (*state.object_state_snapshot.targets, company),
        }
    )
    source = state.exposure.evidence[0].evidence_id
    intents = ((source, company_id), (source, target.object_id))
    if reverse:
        intents = tuple(reversed(intents))
    selected = request.model_copy(update={"state_read_selections": intents})
    contexts = _object_local_state_contexts(selected, state)
    requested = [owner for owner in contexts if owner.state_entry_count is not None]
    assert len(requested) == 2
    assert all(owner.entries for owner in requested)
    assert 0 < sum(len(owner.entries) for owner in requested) <= 32
    assert (
        sum(
            len(entry.dimension or "") + len(entry.statement)
            for owner in requested
            for entry in owner.entries
        )
        <= 8000
    )
    # A warm repeated read is exactly the same bounded selection, not progressive disclosure.
    assert _object_local_state_contexts(selected, state) == contexts


def test_explicit_legacy_read_is_orientation_never_empty_or_an_entry_upgrade():
    turn, request, state, target, handles = read_case()
    legacy = target.current.model_copy(
        update={
            "state_contract_version": 1,
            "summary": "Prior incident recovery remained unverified.",
            "active_entries": (),
            "active_entry_version_ids": (),
            "active_entry_set_digest": None,
        }
    )
    target = target.model_copy(update={"current": legacy})
    state.object_state_snapshot = state.object_state_snapshot.model_copy(
        update={
            "targets": (target, state.object_state_snapshot.targets[1]),
        }
    )
    selected = request.model_copy(
        update={
            "state_read_selections": ((state.exposure.evidence[0].evidence_id, target.object_id),),
        }
    )
    contexts = _object_local_state_contexts(selected, state)
    owner = next(o for o in contexts if o.object_handle == handles[target.object_id])
    assert owner.entries == ()
    assert owner.legacy_orientation == legacy.summary
    current = turn.model_copy(
        update={
            "context": request.context,
            "object_state_target_handles": tuple(handles.values()),
            "object_local_states": contexts,
            "model_evidence_handles": request.context.trigger.evidence_handles,
        }
    )
    payload = _native_joint_payload(reconciliation_request(current, identity_pending=True))
    row = next(o for o in payload["objects"] if o["object"] == handles[target.object_id].token)
    assert row["state_read"]["status"] == "legacy"
    assert row["state_read"]["total_entries"] is None
    assert row["state_read"]["selected_entries"] == 0
    assert not row["state_read"]["complete"]
    assert row["legacy_orientation"] == legacy.summary
    assert row["current_beliefs"] == []
    # Ordinary projection is unchanged unless an explicit lookup requested this owner.
    old = current.model_copy(
        update={"object_local_states": _object_local_state_contexts(request, state)}
    )
    old_payload = _native_joint_payload(reconciliation_request(old, identity_pending=True))
    assert all("legacy_orientation" not in o for o in old_payload["objects"])
