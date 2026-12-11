"""Release regression for a supported Dispatch finding beside an unavailable inquiry."""

import pytest

from fyralis.foundation import FrozenClock, RunId
from fyralis.providers import ScriptedProvider
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    AbstainCall,
    InvestigateCall,
    PostgresInvestigationStore,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticRunRequest,
    SemanticToolName,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryEpistemicForm,
    TrustedAdmission,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.investigations import (
    InvestigationOpenEffect,
    normalize_investigation_question,
)
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object


class InlineScript(ScriptedProvider):
    def supports_inline_search(self, request):
        return request.protocol_version == INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION

    def deliberate_with_search(self, request, execute_search, current_turn):
        return self.deliberate(request)


@pytest.mark.parametrize(
    ("unavailable", "include_finding"),
    [
        pytest.param("lookup_required", True, id="lookup_required"),
        pytest.param("opening_disabled", True, id="opening_disabled"),
        pytest.param("lookup_required", False, id="no_finding_to_keep"),
    ],
)
def test_valid_dispatch_finding_survives_unavailable_inquiry(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    memory_ledger,
    tenant,
    unavailable,
    include_finding,
):
    owner = principal(tenant)
    clock = FrozenClock(instant)
    shipment = register_object(
        object_registry, tenant, "Shipment W90 line 2", "shipment-w90-line-2"
    )
    source = commit_evidence(
        evidence_ledger,
        tenant,
        source="receiving-register",
        item="W90-line-2",
        content="Shipment W90 line 2 had 800 bags unloaded and 300 with signed acceptance.",
    )
    bind_objects(object_registry, source, (shipment,), owner)
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=clock)
    inquiries = PostgresInvestigationStore(connection_factory, clock=clock)
    states = PostgresObjectLocalStateStore(connection_factory, clock=clock)
    config = SemanticExecutionConfig(
        prompt_version=INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
        protocol_version=INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
        max_activated_investigations_per_run=0,
        max_new_investigations_per_run=1 if unavailable == "lookup_required" else 0,
    )

    def request(run_id):
        context = retrieval.bootstrap(
            tenant,
            owner,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=RunId(run_id),
                trigger_evidence_id=source.evidence_id,
            ),
        )
        return SemanticRunRequest(
            tenant_id=tenant,
            principal=owner,
            semantic_run_id=RunId(run_id),
            mode=RunMode.ASSIMILATE,
            context=context,
            config=config,
            capabilities=frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE}),
        )

    if unavailable == "lookup_required":
        previous = request("previous-dispatch-inquiry")
        journal.begin_or_load(previous)
        question = "Why is signed acceptance incomplete for shipment W90 line 2?"
        inquiries.apply_effects(
            tenant,
            previous.semantic_run_id,
            (
                InvestigationOpenEffect(
                    effect_ordinal=1,
                    question=question,
                    normalized_question=normalize_investigation_question(question),
                    materiality="The discrepancy prevents signed transfer reconciliation.",
                    resolution_need="Obtain signed acceptance for the unloaded bags.",
                    focus_object_ids=(shipment.object_id,),
                    seed_evidence_ids=(source.evidence_id,),
                ),
            ),
            (),
            max_open=10,
            inactivity_window=100,
            principal=owner,
            snapshot=previous.context.snapshot,
        )

    dispatch = request("dispatch-mixed-finalization")
    evidence_handle = dispatch.context.trigger.evidence_handles[0]
    shipment_handle = dispatch.context.resolved_objects[0].handle
    finding = "Shipment W90 line 2 had 800 bags unloaded and 300 with signed acceptance."
    calls = (
        UpdateObjectStateCall(
            object=shipment_handle,
            add=(
                StateEntryAdd(
                    dimension="receiving register",
                    statement=finding,
                    epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                    basis_evidence_handles=(evidence_handle,),
                ),
            ),
        ),
        InvestigateCall(
            focus_objects=(shipment_handle,),
            question="What explains the 500-bag signed acceptance gap for shipment W90 line 2?",
            materiality="The unmatched acceptance prevents signed reconciliation.",
            resolution_need="Reconcile the signed receiving record with the gate load.",
            seed_evidence_handles=(evidence_handle,),
        ),
    )
    response = SemanticTurnResponse(calls=calls if include_finding else calls[1:])
    provider = InlineScript(
        (
            response,
            SemanticTurnResponse(
                calls=(
                    AbstainCall(
                        reason="The required same-scope inquiry lookup is unavailable in this repair.",
                    ),
                )
            ),
        )
    )
    runtime = SemanticLoop(
        provider,
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        journal,
        inquiries,
        states,
    )
    # Native staged proposals use the preview boundary before durable admission.
    # Preview must agree with publishing and must never write a State version.
    preview_issues = runtime.validate_identity_proposal(dispatch, response)
    assert bool(preview_issues) is not include_finding
    assert states.load_version(tenant, owner, shipment.object_id, 1) is None
    result = runtime.run(dispatch)

    if not include_finding:
        assert result.disposition == SemanticDisposition.ABSTAINED_NO_WRITE
        assert states.load_version(tenant, owner, shipment.object_id, 1) is None
        assert inquiries.open_count(tenant, owner) == 1
        return

    assert result.disposition == SemanticDisposition.COMPLETED_WITH_WRITES, result
    assert result.semantic_calls == 1 and result.semantic_repairs == 0
    assert result.investigation_receipt is None
    (rejected,) = result.rejected_noncanonical_calls
    assert rejected.ordinal == 2 and rejected.tool == SemanticToolName.OPEN_INVESTIGATION
    assert rejected.error_code.startswith(
        "invalid_investigation_request"
        if unavailable == "lookup_required"
        else "semantic_tool_not_allowed"
    )
    stored = states.load_version(tenant, owner, shipment.object_id, 1)
    assert stored is not None
    (entry,) = stored.active_entries
    assert entry.statement == f"Attributed report: {finding}"
    assert entry.basis_evidence_ids == (source.evidence_id,)
    assert inquiries.open_count(tenant, owner) == int(unavailable == "lookup_required")
    assert runtime.run(dispatch) == result.model_copy(update={"replayed": True})
    assert len(provider.requests) == 1
