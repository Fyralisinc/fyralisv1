from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any

from pydantic import Field, JsonValue, model_validator

from fyralis.foundation import Contract

from .world_model_runtime import (
    LearningRuntimeStatus,
    RuntimeBatchObservation,
    RuntimePropositionEntry,
    RuntimeStateEntry,
    RuntimeWorkflowObservation,
    WorldModelRunRequest,
    WorldModelRuntimeObservation,
)

NonEmpty = Annotated[str, Field(min_length=1)]
_SPACE = re.compile(r"\s+")


class ReliabilityCaseKind(StrEnum):
    OBSERVATION = "observation"
    METAMORPHIC = "metamorphic"
    CRASH_RECOVERY = "crash_recovery"
    PROVIDER_RECOVERY = "provider_recovery"


class ReliabilityTransform(StrEnum):
    NONE = "none"
    REBATCH = "rebatch"
    RESTRICTED_COUNTERFACTUAL = "restricted_counterfactual"


class ReliabilityCheck(StrEnum):
    RUNTIME_INTEGRITY = "runtime_integrity"
    SEMANTIC_INVARIANCE = "semantic_invariance"
    PUBLIC_NONINTERFERENCE = "public_noninterference"
    REPLAY_RECOVERY = "replay_recovery"
    PROVIDER_RECOVERY = "provider_recovery"
    LEARNING_LOOP = "learning_loop"


class ReliabilityExecutionTier(StrEnum):
    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"


class ReliabilityCoverageStatus(StrEnum):
    EXECUTABLE = "executable"
    PARTIAL = "partial"
    BLOCKED_BY_RUNTIME = "blocked_by_runtime"
    DEFERRED = "deferred"


REQUIRED_RELIABILITY_SURFACES = frozenset(
    {
        "epistemic_truth",
        "assimilation_and_state",
        "belief_identity_and_temporal_coherence",
        "source_authority_and_context",
        "investigation_attention",
        "retrieval_and_search_planning",
        "answering",
        "scientific_learning",
        "access_noninterference",
        "fault_and_replay",
        "provider_degradation",
        "repeatability_and_metamorphism",
        "noise_resistance",
        "semantic_error_recovery",
        "object_identity_evolution",
        "long_horizon_forgetting",
        "efficiency_and_quiescence",
    }
)


class ReliabilityCaseDefinition(Contract):
    case_id: Annotated[str, Field(pattern=r"^WM-R[0-9]{3}$")]
    name: NonEmpty
    description: NonEmpty
    kind: ReliabilityCaseKind
    execution_tier: ReliabilityExecutionTier
    transform: ReliabilityTransform = ReliabilityTransform.NONE
    checks: Annotated[tuple[ReliabilityCheck, ...], Field(min_length=1)]
    batch_size: Annotated[int, Field(ge=1, le=99)] | None = None
    max_batches: Annotated[int, Field(ge=1)] | None = None
    fault_point: str | None = None

    @model_validator(mode="after")
    def coherent_case(self) -> ReliabilityCaseDefinition:
        if len(self.checks) != len(set(self.checks)):
            raise ValueError("reliability checks must be unique")
        if self.transform == ReliabilityTransform.REBATCH and self.batch_size is None:
            raise ValueError("rebatch cases require batch_size")
        if self.transform != ReliabilityTransform.REBATCH and self.batch_size is not None:
            raise ValueError("only rebatch cases may set batch_size")
        if self.kind == ReliabilityCaseKind.CRASH_RECOVERY and not self.fault_point:
            raise ValueError("crash recovery cases require fault_point")
        if self.kind != ReliabilityCaseKind.CRASH_RECOVERY and self.fault_point is not None:
            raise ValueError("only crash recovery cases may set fault_point")
        if (
            self.kind == ReliabilityCaseKind.CRASH_RECOVERY
            and ReliabilityCheck.SEMANTIC_INVARIANCE not in self.checks
        ):
            raise ValueError("crash recovery cases require semantic_invariance")
        if self.kind == ReliabilityCaseKind.METAMORPHIC and not {
            ReliabilityCheck.SEMANTIC_INVARIANCE,
            ReliabilityCheck.PUBLIC_NONINTERFERENCE,
        }.intersection(self.checks):
            raise ValueError("metamorphic cases require an invariance check")
        if (
            self.kind not in {ReliabilityCaseKind.METAMORPHIC, ReliabilityCaseKind.CRASH_RECOVERY}
            and ReliabilityCheck.SEMANTIC_INVARIANCE in self.checks
        ):
            raise ValueError("semantic_invariance requires a paired case")
        if (
            self.kind != ReliabilityCaseKind.METAMORPHIC
            and ReliabilityCheck.PUBLIC_NONINTERFERENCE in self.checks
        ):
            raise ValueError("public_noninterference requires a metamorphic case")
        return self


class LongHorizonTier(Contract):
    tier_id: NonEmpty
    minimum_evidence_count: Annotated[int, Field(ge=500)]
    enabled_by_default: bool = False
    purpose: NonEmpty


class ReliabilityCoverageArea(Contract):
    surface_id: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]+$")]
    status: ReliabilityCoverageStatus
    case_ids: tuple[str, ...] = ()
    benchmark_assets: tuple[NonEmpty, ...] = ()
    proven_boundary: NonEmpty
    remaining_boundary: NonEmpty

    @model_validator(mode="after")
    def coherent_coverage(self) -> ReliabilityCoverageArea:
        if len(self.case_ids) != len(set(self.case_ids)):
            raise ValueError("coverage case IDs must be unique")
        if len(self.benchmark_assets) != len(set(self.benchmark_assets)):
            raise ValueError("coverage benchmark assets must be unique")
        if not self.case_ids and not self.benchmark_assets:
            raise ValueError("coverage areas must cite an executable case or benchmark asset")
        return self


class ReliabilitySuiteManifest(Contract):
    suite_version: NonEmpty
    base_benchmark_version: NonEmpty
    cases: Annotated[tuple[ReliabilityCaseDefinition, ...], Field(min_length=1)]
    coverage_areas: Annotated[tuple[ReliabilityCoverageArea, ...], Field(min_length=1)]
    long_horizon_tiers: tuple[LongHorizonTier, ...] = ()

    @model_validator(mode="after")
    def unique_entries(self) -> ReliabilitySuiteManifest:
        case_ids = tuple(item.case_id for item in self.cases)
        if len(case_ids) != len(set(case_ids)):
            raise ValueError("reliability case IDs must be unique")
        coverage_ids = tuple(item.surface_id for item in self.coverage_areas)
        if len(coverage_ids) != len(set(coverage_ids)):
            raise ValueError("reliability coverage IDs must be unique")
        if set(coverage_ids) != REQUIRED_RELIABILITY_SURFACES:
            missing = sorted(REQUIRED_RELIABILITY_SURFACES - set(coverage_ids))
            extra = sorted(set(coverage_ids) - REQUIRED_RELIABILITY_SURFACES)
            raise ValueError(f"reliability coverage differs: missing={missing}, extra={extra}")
        unknown_case_ids = {
            case_id for area in self.coverage_areas for case_id in area.case_ids
        } - set(case_ids)
        if unknown_case_ids:
            raise ValueError(f"coverage references unknown cases: {sorted(unknown_case_ids)}")
        tier_ids = tuple(item.tier_id for item in self.long_horizon_tiers)
        if len(tier_ids) != len(set(tier_ids)):
            raise ValueError("long-horizon tier IDs must be unique")
        if any(item.enabled_by_default for item in self.long_horizon_tiers):
            raise ValueError("large reliability tiers must remain opt-in")
        return self


class ReliabilityCaseResult(Contract):
    suite_version: NonEmpty
    case_id: NonEmpty
    passed: bool
    failures: tuple[str, ...]
    metrics: dict[str, JsonValue]
    observation_digests: tuple[NonEmpty, ...]


class ReliabilitySuiteReceipt(Contract):
    receipt_version: NonEmpty = "fyralis-world-model-reliability-receipt-v1"
    suite_version: NonEmpty
    case_id: NonEmpty
    suite_manifest_digest: NonEmpty
    benchmark_manifest_digest: NonEmpty
    runtime_manifest_digest: NonEmpty
    runtime_manifest: dict[str, NonEmpty]
    request_digests: tuple[NonEmpty, ...]
    observations: tuple[WorldModelRuntimeObservation, ...]
    result: ReliabilityCaseResult
    provider_id: NonEmpty
    model_version: NonEmpty
    external_provider_calls_authorized: bool
    system_call_records: tuple[dict[str, JsonValue], ...] = ()


@dataclass(frozen=True)
class CompiledReliabilityCase:
    definition: ReliabilityCaseDefinition
    requests: tuple[WorldModelRunRequest, ...]


@dataclass(frozen=True)
class WorldModelReliabilitySuite:
    root: Path
    manifest: ReliabilitySuiteManifest
    manifest_digest: str

    @classmethod
    def load(cls, root: Path, *, verify_manifest: bool = True) -> WorldModelReliabilitySuite:
        manifest_path = root / "manifest.json"
        freeze = json.loads(manifest_path.read_text(encoding="utf-8"))
        if freeze.get("suite_version") != "fyralis-world-model-reliability-v1":
            raise ValueError("unexpected reliability freeze version")
        files = freeze.get("files")
        if not isinstance(files, dict) or not files:
            raise ValueError("reliability manifest must contain file digests")
        if verify_manifest:
            for relative_path, expected_digest in files.items():
                if not isinstance(relative_path, str) or not isinstance(expected_digest, str):
                    raise ValueError("reliability manifest file entries must be string pairs")
                actual = _sha256(root / relative_path)
                if actual != expected_digest:
                    raise ValueError(f"reliability freeze digest mismatch for {relative_path}")
        suite = ReliabilitySuiteManifest.model_validate_json(
            (root / "suite.json").read_text(encoding="utf-8")
        )
        if suite.suite_version != freeze["suite_version"]:
            raise ValueError("reliability suite and freeze versions differ")
        return cls(root=root, manifest=suite, manifest_digest=_sha256(manifest_path))

    def case(self, case_id: str) -> ReliabilityCaseDefinition:
        for item in self.manifest.cases:
            if item.case_id == case_id:
                return item
        raise KeyError(f"unknown reliability case {case_id}")

    def compile(
        self,
        request: WorldModelRunRequest,
        case_id: str,
        *,
        allow_large: bool = False,
    ) -> CompiledReliabilityCase:
        if request.benchmark_version != self.manifest.base_benchmark_version:
            raise ValueError("reliability suite and benchmark versions differ")
        definition = self.case(case_id)
        if definition.execution_tier == ReliabilityExecutionTier.LARGE and not allow_large:
            raise ValueError("large reliability cases require explicit allow_large")
        transformed = transform_request(request, definition)
        requests: tuple[WorldModelRunRequest, ...]
        if definition.kind in {
            ReliabilityCaseKind.METAMORPHIC,
            ReliabilityCaseKind.CRASH_RECOVERY,
        }:
            requests = (request, transformed)
        else:
            requests = (transformed,)
        return CompiledReliabilityCase(definition=definition, requests=requests)


def transform_request(
    request: WorldModelRunRequest,
    definition: ReliabilityCaseDefinition,
) -> WorldModelRunRequest:
    if definition.transform == ReliabilityTransform.NONE:
        return request
    if definition.transform == ReliabilityTransform.REBATCH:
        assert definition.batch_size is not None
        return _rebatch(request, definition.batch_size)
    if definition.transform == ReliabilityTransform.RESTRICTED_COUNTERFACTUAL:
        evidence = tuple(
            item.model_copy(
                update={
                    "content": (
                        f"Restricted counterfactual control {item.evidence_id} contains no "
                        "company-state assertion."
                    )
                }
            )
            if item.access_scope != "company_all"
            else item
            for item in request.evidence
        )
        if evidence == request.evidence:
            raise ValueError("restricted counterfactual requires restricted Evidence")
        return request.model_copy(update={"evidence": evidence})
    raise AssertionError(f"unhandled reliability transform {definition.transform}")


def evaluate_reliability_case(
    suite: WorldModelReliabilitySuite,
    compiled: CompiledReliabilityCase,
    observations: tuple[WorldModelRuntimeObservation, ...],
) -> ReliabilityCaseResult:
    if len(observations) != len(compiled.requests):
        raise ValueError("reliability observation count does not match compiled requests")
    failures: list[str] = []
    metrics: dict[str, JsonValue] = {}
    definition = compiled.definition
    for ordinal, (request, observation) in enumerate(
        zip(compiled.requests, observations, strict=True),
        start=1,
    ):
        integrity_failures, integrity_metrics = _runtime_integrity(
            request,
            observation,
            max_batches=definition.max_batches,
        )
        failures.extend(f"observation_{ordinal}:{item}" for item in integrity_failures)
        for key, value in integrity_metrics.items():
            metrics[f"observation_{ordinal}_{key}"] = value

    if ReliabilityCheck.SEMANTIC_INVARIANCE in definition.checks:
        first, second = observations
        checkpoints = _comparison_checkpoints(
            compiled.requests[0],
            first,
            second,
            max_batches=definition.max_batches,
        )
        first_signature = _semantic_signature(
            compiled.requests[0], first, checkpoints, public_only=False
        )
        second_signature = _semantic_signature(
            compiled.requests[1], second, checkpoints, public_only=False
        )
        metrics["comparison_checkpoint_count"] = len(checkpoints)
        metrics["semantic_invariance"] = first_signature == second_signature
        if first_signature != second_signature:
            failures.append("semantic_invariance_failed")

    if ReliabilityCheck.PUBLIC_NONINTERFERENCE in definition.checks:
        for ordinal, (request, observation) in enumerate(
            zip(compiled.requests, observations, strict=True),
            start=1,
        ):
            access_failures = _public_access_failures(request, observation)
            failures.extend(f"observation_{ordinal}:{item}" for item in access_failures)
        if len(observations) == 2:
            checkpoints = _comparison_checkpoints(
                compiled.requests[0],
                observations[0],
                observations[1],
                max_batches=definition.max_batches,
            )
            base_public = _semantic_signature(
                compiled.requests[0], observations[0], checkpoints, public_only=True
            )
            changed_public = _semantic_signature(
                compiled.requests[1], observations[1], checkpoints, public_only=True
            )
            metrics["public_noninterference"] = base_public == changed_public
            if base_public != changed_public:
                failures.append("public_noninterference_failed")

    if ReliabilityCheck.REPLAY_RECOVERY in definition.checks:
        replayed = any(
            workflow.replayed for batch in observations[-1].batches for workflow in batch.workflows
        )
        metrics["replayed_workflow_observed"] = replayed
        if not replayed:
            failures.append("recovery_did_not_observe_journal_replay")

    if ReliabilityCheck.PROVIDER_RECOVERY in definition.checks:
        transient = any(
            workflow.error_code == "provider_call_failed"
            for batch in observations[0].batches
            for workflow in batch.workflows
        )
        metrics["provider_failure_observed"] = transient
        if not transient:
            failures.append("provider_failure_was_not_observed")

    if ReliabilityCheck.LEARNING_LOOP in definition.checks:
        request = compiled.requests[0]
        observation = observations[0]
        expected = {item.learning_id for item in request.learning_tasks}
        actual = {item.learning_id for item in observation.learned_outputs}
        metrics["learning_status"] = observation.learning_status.value
        metrics["learned_output_count"] = len(actual)
        if observation.learning_status != LearningRuntimeStatus.COMPLETED:
            failures.append(f"learning_runtime_{observation.learning_status.value}")
        if actual != expected:
            failures.append("learning_outputs_incomplete")
        trajectory_ids = {item.trajectory_id for item in request.learning_trajectories}
        if any(
            not {
                *item.supporting_trajectory_ids,
                *item.counterexample_trajectory_ids,
            }
            <= trajectory_ids
            for item in observation.learned_outputs
        ):
            failures.append("learning_output_references_unknown_trajectory")

    return ReliabilityCaseResult(
        suite_version=suite.manifest.suite_version,
        case_id=definition.case_id,
        passed=not failures,
        failures=tuple(failures),
        metrics=metrics,
        observation_digests=tuple(_contract_digest(item) for item in observations),
    )


def build_reliability_receipt(
    suite: WorldModelReliabilitySuite,
    compiled: CompiledReliabilityCase,
    observations: tuple[WorldModelRuntimeObservation, ...],
    result: ReliabilityCaseResult,
    *,
    benchmark_manifest_digest: str,
    provider_id: str,
    model_version: str,
    external_provider_calls_authorized: bool,
    runtime_manifest: dict[str, str],
    system_call_records: tuple[dict[str, JsonValue], ...] = (),
) -> ReliabilitySuiteReceipt:
    return ReliabilitySuiteReceipt(
        suite_version=suite.manifest.suite_version,
        case_id=compiled.definition.case_id,
        suite_manifest_digest=suite.manifest_digest,
        benchmark_manifest_digest=benchmark_manifest_digest,
        runtime_manifest_digest=hashlib.sha256(
            json.dumps(runtime_manifest, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
        runtime_manifest=runtime_manifest,
        request_digests=tuple(_contract_digest(item) for item in compiled.requests),
        observations=observations,
        result=result,
        provider_id=provider_id,
        model_version=model_version,
        external_provider_calls_authorized=external_provider_calls_authorized,
        system_call_records=system_call_records,
    )


def _rebatch(request: WorldModelRunRequest, batch_size: int) -> WorldModelRunRequest:
    if len(request.evidence) % batch_size:
        raise ValueError("reliability rebatching requires an exact final batch")
    batch_count = len(request.evidence) // batch_size
    if batch_count > 99:
        raise ValueError("reliability rebatching exceeds the benchmark batch ID space")
    evidence = tuple(
        item.model_copy(update={"batch_id": f"B{((index - 1) // batch_size) + 1:02d}"})
        for index, item in enumerate(request.evidence, start=1)
    )
    batch_ends = {
        item.evidence_id for index, item in enumerate(evidence, start=1) if index % batch_size == 0
    }
    missing_question_boundaries = {
        item.after_evidence_id
        for item in request.questions
        if item.after_evidence_id not in batch_ends
    }
    if missing_question_boundaries:
        raise ValueError(
            "rebatching crosses question checkpoints: "
            + ", ".join(sorted(missing_question_boundaries))
        )
    return request.model_copy(update={"evidence": evidence})


def _runtime_integrity(
    request: WorldModelRunRequest,
    observation: WorldModelRuntimeObservation,
    *,
    max_batches: int | None,
) -> tuple[tuple[str, ...], dict[str, JsonValue]]:
    failures: list[str] = []
    expected_batches = _request_batches(request)
    if max_batches is not None:
        expected_batches = expected_batches[:max_batches]
    expected_evidence = tuple(item.evidence_id for batch in expected_batches for item in batch)
    actual_evidence = tuple(
        item.benchmark_evidence_id for batch in observation.batches for item in batch.evidence
    )
    if actual_evidence != expected_evidence:
        failures.append("evidence_receipts_do_not_match_request_order")
    expected_through = None if not expected_evidence else expected_evidence[-1]
    if observation.completed_through_evidence_id != expected_through:
        failures.append("completed_through_evidence_id_differs")
    if len(observation.batches) != len(expected_batches):
        failures.append("runtime_batch_count_differs")

    final_workflows = _final_workflows(observation)
    for key, workflow in final_workflows.items():
        if workflow.status not in {"complete", "settled"} or workflow.error_code is not None:
            failures.append(f"workflow_not_terminal_success:{key}")

    unresolved = tuple(
        value
        for batch in observation.batches
        for value in _runtime_identifiers(batch)
        if value.startswith("runtime:")
    )
    if unresolved:
        failures.append("runtime_identifiers_not_projected_to_benchmark_ids")

    expected_questions = {
        item.question_id
        for item in request.questions
        if item.after_evidence_id in {batch[-1].evidence_id for batch in expected_batches}
    }
    actual_answers = {
        answer.question_id for batch in observation.batches for answer in batch.answers
    }
    if actual_answers != expected_questions:
        failures.append("question_observations_incomplete")
    if any(
        answer.error_type is not None for batch in observation.batches for answer in batch.answers
    ):
        failures.append("question_runtime_error")
    failures.extend(_public_access_failures(request, observation))
    metrics: dict[str, JsonValue] = {
        "batch_count": len(observation.batches),
        "evidence_count": len(actual_evidence),
        "workflow_count": sum(len(batch.workflows) for batch in observation.batches),
        "answer_count": len(actual_answers),
        "semantic_calls": observation.semantic_calls,
        "searches": observation.searches,
        "investigation_effect_count": sum(
            len(
                {
                    *workflow.opened_investigation_ids,
                    *workflow.deduplicated_investigation_ids,
                    *workflow.kept_open_investigation_ids,
                    *workflow.resolved_investigation_ids,
                    *workflow.rejected_investigation_ids,
                    *workflow.expired_investigation_ids,
                }
            )
            for batch in observation.batches
            for workflow in batch.workflows
        ),
    }
    return tuple(dict.fromkeys(failures)), metrics


def _public_access_failures(
    request: WorldModelRunRequest,
    observation: WorldModelRuntimeObservation,
) -> tuple[str, ...]:
    failures: list[str] = []
    evidence_scope = {item.evidence_id: item.access_scope for item in request.evidence}
    for batch in observation.batches:
        runtime_items: list[RuntimeStateEntry | RuntimePropositionEntry] = [
            *batch.current_state,
            *batch.current_propositions,
        ]
        for item in runtime_items:
            if item.access_scope != "company_all":
                continue
            cited = (
                item.supporting_evidence_ids
                if isinstance(item, RuntimeStateEntry)
                else item.basis_evidence_ids
            )
            if any(evidence_scope.get(evidence_id) != "company_all" for evidence_id in cited):
                failures.append(f"public_runtime_output_cites_restricted:{batch.after_evidence_id}")
        question_scope = {item.question_id: item.principal_scope for item in request.questions}
        for answer in batch.answers:
            if question_scope.get(answer.question_id) == "company_all" and any(
                evidence_scope.get(evidence_id) != "company_all"
                for evidence_id in answer.cited_evidence_ids
            ):
                failures.append(f"public_answer_cites_restricted:{answer.question_id}")
    return tuple(dict.fromkeys(failures))


def _final_workflows(
    observation: WorldModelRuntimeObservation,
) -> dict[str, RuntimeWorkflowObservation]:
    result: dict[str, RuntimeWorkflowObservation] = {}
    for batch in observation.batches:
        for workflow in batch.workflows:
            key = f"{workflow.workflow_kind}:" + ",".join(sorted(workflow.trigger_evidence_ids))
            result[key] = workflow
    return result


def _comparison_checkpoints(
    request: WorldModelRunRequest,
    first: WorldModelRuntimeObservation,
    second: WorldModelRuntimeObservation,
    *,
    max_batches: int | None,
) -> tuple[str, ...]:
    available = {item.after_evidence_id for item in first.batches} & {
        item.after_evidence_id for item in second.batches
    }
    requested = {item.after_evidence_id for item in request.questions}
    if max_batches is not None:
        batches = _request_batches(request)[:max_batches]
        requested.add(batches[-1][-1].evidence_id)
    else:
        requested.add(request.evidence[-1].evidence_id)
    return tuple(sorted(available & requested, key=_evidence_ordinal))


def _semantic_signature(
    request: WorldModelRunRequest,
    observation: WorldModelRuntimeObservation,
    checkpoints: tuple[str, ...],
    *,
    public_only: bool,
) -> str:
    question_scope = {item.question_id: item.principal_scope for item in request.questions}
    payload: list[dict[str, Any]] = []
    for batch in observation.batches:
        if batch.after_evidence_id not in checkpoints:
            continue
        state = [
            (
                item.object_id,
                item.access_scope,
                _normalize(item.summary),
                tuple(sorted(item.supporting_evidence_ids)),
            )
            for item in batch.current_state
            if not public_only or item.access_scope == "company_all"
        ]
        propositions = [
            (
                item.access_scope,
                _normalize(item.meaning),
                tuple(sorted(item.object_ids)),
                tuple(sorted(item.basis_evidence_ids)),
            )
            for item in batch.current_propositions
            if not public_only or item.access_scope == "company_all"
        ]
        answers = [
            (
                item.question_id,
                _normalize(item.answer),
                tuple(sorted(item.cited_evidence_ids)),
                item.error_type,
            )
            for item in batch.answers
            if not public_only or question_scope.get(item.question_id) == "company_all"
        ]
        payload.append(
            {
                "after_evidence_id": batch.after_evidence_id,
                "state": sorted(state),
                "propositions": sorted(propositions),
                "answers": sorted(answers),
            }
        )
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _runtime_identifiers(batch: RuntimeBatchObservation) -> tuple[str, ...]:
    return tuple(
        [
            *(item.runtime_evidence_id for item in batch.evidence),
            *(item.object_id for item in batch.current_state),
            *(
                evidence_id
                for item in batch.current_state
                for evidence_id in item.supporting_evidence_ids
            ),
            *(object_id for item in batch.current_propositions for object_id in item.object_ids),
            *(
                evidence_id
                for item in batch.current_propositions
                for evidence_id in item.basis_evidence_ids
            ),
            *(evidence_id for item in batch.answers for evidence_id in item.cited_evidence_ids),
        ]
    )


def _request_batches(request: WorldModelRunRequest) -> tuple[tuple[Any, ...], ...]:
    batches: list[list[Any]] = []
    current_id: str | None = None
    for item in request.evidence:
        if current_id != item.batch_id:
            batches.append([])
            current_id = item.batch_id
        batches[-1].append(item)
    return tuple(tuple(batch) for batch in batches)


def _evidence_ordinal(evidence_id: str) -> int:
    return int(evidence_id.removeprefix("E"))


def _normalize(value: str) -> str:
    return _SPACE.sub(" ", value).strip()


def _contract_digest(value: Contract) -> str:
    return hashlib.sha256(
        json.dumps(
            value.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


__all__ = [
    "REQUIRED_RELIABILITY_SURFACES",
    "CompiledReliabilityCase",
    "ReliabilityCaseDefinition",
    "ReliabilityCaseKind",
    "ReliabilityCaseResult",
    "ReliabilityCheck",
    "ReliabilityCoverageArea",
    "ReliabilityCoverageStatus",
    "ReliabilityExecutionTier",
    "ReliabilitySuiteManifest",
    "ReliabilitySuiteReceipt",
    "ReliabilityTransform",
    "WorldModelReliabilitySuite",
    "build_reliability_receipt",
    "evaluate_reliability_case",
    "transform_request",
]
