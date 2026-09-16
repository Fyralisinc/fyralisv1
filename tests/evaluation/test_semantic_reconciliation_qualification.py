from pathlib import Path

from fyralis_evaluation.semantic_reconciliation import (
    SemanticReconciliationBenchmark,
    build_semantic_reconciliation_fixture,
    score_compilation,
    score_semantic_output,
)
from scripts.run_semantic_reconciliation_qualification import (
    CASE_COUNT,
    PHYSICAL_CALL_CAP,
    REPAIR_CASE_IDS,
    REPAIR_PHYSICAL_CALL_CAP,
    REPAIR_REPETITIONS,
    REPETITIONS,
    build_provider_free_receipt,
    round_trip_ideal_semantic_output,
)

ROOT = Path(__file__).resolve().parents[2] / "benchmarks" / "semantic_reconciliation_v6"


def test_every_declarative_ideal_is_reachable_through_exact_schema_and_parser() -> None:
    benchmark = SemanticReconciliationBenchmark.load(ROOT)

    for case in benchmark.cases:
        fixture = build_semantic_reconciliation_fixture(case)
        actual, wire, schema = round_trip_ideal_semantic_output(fixture)

        assert score_semantic_output(fixture, actual)["passed"], case.case_id
        assert score_compilation(fixture, actual)["passed"], case.case_id
        assert wire["response"]["kind"] == "finalize"
        issued = {
            belief.belief.token for item in fixture.request.objects for belief in item.beliefs
        }
        decided: list[str] = []
        for item in wire["response"]["objects"]:
            for belief in item["beliefs"]:
                assert "lifecycle" not in belief
                assert belief["decision"] in {"current", "unaffected"}
                if belief["belief"] is not None:
                    decided.append(belief["belief"])
                if belief["decision"] == "unaffected":
                    assert belief == {
                        "belief": belief["belief"],
                        "decision": "unaffected",
                        "stable_question": None,
                        "current_answer": None,
                        "retains_existing_meaning": False,
                        "admission_path": None,
                        "consequence": None,
                        "basis_evidence_handles": [],
                    }
                if belief["belief"] is not None and case.case_id in {
                    "SR07_INDEPENDENT_SUPPORT",
                    "SR13_RESTRICTED_INDEPENDENT_SUPPORT",
                }:
                    assert belief["decision"] == "current"
                    assert belief["current_answer"] is None
            decided.extend(removal["belief"] for removal in item["remove"])
        assert sorted(decided) == sorted(issued), case.case_id
        assert len(decided) == len(set(decided)), case.case_id
        assert schema["additionalProperties"] is False


def test_provider_free_receipt_splits_transport_semantics_and_compilation() -> None:
    receipt, prompts = build_provider_free_receipt()

    assert receipt["passed"] is True
    assert receipt["executed_provider_calls"] == 0
    assert receipt["transport_passed_cases"] == CASE_COUNT == 18
    assert receipt["semantic_passed_cases"] == CASE_COUNT
    assert receipt["compiler_passed_cases"] == CASE_COUNT
    assert receipt["physical_call_cap_if_live"] == PHYSICAL_CALL_CAP == CASE_COUNT * REPETITIONS
    assert receipt["repair_case_ids"] == list(REPAIR_CASE_IDS)
    assert receipt["repair_repetitions_if_live"] == REPAIR_REPETITIONS == 3
    assert receipt["repair_physical_call_cap_if_live"] == REPAIR_PHYSICAL_CALL_CAP == 6
    assert len(prompts) == CASE_COUNT
