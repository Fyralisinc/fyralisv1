import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from fyralis.code_index.lsp_session_qualification import (
    LspSessionLimitsV1,
    evaluate_lsp_session_receipt_v1,
    lsp_session_cache_key_v1,
)

FIXTURE_ROOT = Path(__file__).parent / "fixtures" / "lsp_session_v1"
FIXTURE = FIXTURE_ROOT / "receipt.json"
LIMITS = LspSessionLimitsV1(
    required_runs=2,
    required_question_count=5,
    max_ready_ms=30_000,
    max_query_ms=2_000,
    max_peak_rss_kib=2_097_152,
    required_max_in_flight=2,
)
ARGUMENTS = {
    "expected_language": "go",
    "expected_tool_name": "synthetic-lsp",
    "expected_tool_version": "1.0.0",
    "expected_tool_binary_sha256": "3" * 64,
    "expected_repository_id": 101,
    "expected_full_name": "example/project",
    "expected_commit_sha": "1" * 40,
    "expected_configuration_sha256": "2" * 64,
    "expected_transcript_sha256": "4" * 64,
    "limits": LIMITS,
}


def test_session_fixture_and_public_policy_are_immutable_and_non_authorizing() -> None:
    manifest = json.loads((FIXTURE_ROOT / "manifest.json").read_bytes())
    assert manifest["authorizes_graph_import"] is False
    assert manifest["authorizes_runtime"] is False
    actual_files = {
        path.name
        for path in FIXTURE_ROOT.iterdir()
        if path.is_file() and path.name != "manifest.json"
    }
    assert set(manifest["files"]) == actual_files
    for path, digest in manifest["files"].items():
        assert hashlib.sha256((FIXTURE_ROOT / path).read_bytes()).hexdigest() == digest

    policy = json.loads((FIXTURE_ROOT / "go-public-policy.json").read_bytes())
    assert policy["limits"] == {
        "max_peak_rss_kib": 2_097_152,
        "max_query_ms": 2_000,
        "max_ready_ms": 30_000,
        "required_max_in_flight": 2,
        "required_question_count": 5,
        "required_runs": 2,
    }
    assert policy["isolation"] == {
        "disposable_home": True,
        "network_enabled": False,
        "source_read_only": True,
    }


def test_exact_isolated_deterministic_session_receipt_passes_candidate_gate() -> None:
    result = evaluate_lsp_session_receipt_v1(FIXTURE.read_bytes(), **ARGUMENTS)

    assert result.run_count == 2
    assert result.candidate_for_partial_navigation is True
    assert result.authorizes_graph_import is False
    assert result.failures == ()


@pytest.mark.parametrize(
    ("mutation", "failure"),
    [
        (lambda value: value["runs"][0].update(ready_ms=30_001), "ready limit exceeded"),
        (lambda value: value["runs"][0].update(max_query_ms=2_001), "query limit exceeded"),
        (lambda value: value["runs"][0].update(peak_rss_kib=2_097_153), "RSS limit exceeded"),
        (
            lambda value: value["runs"][0].update(observed_max_in_flight=1),
            "concurrency proof is incomplete",
        ),
        (
            lambda value: value["runs"][0]["isolation"].update(network_enabled=True),
            "isolation proof failed",
        ),
        (
            lambda value: value["runs"][1].update(concurrent_transcript_sha256="5" * 64),
            "transcript replay differs",
        ),
    ],
)
def test_resource_replay_concurrency_and_isolation_fail_closed(
    mutation: Callable[[dict[str, Any]], None], failure: str
) -> None:
    receipt = json.loads(FIXTURE.read_bytes())
    mutation(receipt)

    result = evaluate_lsp_session_receipt_v1(json.dumps(receipt).encode(), **ARGUMENTS)

    assert result.candidate_for_partial_navigation is False
    assert failure in result.failures
    assert result.authorizes_graph_import is False


def test_receipt_rejects_unknown_duplicate_and_wrong_cache_identity() -> None:
    with pytest.raises(ValueError, match="duplicate JSON key"):
        evaluate_lsp_session_receipt_v1(b'{"version":"v1","version":"v1"}', **ARGUMENTS)

    receipt = json.loads(FIXTURE.read_bytes())
    receipt["future"] = True
    with pytest.raises(ValueError, match="unknown field"):
        evaluate_lsp_session_receipt_v1(json.dumps(receipt).encode(), **ARGUMENTS)

    receipt = json.loads(FIXTURE.read_bytes())
    receipt["cache_key_sha256"] = "6" * 64
    with pytest.raises(ValueError, match="cache key"):
        evaluate_lsp_session_receipt_v1(json.dumps(receipt).encode(), **ARGUMENTS)


def test_cache_identity_changes_for_commit_tool_and_configuration() -> None:
    base = {
        "language": "go",
        "tool_name": "synthetic-lsp",
        "tool_version": "1.0.0",
        "tool_binary_sha256": "3" * 64,
        "repository_id": 101,
        "full_name": "example/project",
        "commit_sha": "1" * 40,
        "configuration_sha256": "2" * 64,
    }
    expected = lsp_session_cache_key_v1(**base)
    assert expected == "032aa870af8e6c308e33e5764a5fcdca63d5655aa44122734170d2c8bac8756d"
    assert lsp_session_cache_key_v1(**(base | {"commit_sha": "a" * 40})) != expected
    assert lsp_session_cache_key_v1(**(base | {"tool_version": "1.0.1"})) != expected
    assert lsp_session_cache_key_v1(**(base | {"configuration_sha256": "b" * 64})) != expected
