#!/usr/bin/env python3
"""Prove automatic Scientific Learning from naturally versioned current State.

The assay processes two genuine batches of twenty signals. Eight Projects enter an active
release-readiness review in batch one, then receive a changed current readiness answer in batch
two. This lets normal ADD/REVISE assimilation create the longitudinal State trajectories consumed
by automatic Scientific Learning. Historical-only State recording is intentionally not involved.
"""

from __future__ import annotations

import gzip
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from fyralis.app.companyyear_bundle import json_digest, write_immutable_json
from fyralis.evaluation import NativeSourceRecord
from fyralis.evaluation.native_sources import emit_native_record
from fyralis.foundation import RunHandle
from fyralis.semantic_loop import (
    LearningDiscoveryOutput,
    LearningFrontierDismissal,
    ObjectLocalStateRevisionSupportMode,
    SemanticTurnRequest,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryRevision,
    UpdateObjectStateCall,
)
from scripts import run_automatic_scientific_learning_live_canary as historical
from scripts import run_canonical_learning_20_canary as canonical
from scripts import run_full_system_e2e_100 as full

ROOT = Path(__file__).resolve().parents[1]
KIND = "chronological-automatic-scientific-learning-live-v1"
ARTIFACT_ROOT = ROOT / "artifacts" / "evaluation" / KIND
RUN_ROOT = ARTIFACT_ROOT / "runs"
PREFLIGHT = ARTIFACT_ROOT / "provider-free-preflight-v2.json"
QUALITY_REVIEW = "automatic-learning-quality-v1.json"
SIGNAL_COUNT = 40
BATCH_SIZE = 20
RESTART_AFTER = 20
EXPECTED_BATCH_COUNT = 2
SEMANTIC_CALL_LIMIT = 16
LEARNING_CALL_LIMIT = 26
STATUS_DIMENSION = "current standard release-readiness status"


class _ProviderFreeSemanticModel(canonical._CanonicalProviderFreeSemanticModel):
    """Create the same ADD-then-REVISE trajectories expected from the live semantic model."""

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        if request.mode.value == "question":
            return super().deliberate(request)

        names = {item.handle: item.canonical_name for item in request.context.resolved_objects}
        states = {item.object_handle: item for item in request.object_local_states}
        additions: dict[RunHandle, list[StateEntryAdd]] = defaultdict(list)
        revisions: dict[RunHandle, list[StateEntryRevision]] = defaultdict(list)

        for evidence in request.context.visible_evidence:
            if (
                evidence.handle not in request.context.trigger.evidence_handles
                or "standard release-readiness review" not in evidence.content
                or "Current release-readiness status" not in evidence.content
            ):
                continue
            project = next(
                (
                    handle
                    for handle in evidence.bound_object_handles
                    if names.get(handle, "").startswith("Project ")
                ),
                None,
            )
            if project is None:
                continue
            current = next(
                (
                    entry
                    for entry in (() if states.get(project) is None else states[project].entries)
                    if entry.dimension == STATUS_DIMENSION
                ),
                None,
            )
            if current is None:
                additions[project].append(
                    StateEntryAdd(
                        dimension=STATUS_DIMENSION,
                        statement=evidence.content,
                        basis_evidence_handles=(evidence.handle,),
                    )
                )
            else:
                revisions[project].append(
                    StateEntryRevision(
                        entry=current.entry,
                        support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                        statement=evidence.content,
                        basis_evidence_handles=(evidence.handle,),
                    )
                )

        owners = set(additions) | set(revisions)
        if owners:
            return SemanticTurnResponse(
                calls=tuple(
                    UpdateObjectStateCall(
                        object=owner,
                        add=tuple(additions[owner]),
                        revise=tuple(revisions[owner]),
                    )
                    for owner in sorted(owners, key=str)
                )
            )
        return super().deliberate(request)


class _ProviderFreeScientificModel(historical._ProviderFreeScientificModel):
    """Dismiss pending-only observations, then require real two-version trajectories."""

    def discover_learning(self, request: Any) -> LearningDiscoveryOutput:
        relevant = tuple(
            item for item in request.frontier_entries if item.dimension == STATUS_DIMENSION
        )
        if relevant and all("awaiting approval" in item.statement for item in relevant):
            self.discovery_requests.append(request)
            return LearningDiscoveryOutput(
                seeds=(),
                dismissed=tuple(
                    LearningFrontierDismissal(
                        entry_version_id=item.entry_version_id,
                        reason="Approval outcomes are not yet observed for this active review.",
                    )
                    for item in sorted(
                        request.frontier_entries,
                        key=lambda entry: entry.entry_version_id,
                    )
                ),
            )
        return super().discover_learning(request)

    def test_learning_hypothesis(self, request: Any) -> Any:
        if len(request.trajectories) != len(historical._EPISODES) or any(
            len(trajectory.entries) != 2 for trajectory in request.trajectories
        ):
            raise RuntimeError(
                "chronological canary did not expose eight exact two-version trajectories"
            )
        return super().test_learning_hypothesis(request)


def _materialize_runtime_slice(
    source_root: Path,
    source_corpus: Any,
    source_company: Any,
    output_root: Path,
) -> tuple[Path, Any, Any, tuple[Any, ...], Any]:
    canonical.SIGNAL_COUNT = SIGNAL_COUNT
    slice_root, corpus, company, initial, revision = canonical._materialize_runtime_slice(
        source_root,
        source_corpus,
        source_company,
        output_root,
    )

    entity_path = slice_root / company.entities.path
    with gzip.open(entity_path, "rt", encoding="utf-8") as stream:
        entities = [json.loads(line) for line in stream]
    projects = [item for item in entities if item["entity_type"] == "project"]
    vendors = [item for item in entities if item["entity_type"] == "vendor"]
    preserved_ids = {revision.supersedes_signal_id}
    accessible = next(
        item
        for item in initial
        if not item.required_compartments and full._PROJECT_STATUS.search(item.content)
    )
    restricted = next(
        item
        for item in initial
        if item.required_compartments and full._PROJECT_STATUS.search(item.content)
    )
    preserved_ids.update((accessible.signal_id, restricted.signal_id))
    preserved_project_ids = {
        entity_id
        for signal in initial
        if signal.signal_id in preserved_ids
        for entity_id in signal.entity_ids
        if entity_id.startswith("project-")
    }
    project_usage = Counter(
        entity_id
        for signal in initial
        for entity_id in signal.entity_ids
        if entity_id.startswith("project-")
    )
    episode_projects = sorted(
        (item for item in projects if item["entity_id"] not in preserved_project_ids),
        key=lambda item: (project_usage[item["entity_id"]], item["entity_id"]),
    )[: len(historical._EPISODES)]
    if len(episode_projects) != len(historical._EPISODES) or not vendors:
        raise RuntimeError("source catalog lacks the Objects required by the chronological canary")
    vendor = vendors[0]

    def candidates(start: int, stop: int) -> tuple[Any, ...]:
        eligible = (
            item
            for item in initial
            if (
                start <= item.ordinal <= stop
                and item.role.value in {"routine", "long_document"}
                and not item.required_compartments
                and item.signal_id not in preserved_ids
            )
        )
        selected = tuple(
            sorted(eligible, key=lambda item: item.ordinal)[: len(historical._EPISODES)]
        )
        if len(selected) != len(historical._EPISODES):
            raise RuntimeError(f"batch {start}-{stop} lacks eight replaceable routine records")
        return selected

    first_batch = candidates(1, BATCH_SIZE)
    second_batch = candidates(BATCH_SIZE + 1, BATCH_SIZE * 2)
    replacements: dict[str, Any] = {}
    for first, second, project, (condition, outcome) in zip(
        first_batch,
        second_batch,
        episode_projects,
        historical._EPISODES,
        strict=True,
    ):
        if second.occurred_at < first.occurred_at or second.arrived_at < first.arrived_at:
            raise RuntimeError("chronological episode update precedes its initial active status")
        project_name = project["canonical_name"]
        common_ids = tuple(
            dict.fromkeys((first.author_id, project["entity_id"], vendor["entity_id"]))
        )
        first_content = (
            f"{vendor['canonical_name']} operates the standard release-readiness review used by "
            f"{project_name}. An authoritative release-operations update records the active "
            f"review for {project_name}. Current release-readiness status for {project_name}: "
            f"awaiting approval after it {condition}."
        )
        second_content = (
            f"{vendor['canonical_name']} operates the same standard release-readiness review for "
            f"{project_name}. An authoritative release-operations update changes the current "
            f"answer. Current release-readiness status for {project_name}: approved and awaiting "
            f"deployment; it {outcome} after it {condition}."
        )
        replacements[first.signal_id] = first.model_copy(
            update={
                "content": first_content,
                "entity_ids": common_ids,
                "role": next(item.role for item in initial if item.role.value == "routine"),
                "narrative_arc_id": None,
                "duplicate_of": None,
                "predecessor_revision_key": None,
                "supersedes_signal_id": None,
            }
        )
        replacements[second.signal_id] = second.model_copy(
            update={
                "content": second_content,
                "entity_ids": tuple(
                    dict.fromkeys((second.author_id, project["entity_id"], vendor["entity_id"]))
                ),
                "role": next(item.role for item in initial if item.role.value == "routine"),
                "narrative_arc_id": None,
                "duplicate_of": None,
                "predecessor_revision_key": None,
                "supersedes_signal_id": None,
            }
        )

    rewritten_initial = tuple(replacements.get(item.signal_id, item) for item in initial)
    native_path = slice_root / company.native_records.path
    with gzip.open(native_path, "rt", encoding="utf-8") as stream:
        native_by_id = {
            item.delivery_id: item
            for item in (NativeSourceRecord.model_validate_json(line) for line in stream)
        }
    rewritten_native = tuple(
        emit_native_record(signal.native_intent(), {})
        if signal.signal_id in replacements
        else native_by_id[signal.signal_id]
        for signal in (*rewritten_initial, revision)
    )
    full._write_gzip_models(native_path, rewritten_native)
    signal_path = slice_root / company.signals.path
    full._write_gzip_models(signal_path, (*rewritten_initial, revision))
    native_contract = full._materialized_file(
        company.native_records, native_path, SIGNAL_COUNT + 1
    )
    signal_contract = full._materialized_file(company.signals, signal_path, SIGNAL_COUNT + 1)
    role_counts = Counter(item.role.value for item in (*rewritten_initial, revision))
    metrics = company.metrics.model_copy(
        update={
            "role_counts": dict(sorted(role_counts.items())),
            "signal_digest": signal_contract.uncompressed_sha256,
            "native_record_digest": native_contract.uncompressed_sha256,
        }
    )
    rewritten_company = company.model_copy(
        update={
            "metrics": metrics,
            "native_records": native_contract,
            "signals": signal_contract,
        }
    )
    rewritten_corpus = corpus.model_copy(
        update={
            "companies": (rewritten_company,),
            "corpus_digest": json_digest(
                {
                    "source_corpus_digest": source_corpus.corpus_digest,
                    "signal_digest": signal_contract.uncompressed_sha256,
                    "native_record_digest": native_contract.uncompressed_sha256,
                }
            ),
        }
    )
    return slice_root, rewritten_corpus, rewritten_company, rewritten_initial, revision


def _quality_review(run_dir: Path) -> bool:
    receipt_path = run_dir / "receipt.json"
    if not receipt_path.exists():
        return False
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    learning = receipt.get("learning", {})
    outcomes = learning.get("seed_outcomes", []) if isinstance(learning, dict) else []
    learned = [item for item in outcomes if item.get("disposition") == "learned_belief"]
    frontiers = learning.get("frontiers", []) if isinstance(learning, dict) else []
    state_counts = receipt.get("table_counts", {})
    histories: dict[str, list[tuple[int, str]]] = defaultdict(list)
    with gzip.open(run_dir / "tenant-state.jsonl.gz", "rt", encoding="utf-8") as stream:
        for line in stream:
            record = json.loads(line)
            if (
                record.get("schema") != "semantic_runs"
                or record.get("table") != "object_local_state_entry_versions"
            ):
                continue
            row = record["row"]
            if row.get("formation_mode") != "observed" or row.get("dimension") != STATUS_DIMENSION:
                continue
            histories[row["entry_id"]].append((row["entry_version"], row["operation"]))
    exact_histories = len(histories) == len(historical._EPISODES) and all(
        sorted(versions) == [(1, "add"), (2, "revise")] for versions in histories.values()
    )
    checks = {
        "base_gate_passed": receipt.get("passed") is True,
        "two_true_width_20_batches": len(receipt.get("batches", [])) == 2,
        "observed_state_history_created": state_counts.get(
            "semantic_runs.object_local_state_entry_versions", 0
        )
        >= 16,
        "eight_exact_add_revise_histories": exact_histories,
        "discovery_called_after_state_changes": learning.get("discovery_request_count", 0) >= 2,
        "batch_two_revision_frontier_seeded": any(
            frontier.get("from_learning_sequence") == 8
            and frontier.get("through_learning_sequence") == 16
            and frontier.get("provider_calls") == 1
            and bool(frontier.get("seed_ids"))
            for frontier in frontiers
        ),
        "hypothesis_called": learning.get("hypothesis_request_count", 0) >= 1,
        "learned_belief_admitted": bool(learned),
        "synthesized_state_written": any(item.get("state_write") for item in learned),
        "automatic_replay_zero_calls": receipt.get("invariants", {}).get(
            "automatic_learning_replay_zero_calls"
        )
        is True,
    }
    review = {
        "schema_version": 1,
        "kind": KIND,
        "execution_id": receipt.get("execution_id"),
        "receipt_digest": receipt.get("receipt_digest"),
        "checks": checks,
        "passed": all(checks.values()),
        "seed_outcomes": outcomes,
    }
    write_immutable_json(run_dir / QUALITY_REVIEW, review, json_digest(review))
    return bool(review["passed"])


def _configure_runner() -> None:
    historical.EPISODE_DIMENSION = STATUS_DIMENSION
    full.KIND = KIND
    full.ARTIFACT_ROOT = ARTIFACT_ROOT
    full.RUN_ROOT = RUN_ROOT
    full.PREFLIGHT = PREFLIGHT
    full.SIGNAL_COUNT = SIGNAL_COUNT
    full.BATCH_SIZE = BATCH_SIZE
    full.RESTART_AFTER = RESTART_AFTER
    full.EXPECTED_BATCH_COUNT = EXPECTED_BATCH_COUNT
    full.SEMANTIC_CALL_LIMIT = SEMANTIC_CALL_LIMIT
    full.LEARNING_CALL_LIMIT = LEARNING_CALL_LIMIT
    full.TOTAL_CALL_LIMIT = SEMANTIC_CALL_LIMIT + LEARNING_CALL_LIMIT
    full._ProviderFreeSemanticModel = _ProviderFreeSemanticModel  # type: ignore[misc]
    full._ProviderFreeScientificLearningModel = _ProviderFreeScientificModel  # type: ignore[misc]
    full._materialize_runtime_slice = _materialize_runtime_slice
    full._RUNTIME_PATHS = (
        *full._RUNTIME_PATHS,
        "scripts/run_canonical_learning_20_canary.py",
        "scripts/run_automatic_scientific_learning_live_canary.py",
        "scripts/run_chronological_automatic_learning_live_canary.py",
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
