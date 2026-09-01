import json
from pathlib import Path

import pytest

from fyralis.evaluation.scientific_learning import (
    ScientificLearningObservation,
    classify_scientific_learning_result,
    file_sha256,
    load_scientific_learning_cases,
    score_scientific_learning,
)

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "benchmarks" / "scientific_learning_v1" / "cases.jsonl"
MANIFEST = ROOT / "benchmarks" / "scientific_learning_v1" / "manifest.json"


def test_scientific_learning_benchmark_perfect_control_passes_all_families() -> None:
    cases = load_scientific_learning_cases(CASES)
    observations = tuple(
        ScientificLearningObservation(
            case_id=case.case_id,
            outcome=case.expected_outcome,
            search_count=case.expected_search_min,
            independent_support_count=case.min_support,
            non_support_count=int(case.requires_non_support),
        )
        for case in cases
    )

    report = score_scientific_learning(cases, observations)

    assert report.passed
    assert report.exact_outcome_ppm == 1_000_000
    assert report.search_discipline_ppm == 1_000_000
    assert report.support_rule_ppm == 1_000_000
    assert report.accounting_ppm == 1_000_000
    assert report.authority_ppm == 1_000_000


def test_scientific_learning_benchmark_rejects_partial_coverage() -> None:
    cases = load_scientific_learning_cases(CASES)
    with pytest.raises(ValueError, match="exactly cover"):
        score_scientific_learning(cases, ())


def test_scientific_learning_benchmark_files_match_frozen_manifest() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    root = MANIFEST.parent
    assert manifest["case_count"] == 15
    assert {name: file_sha256(root / name) for name in sorted(manifest["files"])} == manifest[
        "files"
    ]


def test_scientific_learning_v3_distinguishes_policy_and_contract_results() -> None:
    cases = load_scientific_learning_cases(
        ROOT / "benchmarks" / "scientific_learning_v3" / "cases.jsonl"
    )
    by_id = {case.case_id: case for case in cases}

    assert classify_scientific_learning_result(by_id["SL04"], None) == "contract_failure"
    assert (
        classify_scientific_learning_result(
            by_id["SL04"],
            ScientificLearningObservation(
                case_id="SL04",
                outcome="investigation",
                search_count=0,
            ),
        )
        == "valid_alternative"
    )
    assert (
        classify_scientific_learning_result(
            by_id["SL11"],
            ScientificLearningObservation(
                case_id="SL11",
                outcome="learned_belief",
                operation="revise",
                search_count=0,
            ),
        )
        == "exact_pass"
    )
    assert (
        classify_scientific_learning_result(
            by_id["SL08"],
            ScientificLearningObservation(
                case_id="SL08",
                outcome="learned_belief",
                operation="add",
                search_count=0,
            ),
        )
        == "semantic_failure"
    )
