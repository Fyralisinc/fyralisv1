import hashlib
import json
from pathlib import Path

import pytest

from fyralis.code_index.scip_qualification import (
    ScipSemanticQuestionKindV1,
    evaluate_scip_semantic_questions_v1,
    load_scip_semantic_questions_v1,
)

FIXTURE = Path(__file__).parent / "fixtures" / "scip_rust_go_v1"


def test_question_sets_are_immutable_and_cover_the_approved_semantics() -> None:
    manifest = json.loads((FIXTURE / "manifest.json").read_bytes())
    assert manifest["authorizes_runtime"] is False
    assert manifest["authorizes_graph_import"] is False
    actual_files = {
        path.relative_to(FIXTURE).as_posix()
        for path in FIXTURE.rglob("*")
        if path.is_file() and path.name != "manifest.json"
    }
    assert set(manifest["files"]) == actual_files
    for path, digest in manifest["files"].items():
        assert hashlib.sha256((FIXTURE / path).read_bytes()).hexdigest() == digest

    rust = load_scip_semantic_questions_v1((FIXTURE / "rust-questions.json").read_bytes())
    go = load_scip_semantic_questions_v1((FIXTURE / "go-questions.json").read_bytes())

    assert {question.kind for question in rust.questions} == {
        ScipSemanticQuestionKindV1.REFERENCE_NAVIGATION,
        ScipSemanticQuestionKindV1.CALL_SITE_NAVIGATION,
        ScipSemanticQuestionKindV1.IMPLEMENTATION_RELATIONSHIP,
    }
    assert {question.kind for question in go.questions} == {
        ScipSemanticQuestionKindV1.REFERENCE_NAVIGATION,
        ScipSemanticQuestionKindV1.CALL_SITE_NAVIGATION,
        ScipSemanticQuestionKindV1.IMPLEMENTATION_RELATIONSHIP,
    }


def test_evaluator_scores_navigation_and_relationships_without_importing_edges() -> None:
    questions = load_scip_semantic_questions_v1((FIXTURE / "evaluator-questions.json").read_bytes())
    payload = (FIXTURE / "evaluator-index.json").read_bytes()

    result = evaluate_scip_semantic_questions_v1(
        payload,
        questions=questions,
        expected_tool_name="synthetic-scip",
        expected_tool_version="1.0.0",
        lint_clean=True,
    )

    assert result.question_count == 3
    assert result.passed_count == 3
    assert result.failed_count == 0
    assert result.admissible_for_graph_import is True
    assert result.index_sha256 == hashlib.sha256(payload).hexdigest()
    assert [item.question_id for item in result.results] == [
        "call-load",
        "impl-memory",
        "reference-store",
    ]
    assert all(item.passed for item in result.results)


def test_evaluator_reports_missing_and_ambiguous_answers_fail_closed() -> None:
    questions = load_scip_semantic_questions_v1((FIXTURE / "evaluator-questions.json").read_bytes())
    payload = json.loads((FIXTURE / "evaluator-index.json").read_bytes())
    worker = next(item for item in payload["documents"] if item["relativePath"] == "src/worker.rs")
    worker["occurrences"].append(worker["occurrences"][0])

    result = evaluate_scip_semantic_questions_v1(
        json.dumps(payload).encode(),
        questions=questions,
        expected_tool_name="synthetic-scip",
        expected_tool_version="1.0.0",
        lint_clean=True,
    )

    assert result.passed_count == 2
    assert result.failed_count == 1
    failure = next(item for item in result.results if not item.passed)
    assert failure.question_id == "reference-store"
    assert failure.reason == "query occurrence is ambiguous"


def test_question_and_index_contracts_reject_unknown_duplicate_and_wrong_tool_data() -> None:
    raw_questions = (FIXTURE / "evaluator-questions.json").read_bytes()
    with pytest.raises(ValueError, match="duplicate JSON key"):
        load_scip_semantic_questions_v1(b'{"version":"v1","version":"v1"}')
    questions = load_scip_semantic_questions_v1(raw_questions)
    question_object = json.loads(raw_questions)
    question_object["future"] = True
    with pytest.raises(ValueError, match="unknown field"):
        load_scip_semantic_questions_v1(json.dumps(question_object).encode())

    with pytest.raises(ValueError, match="tool identity"):
        evaluate_scip_semantic_questions_v1(
            (FIXTURE / "evaluator-index.json").read_bytes(),
            questions=questions,
            expected_tool_name="wrong",
            expected_tool_version="1.0.0",
            lint_clean=True,
        )


def test_non_clean_lint_never_becomes_admissible_even_when_questions_pass() -> None:
    result = evaluate_scip_semantic_questions_v1(
        (FIXTURE / "evaluator-index.json").read_bytes(),
        questions=load_scip_semantic_questions_v1(
            (FIXTURE / "evaluator-questions.json").read_bytes()
        ),
        expected_tool_name="synthetic-scip",
        expected_tool_version="1.0.0",
        lint_clean=False,
    )

    assert result.passed_count == result.question_count
    assert result.admissible_for_graph_import is False
