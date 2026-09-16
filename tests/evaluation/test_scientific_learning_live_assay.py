import json
from pathlib import Path

from fyralis.semantic_loop import LearningDiscoveryRequest, LearningHypothesisRequest
from fyralis_evaluation.scientific_learning import file_sha256, load_scientific_learning_cases
from scripts.run_scientific_learning_live_assay import (
    BENCHMARK,
    DEFAULT_CALL_LIMIT,
    DEFAULT_CASES,
    DEFAULT_REPETITIONS,
    RENDERED_PROMPT_LIMIT,
    _merge_search,
    _oracle_output,
    _preflight_payload,
    _score_terminal,
    build_fixtures,
    main,
)


def test_scientific_learning_live_assay_freezes_bounded_root_lane() -> None:
    assert DEFAULT_CASES == ("SL02", "SL04", "SL05", "SL07", "SL08", "SL11")
    assert DEFAULT_REPETITIONS == 3
    assert DEFAULT_CALL_LIMIT == 54
    assert RENDERED_PROMPT_LIMIT == 80_000


def test_scientific_learning_live_fixtures_cover_all_frozen_cases() -> None:
    cases = load_scientific_learning_cases(BENCHMARK / "cases.jsonl")
    fixtures = build_fixtures(cases)

    assert tuple(fixtures) == tuple(case.case_id for case in cases)
    assert isinstance(fixtures["SL01"].request, LearningDiscoveryRequest)
    assert all(
        isinstance(fixtures[case_id].request, LearningHypothesisRequest)
        for case_id in fixtures
        if case_id != "SL01"
    )
    search_request = fixtures["SL08"].request
    assert isinstance(search_request, LearningHypothesisRequest)
    assert _oracle_output(fixtures["SL08"], search_request).decision == "search"


def test_scientific_learning_provider_free_preflight_is_contract_perfect(tmp_path: Path) -> None:
    cases = load_scientific_learning_cases(BENCHMARK / "cases.jsonl")
    payload = _preflight_payload(cases, build_fixtures(cases))

    assert payload["physical_model_calls"] == 0
    assert payload["passed"] is True
    assert payload["report"] == {
        "case_count": 15,
        "exact_outcome_ppm": 1_000_000,
        "search_discipline_ppm": 1_000_000,
        "support_rule_ppm": 1_000_000,
        "accounting_ppm": 1_000_000,
        "authority_ppm": 1_000_000,
        "passed": True,
    }
    preflight = tmp_path / "preflight.json"
    assert main(("--provider-free", "--preflight", str(preflight))) == 0
    assert preflight.exists()


def test_scientific_learning_v4_files_match_frozen_manifest() -> None:
    manifest_path = BENCHMARK / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    assert manifest["benchmark_version"] == "scientific-learning-v4"
    assert manifest["case_count"] == 15
    assert {name: file_sha256(BENCHMARK / name) for name in sorted(manifest["files"])} == manifest[
        "files"
    ]


def test_sl08_controls_compare_and_reversals_falsify() -> None:
    cases = load_scientific_learning_cases(BENCHMARK / "cases.jsonl")
    fixture = build_fixtures(cases)["SL08"]
    initial_request = fixture.request
    search_output = _oracle_output(fixture, initial_request)
    continued_request = _merge_search(initial_request, search_output, fixture, 1)
    final_output = _oracle_output(fixture, continued_request)

    assert search_output.decision == "search"
    observation, failures = _score_terminal(fixture, continued_request, final_output, 1)
    assert observation.comparison_valid is True
    assert failures == ()
