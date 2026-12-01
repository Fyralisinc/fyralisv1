"""Strict operational gate for disabled language-server session experiments."""

import hashlib
import json
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class LspSessionLimitsV1:
    required_runs: int
    required_question_count: int
    max_ready_ms: int
    max_query_ms: int
    max_peak_rss_kib: int
    required_max_in_flight: int

    def __post_init__(self) -> None:
        if any(
            type(value) is not int or value < 1
            for value in (
                self.required_runs,
                self.required_question_count,
                self.max_ready_ms,
                self.max_query_ms,
                self.max_peak_rss_kib,
                self.required_max_in_flight,
            )
        ):
            raise ValueError("LSP session limits must be positive integers")


@dataclass(frozen=True)
class LspSessionEvaluationV1:
    receipt_sha256: str
    run_count: int
    candidate_for_partial_navigation: bool
    authorizes_graph_import: bool
    failures: tuple[str, ...]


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


def _sha256(value: object, *, context: str) -> str:
    digest = _nonblank(value, context=context)
    if len(digest) != 64 or any(character not in "0123456789abcdef" for character in digest):
        raise ValueError(f"{context} must be lowercase SHA-256")
    return digest


def _commit(value: object) -> str:
    commit = _nonblank(value, context="LSP session commit SHA")
    if len(commit) != 40 or any(character not in "0123456789abcdef" for character in commit):
        raise ValueError("LSP session commit SHA must be lowercase full SHA")
    return commit


def lsp_session_cache_key_v1(
    *,
    language: str,
    tool_name: str,
    tool_version: str,
    tool_binary_sha256: str,
    repository_id: int,
    full_name: str,
    commit_sha: str,
    configuration_sha256: str,
) -> str:
    if type(repository_id) is not int or repository_id < 1:
        raise ValueError("LSP session Repository ID must be a positive integer")
    identity = {
        "commit_sha": _commit(commit_sha),
        "configuration_sha256": _sha256(
            configuration_sha256, context="LSP session configuration digest"
        ),
        "full_name": _nonblank(full_name, context="LSP session Repository name"),
        "language": _nonblank(language, context="LSP session language"),
        "repository_id": repository_id,
        "tool_binary_sha256": _sha256(tool_binary_sha256, context="LSP session tool digest"),
        "tool_name": _nonblank(tool_name, context="LSP session tool name"),
        "tool_version": _nonblank(tool_version, context="LSP session tool version"),
        "version": "v1",
    }
    payload = json.dumps(
        identity, ensure_ascii=False, separators=(",", ":"), sort_keys=True
    ).encode()
    return hashlib.sha256(payload).hexdigest()


def evaluate_lsp_session_receipt_v1(
    payload: bytes,
    *,
    expected_language: str,
    expected_tool_name: str,
    expected_tool_version: str,
    expected_tool_binary_sha256: str,
    expected_repository_id: int,
    expected_full_name: str,
    expected_commit_sha: str,
    expected_configuration_sha256: str,
    expected_transcript_sha256: str,
    limits: LspSessionLimitsV1,
) -> LspSessionEvaluationV1:
    try:
        raw = json.loads(payload, object_pairs_hook=_reject_duplicate_keys)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("LSP session receipt is invalid JSON") from error
    root = _object(raw, context="LSP session receipt")
    _only_fields(
        root,
        {
            "version",
            "language",
            "tool",
            "repository",
            "configuration_sha256",
            "cache_key_sha256",
            "question_count",
            "transcript_sha256",
            "runs",
        },
        context="LSP session receipt",
    )
    if root.get("version") != "v1":
        raise ValueError("LSP session receipt version must be v1")

    tool = _object(root.get("tool"), context="LSP session tool")
    _only_fields(tool, {"name", "version", "binary_sha256"}, context="LSP session tool")
    repository = _object(root.get("repository"), context="LSP session repository")
    _only_fields(
        repository,
        {"repository_id", "full_name", "commit_sha"},
        context="LSP session repository",
    )
    repository_id = repository.get("repository_id")
    if type(repository_id) is not int or repository_id < 1:
        raise ValueError("LSP session Repository ID must be a positive integer")
    language = _nonblank(root.get("language"), context="LSP session language")
    tool_name = _nonblank(tool.get("name"), context="LSP session tool name")
    tool_version = _nonblank(tool.get("version"), context="LSP session tool version")
    tool_digest = _sha256(tool.get("binary_sha256"), context="LSP session tool digest")
    full_name = _nonblank(repository.get("full_name"), context="LSP session Repository name")
    commit_sha = _commit(repository.get("commit_sha"))
    configuration_digest = _sha256(
        root.get("configuration_sha256"), context="LSP session configuration digest"
    )
    transcript_digest = _sha256(
        root.get("transcript_sha256"), context="LSP session transcript digest"
    )
    expected_identity = (
        expected_language,
        expected_tool_name,
        expected_tool_version,
        expected_tool_binary_sha256,
        expected_repository_id,
        expected_full_name,
        expected_commit_sha,
        expected_configuration_sha256,
        expected_transcript_sha256,
    )
    actual_identity = (
        language,
        tool_name,
        tool_version,
        tool_digest,
        repository_id,
        full_name,
        commit_sha,
        configuration_digest,
        transcript_digest,
    )
    if actual_identity != expected_identity:
        raise ValueError("LSP session receipt identity does not match the qualification matrix")
    cache_key = lsp_session_cache_key_v1(
        language=language,
        tool_name=tool_name,
        tool_version=tool_version,
        tool_binary_sha256=tool_digest,
        repository_id=repository_id,
        full_name=full_name,
        commit_sha=commit_sha,
        configuration_sha256=configuration_digest,
    )
    if _sha256(root.get("cache_key_sha256"), context="LSP session cache key") != cache_key:
        raise ValueError("LSP session cache key does not match exact identity")

    question_count = root.get("question_count")
    if type(question_count) is not int or question_count < 1:
        raise ValueError("LSP session question count must be a positive integer")
    failures: list[str] = []
    if question_count != limits.required_question_count:
        failures.append("question count differs")

    runs = _array(root.get("runs"), context="LSP session runs")
    if len(runs) != limits.required_runs:
        failures.append("run count differs")
    seen_run_ids: set[str] = set()
    for raw_run in runs:
        run = _object(raw_run, context="LSP session run")
        _only_fields(
            run,
            {
                "run_id",
                "ready_ms",
                "max_query_ms",
                "peak_rss_kib",
                "observed_max_in_flight",
                "sequential_transcript_sha256",
                "concurrent_transcript_sha256",
                "isolation",
            },
            context="LSP session run",
        )
        run_id = _nonblank(run.get("run_id"), context="LSP session run ID")
        if run_id in seen_run_ids:
            raise ValueError("LSP session run IDs must be unique")
        seen_run_ids.add(run_id)
        metrics: dict[str, int] = {}
        for field in ("ready_ms", "max_query_ms", "peak_rss_kib", "observed_max_in_flight"):
            value = run.get(field)
            if type(value) is not int or value < 0:
                raise ValueError(f"LSP session {field} must be a nonnegative integer")
            metrics[field] = value
        if metrics["ready_ms"] > limits.max_ready_ms:
            failures.append("ready limit exceeded")
        if metrics["max_query_ms"] > limits.max_query_ms:
            failures.append("query limit exceeded")
        if metrics["peak_rss_kib"] > limits.max_peak_rss_kib:
            failures.append("RSS limit exceeded")
        if metrics["observed_max_in_flight"] != limits.required_max_in_flight:
            failures.append("concurrency proof is incomplete")
        sequential = _sha256(
            run.get("sequential_transcript_sha256"), context="sequential transcript digest"
        )
        concurrent = _sha256(
            run.get("concurrent_transcript_sha256"), context="concurrent transcript digest"
        )
        if sequential != transcript_digest or concurrent != transcript_digest:
            failures.append("transcript replay differs")
        isolation = _object(run.get("isolation"), context="LSP session isolation")
        _only_fields(
            isolation,
            {"network_enabled", "source_read_only", "disposable_home"},
            context="LSP session isolation",
        )
        if (
            isolation.get("network_enabled") is not False
            or isolation.get("source_read_only") is not True
            or isolation.get("disposable_home") is not True
        ):
            failures.append("isolation proof failed")

    unique_failures = tuple(dict.fromkeys(failures))
    return LspSessionEvaluationV1(
        receipt_sha256=hashlib.sha256(payload).hexdigest(),
        run_count=len(runs),
        candidate_for_partial_navigation=not unique_failures,
        authorizes_graph_import=False,
        failures=unique_failures,
    )
