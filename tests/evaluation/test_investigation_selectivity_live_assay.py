from fyralis.foundation import HandleKind, RunHandle
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import (
    InvestigationDecision,
    InvestigationDisposition,
    InvestigationHandle,
    NoChange,
    RememberCall,
    SemanticFinalization,
    SemanticTurnResponse,
)
from scripts.run_investigation_selectivity_live_assay import _requests, _score


def test_live_assay_requests_are_current_contract_closed_and_bounded() -> None:
    requests = _requests()
    provider = CodexCliProvider(CodexCliConfig())

    assert tuple(case for case, _ in requests) == ("record", "case", "holding")
    assert len(requests[0][1].activated_investigations) == 0
    assert len(requests[1][1].activated_investigations) == 1
    assert len(requests[2][1].context.trigger.evidence_handles) == 2
    assert all(len(provider.render_prompt(request)) <= 60_000 for _, request in requests)


def test_live_assay_scores_only_record_case_and_multi_evidence_holding_shapes() -> None:
    record = SemanticTurnResponse(
        finalization=SemanticFinalization(no_change=NoChange(reason="Routine record only."))
    )
    case = SemanticTurnResponse(
        finalization=SemanticFinalization(
            investigation_decisions=(
                InvestigationDecision(
                    investigation=InvestigationHandle(token="case-investigation"),
                    disposition=InvestigationDisposition.KEEP_OPEN,
                    reason="The cause remains unresolved.",
                    evidence_handles=(RunHandle(kind=HandleKind.EVIDENCE, token="case-e1"),),
                    working_state="Another delay occurred without a stable cause.",
                    next_needed="Independent evidence identifying or disproving a shared blocker.",
                ),
            )
        )
    )
    holding = SemanticTurnResponse(
        finalization=SemanticFinalization(
            actions=(
                RememberCall(
                    statement=(
                        "Acme's expired API certificate blocks Atlas integration testing. "
                        "⟦holding-e1⟧ ⟦holding-e2⟧"
                    )
                ),
            ),
            investigation_decisions=(
                InvestigationDecision(
                    investigation=InvestigationHandle(token="holding-investigation"),
                    disposition=InvestigationDisposition.KEEP_OPEN,
                    reason="The narrow blocker is established but the broader recurrence is not.",
                    evidence_handles=(
                        RunHandle(kind=HandleKind.EVIDENCE, token="holding-e1"),
                        RunHandle(kind=HandleKind.EVIDENCE, token="holding-e2"),
                    ),
                    working_state="The current blocker is established; recurrence remains open.",
                    next_needed="Independent evidence showing whether the blocker recurs.",
                ),
            ),
        )
    )

    assert _score("record", record)["passed"]
    assert _score("case", case)["passed"]
    assert _score("holding", holding)["passed"]
