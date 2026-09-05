import json
from pathlib import Path

import pytest

from fyralis.evaluation import (
    observations_from_persisted_attempts,
    observe_repair_drift,
    summarize_repair_drift,
)
from fyralis.foundation import HandleKind, RunHandle
from fyralis.semantic_loop import (
    NoChangeCall,
    RememberCall,
    SemanticFinalization,
    SemanticTurnResponse,
    StateEntryAdd,
    UpdateObjectStateCall,
)

FIXTURE = (
    Path(__file__).parents[1]
    / "semantic_loop"
    / "fixtures"
    / "companyyear_v6_pronoun_six_action.json"
)


def test_legacy_summary_receipts_are_reported_as_incompatible_not_upgraded() -> None:
    response = {
        "calls": [{"tool": "update_object_state", "object": "old-object", "summary": "Old state"}]
    }
    attempts = (
        {"attempt_number": 1, "error_code": "repair", "response_json": response},
        {"attempt_number": 2, "response_json": response},
    )
    with pytest.warns(RuntimeWarning, match="pinned runtime"):
        assert observations_from_persisted_attempts(attempts) == ()


def _observed_response() -> SemanticTurnResponse:
    payload = json.loads(FIXTURE.read_text())
    return SemanticTurnResponse.model_validate_json(json.dumps(payload["response_json"]))


def _repair(action_count: int, *, preserve_multi: bool = False) -> SemanticTurnResponse:
    tokens = (
        "h_52ea91b4273e7e7d0f0bc758",
        "h_69f49f821fa93f24ce5b1485",
        "h_f64249f956b43addb0060882",
        "h_7bdefc02f8279c15196f723e",
        "h_653a10bd89b2aa0ca1468ea4",
        "h_bc7b931e4ca3c505c50fd4bb",
        "h_f48eb3d8b1348b59aae70edc",
        "h_30624bc44888b60893d88704",
        "h_882f07a0c49f27fb71d18372",
        "h_e009a8dd7fee5b2c58d751bd",
    )
    actions = []
    for ordinal in range(action_count):
        citations = [tokens[ordinal % len(tokens)]]
        if preserve_multi and ordinal == 4:
            citations = list(tokens[4:8])
        elif preserve_multi and ordinal == 5:
            citations = list(tokens[8:10])
        markers = " ".join(f"⟦{token}⟧" for token in citations)
        actions.append(RememberCall(statement=f"Repaired statement {ordinal + 1}. {markers}"))
    return SemanticTurnResponse(finalization=SemanticFinalization(actions=tuple(actions)))


def test_observed_companyyear_repair_drift_is_measured_without_meanings() -> None:
    rejected = _observed_response()
    repaired = _repair(19)
    triggers = {
        "h_52ea91b4273e7e7d0f0bc758",
        "h_69f49f821fa93f24ce5b1485",
        "h_f64249f956b43addb0060882",
        "h_7bdefc02f8279c15196f723e",
        "h_653a10bd89b2aa0ca1468ea4",
        "h_bc7b931e4ca3c505c50fd4bb",
        "h_f48eb3d8b1348b59aae70edc",
        "h_30624bc44888b60893d88704",
        "h_882f07a0c49f27fb71d18372",
        "h_e009a8dd7fee5b2c58d751bd",
    }

    observed = observe_repair_drift(
        rejected,
        repaired,
        error_code="unknown_object[its]",
        trigger_evidence_tokens=triggers,
    )

    assert observed.actions_before == 6
    assert observed.actions_after == 19
    assert observed.multi_evidence_actions_before == 2
    assert observed.multi_evidence_actions_after == 0
    assert observed.trigger_coverage_before == 10
    assert observed.trigger_coverage_after == 10
    assert not observed.topology_preserved
    assert "statement" not in observed.model_dump_json()
    assert summarize_repair_drift((observed,)) == {
        "observed_repairs": 1,
        "topology_preserved": 0,
        "topology_drifted": 1,
        "action_expansion_events": 1,
        "multi_evidence_loss_events": 1,
        "errors": {"unknown_object[its]": 1},
    }


def test_wording_only_repair_preserves_topology() -> None:
    rejected = _repair(6, preserve_multi=True)
    repaired = _repair(6, preserve_multi=True)

    observed = observe_repair_drift(
        rejected,
        repaired,
        error_code="unresolved_reference[its]",
    )

    assert observed.topology_preserved
    assert observed.actions_before == observed.actions_after == 6
    assert observed.multi_evidence_actions_before == observed.multi_evidence_actions_after == 2


def test_persisted_local_repair_is_scored_after_frozen_sibling_recombination() -> None:
    evidence = RunHandle(kind=HandleKind.EVIDENCE, token="evidence-one")
    atlas = RunHandle(kind=HandleKind.OBJECT, token="atlas-object")
    rejected = SemanticTurnResponse(
        calls=(
            RememberCall(statement="Atlas is approved. ⟦evidence-one⟧"),
            UpdateObjectStateCall(
                object=atlas,
                add=(
                    StateEntryAdd(

                        dimension="approval status",
                        statement="It remains approved. ⟦evidence-one⟧",
                        basis_evidence_handles=(evidence,),
                    ),
                ),
            ),
        )
    )
    repaired = SemanticTurnResponse(
        calls=(
            UpdateObjectStateCall(
                object=atlas,
                add=(
                    StateEntryAdd(

                        dimension="approval status",
                        statement="Atlas remains approved. ⟦evidence-one⟧",
                        basis_evidence_handles=(evidence,),
                    ),
                ),
            ),
        )
    )

    observations = observations_from_persisted_attempts(
        (
            {
                "attempt_number": 1,
                "error_code": "semantic_repair[2]|unresolved_reference[it]",
                "response_json": rejected.model_dump(mode="json"),
            },
            {
                "attempt_number": 2,
                "error_code": None,
                "response_json": repaired.model_dump(mode="json"),
            },
        )
    )

    assert len(observations) == 1
    assert observations[0].actions_before == observations[0].actions_after == 1
    assert observations[0].topology_preserved


def test_persisted_repairs_are_paired_only_within_their_semantic_run() -> None:
    rejected = _repair(2)
    repaired = _repair(1)
    unrelated = SemanticTurnResponse(calls=(NoChangeCall(reason="No source revision."),))

    observations = observations_from_persisted_attempts(
        (
            {
                "semantic_run_id": "assimilation-run",
                "attempt_number": 1,
                "error_code": "semantic_repair[1]|unresolved_reference[its]",
                "response_json": rejected.model_dump(mode="json"),
            },
            {
                "semantic_run_id": "source-reconciliation-run",
                "attempt_number": 1,
                "error_code": None,
                "response_json": unrelated.model_dump(mode="json"),
            },
            {
                "semantic_run_id": "assimilation-run",
                "attempt_number": 2,
                "error_code": None,
                "response_json": repaired.model_dump(mode="json"),
            },
        )
    )

    assert len(observations) == 1
    assert observations[0].topology_preserved
