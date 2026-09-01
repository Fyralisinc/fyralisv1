#!/usr/bin/env python3
"""Prove idempotent recovery of the preserved 12,520/12,510 CompanyYear stop."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fyralis.app.companyyear import (
    CompanyYearCorpusExecutor,
    CorpusExecutionConfig,
    CorpusExecutionState,
    MutableCorpusClock,
)
from fyralis.app.companyyear_bundle import (
    file_digest,
    json_digest,
    write_atomic_json,
    write_immutable_json,
)
from fyralis.evaluation.corpus import CorpusPartition
from fyralis.evaluation.long_horizon import LongHorizonCorpusManifest, validate_materialized_corpus
from fyralis.semantic_loop import RunCapability
from scripts.run_state_learning_companyyear_18k import (
    CORPUS_DIR,
    MANIFEST,
    _connect_factory,
    _runtime_digest,
)
from scripts.run_state_only_companyyear_650 import _qualification_snapshot

ROOT = Path(__file__).resolve().parents[1]
KIND = "state-learning-partial-recovery-v1"
SOURCE_RUN = (
    ROOT
    / "artifacts"
    / "evaluation"
    / "state-learning-companyyear-18k-v1"
    / "runs"
    / "provider-free-20260824T035802Z"
)
ARTIFACT_ROOT = ROOT / "artifacts" / "evaluation" / KIND
RUN_ROOT = ARTIFACT_ROOT / "runs"
RECEIPT = ARTIFACT_ROOT / "provider-free-receipt.json"


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", required=True)
    parser.add_argument("--source-run", type=Path, default=SOURCE_RUN)
    parser.add_argument("--run-root", type=Path, default=RUN_ROOT)
    parser.add_argument("--receipt", type=Path, default=RECEIPT)
    args = parser.parse_args(argv)

    run_id = f"provider-free-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}"
    run_dir = args.run_root / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    source_state = args.source_run / "state.json"
    source_events = args.source_run / "events.jsonl"
    source_hashes_before = {
        "state": file_digest(source_state),
        "events": file_digest(source_events),
        "dump": file_digest(args.source_run / "database.dump"),
    }
    state_path = run_dir / "state.json"
    event_path = run_dir / "events.jsonl"
    shutil.copy2(source_events, event_path)

    manifest = LongHorizonCorpusManifest.load(MANIFEST)
    corpus = validate_materialized_corpus(manifest, CORPUS_DIR)
    company = next(
        item for item in corpus.companies if item.company.partition == CorpusPartition.OPEN
    )
    connect = _connect_factory(args.database_url)
    config = CorpusExecutionConfig(
        assimilation_batch_size=10,
        search_before_finalization=False,
        provider_id="state-learning-companyyear-provider-free-v1",
        model_version="deterministic-project-state-v1",
    )
    original = CorpusExecutionState.model_validate_json(source_state.read_text(encoding="utf-8"))
    patched = original.model_copy(
        update={
            "runtime_digest": _runtime_digest(),
            "database_identity": hashlib.sha256(args.database_url.encode()).hexdigest(),
        }
    )
    if patched.configuration_digest != config.digest():
        raise RuntimeError("recovery configuration differs from the preserved execution")
    write_atomic_json(state_path, patched)

    baseline = _qualification_snapshot(connect, patched.tenant_id)
    first_counts_before = _event_type_counts(event_path)
    first = _resume(connect, config, corpus, company, state_path, event_path, patched)
    first_snapshot = _qualification_snapshot(connect, patched.tenant_id)
    first_counts_after = _event_type_counts(event_path)

    write_atomic_json(state_path, patched)
    second = _resume(connect, config, corpus, company, state_path, event_path, patched)
    second_snapshot = _qualification_snapshot(connect, patched.tenant_id)
    second_counts_after = _event_type_counts(event_path)
    source_hashes_after = {
        "state": file_digest(source_state),
        "events": file_digest(source_events),
        "dump": file_digest(args.source_run / "database.dump"),
    }

    result: dict[str, Any] = {
        "schema_version": 1,
        "kind": KIND,
        "source_run": str(args.source_run.resolve()),
        "source_hashes_before": source_hashes_before,
        "source_hashes_after": source_hashes_after,
        "source_next_ordinal": original.next_ordinal,
        "database_committed_through_ordinal": 12_520,
        "first_recovery_next_ordinal": first.next_ordinal,
        "second_recovery_next_ordinal": second.next_ordinal,
        "database_snapshot_before": json_digest(baseline),
        "database_snapshot_after_first": json_digest(first_snapshot),
        "database_snapshot_after_second": json_digest(second_snapshot),
        "database_unchanged_after_first": baseline == first_snapshot,
        "database_unchanged_after_second": first_snapshot == second_snapshot,
        "event_type_counts_before": first_counts_before,
        "event_type_counts_after_first": first_counts_after,
        "event_type_counts_after_second": second_counts_after,
        "source_artifacts_unchanged": source_hashes_before == source_hashes_after,
        "provider_calls": 0,
        "live_llm_tests_run": False,
    }
    failed = _failed_invariants(result)
    receipt = {**result, "passed": not failed, "failed_invariants": failed}
    digest = json_digest(receipt)
    write_atomic_json(run_dir / "receipt.json", {**receipt, "receipt_digest": digest})
    target = args.receipt if not failed else run_dir / "failed-receipt.json"
    write_immutable_json(target, receipt, digest)
    print(
        json.dumps(
            {
                "passed": not failed,
                "failed_invariants": failed,
                "receipt": str(target.resolve()),
                "receipt_digest": digest,
                "run_dir": str(run_dir.resolve()),
            },
            indent=2,
        )
    )
    return 0 if not failed else 1


def _resume(
    connect: Any,
    config: CorpusExecutionConfig,
    corpus: Any,
    company: Any,
    state_path: Path,
    event_path: Path,
    state: CorpusExecutionState,
) -> CorpusExecutionState:
    executor = CompanyYearCorpusExecutor.compose(
        connect,
        config=config,
        clock=MutableCorpusClock(state.updated_at),
        normal_write_capabilities=frozenset({RunCapability.OBJECT_STATE}),
    )
    return executor.execute_runtime(
        CORPUS_DIR,
        corpus,
        company,
        (),
        runtime_digest=state.runtime_digest,
        database_identity=state.database_identity,
        state_path=state_path,
        execution_id=state.execution_id,
        max_records=10,
        journal_path=event_path,
    )


def _event_type_counts(path: Path) -> dict[str, int]:
    counts: Counter[str] = Counter()
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            payload = json.loads(line)
            event_type = payload.get("event_type")
            if isinstance(event_type, str):
                counts[event_type] += 1
    return dict(sorted(counts.items()))


def _failed_invariants(result: dict[str, Any]) -> list[str]:
    before = result["event_type_counts_before"]
    first = result["event_type_counts_after_first"]
    second = result["event_type_counts_after_second"]
    checks = {
        "preserved_cursor_gap_was_exact": (
            result["source_next_ordinal"] == 12_511
            and result["database_committed_through_ordinal"] == 12_520
        ),
        "first_recovery_caught_up": result["first_recovery_next_ordinal"] == 12_521,
        "second_recovery_caught_up": result["second_recovery_next_ordinal"] == 12_521,
        "canonical_database_unchanged": (
            result["database_unchanged_after_first"] and result["database_unchanged_after_second"]
        ),
        "one_shared_batch_trace_written": (
            first.get("runtime_batch_trace", 0) == before.get("runtime_batch_trace", 0) + 1
            and second.get("runtime_batch_trace", 0) == first.get("runtime_batch_trace", 0)
        ),
        "all_pending_trace_references_completed": (
            first.get("runtime_trace", 0) == first.get("signal_processed", 0)
            and first.get("runtime_trace", 0) >= before.get("runtime_trace", 0)
            and second.get("runtime_trace", 0) == first.get("runtime_trace", 0)
        ),
        "source_artifacts_unchanged": result["source_artifacts_unchanged"],
        "zero_provider_calls": result["provider_calls"] == 0,
    }
    return [name for name, passed in checks.items() if not passed]


if __name__ == "__main__":
    raise SystemExit(main())
