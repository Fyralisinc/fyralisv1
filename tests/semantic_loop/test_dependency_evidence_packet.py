"""Selected-entry evidence must survive actual serialization independently of write scope."""

import pytest

from fyralis.foundation import RunId
from fyralis.providers.codex_cli import _belief_reconciliation_payload, _provider_payload
from fyralis.providers.native_joint_wire import compact_initial_packet, compact_payload
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import RunCapability, RunMode, SemanticRunRequest, SemanticTurnRequest
from fyralis.semantic_loop.belief_reconciliation import reconciliation_request
from fyralis.semantic_loop.object_states import ObjectLocalStateSnapshot
from fyralis.semantic_loop.runtime import (
    _ExecutionState,
    _model_evidence_handles,
    _object_local_state_contexts,
    _object_state_target_handles,
)
from fyralis.semantic_loop.types import SemanticPhase, SemanticToolName
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.support.semantic_loop_runtime_state_entry_routing import _target


def test_empty_support_only_target_keeps_scope_in_first_model_packet(
    connection_factory, evidence_ledger, object_registry, tenant, instant
):
    retrieval = PostgresRetrieval(connection_factory)
    viewer = principal(tenant)
    obj = register_object(object_registry, tenant, "Project 00", "support-only-target")
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        source="decision",
        item="change",
        content="Project 00 launch moves to October 20.",
    )
    bind_objects(object_registry, trigger, (obj,), viewer)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("empty-support-only-packet"),
            trigger_evidence_id=trigger.evidence_id,
        ),
    )
    context = context.model_copy(
        update={
            "visible_evidence": tuple(
                item.model_copy(update={"signal_type": "issue_tracker.issue.fields.description"})
                for item in context.visible_evidence
            )
        }
    )
    target = _target(
        object_id=obj.object_id,
        canonical_name=obj.canonical_name,
        evidence_id=trigger.evidence_id,
        ordinal=0,
        instant=instant,
        write_scope="visible_support_only",
        synthesized=False,
    ).model_copy(update={"current": None})
    state = _ExecutionState(
        exposure=retrieval.expose(tenant, viewer, context),
        context=context,
        object_state_snapshot=ObjectLocalStateSnapshot(
            access_scope_digest=context.snapshot.access_scope_digest, targets=(target,)
        ),
    )
    req = SemanticRunRequest(
        tenant_id=tenant,
        semantic_run_id=context.snapshot.scope_id,
        principal=viewer,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.OBJECT_STATE}),
        context=context,
    )
    contexts = _object_local_state_contexts(req, state)
    assert len(contexts) == 1
    assert contexts[0].write_scope == "visible_support_only"
    assert contexts[0].entries == ()
    turn = SemanticTurnRequest(
        mode=req.mode,
        phase=SemanticPhase.INVESTIGATION,
        capabilities=req.capabilities,
        instructions="Maintain State.",
        context=context,
        model_evidence_handles=tuple(item.handle for item in context.visible_evidence),
        object_local_states=contexts,
        object_state_target_handles=_object_state_target_handles(req, state),
        allowed_tools=(SemanticToolName.UPDATE_OBJECT_STATE,),
        remaining_search_rounds=0,
    )
    projected = reconciliation_request(turn)
    assert projected.objects[0].write_scope == "visible_support_only"
    packet, _ = compact_initial_packet(
        compact_payload(_belief_reconciliation_payload(projected)), []
    )
    assert packet["objects"][0]["object"] == turn.object_state_target_handles[0].token
    assert packet["objects"][0]["write_scope"] == "visible_support_only"
    assert len(packet["objects"]) == 1


@pytest.mark.parametrize("scope", ["direct", "affected_existing", "visible_support_only"])
@pytest.mark.parametrize("basis_available", [True, False])
def test_selected_basis_reaches_provider_without_granting_writes(
    connection_factory, evidence_ledger, object_registry, tenant, instant, scope, basis_available
):
    retrieval = PostgresRetrieval(connection_factory)
    viewer = principal(tenant)
    obj = register_object(object_registry, tenant, "Project 00", "packet-object")
    policy = commit_evidence(
        evidence_ledger,
        tenant,
        source="policy",
        item="rule",
        content="Project 00 review must precede its launch by two days.",
    )
    change = commit_evidence(
        evidence_ledger,
        tenant,
        source="decision",
        item="change",
        content="Project 00 launch moves to October 20.",
    )
    for evidence in (policy, change):
        bind_objects(object_registry, evidence, (obj,), viewer)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("dependency-packet"),
            trigger_evidence_id=change.evidence_id,
        ),
    )
    assert any(e.source_item_key == "rule" for e in context.visible_evidence)
    if not basis_available:
        context = context.model_copy(
            update={
                "why_retrieved": (),
                "counterevidence_candidates": (),
                "evidence_candidates": (),
                "visible_evidence": tuple(
                    e for e in context.visible_evidence if e.source_item_key != "rule"
                ),
            }
        )
    target = _target(
        object_id=obj.object_id,
        canonical_name=obj.canonical_name,
        evidence_id=policy.evidence_id,
        ordinal=0,
        instant=instant,
        write_scope=scope,
        synthesized=False,
    )
    state = _ExecutionState(
        exposure=retrieval.expose(tenant, viewer, context),
        context=context,
        object_state_snapshot=ObjectLocalStateSnapshot(
            access_scope_digest=context.snapshot.access_scope_digest, targets=(target,)
        ),
    )
    req = SemanticRunRequest(
        tenant_id=tenant,
        semantic_run_id=context.snapshot.scope_id,
        principal=viewer,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.OBJECT_STATE}),
        context=context,
    )
    contexts = _object_local_state_contexts(req, state)
    assert contexts[0].write_scope == scope
    handles = _model_evidence_handles(
        req,
        context,
        (),
        required_handles=tuple(
            h
            for obj_state in contexts
            for entry in obj_state.entries
            for h in entry.supporting_evidence_handles
        ),
    )
    turn = SemanticTurnRequest(
        mode=req.mode,
        phase=SemanticPhase.INVESTIGATION,
        capabilities=req.capabilities,
        instructions="Maintain State.",
        context=context,
        model_evidence_handles=handles,
        object_local_states=contexts,
        object_state_target_handles=_object_state_target_handles(req, state),
        allowed_tools=(SemanticToolName.UPDATE_OBJECT_STATE,),
        remaining_search_rounds=0,
    )
    packet = _provider_payload(turn)
    assert {e["source_item_key"] for e in packet["record_catalog"]["evidence"]} == (
        {"rule", "change"} if basis_available else {"change"}
    )
