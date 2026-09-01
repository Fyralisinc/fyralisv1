from fyralis.semantic_loop import BeliefReconciliationOutput
from scripts.run_long_plan_investigation_assay import (
    CONTENT_SHA256,
    EVIDENCE,
    build_request,
    contract_perfect_output,
    score_output,
)


def test_exact_long_plan_contract_perfect_state_and_investigation() -> None:
    request = build_request()

    assert len(request.evidence[0].content) == 13_840
    assert CONTENT_SHA256 == "070680531391cbdaf761f46bf895fe66106e8991b7000809fdcfe5328be993c7"
    assert request.trigger_evidence_handles == (EVIDENCE,)
    assert score_output(contract_perfect_output()) == ()


def test_long_plan_gate_rejects_missing_investigation() -> None:
    expected = contract_perfect_output()
    assert expected.investigation_assessment is not None
    without_investigation = expected.model_copy(
        update={
            "open_investigations": (),
            "investigation_assessment": expected.investigation_assessment.model_copy(
                update={"disposition": "none"}
            ),
        }
    )

    assert "tools" in score_output(without_investigation)


def test_long_plan_gate_rejects_missing_state() -> None:
    expected = contract_perfect_output()
    without_state = expected.model_copy(update={"objects": ()})

    assert score_output(without_state)


def test_long_plan_gate_rejects_no_change_only() -> None:
    no_change = BeliefReconciliationOutput(no_change_evidence_handles=(EVIDENCE,))

    assert score_output(no_change)
