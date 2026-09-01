#!/usr/bin/env python3
"""Run one falsification-rich width-20 batch through automatic Scientific Learning."""

from __future__ import annotations

import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from fyralis.app.companyyear_bundle import json_digest, write_immutable_json
from fyralis.evaluation import NativeSourceRecord
from fyralis.evaluation.native_sources import emit_native_record
from fyralis.semantic_loop import (
    LearningDiscoveryOutput,
    LearningFrontierDismissal,
    LearningHypothesisOutput,
    LearningSeedProposal,
    LearningTrajectoryAssessment,
    SemanticTurnRequest,
    SemanticTurnResponse,
    StateEntryAdd,
    UpdateObjectStateCall,
)
from scripts import run_canonical_learning_20_canary as base
from scripts import run_full_system_e2e_100 as full

ROOT = Path(__file__).resolve().parents[1]
KIND = "automatic-scientific-learning-live-v1"
ARTIFACT_ROOT = ROOT / "artifacts" / "evaluation" / KIND
RUN_ROOT = ARTIFACT_ROOT / "runs"
PREFLIGHT = ARTIFACT_ROOT / "provider-free-preflight-v3.json"
QUALITY_REVIEW = "automatic-learning-quality-v1.json"
SIGNAL_COUNT = 20
BATCH_SIZE = 20
SEMANTIC_CALL_LIMIT = 8
LEARNING_CALL_LIMIT = 13  # discovery plus at most four seeds with three attempts each
EPISODE_DIMENSION = "completed standard release-readiness episode"
CONTEXT_DIMENSION = "standard release-readiness review operator role"

_EPISODES = (
    (
        "entered review without an assigned rollback owner",
        "waited four days for readiness approval",
    ),
    (
        "entered review without an assigned rollback owner",
        "waited three days for readiness approval",
    ),
    (
        "entered review without an assigned rollback owner",
        "waited five days for readiness approval",
    ),
    (
        "entered review with an assigned rollback owner",
        "received readiness approval immediately",
    ),
    (
        "entered review with an assigned rollback owner",
        "received readiness approval the same day",
    ),
    (
        "entered review with an assigned rollback owner",
        "received readiness approval immediately",
    ),
    (
        "entered review without an assigned rollback owner",
        "received readiness approval immediately",
    ),
    (
        "entered review with an assigned rollback owner",
        "waited four days for readiness approval",
    ),
)


def _is_context_trajectory(trajectory: Any) -> bool:
    return all(entry.dimension == CONTEXT_DIMENSION for entry in trajectory.entries)


class _ProviderFreeSemanticModel(base._CanonicalProviderFreeSemanticModel):
    """Project only the eight explicitly completed episodes onto their Project owners."""

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        response = super().deliberate(request)
        if request.mode.value == "question":
            return response
        names = {item.handle: item.canonical_name for item in request.context.resolved_objects}
        additions: dict[Any, list[StateEntryAdd]] = defaultdict(list)
        for evidence in request.context.visible_evidence:
            if (
                evidence.handle not in request.context.trigger.evidence_handles
                or "completed standard release-readiness review" not in evidence.content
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
            additions[project].append(
                StateEntryAdd(
                    dimension=EPISODE_DIMENSION,
                    statement=evidence.content,
                    basis_evidence_handles=(evidence.handle,),
                )
            )
        if not additions:
            return response
        calls = [
            UpdateObjectStateCall(object=owner, add=tuple(entries))
            for owner, entries in sorted(additions.items(), key=lambda item: str(item[0]))
        ]
        return SemanticTurnResponse(calls=tuple(calls))


class _ProviderFreeScientificModel(full._ProviderFreeScientificLearningModel):
    """Prove the exact automatic seed, falsification and admitted-write plumbing."""

    def discover_learning(self, request: Any) -> LearningDiscoveryOutput:
        self.discovery_requests.append(request)
        relevant = tuple(
            item for item in request.frontier_entries if item.dimension == EPISODE_DIMENSION
        )
        if len(relevant) != len(_EPISODES):
            raise RuntimeError("provider-free canary did not expose exactly eight episode entries")
        common_ground = set(relevant[0].grounded_object_ids)
        for item in relevant[1:]:
            common_ground.intersection_update(item.grounded_object_ids)
        if len(common_ground) != 1:
            raise RuntimeError("episode entries do not share one grounded review owner")
        source_ids = tuple(sorted(item.entry_version_id for item in relevant))
        return LearningDiscoveryOutput(
            seeds=(
                LearningSeedProposal(
                    ordinal=1,
                    hypothesis=(
                        "Missing rollback ownership may be associated with longer readiness "
                        "approval waits in the standard review."
                    ),
                    population_scope="Completed standard release-readiness reviews.",
                    why_useful="The relationship could improve interpretation of release risk.",
                    focus_object_ids=tuple(common_ground),
                    source_entry_version_ids=source_ids,
                ),
            ),
            dismissed=tuple(
                LearningFrontierDismissal(
                    entry_version_id=item.entry_version_id,
                    reason="This entry is outside the frozen readiness-episode comparison.",
                )
                for item in request.frontier_entries
                if item not in relevant
            ),
        )

    def test_learning_hypothesis(self, request: Any) -> LearningHypothesisOutput:
        self.hypothesis_requests.append(request)
        assessments: list[LearningTrajectoryAssessment] = []
        for trajectory in request.trajectories:
            text = " ".join(entry.statement.casefold() for entry in trajectory.entries)
            if _is_context_trajectory(trajectory):
                assessments.append(
                    LearningTrajectoryAssessment(
                        trajectory_id=trajectory.trajectory_id,
                        population="out_of_scope",
                        roles=("context",),
                        out_of_scope_reason=(
                            "This Vendor trajectory defines the shared review workflow but is "
                            "not a Project episode."
                        ),
                    )
                )
                continue
            roles: list[str] = ["basis"]
            if "with an assigned rollback owner" in text:
                roles.extend(("comparison", "falsification_test"))
            is_counterexample = (
                "without an assigned rollback owner" in text
                and "approval immediately" in text
            ) or (
                "with an assigned rollback owner" in text and "waited four days" in text
            )
            if is_counterexample:
                if "falsification_test" not in roles:
                    roles.append("falsification_test")
                roles.append("counterexample")
            assessments.append(
                LearningTrajectoryAssessment.model_validate(
                    {
                        "trajectory_id": trajectory.trajectory_id,
                        "population": "in_scope",
                        "roles": roles,
                    }
                )
            )
        return LearningHypothesisOutput(
            decision="learned_belief",
            operation="add",
            owner_object_id=request.owner_candidates[0].object_id,
            dimension="rollback ownership association with readiness approval duration",
            statement=(
                "Across the reviewed standard release episodes, missing rollback ownership was "
                "associated with longer readiness approval waits, with observed exceptions; "
                "causality is not established."
            ),
            population_scope="Completed standard release-readiness reviews.",
            condition="The release entered review without an assigned rollback owner.",
            comparison="Comparable reviews with an assigned rollback owner.",
            outcome="Readiness approval took multiple days rather than completing promptly.",
            time_or_condition_scope="While the standard readiness workflow remains comparable.",
            strength="conditional_association",
            trajectory_assessments=tuple(assessments),
            falsification_target=(
                "Comparable ownerless reviews approved promptly or owner-assigned reviews that "
                "still waited."
            ),
            falsification_result="weakened",
            predictive_or_interpretive_value=(
                "Missing ownership should raise, but not determine, expected readiness-wait risk."
            ),
            reason="Multiple independent episodes support a narrow noncausal association.",
        )


def _materialize_runtime_slice(
    source_root: Path,
    source_corpus: Any,
    source_company: Any,
    output_root: Path,
) -> tuple[Path, Any, Any, tuple[Any, ...], Any]:
    slice_root, corpus, company, initial, revision = base._materialize_runtime_slice(
        source_root, source_corpus, source_company, output_root
    )
    entity_path = slice_root / company.entities.path
    with gzip.open(entity_path, "rt", encoding="utf-8") as stream:
        entities = [json.loads(line) for line in stream]
    projects = [item for item in entities if item["entity_type"] == "project"]
    vendors = [item for item in entities if item["entity_type"] == "vendor"]
    used_project_ids = {
        entity_id
        for signal in initial
        for entity_id in signal.entity_ids
        if entity_id.startswith("project-")
    }
    episode_projects = [item for item in projects if item["entity_id"] not in used_project_ids][
        : len(_EPISODES)
    ]
    if len(episode_projects) != len(_EPISODES) or not vendors:
        raise RuntimeError("source catalog lacks the episode Objects required by the canary")
    vendor = vendors[0]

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
    candidates = sorted(
        (
            item
            for item in initial
            if not item.required_compartments and item.signal_id not in preserved_ids
        ),
        key=lambda item: (item.role.value != "long_document", item.ordinal),
    )[: len(_EPISODES)]
    if len(candidates) != len(_EPISODES):
        raise RuntimeError("source slice lacks eight replaceable unrestricted routine records")

    routine_role = next(item.role for item in initial if item.role.value == "routine")
    replacements: dict[str, Any] = {}
    for signal, project, (condition, outcome) in zip(
        candidates, episode_projects, _EPISODES, strict=True
    ):
        content = (
            f"{vendor['canonical_name']} operates the standard release-readiness review used by "
            f"{project['canonical_name']}. An authoritative release-operations record says the "
            f"completed standard release-readiness review for {project['canonical_name']} "
            f"{condition} and {outcome}."
        )
        replacements[signal.signal_id] = signal.model_copy(
            update={
                "content": content,
                "entity_ids": tuple(
                    dict.fromkeys(
                        (signal.author_id, project["entity_id"], vendor["entity_id"])
                    )
                ),
                "role": routine_role,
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
    checks = {
        "base_gate_passed": receipt.get("passed") is True,
        "discovery_called": learning.get("discovery_request_count", 0) >= 1,
        "hypothesis_called": learning.get("hypothesis_request_count", 0) >= 1,
        "seed_discovered": bool(outcomes),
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
    base._configure_runner()
    full.KIND = KIND
    full.ARTIFACT_ROOT = ARTIFACT_ROOT
    full.RUN_ROOT = RUN_ROOT
    full.PREFLIGHT = PREFLIGHT
    full.SEMANTIC_CALL_LIMIT = SEMANTIC_CALL_LIMIT
    full.LEARNING_CALL_LIMIT = LEARNING_CALL_LIMIT
    full.TOTAL_CALL_LIMIT = SEMANTIC_CALL_LIMIT + LEARNING_CALL_LIMIT
    full._ProviderFreeSemanticModel = _ProviderFreeSemanticModel  # type: ignore[misc]
    full._ProviderFreeScientificLearningModel = _ProviderFreeScientificModel  # type: ignore[misc]
    full._materialize_runtime_slice = _materialize_runtime_slice
    full._RUNTIME_PATHS = (  # type: ignore[assignment]
        *full._RUNTIME_PATHS,
        "scripts/run_automatic_scientific_learning_live_canary.py",
    )


def main(argv: tuple[str, ...] | None = None) -> int:
    _configure_runner()
    before = set(RUN_ROOT.iterdir()) if RUN_ROOT.exists() else set()
    result = full.main(argv)
    after = set(RUN_ROOT.iterdir()) if RUN_ROOT.exists() else set()
    created = sorted(after - before)
    if result != 0 or len(created) != 1:
        return result or 1
    return 0 if _quality_review(created[0]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
