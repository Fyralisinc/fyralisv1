import hashlib
import json
from pathlib import Path

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import (
    BeliefReconciliationOutput,
    InvestigateCall,
    InvestigationAssessment,
    ObjectLocalStateLifecycle,
    ReconciledBelief,
    ReconciledObject,
    SemanticToolName,
)
from scripts.run_mandatory_investigation_assay import (
    BENCHMARK,
    CASES,
    build_request,
    contract_perfect_output,
    load_cases,
    score_output,
    score_output_v2,
)

V2 = Path(__file__).resolve().parents[2] / "benchmarks/mandatory_investigation_v2"


def test_frozen_mandatory_investigation_fixture() -> None:
    manifest = json.loads((BENCHMARK / "manifest.json").read_text())
    cases = load_cases()

    assert len(cases) == 13
    assert sum(case["expected_assessment"] == "open" for case in cases) == 3
    assert sum(case["expected_assessment"] != "open" for case in cases) == 10
    for name, expected in manifest["files"].items():
        assert hashlib.sha256((BENCHMARK / name).read_bytes()).hexdigest() == expected
    assert Path(CASES).is_file()


def test_v2_preserves_v1_cases_and_freezes_only_scoring_rules() -> None:
    manifest = json.loads((V2 / "manifest.json").read_text())

    assert manifest["preserves_case_bytes_from"] == "mandatory-investigation-v1"
    assert hashlib.sha256(CASES.read_bytes()).hexdigest() == manifest["source_cases_sha256"]
    for name, expected in manifest["files"].items():
        assert hashlib.sha256((V2 / name).read_bytes()).hexdigest() == expected


def test_positive_cases_pin_exact_companyyear_long_documents() -> None:
    positives = tuple(case for case in load_cases() if case["expected_assessment"] == "open")

    assert [len(build_request(case).evidence[0].content) for case in positives] == [
        13_840,
        13_694,
        15_888,
    ]
    assert [case["content_sha256"] for case in positives] == [
        "070680531391cbdaf761f46bf895fe66106e8991b7000809fdcfe5328be993c7",
        "b408a687b1a060d72ff05b5ba322487a2b2fc6351e898505342f399df5503502",
        "d8e01248402f7d582a518a5be5f01e748b963598392383e2b1948498d4e2632e",
    ]


def test_contract_perfect_outputs_pass_all_cases() -> None:
    for case in load_cases():
        assert score_output(case, contract_perfect_output(case)) == (), case["case_id"]
        assert score_output_v2(case, contract_perfect_output(case)) == ("PREFERRED", ())


def test_v2_accepts_valid_negative_state_without_opening() -> None:
    case = load_cases()[6]
    request = build_request(case)
    output = BeliefReconciliationOutput(
        objects=(
            ReconciledObject(
                object=request.objects[0].object,
                beliefs=(
                    ReconciledBelief(
                        belief=None,

                        topic="production acceptance outcome",
                        lifecycle=ObjectLocalStateLifecycle.EPISODIC,
                        statement="Atlas passed the required production test.",
                        admission_path="direct_durable",
                        consequence="The authoritative acceptance outcome governs readiness.",
                        basis_evidence_handles=request.trigger_evidence_handles,
                    ),
                ),
            ),
        ),
        investigation_assessment=InvestigationAssessment(
            disposition="none",
            reason="The authoritative report resolves the question.",
        ),
    )

    assert score_output(case, output) == ("missing_no_change",)
    assert score_output_v2(case, output) == ("PREFERRED", ())


def test_v2_distinguishes_supported_secondary_priority() -> None:
    case = load_cases()[0]
    expected = contract_perfect_output(case)
    request = build_request(case)
    output = expected.model_copy(
        update={
            "open_investigations": (
                InvestigateCall(
                    focus_objects=(request.objects[0].object,),
                    question="Which dependency dates should govern Project BC87A6?",
                    materiality="The schedule conflict changes delivery coordination.",
                    resolution_need="A reconciled tracker naming the accepted dependency dates.",
                    seed_evidence_handles=request.trigger_evidence_handles,
                ),
            ),
        }
    )

    assert score_output_v2(case, output) == ("VALID_SECONDARY", ())


def test_v2_marks_search_as_incomplete_until_continuation() -> None:
    case = load_cases()[0]
    output = BeliefReconciliationOutput(
        search_questions=("Which authoritative acceptance result governs the dependency?",)
    )

    assert score_output_v2(case, output) == (
        "INCOMPLETE_SEARCH",
        ("search_continuation_required",),
    )


def test_every_case_offers_search_and_opening_but_requires_final_assessment() -> None:
    provider = CodexCliProvider(CodexCliConfig())

    for case in load_cases():
        request = build_request(case)
        assert SemanticToolName.SEARCH_MEMORY in request.allowed_tools
        assert SemanticToolName.OPEN_INVESTIGATION in request.allowed_tools
        assert request.remaining_search_rounds == 1
        variants = provider.render_belief_reconciliation_schema(request)["properties"]["response"][
            "anyOf"
        ]
        by_kind = {variant["properties"]["kind"]["const"]: variant for variant in variants}
        assert "investigation_assessment" in by_kind["finalize"]["required"]
        assert "investigation_assessment" not in by_kind["search"]["properties"]


def test_gate_rejects_opening_on_a_negative_case() -> None:
    case = load_cases()[3]
    request = build_request(case)
    output = contract_perfect_output(case).model_copy(
        update={
            "open_investigations": (
                InvestigateCall(
                    focus_objects=(request.objects[0].object,),
                    question="What routine status will Atlas report next?",
                    materiality="This merely repeats ordinary status monitoring.",
                    resolution_need="Another routine public status record.",
                    seed_evidence_handles=request.trigger_evidence_handles,
                ),
            ),
            "investigation_assessment": InvestigationAssessment(
                disposition="open",
                reason="Routine status creates an unnecessary question.",
            ),
        }
    )

    assert score_output(case, output)


def test_gate_rejects_missing_positive_opening() -> None:
    case = load_cases()[0]
    expected = contract_perfect_output(case)
    assert expected.investigation_assessment is not None
    output = expected.model_copy(
        update={
            "open_investigations": (),
            "investigation_assessment": expected.investigation_assessment.model_copy(
                update={"disposition": "none"}
            ),
        }
    )

    assert score_output(case, output)
