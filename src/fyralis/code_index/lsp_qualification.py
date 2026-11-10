"""Content-free scoring for disabled language-server point-query qualification.

The transcript is an evaluation artifact, not graph input. It binds normalized point-query
answers to one exact Repository commit and always denies graph-import authority.
"""

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from fyralis.code_index.scip_qualification import ScipSemanticQuestionSetV1


@dataclass(frozen=True)
class LspPointQuestionResultV1:
    question_id: str
    passed: bool
    reason: str


@dataclass(frozen=True)
class LspPointEvaluationV1:
    transcript_sha256: str
    question_count: int
    passed_count: int
    failed_count: int
    complete: bool
    authorizes_graph_import: bool
    results: tuple[LspPointQuestionResultV1, ...]


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _object(value: object, *, context: str) -> dict[str, Any]:
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise ValueError(f"{context} must be an object")
    return value


def _array(value: object, *, context: str) -> list[Any]:
    if not isinstance(value, list):
        raise ValueError(f"{context} must be an array")
    return value


def _only_fields(value: dict[str, Any], fields: set[str], *, context: str) -> None:
    unknown = sorted(set(value) - fields)
    if unknown:
        raise ValueError(f"{context} has unknown field: {unknown[0]}")


def _nonblank(value: object, *, context: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ValueError(f"{context} must be a nonblank string")
    return value


def _path(value: object, *, context: str) -> str:
    path = _nonblank(value, context=context)
    if path.startswith("/") or "\\" in path or "\x00" in path:
        raise ValueError(f"{context} must be repository-relative")
    if any(part in {"", ".", ".."} for part in path.split("/")):
        raise ValueError(f"{context} must be repository-relative")
    return path


def evaluate_lsp_point_transcript_v1(
    payload: bytes,
    *,
    questions: ScipSemanticQuestionSetV1,
    expected_tool_name: str,
    expected_tool_version: str,
    expected_repository_id: int,
    expected_full_name: str,
    expected_commit_sha: str,
) -> LspPointEvaluationV1:
    try:
        root_value = json.loads(payload, object_pairs_hook=_reject_duplicate_keys)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("LSP point transcript is invalid JSON") from error
    root = _object(root_value, context="LSP point transcript")
    _only_fields(
        root,
        {"version", "language", "tool", "repository", "answers"},
        context="LSP point transcript",
    )
    if root.get("version") != "v1":
        raise ValueError("LSP point transcript version must be v1")
    if root.get("language") != questions.language:
        raise ValueError("LSP point transcript language does not match frozen questions")

    tool = _object(root.get("tool"), context="LSP point tool")
    _only_fields(tool, {"name", "version"}, context="LSP point tool")
    if tool.get("name") != expected_tool_name or tool.get("version") != expected_tool_version:
        raise ValueError("LSP point tool identity does not match the qualification matrix")

    repository = _object(root.get("repository"), context="LSP point repository")
    _only_fields(
        repository,
        {"repository_id", "full_name", "commit_sha"},
        context="LSP point repository",
    )
    repository_id = repository.get("repository_id")
    full_name = _nonblank(repository.get("full_name"), context="LSP point repository name")
    commit_sha = _nonblank(repository.get("commit_sha"), context="LSP point commit SHA")
    if (
        type(repository_id) is not int
        or repository_id < 1
        or len(commit_sha) != 40
        or any(character not in "0123456789abcdef" for character in commit_sha)
    ):
        raise ValueError("LSP point repository identity is invalid")
    if (
        repository_id != expected_repository_id
        or full_name != expected_full_name
        or commit_sha != expected_commit_sha
    ):
        raise ValueError("LSP point repository identity does not match the qualification matrix")

    answers: dict[str, tuple[tuple[str, int], ...]] = {}
    for raw_answer in _array(root.get("answers"), context="LSP point answers"):
        answer = _object(raw_answer, context="LSP point answer")
        _only_fields(answer, {"question_id", "locations"}, context="LSP point answer")
        question_id = _nonblank(answer.get("question_id"), context="LSP point answer ID")
        if question_id in answers:
            raise ValueError("LSP point answer IDs must be unique")
        answer_locations: list[tuple[str, int]] = []
        for raw_location in _array(answer.get("locations"), context="LSP point answer locations"):
            location = _object(raw_location, context="LSP point answer location")
            _only_fields(location, {"path", "line"}, context="LSP point answer location")
            line = location.get("line")
            if type(line) is not int or line < 1:
                raise ValueError("LSP point answer line must be a positive integer")
            answer_locations.append(
                (_path(location.get("path"), context="LSP point answer path"), line)
            )
        answers[question_id] = tuple(answer_locations)

    frozen_ids = {question.question_id for question in questions.questions}
    if set(answers) != frozen_ids:
        raise ValueError("LSP point answer IDs must exactly match frozen questions")

    results: list[LspPointQuestionResultV1] = []
    for question in sorted(questions.questions, key=lambda item: item.question_id):
        locations = answers[question.question_id]
        expected = (question.expected.path, question.expected.line)
        if not locations:
            passed, reason = False, "answer is missing"
        elif len(locations) != 1:
            passed, reason = False, "answer is ambiguous"
        elif locations[0] != expected:
            passed, reason = False, "answer differs"
        else:
            passed, reason = True, "matched exact definition location"
        results.append(
            LspPointQuestionResultV1(
                question_id=question.question_id,
                passed=passed,
                reason=reason,
            )
        )

    passed_count = sum(item.passed for item in results)
    return LspPointEvaluationV1(
        transcript_sha256=hashlib.sha256(payload).hexdigest(),
        question_count=len(results),
        passed_count=passed_count,
        failed_count=len(results) - passed_count,
        complete=passed_count == len(results),
        authorizes_graph_import=False,
        results=tuple(results),
    )
