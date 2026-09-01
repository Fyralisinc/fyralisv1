#!/usr/bin/env python3
"""Run a 200-signal multi-source pilot with automatic Scientific Learning."""

from __future__ import annotations

import gzip
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from fyralis.app.companyyear_bundle import json_digest, write_immutable_json
from fyralis.evaluation import NativeSourceRecord
from fyralis.semantic_loop import LearningDiscoveryOutput, LearningFrontierDismissal
from scripts import run_chronological_automatic_learning_live_canary as chronological
from scripts import run_full_system_e2e_100 as full

ROOT = Path(__file__).resolve().parents[1]
KIND = "multisource-automatic-learning-pilot-200-v1"
ARTIFACT_ROOT = ROOT / "artifacts" / "evaluation" / KIND
RUN_ROOT = ARTIFACT_ROOT / "runs"
PREFLIGHT = ARTIFACT_ROOT / "provider-free-preflight-v4.json"
QUALITY_REVIEW = "pilot-quality-v1.json"
SIGNAL_COUNT = 200
BATCH_SIZE = 20
RESTART_AFTER = 100
EXPECTED_BATCH_COUNT = 10
SEMANTIC_CALL_LIMIT = 50
LEARNING_CALL_LIMIT = 70
REQUIRED_SOURCE_KEYS = frozenset(
    {"issue_tracker", "executive_email", "wiki", "document_drive"}
)
SLACK_SOURCE_KEYS = frozenset({"team_chat", "incident_chat"})


class _ProviderFreeScientificModel(chronological._ProviderFreeScientificModel):
    """Prove the chronological cohort and conservatively dismiss unrelated natural frontiers."""

    def discover_learning(self, request: Any) -> LearningDiscoveryOutput:
        if any(
            item.dimension == chronological.STATUS_DIMENSION
            for item in request.frontier_entries
        ):
            return super().discover_learning(request)
        self.discovery_requests.append(request)
        return LearningDiscoveryOutput(
            seeds=(),
            dismissed=tuple(
                LearningFrontierDismissal(
                    entry_version_id=item.entry_version_id,
                    reason=(
                        "Provider-free control preserves semantic abstention outside the cohort."
                    ),
                )
                for item in sorted(
                    request.frontier_entries,
                    key=lambda entry: entry.entry_version_id,
                )
            ),
        )


def _quality_review(run_dir: Path) -> bool:
    receipt_path = run_dir / "receipt.json"
    export_path = run_dir / "tenant-state.jsonl.gz"
    native_path = run_dir / "input" / "runtime" / "open-native-records.jsonl.gz"
    if not receipt_path.exists() or not export_path.exists() or not native_path.exists():
        return False
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    learning = receipt.get("learning", {})
    frontiers = learning.get("frontiers", []) if isinstance(learning, dict) else []
    outcomes = learning.get("seed_outcomes", []) if isinstance(learning, dict) else []

    source_counts: Counter[str] = Counter()
    with gzip.open(native_path, "rt", encoding="utf-8") as stream:
        for line in stream:
            source_counts[NativeSourceRecord.model_validate_json(line).source_key] += 1

    observed: dict[str, list[tuple[int, str]]] = defaultdict(list)
    formation_counts: Counter[str] = Counter()
    operation_counts: Counter[str] = Counter()
    with gzip.open(export_path, "rt", encoding="utf-8") as stream:
        for line in stream:
            record = json.loads(line)
            if (
                record.get("schema") != "semantic_runs"
                or record.get("table") != "object_local_state_entry_versions"
            ):
                continue
            row = record["row"]
            formation_counts[row["formation_mode"]] += 1
            operation_counts[row["operation"]] += 1
            if row["formation_mode"] == "observed":
                observed[row["entry_id"]].append(
                    (int(row["entry_version"]), row["operation"])
                )

    revised_lineages = sum(
        any(operation == "revise" for _, operation in versions)
        for versions in observed.values()
    )
    closed_lineages = sum(
        any(operation == "close" for _, operation in versions)
        for versions in observed.values()
    )
    seed_count = sum(len(frontier.get("seed_ids", [])) for frontier in frontiers)
    valid_outcomes = all(
        outcome.get("disposition") in {"no_candidate", "investigation", "learned_belief"}
        for outcome in outcomes
    )
    frontier_widths = [
        int(frontier.get("through_learning_sequence", 0))
        - int(frontier.get("from_learning_sequence", 0))
        for frontier in frontiers
    ]
    checks = {
        "base_full_system_gate_passed": receipt.get("passed") is True,
        "ten_true_width_20_batches": (
            len(receipt.get("batches", [])) == EXPECTED_BATCH_COUNT
            and all(item.get("member_count") == BATCH_SIZE for item in receipt.get("batches", []))
        ),
        "at_least_40_source_systems": len(source_counts) >= 40,
        "required_collaboration_sources_present": (
            set(source_counts) >= REQUIRED_SOURCE_KEYS
            and bool(set(source_counts) & SLACK_SOURCE_KEYS)
        ),
        "observed_state_created": formation_counts["observed"] >= 16,
        "state_history_revised_or_closed": revised_lineages >= 8 or closed_lineages >= 1,
        "automatic_learning_checkpointed_every_boundary": len(frontiers) == 11,
        "learning_frontier_never_saturated": max(frontier_widths, default=0) < 64,
        "automatic_learning_discovered_work": learning.get("discovery_request_count", 0) >= 1,
        "at_least_one_hypothesis_tested": learning.get("hypothesis_request_count", 0) >= 1,
        "every_seed_has_terminal_outcome": seed_count == len(outcomes),
        "all_learning_outcomes_valid": valid_outcomes,
        "automatic_replay_zero_calls": receipt.get("invariants", {}).get(
            "automatic_learning_replay_zero_calls"
        )
        is True,
        "learning_backlog_below_trigger": receipt.get("invariants", {}).get(
            "automatic_learning_tail_below_trigger_threshold"
        )
        is True,
    }
    review = {
        "schema_version": 1,
        "kind": KIND,
        "execution_id": receipt.get("execution_id"),
        "receipt_digest": receipt.get("receipt_digest"),
        "source_system_counts": dict(sorted(source_counts.items())),
        "state": {
            "formation_counts": dict(sorted(formation_counts.items())),
            "operation_counts": dict(sorted(operation_counts.items())),
            "observed_lineage_count": len(observed),
            "revised_lineage_count": revised_lineages,
            "closed_lineage_count": closed_lineages,
        },
        "learning": {
            "frontier_count": len(frontiers),
            "seed_count": seed_count,
            "outcome_counts": dict(
                sorted(Counter(item.get("disposition") for item in outcomes).items())
            ),
        },
        "checks": checks,
        "passed": all(checks.values()),
        "proof_boundary": (
            "Provider-free structural proof of 200 assimilations plus one revision probe, with "
            "an engineered 16-record Learning cohort; live semantic quality is not proven."
            if receipt.get("lane") == "provider_free"
            else "One bounded live synthetic multi-source pilot of 200 assimilations plus one "
            "revision probe, with an engineered 16-record Learning cohort; production "
            "connectors, broad semantic recall, deployment and production reliability are not "
            "proven."
        ),
    }
    write_immutable_json(run_dir / QUALITY_REVIEW, review, json_digest(review))
    return bool(review["passed"])


def _configure_runner() -> None:
    chronological.KIND = KIND
    chronological.ARTIFACT_ROOT = ARTIFACT_ROOT
    chronological.RUN_ROOT = RUN_ROOT
    chronological.PREFLIGHT = PREFLIGHT
    chronological.SIGNAL_COUNT = SIGNAL_COUNT
    chronological.BATCH_SIZE = BATCH_SIZE
    chronological.RESTART_AFTER = RESTART_AFTER
    chronological.EXPECTED_BATCH_COUNT = EXPECTED_BATCH_COUNT
    chronological.SEMANTIC_CALL_LIMIT = SEMANTIC_CALL_LIMIT
    chronological.LEARNING_CALL_LIMIT = LEARNING_CALL_LIMIT
    chronological._configure_runner()
    full._ProviderFreeScientificLearningModel = _ProviderFreeScientificModel  # type: ignore[misc]
    full._RUNTIME_PATHS = tuple(
        dict.fromkeys(
            (*full._RUNTIME_PATHS, "scripts/run_multisource_automatic_learning_pilot_200.py")
        )
    )


def main(argv: tuple[str, ...] | None = None) -> int:
    _configure_runner()
    arguments = tuple(sys.argv[1:]) if argv is None else argv
    run_root = RUN_ROOT
    if "--run-root" in arguments:
        index = arguments.index("--run-root")
        if index + 1 >= len(arguments):
            raise RuntimeError("--run-root requires a path")
        run_root = Path(arguments[index + 1])
    before = set(run_root.iterdir()) if run_root.exists() else set()
    result = full.main(argv)
    after = set(run_root.iterdir()) if run_root.exists() else set()
    created = sorted(after - before)
    if result != 0 or len(created) != 1:
        return result or 1
    return 0 if _quality_review(created[0]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
