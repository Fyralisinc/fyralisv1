import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from fyralis.code_index.lsp_qualification import evaluate_lsp_point_transcript_v1
from fyralis.code_index.scip_qualification import load_scip_semantic_questions_v1

FIXTURE = Path(__file__).parent / "fixtures" / "lsp_point_v1"


def test_point_query_fixture_is_immutable_and_authorizes_no_runtime() -> None:
    manifest = json.loads((FIXTURE / "manifest.json").read_bytes())
    assert manifest["authorizes_graph_import"] is False
    assert manifest["authorizes_runtime"] is False
    actual_files = {
        path.name for path in FIXTURE.iterdir() if path.is_file() and path.name != "manifest.json"
    }
    assert set(manifest["files"]) == actual_files
    for path, digest in manifest["files"].items():
        assert hashlib.sha256((FIXTURE / path).read_bytes()).hexdigest() == digest


def test_exact_point_answers_pass_without_creating_graph_authority() -> None:
    payload = (FIXTURE / "transcript.json").read_bytes()
    result = evaluate_lsp_point_transcript_v1(
        payload,
        questions=load_scip_semantic_questions_v1((FIXTURE / "questions.json").read_bytes()),
        expected_tool_name="synthetic-lsp",
        expected_tool_version="1.0.0",
        expected_repository_id=101,
        expected_full_name="example/project",
        expected_commit_sha="1111111111111111111111111111111111111111",
    )

    assert result.question_count == 2
    assert result.passed_count == 2
    assert result.failed_count == 0
    assert result.complete is True
    assert result.authorizes_graph_import is False
    assert [item.question_id for item in result.results] == ["call-load", "ref-store"]


@pytest.mark.parametrize(
    ("mutation", "reason"),
    [
        (lambda value: value["answers"][0]["locations"].clear(), "answer is missing"),
        (
            lambda value: value["answers"][0]["locations"].append(
                {"path": "src/other.rs", "line": 9}
            ),
            "answer is ambiguous",
        ),
        (lambda value: value["answers"][0]["locations"][0].update(line=5), "answer differs"),
    ],
)
def test_missing_ambiguous_and_wrong_point_answers_fail_closed(
    mutation: Callable[[dict[str, Any]], None], reason: str
) -> None:
    payload = json.loads((FIXTURE / "transcript.json").read_bytes())
    mutation(payload)

    result = evaluate_lsp_point_transcript_v1(
        json.dumps(payload).encode(),
        questions=load_scip_semantic_questions_v1((FIXTURE / "questions.json").read_bytes()),
        expected_tool_name="synthetic-lsp",
        expected_tool_version="1.0.0",
        expected_repository_id=101,
        expected_full_name="example/project",
        expected_commit_sha="1111111111111111111111111111111111111111",
    )

    assert result.complete is False
    failure = next(item for item in result.results if not item.passed)
    assert failure.reason == reason


def test_transcript_rejects_duplicate_unknown_identity_and_question_data() -> None:
    questions = load_scip_semantic_questions_v1((FIXTURE / "questions.json").read_bytes())
    arguments = {
        "questions": questions,
        "expected_tool_name": "synthetic-lsp",
        "expected_tool_version": "1.0.0",
        "expected_repository_id": 101,
        "expected_full_name": "example/project",
        "expected_commit_sha": "1111111111111111111111111111111111111111",
    }
    with pytest.raises(ValueError, match="duplicate JSON key"):
        evaluate_lsp_point_transcript_v1(b'{"version":"v1","version":"v1"}', **arguments)

    for field, value, match in (
        ("future", True, "unknown field"),
        ("language", "go", "language does not match"),
    ):
        payload = json.loads((FIXTURE / "transcript.json").read_bytes())
        payload[field] = value
        with pytest.raises(ValueError, match=match):
            evaluate_lsp_point_transcript_v1(json.dumps(payload).encode(), **arguments)

    payload = json.loads((FIXTURE / "transcript.json").read_bytes())
    payload["answers"].append(payload["answers"][0])
    with pytest.raises(ValueError, match="answer IDs must be unique"):
        evaluate_lsp_point_transcript_v1(json.dumps(payload).encode(), **arguments)

    payload = json.loads((FIXTURE / "transcript.json").read_bytes())
    payload["repository"]["repository_id"] = 101.0
    with pytest.raises(ValueError, match="repository identity is invalid"):
        evaluate_lsp_point_transcript_v1(json.dumps(payload).encode(), **arguments)

    payload = json.loads((FIXTURE / "transcript.json").read_bytes())
    payload["answers"][0]["question_id"] = "unfrozen"
    with pytest.raises(ValueError, match="exactly match frozen questions"):
        evaluate_lsp_point_transcript_v1(json.dumps(payload).encode(), **arguments)
