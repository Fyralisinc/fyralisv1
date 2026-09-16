"""Content-free scoring for disabled SCIP indexer qualification.

This module does not create graph edges.  It answers a frozen set of exact navigation
questions so an indexer can be evaluated before its output is trusted by the code graph.
"""

import hashlib
import json
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, cast


class ScipSemanticQuestionKindV1(StrEnum):
    REFERENCE_NAVIGATION = "reference_navigation"
    CALL_SITE_NAVIGATION = "call_site_navigation"
    IMPLEMENTATION_RELATIONSHIP = "implementation_relationship"


@dataclass(frozen=True)
class ScipSemanticLocationV1:
    path: str
    line: int
    token: str


@dataclass(frozen=True)
class ScipSemanticQuestionV1:
    question_id: str
    kind: ScipSemanticQuestionKindV1
    query: ScipSemanticLocationV1
    expected: ScipSemanticLocationV1


@dataclass(frozen=True)
class ScipSemanticQuestionSetV1:
    language: str
    questions: tuple[ScipSemanticQuestionV1, ...]


@dataclass(frozen=True)
class ScipSemanticQuestionResultV1:
    question_id: str
    passed: bool
    reason: str


@dataclass(frozen=True)
class ScipSemanticEvaluationV1:
    index_sha256: str
    question_set_sha256: str
    tool_name: str
    tool_version: str
    lint_clean: bool
    admissible_for_graph_import: bool
    question_count: int
    passed_count: int
    failed_count: int
    results: tuple[ScipSemanticQuestionResultV1, ...]


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _json_object(payload: bytes, *, context: str) -> dict[str, Any]:
    try:
        value = json.loads(payload, object_pairs_hook=_reject_duplicate_keys)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"{context} is invalid JSON") from error
    if not isinstance(value, dict):
        raise ValueError(f"{context} must be an object")
    return value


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


def _spelling(value: dict[str, Any], camel: str, snake: str, *, default: object = None) -> object:
    if camel in value and snake in value:
        raise ValueError(f"SCIP JSON has ambiguous field spelling: {camel}")
    if camel in value:
        return value[camel]
    return value.get(snake, default)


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


def _location(value: object, *, context: str) -> ScipSemanticLocationV1:
    item = _object(value, context=context)
    _only_fields(item, {"path", "line", "token"}, context=context)
    line = item.get("line")
    if type(line) is not int or line < 1:
        raise ValueError(f"{context} line must be a positive integer")
    return ScipSemanticLocationV1(
        path=_path(item.get("path"), context=f"{context} path"),
        line=line,
        token=_nonblank(item.get("token"), context=f"{context} token"),
    )


def load_scip_semantic_questions_v1(payload: bytes) -> ScipSemanticQuestionSetV1:
    root = _json_object(payload, context="SCIP semantic question set")
    _only_fields(root, {"version", "language", "questions"}, context="question set")
    if root.get("version") != "v1":
        raise ValueError("SCIP semantic question set version must be v1")
    language = _nonblank(root.get("language"), context="question language")
    questions: list[ScipSemanticQuestionV1] = []
    seen_ids: set[str] = set()
    for raw in _array(root.get("questions"), context="questions"):
        item = _object(raw, context="question")
        _only_fields(item, {"question_id", "kind", "query", "expected"}, context="question")
        question_id = _nonblank(item.get("question_id"), context="question ID")
        if question_id in seen_ids:
            raise ValueError("question IDs must be unique")
        seen_ids.add(question_id)
        raw_kind = item.get("kind")
        if not isinstance(raw_kind, str):
            raise ValueError("question kind is unsupported")
        try:
            kind = ScipSemanticQuestionKindV1(raw_kind)
        except ValueError as error:
            raise ValueError("question kind is unsupported") from error
        questions.append(
            ScipSemanticQuestionV1(
                question_id=question_id,
                kind=kind,
                query=_location(item.get("query"), context="question query"),
                expected=_location(item.get("expected"), context="question expected target"),
            )
        )
    if not questions:
        raise ValueError("SCIP semantic question set cannot be empty")
    return ScipSemanticQuestionSetV1(language=language, questions=tuple(questions))


@dataclass(frozen=True)
class _Occurrence:
    path: str
    start_line: int
    symbol: str
    definition: bool


def _range_start_line(value: object) -> int:
    items = _array(value, context="SCIP occurrence range")
    if len(items) not in {3, 4} or not all(type(item) is int and item >= 0 for item in items):
        raise ValueError("SCIP occurrence range must contain three or four nonnegative integers")
    return cast(int, items[0]) + 1


def _symbol_matches_token(symbol: str, token: str) -> bool:
    return token.casefold() in symbol.casefold()


def _select_occurrence(
    occurrences: tuple[_Occurrence, ...],
    location: ScipSemanticLocationV1,
    *,
    definition: bool | None = None,
) -> tuple[_Occurrence | None, str | None]:
    candidates = [
        occurrence
        for occurrence in occurrences
        if occurrence.path == location.path
        and occurrence.start_line == location.line
        and _symbol_matches_token(occurrence.symbol, location.token)
        and (definition is None or occurrence.definition is definition)
    ]
    if not candidates:
        return None, "query occurrence is missing"
    unique = {
        (item.path, item.start_line, item.symbol, item.definition): item for item in candidates
    }
    if len(unique) != 1 or len(candidates) != 1:
        return None, "query occurrence is ambiguous"
    return next(iter(unique.values())), None


def evaluate_scip_semantic_questions_v1(
    payload: bytes,
    *,
    questions: ScipSemanticQuestionSetV1,
    expected_tool_name: str,
    expected_tool_version: str,
    lint_clean: bool,
) -> ScipSemanticEvaluationV1:
    if type(lint_clean) is not bool:
        raise TypeError("SCIP lint result must be boolean")
    root = _json_object(payload, context="SCIP index")
    _only_fields(root, {"metadata", "documents", "externalSymbols"}, context="SCIP index")
    metadata = _object(root.get("metadata"), context="SCIP metadata")
    tool = _object(_spelling(metadata, "toolInfo", "tool_info"), context="SCIP tool info")
    if tool.get("name") != expected_tool_name or tool.get("version") != expected_tool_version:
        raise ValueError("SCIP tool identity does not match the qualification matrix")

    occurrences: list[_Occurrence] = []
    relationships: set[tuple[str, str]] = set()
    paths: set[str] = set()
    for raw_document in _array(root.get("documents"), context="SCIP documents"):
        document = _object(raw_document, context="SCIP document")
        path = _path(
            _spelling(document, "relativePath", "relative_path"),
            context="SCIP document path",
        )
        if path in paths:
            raise ValueError("SCIP document paths must be unique")
        paths.add(path)
        for raw_occurrence in _array(document.get("occurrences", []), context="SCIP occurrences"):
            occurrence = _object(raw_occurrence, context="SCIP occurrence")
            symbol = _nonblank(occurrence.get("symbol"), context="SCIP occurrence symbol")
            roles = _spelling(occurrence, "symbolRoles", "symbol_roles", default=0)
            if type(roles) is not int or roles < 0:
                raise ValueError("SCIP occurrence roles must be a nonnegative integer")
            occurrences.append(
                _Occurrence(
                    path=path,
                    start_line=_range_start_line(occurrence.get("range")),
                    symbol=symbol,
                    definition=bool(roles & 0x1),
                )
            )
        for raw_symbol in _array(document.get("symbols", []), context="SCIP symbols"):
            symbol_information = _object(raw_symbol, context="SCIP symbol information")
            owner = _nonblank(symbol_information.get("symbol"), context="SCIP symbol")
            for raw_relationship in _array(
                symbol_information.get("relationships", []), context="SCIP relationships"
            ):
                relationship = _object(raw_relationship, context="SCIP relationship")
                target = _nonblank(relationship.get("symbol"), context="SCIP relationship symbol")
                if (
                    _spelling(
                        relationship,
                        "isImplementation",
                        "is_implementation",
                        default=False,
                    )
                    is True
                ):
                    relationships.add((owner, target))

    occurrence_tuple = tuple(occurrences)
    results: list[ScipSemanticQuestionResultV1] = []
    for question in sorted(questions.questions, key=lambda item: item.question_id):
        query, query_error = _select_occurrence(occurrence_tuple, question.query)
        expected, expected_error = _select_occurrence(
            occurrence_tuple, question.expected, definition=True
        )
        reason = query_error or (
            "expected definition is missing"
            if expected_error == "query occurrence is missing"
            else "expected definition is ambiguous"
            if expected_error
            else None
        )
        if reason is None and query is not None and expected is not None:
            if question.kind is ScipSemanticQuestionKindV1.IMPLEMENTATION_RELATIONSHIP:
                passed = (query.symbol, expected.symbol) in relationships or (
                    expected.symbol,
                    query.symbol,
                ) in relationships
                reason = (
                    "matched exact implementation relationship"
                    if passed
                    else ("implementation relationship is missing")
                )
            else:
                passed = query.symbol == expected.symbol
                reason = (
                    "matched exact definition symbol" if passed else "definition symbol differs"
                )
        else:
            passed = False
        results.append(
            ScipSemanticQuestionResultV1(
                question_id=question.question_id,
                passed=passed,
                reason=reason or "qualification failed",
            )
        )

    question_identity = {
        "language": questions.language,
        "questions": [
            {
                "expected": vars(item.expected),
                "kind": item.kind.value,
                "query": vars(item.query),
                "question_id": item.question_id,
            }
            for item in sorted(questions.questions, key=lambda item: item.question_id)
        ],
        "version": "v1",
    }
    question_bytes = json.dumps(
        question_identity, ensure_ascii=False, separators=(",", ":"), sort_keys=True
    ).encode()
    passed_count = sum(item.passed for item in results)
    return ScipSemanticEvaluationV1(
        index_sha256=hashlib.sha256(payload).hexdigest(),
        question_set_sha256=hashlib.sha256(question_bytes).hexdigest(),
        tool_name=expected_tool_name,
        tool_version=expected_tool_version,
        lint_clean=lint_clean,
        admissible_for_graph_import=lint_clean and passed_count == len(results),
        question_count=len(results),
        passed_count=passed_count,
        failed_count=len(results) - passed_count,
        results=tuple(results),
    )
