import json
from collections.abc import Callable
from pathlib import Path

import pytest
from psycopg import Connection
from pydantic import ValidationError

from scripts.run_jira_trial_scale_rehearsal import (
    JiraScaleProfileV1,
    JiraScaleRehearsalReceiptV1,
    SyntheticJiraCorpusV1,
    run_rehearsal,
)


def test_scale_receipt_rejects_an_incomplete_required_gate() -> None:
    valid = {
        "corpus_digest": "a" * 64,
        "project_count": 2,
        "issue_count": 2,
        "comment_count": 4,
        "evidence_count": 6,
        "object_count": 4,
        "binding_count": 10,
        "pending_route_count": 6,
        "planned_batch_count": 3,
        "largest_mandatory_batch_characters": 100,
        "physical_call_ceiling": 15,
        "request_count": 10,
        "requests_per_source_record": 1.5,
        "retry_429_count": 1,
        "retry_503_count": 1,
        "empty_issue_page_count": 1,
        "duplicate_issue_delivery_count": 1,
        "raw_custody_bytes": 100,
        "normalized_spool_bytes": 200,
        "peak_traced_memory_bytes": 300,
        "stage_elapsed_seconds": (
            ("capture_with_restart", 1.0),
            ("normalize", 1.0),
            ("canonical_import", 1.0),
            ("reverse_import_replay", 1.0),
            ("revision_import", 1.0),
            ("think_preflight", 1.0),
            ("scripted_think_batch", 1.0),
            ("revision_reconciliation", 1.0),
        ),
        "capture_restart_completed": True,
        "credential_free_replay_verified": True,
        "reverse_import_replay_verified": True,
        "scripted_batches_completed": 1,
        "scripted_external_model_calls": 0,
        "scripted_state_effect_count": 0,
        "revision_route_scheduled": True,
        "revision_waited_for_predecessor": True,
    }
    JiraScaleRehearsalReceiptV1.model_validate(valid, strict=True)

    for field, failed_value in (
        ("capture_restart_completed", False),
        ("credential_free_replay_verified", False),
        ("reverse_import_replay_verified", False),
        ("scripted_batches_completed", 2),
        ("revision_route_scheduled", False),
        ("revision_waited_for_predecessor", False),
        ("retry_429_count", 0),
        ("stage_elapsed_seconds", ()),
    ):
        with pytest.raises(ValidationError):
            JiraScaleRehearsalReceiptV1.model_validate({**valid, field: failed_value}, strict=True)


def test_scale_corpus_is_deterministic_and_exercises_required_shapes() -> None:
    profile = JiraScaleProfileV1(
        project_count=2,
        issues_per_project=4,
        comments_per_issue=3,
        page_size=3,
        long_body_characters=21_000,
        assimilation_batch_size=2,
    )

    first = SyntheticJiraCorpusV1(profile)
    second = SyntheticJiraCorpusV1(profile)

    assert first.digest == second.digest
    assert first.issue_count == 8
    assert first.comment_count == 24
    assert len(first.project_ids) == 2
    assert first.has_long_adf
    assert first.has_mixed_adf
    assert first.has_repeated_actors
    assert first.has_same_name_distinct_actors


def test_provider_free_scale_rehearsal_records_complete_content_free_proof(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    tmp_path: Path,
) -> None:
    profile = JiraScaleProfileV1(
        project_count=2,
        issues_per_project=4,
        comments_per_issue=3,
        page_size=3,
        long_body_characters=21_000,
        assimilation_batch_size=2,
    )
    receipt_path = tmp_path / "receipt.json"

    receipt = run_rehearsal(
        connection_factory,
        tmp_path / "artifacts",
        receipt_path,
        profile=profile,
    )

    assert receipt.issue_count == 8
    assert receipt.comment_count == 24
    assert receipt.evidence_count == 32
    assert receipt.project_count == 2
    assert receipt.capture_restart_completed
    assert receipt.retry_429_count == 1
    assert receipt.retry_503_count == 1
    assert receipt.empty_issue_page_count == 1
    assert receipt.duplicate_issue_delivery_count >= 1
    assert receipt.credential_free_replay_verified
    assert receipt.reverse_import_replay_verified
    assert receipt.pending_route_count == 32
    assert receipt.planned_batch_count == 16
    assert receipt.largest_mandatory_batch_characters > 20_000
    assert receipt.physical_call_ceiling == 80
    assert receipt.scripted_batches_completed == 1
    assert receipt.scripted_external_model_calls == 0
    assert receipt.scripted_state_effect_count == 0
    assert receipt.revision_route_scheduled
    assert receipt.revision_waited_for_predecessor
    assert receipt.raw_custody_bytes > 0
    assert receipt.normalized_spool_bytes > receipt.raw_custody_bytes
    assert receipt.peak_traced_memory_bytes > 0
    assert receipt.request_count > 0
    assert receipt.requests_per_source_record > 0
    assert all(value >= 0 for _, value in receipt.stage_elapsed_seconds)

    raw = receipt_path.read_text(encoding="utf-8")
    assert "synthetic-jira-token" not in raw
    assert "Synthetic issue" not in raw
    assert json.loads(raw)["schema_version"] == "jira-trial-scale-rehearsal-v1"
