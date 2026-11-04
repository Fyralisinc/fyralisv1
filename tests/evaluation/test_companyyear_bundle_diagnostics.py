from datetime import UTC, datetime
from pathlib import Path

from fyralis.foundation import UsageAccounting
from fyralis.providers import ModelCallRecord, PromptComponentSizes
from fyralis_evaluation.companyyear_bundle import (
    CorpusExecutionJournal,
    _companyyear_state_quality_observation,
    append_model_call_record,
    diagnostic_report,
    load_model_call_records,
    model_call_summary,
)


def test_diagnostic_report_deduplicates_batch_receipts_and_segments_signal_quality(
    tmp_path: Path,
) -> None:
    path = tmp_path / "events.jsonl"
    journal = CorpusExecutionJournal(path, "diagnostic-run")
    for ordinal, role in ((1, "routine"), (2, "revision")):
        signal_id = f"signal-{ordinal}"
        journal.append(
            "signal_processed",
            "completed",
            ordinal=ordinal,
            signal_id=signal_id,
            corpus_time=datetime(2026, 8, 12, tzinfo=UTC),
            details={
                "source": {"source_key": "chat", "provider_name": "Slack"},
                "normalized": {"role": role, "content_characters": ordinal * 100},
                "author_identity": {"disposition": "inserted"},
                "evidence": {"disposition": "inserted", "semantic_route": "assimilate"},
                "bindings": [{"resolution_basis": "source_reference"}],
            },
        )
        journal.append(
            "runtime_trace",
            "completed",
            ordinal=ordinal,
            signal_id=signal_id,
            corpus_time=datetime(2026, 8, 12, tzinfo=UTC),
            details={
                "memory_actions": [
                    {
                        "commit_id": "shared-commit",
                        "ordinal": 0,
                        "edit_kind": "remember",
                    }
                ],
                "semantic_runs": [
                    {
                        "semantic_run_id": "shared-run",
                        "terminal_outcome": {"disposition": "completed_with_writes"},
                    }
                ],
                "evidence_propositions": [
                    {"proposition_id": f"proposition-{ordinal}", "role": "basis"}
                ],
            },
        )

    report = diagnostic_report(path)

    assert report["signal_role_counts"] == {"revision": 1, "routine": 1}
    assert report["author_reference_dispositions"] == {"inserted": 2}
    assert report["binding_resolution_bases"] == {"source_reference": 2}
    assert report["memory_edit_kinds"] == {"remember": 1}
    assert report["semantic_terminal_dispositions"] == {"completed_with_writes": 1}
    assert report["proposition_link_roles_by_signal_role"] == {
        "revision": {"basis": 1},
        "routine": {"basis": 1},
    }


def test_model_call_ledger_round_trips_prompt_component_sizes_and_loads_old_rows(
    tmp_path: Path,
) -> None:
    path = tmp_path / "model-calls.jsonl"
    sizes = PromptComponentSizes(
        instructions=1,
        trigger=2,
        current_propositions=3,
        historical_propositions=4,
        directly_affected_propositions=5,
        visible_evidence=6,
        objects_and_sources=7,
        retrieval_metadata=8,
        search_history=9,
        investigations=10,
        capabilities_and_handles=11,
        other_request_structure=12,
        provider_wrapper=13,
    )
    record = ModelCallRecord(
        ordinal=1,
        semantic_phase="finalization",
        semantic_request_characters=66,
        rendered_prompt_characters=78,
        usage=UsageAccounting(physical_model_calls=1, input_characters=78),
        succeeded=True,
        token_counts_are_estimates=True,
        response_kind="finalization",
        prompt_component_sizes=sizes,
    )

    append_model_call_record(path, record)
    loaded = load_model_call_records(path)

    assert loaded == (record,)
    assert model_call_summary(loaded)["prompt_component_characters"] == sizes.__dict__

    failed = ModelCallRecord(
        ordinal=2,
        semantic_phase="finalization",
        semantic_request_characters=66,
        rendered_prompt_characters=78,
        usage=UsageAccounting(physical_model_calls=1, input_characters=78),
        succeeded=False,
        token_counts_are_estimates=True,
        error_type="CodexCliProtocolError",
        failure_category="protocol_schema_invalid",
        prompt_component_sizes=sizes,
    )
    append_model_call_record(path, failed)
    loaded = load_model_call_records(path)

    assert loaded == (record, failed)
    assert model_call_summary(loaded)["failure_categories"] == {"protocol_schema_invalid": 1}

    legacy = failed.__class__(
        **{
            **failed.__dict__,
            "failure_category": None,
        }
    )
    assert model_call_summary((legacy,))["failure_categories"] == {"legacy_unclassified": 1}


def test_state_quality_preserves_useful_routine_state_and_flags_epistemic_loss() -> None:
    authority = (
        "Authoritative only for fields owned by this source; "
        "human commentary remains a perspective."
    )
    observation = _companyyear_state_quality_observation(
        (
            {
                "effect_digest": "a" * 64,
                "summary": "Atlas is blocked according to the Jira record.",
                "prior_summary": None,
                "source_types": ["Jira"],
                "authority_notes": [authority],
                "supporting_contents": ["Jira reports that Atlas is blocked."],
            },
            {
                "effect_digest": "b" * 64,
                "summary": "Atlas is complete. Operational metric 22.",
                "prior_summary": "Atlas is in review with an open dependency.",
                "source_types": ["Salesforce"],
                "authority_notes": [authority],
                "supporting_contents": ["Salesforce reports that Atlas is queued."],
            },
            {
                "effect_digest": "c" * 64,
                "summary": "Atlas is blocked according to the Jira record.",
                "prior_summary": "Atlas is blocked according to the Jira record.",
                "source_types": ["Jira"],
                "authority_notes": [authority],
                "supporting_contents": ["Jira reports that Atlas is blocked."],
            },
            {
                "effect_digest": "d" * 64,
                "summary": (
                    "Jira reports that Atlas is blocked while Jira still lists Atlas in review."
                ),
                "prior_summary": "Atlas is in review according to the Jira record.",
                "source_types": ["Jira"],
                "authority_notes": [authority],
                "supporting_contents": ["Jira reports that Atlas is blocked."],
            },
            {
                "effect_digest": "e" * 64,
                "summary": "Jira reports that Atlas's dependency is resolved.",
                "prior_summary": "Atlas has an open dependency according to the Jira record.",
                "source_types": ["Jira"],
                "authority_notes": [authority],
                "supporting_contents": ["Jira reports that Atlas's dependency is resolved."],
            },
        )
    )

    assert observation == {
        "state_active_dimension_loss_count": 1,
        "state_active_entry_count": 0,
        "state_effect_count": 5,
        "state_exact_dimension_collision_count": 0,
        "state_max_active_entry_count": 0,
        "state_multi_status_context_count": 2,
        "state_noise_copy_count": 1,
        "state_perspective_required_count": 5,
        "state_redundant_write_count": 1,
        "state_unlabeled_active_entry_count": 0,
        "state_unqualified_perspective_count": 1,
        "state_unresolved_multi_status_count": 1,
        "violation_effects": [
            {
                "effect_digest": "b" * 64,
                "flags": [
                    "unqualified_perspective",
                    "unresolved_multi_status",
                    "noise_copy",
                    "active_dimension_loss",
                ],
            },
            {"effect_digest": "c" * 64, "flags": ["redundant_write"]},
        ],
    }


def test_state_quality_accepts_semantically_equivalent_attribution_and_status_inflection() -> None:
    authority = "Human commentary remains a perspective."
    observation = _companyyear_state_quality_observation(
        (
            {
                "effect_digest": "f" * 64,
                "summary": (
                    "According to Jordan Smith's Slack incident-channel feedback, Atlas is "
                    "being watched."
                ),
                "prior_summary": None,
                "source_types": ["Slack incident channels"],
                "authority_notes": [authority],
                "supporting_contents": ["Slack incident channels reports that Atlas is watching."],
            },
            {
                "effect_digest": "e" * 64,
                "summary": (
                    "A prior Backstage readout describes Atlas as needing follow-up, while "
                    "Elena's Ramp note describes Atlas as blocked."
                ),
                "prior_summary": "Backstage reports that Atlas needs follow-up.",
                "source_types": ["Ramp"],
                "authority_notes": [authority],
                "supporting_contents": ["Ramp reports that Atlas is blocked."],
            },
            {
                "effect_digest": "d" * 64,
                "summary": (
                    "According to Omar's architecture-decision update, Atlas needs follow-up."
                ),
                "prior_summary": None,
                "source_types": ["Architecture decision repository"],
                "authority_notes": [authority],
                "supporting_contents": [
                    "Architecture decision repository reports that Atlas needs follow-up."
                ],
            },
        )
    )

    assert observation == {
        "state_active_dimension_loss_count": 0,
        "state_active_entry_count": 0,
        "state_effect_count": 3,
        "state_exact_dimension_collision_count": 0,
        "state_max_active_entry_count": 0,
        "state_multi_status_context_count": 1,
        "state_noise_copy_count": 0,
        "state_perspective_required_count": 3,
        "state_redundant_write_count": 0,
        "state_unlabeled_active_entry_count": 0,
        "state_unqualified_perspective_count": 0,
        "state_unresolved_multi_status_count": 0,
        "violation_effects": [],
    }


def test_state_quality_accepts_named_actor_when_source_system_is_omitted() -> None:
    observation = _companyyear_state_quality_observation(
        (
            {
                "effect_digest": "c" * 64,
                "summary": "Jordan Chen 304 reports Project Atlas as queued.",
                "prior_summary": None,
                "source_types": ["NetSuite"],
                "actor_names": ["Jordan Chen 304"],
                "authority_notes": ["Human commentary remains a perspective."],
                "supporting_contents": ["Risk observation by Jordan Chen: Atlas is queued."],
            },
            {
                "effect_digest": "a" * 64,
                "summary": ("Jordan Chen 304 and Iris Torres 136 report Project Atlas as queued."),
                "prior_summary": None,
                "source_types": ["NetSuite"],
                "actor_names": ["Jordan Chen 304", "Iris Torres 136"],
                "authority_notes": ["Human commentary remains a perspective."],
                "supporting_contents": [
                    "Jordan Chen reports Atlas is queued.",
                    "Iris Torres reports Atlas is queued.",
                ],
            },
            {
                "effect_digest": "b" * 64,
                "summary": "Jordan Chen 304 reports Project Atlas as queued.",
                "prior_summary": None,
                "source_types": ["NetSuite"],
                "actor_names": ["Jordan Chen 304", "Iris Torres 136"],
                "authority_notes": ["Human commentary remains a perspective."],
                "supporting_contents": [
                    "Jordan Chen reports Atlas is queued.",
                    "Iris Torres reports Atlas is queued.",
                ],
            },
        )
    )

    assert observation["state_perspective_required_count"] == 3
    assert observation["state_unqualified_perspective_count"] == 1
    assert observation["violation_effects"] == [
        {"effect_digest": "b" * 64, "flags": ["unqualified_perspective"]}
    ]


def test_state_quality_counts_structured_active_dimensions_without_parsing_statements() -> None:
    observation = _companyyear_state_quality_observation(
        (
            {
                "effect_digest": "a" * 64,
                "summary": "Atlas has three current entries.",
                "prior_summary": None,
                "source_types": [],
                "authority_notes": [],
                "supporting_contents": [],
                "active_entries": [
                    {
                        "entry_version_id": "status-v1",
                        "dimension": "execution status",
                        "statement": "Atlas is blocked.",
                    },
                    {
                        "entry_version_id": "legacy-v1",
                        "dimension": None,
                        "statement": "Legacy Atlas orientation.",
                    },
                    {
                        "entry_version_id": "duplicate-v1",
                        "dimension": " Execution   Status ",
                        "statement": "Atlas is queued.",
                    },
                ],
            },
            {
                "effect_digest": "b" * 64,
                "summary": "Beacon is in review.",
                "prior_summary": None,
                "source_types": [],
                "authority_notes": [],
                "supporting_contents": [],
                "active_entries": [
                    {
                        "entry_version_id": "beacon-status-v1",
                        "dimension": "execution status",
                        "statement": "Beacon is in review.",
                    }
                ],
            },
        )
    )

    assert observation["state_active_entry_count"] == 4
    assert observation["state_max_active_entry_count"] == 3
    assert observation["state_unlabeled_active_entry_count"] == 1
    assert observation["state_exact_dimension_collision_count"] == 1
    assert observation["violation_effects"] == [
        {
            "effect_digest": "a" * 64,
            "flags": ["unlabeled_active_entry", "exact_dimension_collision"],
        }
    ]


def test_diagnostic_report_counts_late_resolution_distance_and_settlement_once(
    tmp_path: Path,
) -> None:
    path = tmp_path / "events.jsonl"
    journal = CorpusExecutionJournal(path, "resolution-diagnostic-run")
    for ordinal, status, evaluated, terminal in (
        (1, "open", 1, None),
        (
            9,
            "resolved",
            9,
            {
                "disposition": "completed_with_investigations",
                "investigation_receipt": {
                    "opened_investigation_ids": [],
                    "deduplicated_investigation_ids": [],
                    "kept_open_investigation_ids": [],
                    "resolved_investigation_ids": ["investigation-0BE61D"],
                    "rejected_investigation_ids": [],
                    "expired_investigation_ids": [],
                    "open_investigation_backlog": 0,
                    "settlements": [
                        {
                            "investigation_id": "investigation-0BE61D",
                            "durability": "reusable_structure",
                            "represented_by_proposition_id": None,
                        }
                    ],
                },
            },
        ),
    ):
        signal_id = f"resolution-signal-{ordinal}"
        journal.append(
            "signal_processed",
            "completed",
            ordinal=ordinal,
            signal_id=signal_id,
            details={"normalized": {"role": "routine", "content_characters": 10}},
        )
        run = {"semantic_run_id": f"resolution-run-{ordinal}"}
        if terminal is not None:
            run["terminal_outcome"] = terminal
        journal.append(
            "runtime_trace",
            "completed",
            ordinal=ordinal,
            signal_id=signal_id,
            details={
                "semantic_runs": [run],
                "investigations": [
                    {
                        "investigation_id": "investigation-0BE61D",
                        "status": status,
                        "created_evidence_sequence": 1,
                        "last_evaluated_evidence_sequence": evaluated,
                    }
                ],
            },
        )

    report = diagnostic_report(path)
    frontier = report["investigation_frontier"]

    assert frontier["investigations_resolved"] == 1
    assert frontier["investigation_resolutions_reusable_with_memory_action"] == 1
    assert frontier["resolution_evidence_distance"] == {
        "count": 1,
        "max": 8.0,
        "mean": 8.0,
        "min": 8.0,
        "p50": 8.0,
        "p95": 8.0,
    }
