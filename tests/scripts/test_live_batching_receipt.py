from fyralis.evaluation import EvaluationOnlyModelAdapter
from fyralis.semantic_loop import (
    RememberCall,
    SemanticExecutionConfig,
    SemanticFinalization,
    SemanticTurnRequest,
    SemanticTurnResponse,
)
from scripts.run_live_batching_10x20 import (
    BATCH_COUNT,
    BATCH_SIZE,
    MAX_PROTOCOL_CORRECTIONS,
    MAX_SEARCH_ROUNDS,
    MAX_SEMANTIC_REPAIRS,
    PHYSICAL_CALL_LIMIT,
    SEARCH_MAX_CHARACTERS,
    SEARCH_MAX_RESULTS,
    SIGNAL_COUNT,
    _call_accounting,
    _run_assay,
    _strict_violations,
)


class CompleteBatchProvider:
    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        handles = request.context.trigger.evidence_handles
        assert len(handles) == BATCH_SIZE
        visible = {item.handle: item.content for item in request.context.visible_evidence}
        return SemanticTurnResponse(
            finalization=SemanticFinalization(
                actions=tuple(
                    RememberCall(statement=f"{visible[handle]} ⟦{handle.token}⟧")
                    for handle in handles
                )
            )
        )


def test_provider_free_live_receipt_path_audits_all_ten_batches() -> None:
    provider = EvaluationOnlyModelAdapter(
        CompleteBatchProvider(),
        physical_call_limit=PHYSICAL_CALL_LIMIT,
    )
    config = SemanticExecutionConfig(
        provider_id="provider-free-live-receipt-proof",
        model_version="complete-batch-fixture-v1",
        max_search_rounds=MAX_SEARCH_ROUNDS,
        search_max_results=SEARCH_MAX_RESULTS,
        search_max_characters=SEARCH_MAX_CHARACTERS,
        max_protocol_corrections=MAX_PROTOCOL_CORRECTIONS,
        max_semantic_repairs=MAX_SEMANTIC_REPAIRS,
        max_actions_per_finalization=BATCH_SIZE,
        max_evidence_references_per_finalization=BATCH_SIZE,
        max_basis_evidence_per_action=BATCH_SIZE,
    )

    result = _run_assay(provider, config)

    assert len(provider.records) == BATCH_COUNT
    assert _strict_violations(result, len(provider.records)) == []
    audit = result["semantic_audit"]
    assert audit["violations"] == []
    assert audit["summary"] == {
        "proposition_count": SIGNAL_COUNT,
        "action_count": SIGNAL_COUNT,
        "remember_action_count": SIGNAL_COUNT,
        "current_proposition_count": SIGNAL_COUNT,
        "distinct_basis_signal_count": SIGNAL_COUNT,
        "search_count": 0,
        "searches_with_new_handles": 0,
        "searches_with_new_handles_referenced_by_finalization": 0,
        "supersession_links": 0,
        "retirements": 0,
    }
    assert len(audit["propositions"]) == SIGNAL_COUNT
    assert len(audit["actions"]) == SIGNAL_COUNT
    accounting = _call_accounting(provider)
    assert accounting["semantic_request_characters"] > 0
    assert accounting["rendered_prompt_characters"] == accounting["semantic_request_characters"]
