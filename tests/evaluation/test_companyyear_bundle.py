import json
from pathlib import Path

from fyralis_evaluation.companyyear_bundle import (
    CorpusExecutionJournal,
    diagnostic_report,
    iter_execution_events,
    safe_database_url,
)


def test_execution_journal_is_append_only_idempotent_and_diagnosable(tmp_path: Path) -> None:
    path = tmp_path / "events.jsonl"
    journal = CorpusExecutionJournal(path, "execution-1")
    first = journal.append(
        "signal_processed",
        "completed",
        event_id="signal-1",
        ordinal=1,
        signal_id="delivery-1",
        details={
            "source": {"source_key": "slack", "provider_name": "Slack"},
            "evidence": {
                "disposition": "inserted_initial",
                "semantic_route": "assimilate",
            },
            "durations_ms": {"normalization": 2.5, "evidence_append": 4.0},
        },
    )
    replay = journal.append(
        "signal_processed",
        "completed",
        event_id="signal-1",
        ordinal=1,
        signal_id="delivery-1",
    )
    assert [item.signal_id for item in journal.pending_signal_events()] == ["delivery-1"]
    journal.append(
        "runtime_trace",
        "completed",
        event_id="runtime-trace-1",
        ordinal=1,
        signal_id="delivery-1",
    )
    journal.append(
        "worker_drain",
        "completed",
        details={"durations_ms": {"worker_drain": 10.0}},
    )

    events = tuple(iter_execution_events(path))
    report = diagnostic_report(path)

    assert replay == first
    assert journal._event("signal-1") == first
    assert journal._event("missing") is None
    assert journal.pending_signal_events() == ()
    assert [item.sequence for item in events] == [1, 2, 3]
    assert report["event_count"] == 3
    assert report["source_counts"] == {"slack": 1}
    assert report["provider_counts"] == {"Slack": 1}
    assert report["duration_ms"]["normalization"]["p95"] == 2.5
    assert report["duration_ms"]["worker_drain"]["max"] == 10.0


def test_batch_trace_is_stored_once_and_signal_references_resume_idempotently(
    tmp_path: Path,
) -> None:
    path = tmp_path / "events.jsonl"
    journal = CorpusExecutionJournal(path, "execution-batch-trace")
    for ordinal in (1, 2):
        journal.append(
            "signal_processed",
            "completed",
            event_id=f"signal-{ordinal}",
            ordinal=ordinal,
            signal_id=f"delivery-{ordinal}",
        )
    shared = {
        "evidence_ids": ["evidence-1", "evidence-2"],
        "assimilation_batches": [
            {"batch_id": "batch-1", "evidence_id": "evidence-1"},
            {"batch_id": "batch-1", "evidence_id": "evidence-2"},
        ],
        "assimilation_jobs": [],
        "reconciliation": [],
        "reconciliation_admissions": [],
        "semantic_runs": [{"semantic_run_id": "run-1"}],
        "evidence_propositions": [],
    }
    journal.append(
        "runtime_batch_trace",
        "completed",
        event_id="runtime-batch-trace-batch-1",
        details=shared,
    )
    journal.append(
        "runtime_trace",
        "completed",
        event_id="runtime-trace-1",
        ordinal=1,
        signal_id="delivery-1",
        details={
            "batch_trace_event_id": "runtime-batch-trace-batch-1",
            "evidence_id": "evidence-1",
        },
    )

    resumed = CorpusExecutionJournal(path, "execution-batch-trace")
    assert [item.signal_id for item in resumed.pending_signal_events()] == ["delivery-2"]
    resumed.append(
        "runtime_batch_trace",
        "completed",
        event_id="runtime-batch-trace-batch-1",
        details=shared,
    )
    resumed.append(
        "runtime_trace",
        "completed",
        event_id="runtime-trace-2",
        ordinal=2,
        signal_id="delivery-2",
        details={
            "batch_trace_event_id": "runtime-batch-trace-batch-1",
            "evidence_id": "evidence-2",
        },
    )

    assert resumed.pending_signal_events() == ()
    physical = [json.loads(line) for line in path.read_text().splitlines()]
    assert sum(item["event_type"] == "runtime_batch_trace" for item in physical) == 1
    assert sum(item["event_type"] == "runtime_trace" for item in physical) == 2
    logical = tuple(iter_execution_events(path))
    traces = [item for item in logical if item.event_type == "runtime_trace"]
    assert len(logical) == 4
    assert [item.details["evidence_id"] for item in traces] == ["evidence-1", "evidence-2"]
    assert all(item.details["semantic_runs"] == [{"semantic_run_id": "run-1"}] for item in traces)
    assert [item.details["assimilation_batches"][0]["evidence_id"] for item in traces] == [
        "evidence-1",
        "evidence-2",
    ]


def test_safe_database_url_removes_only_the_password() -> None:
    assert (
        safe_database_url("postgresql://alice:secret@db.example:5433/fyralis?sslmode=require")
        == "postgresql://alice@db.example:5433/fyralis?sslmode=require"
    )
    assert safe_database_url("postgresql:///fyralis") == "postgresql:///fyralis"
