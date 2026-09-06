from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any

from pydantic import Field, model_validator

from fyralis.evaluation.world_model_live import WorldModelRuntimeInput
from fyralis.foundation import Contract, HandleKind, RunHandle
from fyralis.semantic_loop import (
    MAX_OBJECT_STATE_ENTRY_CHARACTERS,
    BeliefReconciliationModel,
    BeliefReconciliationOutput,
    BeliefReconciliationRequest,
    ObjectLocalStateCloseDisposition,
    ObjectLocalStateEntryHandle,
    ObjectLocalStateLifecycle,
    ReconciledBelief,
    ReconciledObject,
    ReconciliationBeliefContext,
    ReconciliationEvidence,
    ReconciliationIssuedObject,
    ReconciliationObjectContext,
    ReconciliationSignalType,
    ReconciliationSource,
    RemovedBelief,
    compile_reconciliation,
)

OBJECT_BELIEF_RECONCILIATION_SCORER_VERSION = "v5"


def hydrate_historical_reconciliation_topics(
    request: BeliefReconciliationRequest,
    output: BeliefReconciliationOutput,
) -> BeliefReconciliationOutput:
    """Restore only already-issued topics omitted by immutable pre-v22 receipts."""

    issued_topics = {
        (item.object, current.belief): current.topic
        for item in request.objects
        for current in item.beliefs
    }
    return output.model_copy(
        update={
            "objects": tuple(
                item.model_copy(
                    update={
                        "beliefs": tuple(
                            belief.model_copy(
                                update={"topic": issued_topics.get((item.object, belief.belief))}
                            )
                            if belief.belief is not None and belief.topic is None
                            else belief
                            for belief in item.beliefs
                        )
                    }
                )
                for item in output.objects
            )
        }
    )


class ExpectedBeliefEffectKind(StrEnum):
    ADD = "ADD"
    REVISE = "REVISE"
    SUPPORT = "SUPPORT"
    CLOSE = "CLOSE"


class ExpectedBeliefEffect(Contract):
    belief_id: Annotated[str, Field(min_length=1)]
    effect: ExpectedBeliefEffectKind
    owner: Annotated[str, Field(min_length=1)]
    topic: Annotated[str, Field(min_length=1, max_length=200)]
    lifecycle: ObjectLocalStateLifecycle
    retains_existing_meaning: bool
    required_meaning: Annotated[
        tuple[Annotated[str, Field(min_length=1)], ...], Field(min_length=1)
    ]


class ReconciliationBenchmarkCase(Contract):
    evidence_id: Annotated[str, Field(pattern=r"^E[0-9]{3}$")]
    effects: tuple[ExpectedBeliefEffect, ...]
    no_change: bool

    @model_validator(mode="after")
    def terminal_shape(self) -> ReconciliationBenchmarkCase:
        if self.no_change == bool(self.effects):
            raise ValueError("benchmark case must contain effects or no-change, never both")
        identities = tuple(item.belief_id for item in self.effects)
        if len(identities) != len(set(identities)):
            raise ValueError("one benchmark case may affect one logical belief only once")
        return self


class ExpectedActiveBelief(Contract):
    belief_id: Annotated[str, Field(min_length=1)]
    owner: Annotated[str, Field(min_length=1)]
    topic: Annotated[str, Field(min_length=1, max_length=200)]
    lifecycle: ObjectLocalStateLifecycle


class ReconciliationCheckpoint(Contract):
    after_evidence_id: Annotated[str, Field(pattern=r"^E[0-9]{3}$")]
    active_beliefs: tuple[ExpectedActiveBelief, ...]
    forbidden_active_beliefs: tuple[Annotated[str, Field(min_length=1)], ...]

    @model_validator(mode="after")
    def unique_beliefs(self) -> ReconciliationCheckpoint:
        active = tuple(item.belief_id for item in self.active_beliefs)
        if len(active) != len(set(active)):
            raise ValueError("checkpoint active beliefs must be unique")
        if set(active) & set(self.forbidden_active_beliefs):
            raise ValueError("active and forbidden checkpoint beliefs must be disjoint")
        return self


@dataclass(frozen=True)
class ObjectBeliefReconciliationBenchmark:
    root: Path
    benchmark_version: str
    cases: tuple[ReconciliationBenchmarkCase, ...]
    checkpoint: ReconciliationCheckpoint
    runtime_input: WorldModelRuntimeInput

    @classmethod
    def load(
        cls,
        root: Path,
        *,
        source_root: Path | None = None,
    ) -> ObjectBeliefReconciliationBenchmark:
        manifest = _verify_manifest(root)
        source = source_root or root.parent / "world_model_v1"
        source_digest = _file_digest(source / "manifest.json")
        if source_digest != _required_string(manifest, "source_manifest_sha256"):
            raise ValueError("reconciliation source benchmark manifest digest changed")
        runtime_input = WorldModelRuntimeInput.load(source)
        cases = tuple(
            ReconciliationBenchmarkCase.model_validate_json(line)
            for line in (root / "cases.jsonl").read_text().splitlines()
            if line.strip()
        )
        checkpoint = ReconciliationCheckpoint.model_validate_json(
            (root / "checkpoint_020.json").read_text()
        )
        benchmark = cls(
            root=root,
            benchmark_version=_required_string(manifest, "benchmark_version"),
            cases=cases,
            checkpoint=checkpoint,
            runtime_input=runtime_input,
        )
        benchmark.validate()
        return benchmark

    def validate(self) -> None:
        if len(self.cases) != 20:
            raise ValueError("reconciliation v1 must contain exactly twenty cases")
        expected_ids = tuple(f"E{ordinal:03d}" for ordinal in range(1, 21))
        if tuple(item.evidence_id for item in self.cases) != expected_ids:
            raise ValueError("reconciliation cases must be ordered E001 through E020")
        source_ids = tuple(item.evidence_id for item in self.runtime_input.evidence[:20])
        if source_ids != expected_ids:
            raise ValueError("source benchmark E001-E020 sequence changed")
        if self.checkpoint.after_evidence_id != "E020":
            raise ValueError("reconciliation v1 checkpoint must follow E020")
        object_ids = {item.object_id for item in self.runtime_input.objects}
        active: dict[str, ExpectedBeliefEffect] = {}
        for case in self.cases:
            for effect in case.effects:
                if effect.owner not in object_ids:
                    raise ValueError(f"{case.evidence_id} uses unknown owner {effect.owner}")
                prior = active.get(effect.belief_id)
                if effect.effect == ExpectedBeliefEffectKind.ADD:
                    if prior is not None:
                        raise ValueError(f"{case.evidence_id} adds an active belief")
                    active[effect.belief_id] = effect
                elif effect.effect == ExpectedBeliefEffectKind.CLOSE:
                    if prior is None:
                        raise ValueError(f"{case.evidence_id} closes an inactive belief")
                    active.pop(effect.belief_id)
                else:
                    if prior is None:
                        raise ValueError(f"{case.evidence_id} changes an inactive belief")
                    if (
                        prior.owner,
                        prior.topic,
                        prior.lifecycle,
                    ) != (
                        effect.owner,
                        effect.topic,
                        effect.lifecycle,
                    ):
                        raise ValueError(f"{case.evidence_id} changes stable belief identity")
                    active[effect.belief_id] = effect
        expected_active = {
            item.belief_id: (item.owner, item.topic, item.lifecycle)
            for item in self.checkpoint.active_beliefs
        }
        actual_active = {
            belief_id: (item.owner, item.topic, item.lifecycle)
            for belief_id, item in active.items()
        }
        if actual_active != expected_active:
            raise ValueError("E020 checkpoint does not match accumulated case effects")
        if set(active) & set(self.checkpoint.forbidden_active_beliefs):
            raise ValueError("forbidden belief remains active at E020")


class ContractPerfectReconciliationModel:
    """Gold-aware structural control, not current signal-origin admission proof.

    Frozen gold declares intended facts. Its synthetic signal types have no catalog
    origination permission and must still fail current trusted admission.
    """

    def __init__(self, benchmark: ObjectBeliefReconciliationBenchmark) -> None:
        self._case_by_id = {item.evidence_id: item for item in benchmark.cases}

    def reconcile_beliefs(self, request: BeliefReconciliationRequest) -> BeliefReconciliationOutput:
        evidence_id = request.trigger_evidence_handles[0].token.upper()
        case = self._case_by_id[evidence_id]
        if case.no_change:
            return BeliefReconciliationOutput(
                no_change_evidence_handles=request.trigger_evidence_handles
            )
        catalog_by_handle = {item.object: item for item in request.object_catalog}
        target_by_owner = {
            _benchmark_owner_id(catalog_by_handle[item.object].canonical_name): item
            for item in request.objects
        }
        beliefs_by_object: dict[RunHandle, list[ReconciledBelief]] = defaultdict(list)
        removals_by_object: dict[RunHandle, list[RemovedBelief]] = defaultdict(list)
        for effect in case.effects:
            target = target_by_owner[effect.owner]
            existing = next(
                (
                    item
                    for item in target.beliefs
                    if _normalized(item.topic) == _normalized(effect.topic)
                ),
                None,
            )
            statement = " ".join(effect.required_meaning) + "."
            if effect.effect == ExpectedBeliefEffectKind.ADD:
                beliefs_by_object[target.object].append(
                    ReconciledBelief(
                        belief=None,

                        topic=effect.topic,
                        lifecycle=effect.lifecycle,
                        statement=statement,
                        basis_evidence_handles=request.trigger_evidence_handles,
                    )
                )
            elif effect.effect == ExpectedBeliefEffectKind.SUPPORT:
                if existing is None:
                    raise ValueError("contract-perfect SUPPORT lacks active belief")
                beliefs_by_object[target.object].append(
                    ReconciledBelief(
                        belief=existing.belief,
                        topic=existing.topic,
                        lifecycle=None,
                        statement=existing.statement,
                        basis_evidence_handles=request.trigger_evidence_handles,
                    )
                )
            elif effect.effect == ExpectedBeliefEffectKind.REVISE:
                if existing is None:
                    raise ValueError("contract-perfect REVISE lacks active belief")
                beliefs_by_object[target.object].append(
                    ReconciledBelief(
                        belief=existing.belief,
                        topic=existing.topic,
                        lifecycle=None,
                        statement=statement,
                        retains_existing_meaning=effect.retains_existing_meaning,
                        basis_evidence_handles=request.trigger_evidence_handles,
                    )
                )
            else:
                if existing is None:
                    raise ValueError("contract-perfect CLOSE lacks active belief")
                removals_by_object[target.object].append(
                    RemovedBelief(
                        belief=existing.belief,
                        disposition=ObjectLocalStateCloseDisposition.RESOLVED,
                        reason=statement,
                        basis_evidence_handles=request.trigger_evidence_handles,
                    )
                )
        return BeliefReconciliationOutput(
            objects=tuple(
                ReconciledObject(
                    object=item.object,
                    beliefs=tuple(beliefs_by_object[item.object]),
                    remove=tuple(removals_by_object[item.object]),
                )
                for item in request.objects
                if beliefs_by_object[item.object] or removals_by_object[item.object]
            )
        )


class ShadowBelief(Contract):
    belief: ObjectLocalStateEntryHandle
    logical_belief_id: Annotated[str, Field(min_length=1)]
    owner_id: Annotated[str, Field(min_length=1)]
    topic: Annotated[str, Field(min_length=1, max_length=200)]
    lifecycle: ObjectLocalStateLifecycle
    statement: Annotated[str, Field(min_length=1, max_length=MAX_OBJECT_STATE_ENTRY_CHARACTERS)]
    establishing_evidence_ids: tuple[Annotated[str, Field(min_length=1)], ...]
    corroborating_evidence_ids: tuple[Annotated[str, Field(min_length=1)], ...] = ()


class ShadowCaseObservation(Contract):
    evidence_id: Annotated[str, Field(pattern=r"^E[0-9]{3}$")]
    passed: bool
    failures: tuple[Annotated[str, Field(min_length=1)], ...]
    active_belief_ids: tuple[Annotated[str, Field(min_length=1)], ...]
    response: dict[str, Any] | None
    compiled_calls: tuple[dict[str, Any], ...]


NonEmptyString = Annotated[str, Field(min_length=1)]


class ShadowRunReport(Contract):
    benchmark_version: NonEmptyString
    completed_cases: Annotated[int, Field(ge=0, le=20)]
    passed_cases: Annotated[int, Field(ge=0, le=20)]
    failures: tuple[Annotated[str, Field(min_length=1)], ...]
    active_beliefs: tuple[ShadowBelief, ...]
    observations: tuple[ShadowCaseObservation, ...]
    passed: bool


class ShadowSemanticQualification(Contract):
    raw_report: ShadowRunReport
    accepted_diagnostics: tuple[Annotated[str, Field(min_length=1)], ...]
    hard_failures: tuple[Annotated[str, Field(min_length=1)], ...]
    passed: bool


_V3_ACCEPTED_DIAGNOSTICS = frozenset({"E018:unexpected_support:orion.operational_health"})


def load_v3_accepted_diagnostics(root: Path, base_root: Path) -> frozenset[str]:
    """Verify the frozen v3 policy and return its explicitly accepted diagnostics."""

    manifest = _verify_manifest(root)
    if _file_digest(base_root / "manifest.json") != _required_string(
        manifest, "base_manifest_sha256"
    ):
        raise ValueError("reconciliation v3 base benchmark manifest digest changed")
    policy = json.loads((root / "policy.json").read_text())
    if not isinstance(policy, dict) or policy.get("schema_version") != 1:
        raise ValueError("reconciliation v3 policy schema is unsupported")
    if policy.get("recall") != {
        "belief_basis_evidence_limit": 8,
        "direct_active_beliefs": True,
        "external_active_lifecycle": "episodic",
        "external_grounding": "intersects_direct_object",
        "external_write_scope": "referenced_close_only",
        "recursive_hops": 0,
        "semantic_search": False,
    }:
        raise ValueError("reconciliation v3 recall policy changed")
    diagnostics = policy.get("accepted_diagnostics")
    if not isinstance(diagnostics, list) or any(not isinstance(item, str) for item in diagnostics):
        raise ValueError("reconciliation v3 diagnostics must be strings")
    accepted = frozenset(diagnostics)
    if accepted != _V3_ACCEPTED_DIAGNOSTICS:
        raise ValueError("reconciliation v3 accepted diagnostics changed")
    return accepted


def load_v4_accepted_diagnostics(
    root: Path,
    base_root: Path,
    failed_v3_root: Path,
) -> frozenset[str]:
    """Verify the narrower frozen v4 policy and its preserved failed predecessor."""

    manifest = _verify_manifest(root)
    if _file_digest(base_root / "manifest.json") != _required_string(
        manifest, "base_manifest_sha256"
    ):
        raise ValueError("reconciliation v4 base benchmark manifest digest changed")
    if _file_digest(failed_v3_root / "manifest.json") != _required_string(
        manifest, "failed_predecessor_manifest_sha256"
    ):
        raise ValueError("reconciliation v4 failed predecessor manifest digest changed")
    policy = json.loads((root / "policy.json").read_text())
    if not isinstance(policy, dict) or policy.get("schema_version") != 1:
        raise ValueError("reconciliation v4 policy schema is unsupported")
    if policy.get("recall") != {
        "direct_belief_basis_evidence": False,
        "external_belief_basis_evidence_limit": 8,
        "external_active_lifecycle": "episodic",
        "external_grounding": "intersects_direct_object",
        "external_write_scope": "referenced_close_only",
        "recursive_hops": 0,
        "semantic_search": False,
    }:
        raise ValueError("reconciliation v4 recall policy changed")
    diagnostics = policy.get("accepted_diagnostics")
    if not isinstance(diagnostics, list) or any(not isinstance(item, str) for item in diagnostics):
        raise ValueError("reconciliation v4 diagnostics must be strings")
    accepted = frozenset(diagnostics)
    if accepted != _V3_ACCEPTED_DIAGNOSTICS:
        raise ValueError("reconciliation v4 accepted diagnostics changed")
    return accepted


def load_v5_policy(root: Path, base_root: Path, recall_root: Path) -> None:
    """Verify the frozen v5 semantic-equivalence policy."""

    manifest = _verify_manifest(root)
    if _file_digest(base_root / "manifest.json") != _required_string(
        manifest, "base_manifest_sha256"
    ):
        raise ValueError("reconciliation v5 base benchmark manifest digest changed")
    if _file_digest(recall_root / "manifest.json") != _required_string(
        manifest, "recall_manifest_sha256"
    ):
        raise ValueError("reconciliation v5 recall manifest digest changed")
    policy = json.loads((root / "policy.json").read_text())
    if policy != {
        "accepted_diagnostics": ["E018:unexpected_support:orion.operational_health"],
        "base_benchmark": "object-belief-reconciliation-v2",
        "meaning_equivalences": [
            {
                "case": "E004",
                "failure": "missing_meaning:cp9.applicability_status",
                "required_fragments": [
                    "CP-9",
                    "Acme",
                    "EMEA",
                    "expansion",
                    "not currently applicable",
                ],
            }
        ],
        "recall_policy": "object-belief-reconciliation-v4",
        "schema_version": 1,
    }:
        raise ValueError("reconciliation v5 policy changed")


def load_v6_policy(
    root: Path,
    base_root: Path,
    recall_root: Path,
    superseded_policy_root: Path,
) -> None:
    """Verify the frozen v6 grammatical-equivalence policy."""

    manifest = _verify_manifest(root)
    for path, key, message in (
        (base_root, "base_manifest_sha256", "base benchmark"),
        (recall_root, "recall_manifest_sha256", "recall"),
        (superseded_policy_root, "superseded_policy_manifest_sha256", "v5 policy"),
    ):
        if _file_digest(path / "manifest.json") != _required_string(manifest, key):
            raise ValueError(f"reconciliation v6 {message} manifest digest changed")
    policy = json.loads((root / "policy.json").read_text())
    if policy != {
        "accepted_diagnostics": ["E018:unexpected_support:orion.operational_health"],
        "base_benchmark": "object-belief-reconciliation-v2",
        "meaning_equivalences": [
            {
                "case": "E004",
                "failure": "missing_meaning:cp9.applicability_status",
                "required_fragments": ["CP-9", "Acme", "EMEA", "expansion"],
                "required_status_alternatives": [
                    "not currently applicable",
                    "currently inapplicable",
                ],
            }
        ],
        "recall_policy": "object-belief-reconciliation-v4",
        "schema_version": 1,
        "supersedes_adjudication_policy": "object-belief-reconciliation-v5",
    }:
        raise ValueError("reconciliation v6 policy changed")


def adjudicate_v3_shadow(report: ShadowRunReport) -> ShadowSemanticQualification:
    """Separate the one frozen equivalent-support diagnostic from hard semantic failures."""

    accepted = tuple(item for item in report.failures if item in _V3_ACCEPTED_DIAGNOSTICS)
    hard = tuple(item for item in report.failures if item not in _V3_ACCEPTED_DIAGNOSTICS)
    return ShadowSemanticQualification(
        raw_report=report,
        accepted_diagnostics=accepted,
        hard_failures=hard,
        passed=report.completed_cases == 20 and not hard,
    )


def adjudicate_v5_shadow(report: ShadowRunReport) -> ShadowSemanticQualification:
    """Apply v3 diagnostics plus v5's one bounded meaning equivalence."""

    equivalent = "E004:missing_meaning:cp9.applicability_status"
    equivalent_present = _e004_equivalence_present(
        report,
        ("not currently applicable",),
    )
    accepted = tuple(
        item
        for item in report.failures
        if item in _V3_ACCEPTED_DIAGNOSTICS or (item == equivalent and equivalent_present)
    )
    hard = tuple(item for item in report.failures if item not in accepted)
    return ShadowSemanticQualification(
        raw_report=report,
        accepted_diagnostics=accepted,
        hard_failures=hard,
        passed=report.completed_cases == 20 and not hard,
    )


def adjudicate_v6_shadow(report: ShadowRunReport) -> ShadowSemanticQualification:
    """Apply v6's two explicit grammatical forms without weakening other failures."""

    equivalent = "E004:missing_meaning:cp9.applicability_status"
    equivalent_present = _e004_equivalence_present(
        report,
        ("not currently applicable", "currently inapplicable"),
    )
    accepted = tuple(
        item
        for item in report.failures
        if item in _V3_ACCEPTED_DIAGNOSTICS or (item == equivalent and equivalent_present)
    )
    hard = tuple(item for item in report.failures if item not in accepted)
    return ShadowSemanticQualification(
        raw_report=report,
        accepted_diagnostics=accepted,
        hard_failures=hard,
        passed=report.completed_cases == 20 and not hard,
    )


def _e004_equivalence_present(
    report: ShadowRunReport,
    status_alternatives: tuple[str, ...],
) -> bool:
    e004 = next((item for item in report.observations if item.evidence_id == "E004"), None)
    response = None if e004 is None else e004.response
    statements = (
        ()
        if response is None
        else tuple(
            belief.get("statement", "")
            for item in response.get("objects", [])
            if isinstance(item, dict)
            for belief in item.get("beliefs", [])
            if isinstance(belief, dict)
        )
    )
    return any(
        meaning_fragments_present(statement, ("CP-9", "Acme", "EMEA", "expansion"))
        and any(status.casefold() in statement.casefold() for status in status_alternatives)
        for statement in statements
        if isinstance(statement, str)
    )


def run_closed_loop_shadow(
    benchmark: ObjectBeliefReconciliationBenchmark,
    model: BeliefReconciliationModel,
) -> ShadowRunReport:
    """Run the frozen E001-E020 sequence without canonical persistence."""

    return _run_shadow(benchmark, model, isolated_gold_context=False)


def run_isolated_gold_context_shadow(
    benchmark: ObjectBeliefReconciliationBenchmark,
    model: BeliefReconciliationModel,
) -> ShadowRunReport:
    """Score every case against its gold prior context so earlier model errors cannot cascade."""

    return _run_shadow(benchmark, model, isolated_gold_context=True)


def run_expanded_recall_shadow(
    benchmark: ObjectBeliefReconciliationBenchmark,
    model: BeliefReconciliationModel,
) -> ShadowRunReport:
    """Run closed-loop with belief basis Evidence and bounded one-hop episodic recall."""

    return _run_shadow(
        benchmark,
        model,
        isolated_gold_context=False,
        expanded_recall=True,
    )


def run_bounded_recovery_shadow(
    benchmark: ObjectBeliefReconciliationBenchmark,
    model: BeliefReconciliationModel,
) -> ShadowRunReport:
    """Run closed-loop with one-hop close recall and basis only for external beliefs."""

    return _run_shadow(
        benchmark,
        model,
        isolated_gold_context=False,
        expanded_recall=True,
        external_basis_only=True,
    )


def score_isolated_reconciliation_response(
    benchmark: ObjectBeliefReconciliationBenchmark,
    evidence_id: str,
    request: BeliefReconciliationRequest,
    output: BeliefReconciliationOutput,
) -> ShadowCaseObservation:
    """Score one response against gold semantics while preserving its exact prompt context."""

    try:
        case_index = next(
            index for index, item in enumerate(benchmark.cases) if item.evidence_id == evidence_id
        )
    except StopIteration as error:
        raise ValueError(f"unknown benchmark Evidence {evidence_id}") from error
    case = benchmark.cases[case_index]
    if request.trigger_evidence_handles[0].token.upper() != evidence_id:
        raise ValueError("request trigger does not match the scored Evidence")

    handles = _gold_belief_handles(benchmark)
    gold_active = _gold_active_before(benchmark, case_index, handles)
    logical_by_gold_handle = {handle.token: belief_id for belief_id, handle in handles.items()}
    active: dict[str, ShadowBelief] = {}
    logical_by_handle: dict[str, str] = {}
    for object_context in request.objects:
        owner_id = _owner_id(request, object_context.object)
        for belief in object_context.beliefs:
            logical_id = logical_by_gold_handle.get(belief.belief.token)
            gold = None if logical_id is None else gold_active.get(logical_id)
            if gold is None or gold.owner_id != owner_id:
                raise ValueError(f"prompt belief {belief.belief.token} has no active gold identity")
            if gold.logical_belief_id in active:
                raise ValueError(f"prompt repeats gold belief {gold.logical_belief_id}")
            active[gold.logical_belief_id] = gold.model_copy(
                update={
                    "belief": belief.belief,
                    "topic": belief.topic,
                    "lifecycle": belief.lifecycle,
                    "statement": belief.statement,
                }
            )
            logical_by_handle[belief.belief.token] = gold.logical_belief_id

    compiled = compile_reconciliation(request, output)
    failures = _score_and_apply_case(
        case,
        request,
        output.objects,
        active,
        logical_by_handle,
        len(handles) + 1,
    )
    if case.no_change != bool(output.no_change_evidence_handles):
        failures.append("no_change_disposition_mismatch")
    return ShadowCaseObservation(
        evidence_id=evidence_id,
        passed=not failures,
        failures=tuple(failures),
        active_belief_ids=tuple(sorted(active)),
        response=output.model_dump(mode="json"),
        compiled_calls=tuple(call.model_dump(mode="json") for call in compiled.calls),
    )


def _run_shadow(
    benchmark: ObjectBeliefReconciliationBenchmark,
    model: BeliefReconciliationModel,
    *,
    isolated_gold_context: bool,
    expanded_recall: bool = False,
    external_basis_only: bool = False,
) -> ShadowRunReport:

    object_by_id = {item.object_id: item for item in benchmark.runtime_input.objects}
    source_by_id = {item.source_id: item for item in benchmark.runtime_input.sources}
    evidence_by_id = {item.evidence_id: item for item in benchmark.runtime_input.evidence}
    object_handle_by_id = {
        item.object_id: RunHandle(kind=HandleKind.OBJECT, token=f"o{ordinal:03d}")
        for ordinal, item in enumerate(benchmark.runtime_input.objects, start=1)
    }
    source_handle_by_id = {
        item.source_id: RunHandle(kind=HandleKind.SOURCE_INSTANCE, token=f"s{ordinal:03d}")
        for ordinal, item in enumerate(benchmark.runtime_input.sources, start=1)
    }
    gold_handles = _gold_belief_handles(benchmark) if isolated_gold_context else {}
    active: dict[str, ShadowBelief] = {}
    logical_by_handle: dict[str, str] = {
        handle.token: belief_id for belief_id, handle in gold_handles.items()
    }
    next_belief_ordinal = len(gold_handles) + 1
    observations: list[ShadowCaseObservation] = []
    run_failures: list[str] = []

    for case_index, case in enumerate(benchmark.cases):
        if isolated_gold_context:
            active = _gold_active_before(benchmark, case_index, gold_handles)
        event = evidence_by_id[case.evidence_id]
        direct_target_ids = tuple(dict.fromkeys(event.bound_object_ids))
        target_ids = direct_target_ids
        if expanded_recall:
            directly_grounded = set(direct_target_ids)
            referenced_owner_ids = tuple(
                dict.fromkeys(
                    belief.owner_id
                    for belief in active.values()
                    if belief.owner_id not in directly_grounded
                    and belief.lifecycle == ObjectLocalStateLifecycle.EPISODIC
                    and any(
                        directly_grounded & set(evidence_by_id[evidence_id].bound_object_ids)
                        for evidence_id in (
                            *belief.establishing_evidence_ids,
                            *belief.corroborating_evidence_ids,
                        )
                    )
                )
            )
            target_ids = (*direct_target_ids, *referenced_owner_ids)
        visible_evidence_ids: tuple[str, ...] = (case.evidence_id,)
        if expanded_recall:
            visible_evidence_ids = tuple(
                dict.fromkeys(
                    (
                        *(
                            evidence_id
                            for belief in active.values()
                            if belief.owner_id in target_ids
                            and (
                                not external_basis_only or belief.owner_id not in direct_target_ids
                            )
                            for evidence_id in (
                                *belief.establishing_evidence_ids,
                                *belief.corroborating_evidence_ids,
                            )
                        ),
                        case.evidence_id,
                    )
                )
            )
        catalog_ids = tuple(
            dict.fromkeys(
                (
                    *target_ids,
                    *(
                        object_id
                        for evidence_id in visible_evidence_ids
                        for object_id in evidence_by_id[evidence_id].bound_object_ids
                    ),
                )
            )
        )
        visible_source_ids = tuple(
            dict.fromkeys(
                evidence_by_id[evidence_id].source_id for evidence_id in visible_evidence_ids
            )
        )
        request = BeliefReconciliationRequest(
            signal_type_catalog_version="world-model-v1-sources-v1",
            signal_types=tuple(
                ReconciliationSignalType(
                    signal_type=_benchmark_signal_type(source_id),

                    description=(
                        f"{source_by_id[source_id].name}: "
                        f"{source_by_id[source_id].semantics} "
                        f"{source_by_id[source_id].authority_notes}"
                    ),
                )
                for source_id in sorted(visible_source_ids)
            ),
            sources=tuple(
                ReconciliationSource(
                    handle=source_handle_by_id[source_id],
                    source_type=source_by_id[source_id].name,
                    semantic_role=source_by_id[source_id].semantics,
                    authority_notes=source_by_id[source_id].authority_notes,
                    freshness_notes="Use supplied event and arrival times.",
                )
                for source_id in visible_source_ids
            ),
            evidence=tuple(
                ReconciliationEvidence(
                    handle=RunHandle(kind=HandleKind.EVIDENCE, token=evidence_id.casefold()),
                    content=evidence_by_id[evidence_id].content,
                    source_handle=source_handle_by_id[evidence_by_id[evidence_id].source_id],
                    signal_type=_benchmark_signal_type(evidence_by_id[evidence_id].source_id),
                    recorded_at=evidence_by_id[evidence_id].arrival_time,
                    source_created_at=evidence_by_id[evidence_id].event_time,
                    source_item_key=evidence_by_id[evidence_id].source_item_id,
                    revision_key=evidence_id,
                    predecessor_revision_key=_predecessor_evidence_id(
                        benchmark,
                        evidence_id,
                        evidence_by_id[evidence_id].source_id,
                        evidence_by_id[evidence_id].source_item_id,
                    ),
                    bound_object_handles=tuple(
                        object_handle_by_id[object_id]
                        for object_id in evidence_by_id[evidence_id].bound_object_ids
                    ),
                )
                for evidence_id in visible_evidence_ids
            ),
            trigger_evidence_handles=(
                RunHandle(kind=HandleKind.EVIDENCE, token=event.evidence_id.casefold()),
            ),
            object_catalog=tuple(
                ReconciliationIssuedObject(
                    object=object_handle_by_id[object_id],
                    kind=object_by_id[object_id].kind,
                    canonical_name=object_by_id[object_id].name,
                )
                for object_id in catalog_ids
            ),
            objects=tuple(
                ReconciliationObjectContext(
                    object=object_handle_by_id[object_id],
                    kind=object_by_id[object_id].kind,
                    canonical_name=object_by_id[object_id].name,
                    write_scope=(
                        "direct" if object_id in direct_target_ids else "referenced_close_only"
                    ),
                    beliefs=tuple(
                        ReconciliationBeliefContext(
                            belief=belief.belief,
                            topic=belief.topic,
                            lifecycle=belief.lifecycle,
                            statement=belief.statement,
                            basis_evidence_handles=(
                                tuple(
                                    RunHandle(
                                        kind=HandleKind.EVIDENCE,
                                        token=evidence_id.casefold(),
                                    )
                                    for evidence_id in (
                                        *belief.establishing_evidence_ids,
                                        *belief.corroborating_evidence_ids,
                                    )
                                )
                                if expanded_recall
                                and (
                                    not external_basis_only
                                    or belief.owner_id not in direct_target_ids
                                )
                                else ()
                            ),
                        )
                        for belief in active.values()
                        if belief.owner_id == object_id
                    ),
                )
                for object_id in target_ids
            ),
            company_timeline_cutoff=event.arrival_time,
        )
        failures: list[str] = []
        response_payload: dict[str, Any] | None = None
        compiled_payload: tuple[dict[str, Any], ...] = ()
        try:
            output = model.reconcile_beliefs(request)
            response_payload = output.model_dump(mode="json")
            compiled = compile_reconciliation(request, output)
            compiled_payload = tuple(call.model_dump(mode="json") for call in compiled.calls)
            failures.extend(
                _score_and_apply_case(
                    case,
                    request,
                    output.objects,
                    active,
                    logical_by_handle,
                    next_belief_ordinal,
                )
            )
            if not isolated_gold_context:
                next_belief_ordinal += sum(
                    1 for item in output.objects for belief in item.beliefs if belief.belief is None
                )
            if case.no_change != bool(output.no_change_evidence_handles):
                failures.append("no_change_disposition_mismatch")
        except Exception as error:
            failures.append(f"terminal_{type(error).__name__}")

        observation = ShadowCaseObservation(
            evidence_id=case.evidence_id,
            passed=not failures,
            failures=tuple(failures),
            active_belief_ids=tuple(sorted(active)),
            response=response_payload,
            compiled_calls=compiled_payload,
        )
        observations.append(observation)
        run_failures.extend(f"{case.evidence_id}:{failure}" for failure in failures)
        if any(failure.startswith("terminal_") for failure in failures):
            break

    if len(observations) == len(benchmark.cases):
        expected_active = {item.belief_id for item in benchmark.checkpoint.active_beliefs}
        if set(active) != expected_active:
            run_failures.append("E020:active_belief_set_mismatch")
        if set(active) & set(benchmark.checkpoint.forbidden_active_beliefs):
            run_failures.append("E020:forbidden_belief_active")
    return ShadowRunReport(
        benchmark_version=benchmark.benchmark_version,
        completed_cases=len(observations),
        passed_cases=sum(item.passed for item in observations),
        failures=tuple(run_failures),
        active_beliefs=tuple(active[key] for key in sorted(active)),
        observations=tuple(observations),
        passed=not run_failures and len(observations) == len(benchmark.cases),
    )


def _gold_belief_handles(
    benchmark: ObjectBeliefReconciliationBenchmark,
) -> dict[str, ObjectLocalStateEntryHandle]:
    belief_ids = tuple(
        effect.belief_id
        for case in benchmark.cases
        for effect in case.effects
        if effect.effect == ExpectedBeliefEffectKind.ADD
    )
    return {
        belief_id: ObjectLocalStateEntryHandle(token=f"b{ordinal:04d}")
        for ordinal, belief_id in enumerate(belief_ids, start=1)
    }


def _gold_active_before(
    benchmark: ObjectBeliefReconciliationBenchmark,
    case_index: int,
    handles: dict[str, ObjectLocalStateEntryHandle],
) -> dict[str, ShadowBelief]:
    active: dict[str, ShadowBelief] = {}
    for case in benchmark.cases[:case_index]:
        for effect in case.effects:
            statement = " ".join(effect.required_meaning) + "."
            current = active.get(effect.belief_id)
            if effect.effect == ExpectedBeliefEffectKind.ADD:
                active[effect.belief_id] = ShadowBelief(
                    belief=handles[effect.belief_id],
                    logical_belief_id=effect.belief_id,
                    owner_id=effect.owner,
                    topic=effect.topic,
                    lifecycle=effect.lifecycle,
                    statement=statement,
                    establishing_evidence_ids=(case.evidence_id,),
                )
            elif effect.effect == ExpectedBeliefEffectKind.REVISE:
                assert current is not None
                active[effect.belief_id] = current.model_copy(
                    update={
                        "statement": (
                            f"{current.statement.rstrip('.')} ; {statement}"
                            if effect.retains_existing_meaning
                            else statement
                        ),
                        "establishing_evidence_ids": (
                            *(
                                current.establishing_evidence_ids
                                if effect.retains_existing_meaning
                                else ()
                            ),
                            case.evidence_id,
                        ),
                    }
                )
            elif effect.effect == ExpectedBeliefEffectKind.SUPPORT:
                assert current is not None
                active[effect.belief_id] = current.model_copy(
                    update={
                        "corroborating_evidence_ids": (
                            *current.corroborating_evidence_ids,
                            case.evidence_id,
                        )
                    }
                )
            else:
                active.pop(effect.belief_id, None)
    return active


def _score_and_apply_case(
    case: ReconciliationBenchmarkCase,
    request: BeliefReconciliationRequest,
    output_objects: tuple[ReconciledObject, ...],
    active: dict[str, ShadowBelief],
    logical_by_handle: dict[str, str],
    next_belief_ordinal: int,
) -> list[str]:
    failures: list[str] = []
    expected = {item.belief_id: item for item in case.effects}
    seen: set[str] = set()
    semantic_text_by_owner: dict[str, list[str]] = defaultdict(list)
    add_ordinal = 0
    trigger_id = case.evidence_id
    for result in output_objects:
        owner_id = _owner_id(request, result.object)
        for belief in result.beliefs:
            semantic_text_by_owner[owner_id].append(belief.statement)
            actual_kind = _actual_effect_kind(belief, logical_by_handle, active)
            if belief.belief is None:
                add_ordinal += 1
                match = _expected_add(case, owner_id)
                logical_id = (
                    f"unmatched.{trigger_id}.{add_ordinal}" if match is None else match.belief_id
                )
                handle = ObjectLocalStateEntryHandle(
                    token=f"b{next_belief_ordinal + add_ordinal - 1:04d}"
                )
                logical_by_handle[handle.token] = logical_id
                assert belief.topic is not None and belief.lifecycle is not None
                active[logical_id] = ShadowBelief(
                    belief=handle,
                    logical_belief_id=logical_id,
                    owner_id=owner_id,
                    topic=belief.topic,
                    lifecycle=belief.lifecycle,
                    statement=belief.statement,
                    establishing_evidence_ids=(trigger_id,),
                )
            else:
                logical_id = logical_by_handle.get(belief.belief.token, "unissued")
                current = active.get(logical_id)
                if current is not None:
                    if actual_kind == ExpectedBeliefEffectKind.SUPPORT:
                        active[logical_id] = current.model_copy(
                            update={
                                "corroborating_evidence_ids": (
                                    *current.corroborating_evidence_ids,
                                    trigger_id,
                                )
                            }
                        )
                    else:
                        active[logical_id] = current.model_copy(
                            update={
                                "statement": belief.statement,
                                "establishing_evidence_ids": (
                                    *(
                                        current.establishing_evidence_ids
                                        if belief.retains_existing_meaning
                                        else ()
                                    ),
                                    trigger_id,
                                ),
                            }
                        )
            expectation = expected.get(logical_id)
            if expectation is None:
                failures.append(f"unexpected_{actual_kind.value.lower()}:{logical_id}")
                continue
            seen.add(logical_id)
            failures.extend(
                _effect_failures(
                    expectation,
                    actual_kind,
                    owner_id,
                    belief,
                )
            )
        for removal in result.remove:
            semantic_text_by_owner[owner_id].append(removal.reason)
            logical_id = logical_by_handle.get(removal.belief.token, "unissued")
            expectation = expected.get(logical_id)
            if expectation is None:
                failures.append(f"unexpected_close:{logical_id}")
            else:
                seen.add(logical_id)
                current = active.get(logical_id)
                if current is None:
                    failures.append(f"close_inactive:{logical_id}")
                else:
                    if current.owner_id != owner_id:
                        failures.append(f"wrong_owner:{logical_id}")
                    if expectation.effect != ExpectedBeliefEffectKind.CLOSE:
                        failures.append(f"wrong_effect:{logical_id}")
                    active.pop(logical_id, None)
    for missing in set(expected) - seen:
        failures.append(f"missing_effect:{missing}")
    for belief_id in seen:
        expectation = expected[belief_id]
        if expectation.effect == ExpectedBeliefEffectKind.CLOSE:
            continue
        owner_text = " ".join(semantic_text_by_owner[expectation.owner])
        if not meaning_fragments_present(owner_text, expectation.required_meaning):
            failures.append(f"missing_meaning:{belief_id}")
    return failures


def _actual_effect_kind(
    belief: ReconciledBelief,
    logical_by_handle: dict[str, str],
    active: dict[str, ShadowBelief],
) -> ExpectedBeliefEffectKind:
    if belief.belief is None:
        return ExpectedBeliefEffectKind.ADD
    logical_id = logical_by_handle.get(belief.belief.token)
    current = None if logical_id is None else active.get(logical_id)
    if current is not None and belief.statement == current.statement:
        return ExpectedBeliefEffectKind.SUPPORT
    return ExpectedBeliefEffectKind.REVISE


def _expected_add(
    case: ReconciliationBenchmarkCase,
    owner_id: str,
) -> ExpectedBeliefEffect | None:
    matches = tuple(
        item
        for item in case.effects
        if item.effect == ExpectedBeliefEffectKind.ADD and item.owner == owner_id
    )
    return matches[0] if len(matches) == 1 else None


def _effect_failures(
    expected: ExpectedBeliefEffect,
    actual_kind: ExpectedBeliefEffectKind,
    owner_id: str,
    belief: ReconciledBelief,
) -> list[str]:
    failures: list[str] = []
    if expected.effect != actual_kind:
        failures.append(f"wrong_effect:{expected.belief_id}")
    if expected.owner != owner_id:
        failures.append(f"wrong_owner:{expected.belief_id}")
    if belief.lifecycle is not None and expected.lifecycle != belief.lifecycle:
        failures.append(f"wrong_lifecycle:{expected.belief_id}")
    if expected.retains_existing_meaning != belief.retains_existing_meaning:
        failures.append(f"wrong_retention:{expected.belief_id}")
    return failures


def _owner_id(request: BeliefReconciliationRequest, handle: RunHandle) -> str:
    catalog = next(item for item in request.object_catalog if item.object == handle)
    return _benchmark_owner_id(catalog.canonical_name)


def _benchmark_owner_id(canonical_name: str) -> str:
    for object_id, item in (
        ("acme", "Acme Industries"),
        ("acme_expansion_msa", "Acme Expansion MSA"),
        ("cp9", "CP-9"),
        ("orion", "Orion"),
    ):
        if canonical_name == item:
            return object_id
    return canonical_name.casefold().replace(" ", "_")


def _benchmark_signal_type(source_id: str) -> str:
    return f"world_model_v1.{source_id}.record"


def _predecessor_evidence_id(
    benchmark: ObjectBeliefReconciliationBenchmark,
    evidence_id: str,
    source_id: str,
    source_item_id: str,
) -> str | None:
    prior = [
        item.evidence_id
        for item in benchmark.runtime_input.evidence
        if item.ordinal < int(evidence_id[1:])
        and item.source_id == source_id
        and item.source_item_id == source_item_id
    ]
    return prior[-1] if prior else None


def _normalized(value: str) -> str:
    return " ".join(value.casefold().split())


def meaning_fragments_present(text: str, fragments: tuple[str, ...]) -> bool:
    text_tokens = [_word_root(item) for item in re.findall(r"[a-z0-9]+", text.casefold())]
    return all(
        _ordered_subsequence(
            [_word_root(item) for item in re.findall(r"[a-z0-9]+", fragment.casefold())],
            text_tokens,
        )
        for fragment in fragments
    )


def _ordered_subsequence(needles: list[str], haystack: list[str]) -> bool:
    remaining = iter(haystack)
    return all(any(candidate == needle for candidate in remaining) for needle in needles)


def _word_root(token: str) -> str:
    for suffix in ("ing", "ed", "es", "s"):
        if token.endswith(suffix) and len(token) > len(suffix) + 3:
            return token[: -len(suffix)]
    return token


def _verify_manifest(root: Path) -> dict[str, Any]:
    manifest = json.loads((root / "manifest.json").read_text())
    if not isinstance(manifest, dict):
        raise TypeError("reconciliation manifest must be an object")
    files = manifest.get("files")
    if not isinstance(files, dict):
        raise TypeError("reconciliation manifest files must be an object")
    for relative, expected in files.items():
        if not isinstance(relative, str) or not isinstance(expected, str):
            raise TypeError("reconciliation manifest file entries must be strings")
        if _file_digest(root / relative) != expected:
            raise ValueError(f"reconciliation freeze digest mismatch for {relative}")
    return manifest


def _file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _required_string(value: dict[str, Any], key: str) -> str:
    item = value.get(key)
    if not isinstance(item, str) or not item:
        raise TypeError(f"{key} must be a nonempty string")
    return item
