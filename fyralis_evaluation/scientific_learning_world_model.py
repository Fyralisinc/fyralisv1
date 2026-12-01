"""Direct observed-State corpus for fast Scientific Learning lifecycle qualification."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import datetime
from itertools import pairwise
from pathlib import Path
from typing import Annotated, Literal, Protocol, cast

from psycopg import Connection
from pydantic import Field, model_validator

from fyralis.app import RuntimeApplication
from fyralis.evidence import EvidenceCandidate, EvidenceKind, RevisionCapability
from fyralis.evidence import SourceDescriptor as EvidenceSourceDescriptor
from fyralis.foundation import (
    AccessLabel,
    Contract,
    EvidenceId,
    ObjectId,
    PrincipalContext,
    PrincipalId,
    RunId,
    SourceInstanceId,
    TenantId,
)
from fyralis.objects import (
    BindEvidenceRequest,
    Mention,
    Object,
    ObjectKind,
    RegisterObjectRequest,
)
from fyralis.retrieval import BootstrapMode, BootstrapRequest, RetrievalSnapshot
from fyralis.semantic_loop import (
    LearningDiscoveryOutput,
    LearningDiscoveryRequest,
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    LearningProposal,
    LearningSeedProposal,
    LearningTrajectory,
    ObjectLocalStateFormationContext,
    RunCapability,
    RunMode,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
    SemanticRunRequest,
    learning_compat,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from fyralis_evaluation.learning_meaning_fixture import fixture_output

NonEmpty = Annotated[str, Field(min_length=1)]
PhaseId = Literal["initial_pattern", "counterexamples"]
WorldModelCorpusVersion = Literal[
    "scientific-learning-world-model-v1",
    "scientific-learning-world-model-v2",
    "scientific-learning-world-model-temporal-v1",
    "scientific-learning-world-model-threshold-v1",
]
ConnectionFactory = Callable[[], Connection[tuple[object, ...]]]
DEFAULT_TENANT_ID = TenantId("scientific-learning-world-model")


class WorldModelObjectSpec(Contract):
    object_key: NonEmpty
    kind: ObjectKind
    canonical_name: NonEmpty


class WorldModelStateVersionSpec(Contract):
    object_key: NonEmpty
    entry_key: NonEmpty
    entry_version: Annotated[int, Field(ge=1, le=2)]
    dimension: NonEmpty
    statement: NonEmpty
    effective_at: datetime


class WorldModelPhaseSpec(Contract):
    phase_id: PhaseId
    state_versions: Annotated[
        tuple[WorldModelStateVersionSpec, ...], Field(min_length=3, max_length=64)
    ]


class ScientificLearningWorldModelCorpus(Contract):
    corpus_version: WorldModelCorpusVersion
    fallback_owner_key: NonEmpty
    objects: Annotated[tuple[WorldModelObjectSpec, ...], Field(min_length=4)]
    phases: Annotated[tuple[WorldModelPhaseSpec, ...], Field(min_length=2, max_length=2)]

    @model_validator(mode="after")
    def coherent_corpus(self) -> ScientificLearningWorldModelCorpus:
        object_keys = tuple(item.object_key for item in self.objects)
        if len(object_keys) != len(set(object_keys)):
            raise ValueError("world-model Object keys must be unique")
        objects = {item.object_key: item for item in self.objects}
        fallback = objects.get(self.fallback_owner_key)
        if fallback is None or fallback.kind != ObjectKind.ORGANIZATION:
            raise ValueError("world-model fallback owner must be an Organization")
        if tuple(item.phase_id for item in self.phases) != (
            "initial_pattern",
            "counterexamples",
        ):
            raise ValueError("world-model phases must be initial_pattern then counterexamples")
        seen_versions: set[tuple[str, int]] = set()
        initial_entries: set[str] = set()
        for phase in self.phases:
            for version in phase.state_versions:
                if version.object_key not in objects:
                    raise ValueError("world-model State references an unknown Object")
                key = (version.entry_key, version.entry_version)
                if key in seen_versions:
                    raise ValueError("world-model State versions must be unique")
                seen_versions.add(key)
                if phase.phase_id == "initial_pattern":
                    if version.entry_version != 1:
                        raise ValueError("initial world-model State must start at version one")
                    initial_entries.add(version.entry_key)
                elif version.entry_version != 2 or version.entry_key not in initial_entries:
                    raise ValueError("counterexamples must revise an initial State entry")
        return self

    @classmethod
    def load(cls, path: Path) -> ScientificLearningWorldModelCorpus:
        return cls.model_validate_json(path.read_text(encoding="utf-8"))


class WorldModelLearningPhaseReceipt(Contract):
    phase_id: PhaseId
    observed_state_versions: Annotated[int, Field(ge=3)]
    frontier_disposition: Literal["no_work", "queued"]
    seed_dispositions: tuple[
        Literal[
            "no_candidate",
            "investigation",
            "learned_belief",
            "admission_rejected",
            "reviewed_without_change",
            "inquiry_resolved",
            "inquiry_rejected",
        ],
        ...,
    ]
    provider_calls: Annotated[int, Field(ge=0)]
    replay_call_free: bool


class ScientificLearningWorldModelReceipt(Contract):
    receipt_version: Literal["scientific-learning-world-model-receipt-v1"] = (
        "scientific-learning-world-model-receipt-v1"
    )
    corpus_version: WorldModelCorpusVersion
    tenant_id: TenantId
    assimilation_jobs: Annotated[int, Field(ge=0)]
    evidence_items: Annotated[int, Field(ge=0)]
    observed_state_versions: Annotated[int, Field(ge=0)]
    synthesized_state_versions: Annotated[int, Field(ge=0)]
    investigation_count: Annotated[int, Field(ge=0)]
    discovery_calls: Annotated[int, Field(ge=0)]
    hypothesis_calls: Annotated[int, Field(ge=0)]
    phases: tuple[WorldModelLearningPhaseReceipt, ...]
    same_belief_lineage: bool
    one_active_successor: bool
    belief_retired: bool
    passed: bool


class RecordedWorldModelScientificLearningModel(Protocol):
    discovery_requests: list[LearningDiscoveryRequest]
    hypothesis_requests: list[LearningHypothesisRequest]

    def discover_learning(self, request: LearningDiscoveryRequest) -> LearningDiscoveryOutput: ...

    def test_learning_hypothesis(
        self, request: LearningHypothesisRequest
    ) -> LearningHypothesisOutput: ...


class ProviderFreeWorldModelScientificLearningModel:
    """Reference decisions for the direct State corpus; never reads its expected receipt."""

    def __init__(self) -> None:
        self.discovery_requests: list[LearningDiscoveryRequest] = []
        self.hypothesis_requests: list[LearningHypothesisRequest] = []

    def discover_learning(self, request: LearningDiscoveryRequest) -> LearningDiscoveryOutput:
        self.discovery_requests.append(request)
        source_ids = tuple(item.entry_version_id for item in request.frontier_entries)
        family = _request_pattern_family(request)
        if request.active_synthesized_entries:
            target = request.active_synthesized_entries[0]
            hypothesis = {
                "association": (
                    "Later same-day approvals may narrow the active rollback-ownership belief."
                ),
                "temporal": (
                    "Later integration delays may narrow the active contract-timing belief."
                ),
                "threshold": (
                    "Later same-day approvals may narrow the active dependency-threshold belief."
                ),
            }[family]
            return LearningDiscoveryOutput(
                seeds=(
                    LearningSeedProposal(
                        ordinal=1,
                        hypothesis=hypothesis,
                        why_useful="It prevents an initial cohort pattern becoming a durable rule.",
                        focus_object_ids=tuple(
                            dict.fromkeys(item.object_id for item in request.frontier_entries)
                        ),
                        source_entry_version_ids=source_ids,
                        target_entry_version_id=target.entry_version_id,
                    ),
                )
            )
        hypothesis, usefulness = {
            "association": (
                "Missing rollback ownership may be associated with longer final approval times.",
                "It may improve interpretation of future release-review risk.",
            ),
            "temporal": (
                "Finalizing an interface contract before implementation begins may be associated "
                "with on-schedule integration and less rework.",
                "It may improve interpretation of integration delivery risk.",
            ),
            "threshold": (
                "Entering final review with at least three unresolved critical dependencies may "
                "be associated with multi-day approval delays.",
                "It may improve interpretation of approval timing risk.",
            ),
        }[family]
        return LearningDiscoveryOutput(
            seeds=(
                LearningSeedProposal(
                    ordinal=1,
                    hypothesis=hypothesis,
                    why_useful=usefulness,
                    focus_object_ids=tuple(
                        dict.fromkeys(item.object_id for item in request.frontier_entries)
                    ),
                    source_entry_version_ids=source_ids,
                ),
            )
        )

    def test_learning_hypothesis(
        self, request: LearningHypothesisRequest
    ) -> LearningHypothesisOutput:
        self.hypothesis_requests.append(request)
        target_id = request.target_entry_version_id
        family = _request_pattern_family(request)
        if target_id is None:
            supporting = tuple(
                item for item in request.trajectories if _supports_family(item, family)
            )
            contrasts = tuple(item for item in request.trajectories if item not in supporting)
            dimension, text = {
                "association": (
                    "rollback ownership association with approval time",
                    "In the initial reviewed releases, missing rollback ownership was associated "
                    "with three-to-five-day final approval times; the reviewed assigned-owner "
                    "contrasts received same-day approval, so this is not causal.",
                ),
                "temporal": (
                    "interface-contract timing association with integration outcome",
                    "In the initial reviewed integrations, contracts finalized before "
                    "implementation were associated with on-schedule delivery without rework, "
                    "while later contracts were associated with rework and delay; this is not "
                    "causal and is limited to the observed projects.",
                ),
                "threshold": (
                    "critical-dependency threshold association with approval time",
                    "In the initial reviewed releases, entering review with at least three "
                    "unresolved critical dependencies was associated with multi-day approval, "
                    "while zero-or-one cases received same-day approval; this is not causal and "
                    "is limited to the observed projects.",
                ),
            }[family]
            return fixture_output(
                request,
                decision="learned_belief",
                basis_entry_version_ids=tuple(
                    sorted(
                        {entry.entry_version_id for case in supporting for entry in case.entries}
                    )
                ),
                grounding_trajectory_ids=tuple(item.trajectory_id for item in supporting),
                falsification_trajectory_ids=tuple(item.trajectory_id for item in contrasts),
                proposal=LearningProposal(
                    dimension=dimension,
                    text=text,
                ),
                reason="Three independent cases support a narrow association with three contrasts.",
            )
        active = next(
            item
            for item in request.active_synthesized_entries
            if item.entry_version_id == target_id
        )
        grounding = request.trajectories[:2]
        falsification = request.trajectories[2:]
        revised_text = {
            "association": (
                "The initial reviewed releases showed an association between missing rollback "
                "ownership and slower approval, but later same-day approvals without assigned "
                "owners show that ownership alone is not a reliable approval-time predictor."
            ),
            "temporal": (
                "The initial integrations associated earlier interface contracts with on-schedule "
                "delivery, but later delayed integrations despite early contracts show that "
                "contract timing alone is not a reliable delivery predictor."
            ),
            "threshold": (
                "The initial reviews associated at least three unresolved critical dependencies "
                "with delayed approval, but later same-day approvals above that threshold show "
                "that dependency count alone is not a reliable approval-time predictor."
            ),
        }[family]
        revised_dimension = (
            f"{active.dimension} and review sequence" if family == "threshold" else active.dimension
        )
        return fixture_output(
            request,
            decision="learned_belief",
            basis_entry_version_ids=tuple(
                sorted({entry.entry_version_id for case in grounding for entry in case.entries})
            ),
            grounding_trajectory_ids=tuple(item.trajectory_id for item in grounding),
            falsification_trajectory_ids=tuple(item.trajectory_id for item in falsification),
            proposal=LearningProposal(
                dimension=revised_dimension,
                text=revised_text,
            ),
            reason="Three later counterexamples materially narrow the initial cohort belief.",
        )


class ScientificLearningWorldModelRunner:
    """Load observed State directly, then exercise the real Scientific Learning lifecycle."""

    def __init__(
        self,
        application: RuntimeApplication,
        model: RecordedWorldModelScientificLearningModel,
        connect: ConnectionFactory,
    ) -> None:
        loop = application.scientific_learning_loop
        if loop is None:
            raise ValueError("Scientific Learning must be composed")
        self._application = application
        self._model = model
        self._connect = connect
        self._loop = loop

    def run(
        self,
        corpus: ScientificLearningWorldModelCorpus,
        *,
        tenant_id: TenantId = DEFAULT_TENANT_ID,
    ) -> ScientificLearningWorldModelReceipt:
        principal = PrincipalContext(
            tenant_id=tenant_id,
            principal_id=PrincipalId("scientific-learning-world-model"),
            policy_version=1,
        )
        objects = self._register_objects(corpus, tenant_id)
        source_id = SourceInstanceId(corpus.corpus_version)
        self._application.evidence.register_source(
            EvidenceSourceDescriptor(
                tenant_id=tenant_id,
                source_instance_id=source_id,
                descriptor_version=1,
                source_type="world_model_state_corpus",
                semantic_role="minimal provenance for observed State benchmark versions",
                authority_notes="authoritative only for the checked-in State version",
                freshness_notes="frozen benchmark corpus",
                revision_capability=RevisionCapability.IMMUTABLE_EVENT,
            )
        )
        phase_receipts: list[WorldModelLearningPhaseReceipt] = []
        for phase in corpus.phases:
            latest_evidence_id = self._seed_phase(
                corpus, phase, tenant_id, principal, source_id, objects
            )
            snapshot = self._learning_snapshot(
                tenant_id, principal, phase.phase_id, latest_evidence_id
            )
            before_calls = (
                len(self._model.discovery_requests),
                len(self._model.hypothesis_requests),
            )
            frontier_request = ScientificLearningFrontierRequest(
                tenant_id=tenant_id,
                learning_run_id=RunId(f"world-model-frontier-{phase.phase_id}"),
                learning_scope="world-model-corpus",
                principal=principal,
            )
            frontier = learning_compat.run_frontier_once(self._loop, frontier_request)
            seed_requests = tuple(
                ScientificLearningSeedRequest(
                    tenant_id=tenant_id,
                    learning_scope="world-model-corpus",
                    principal=principal,
                    snapshot=snapshot,
                    seed_id=seed_id,
                    fallback_owner_object_id=objects[corpus.fallback_owner_key].object_id,
                )
                for seed_id in frontier.seed_ids
            )
            outcomes = (
                ()
                if not seed_requests
                else learning_compat.run_seed_batch(self._loop, seed_requests)
            )
            completed = tuple(item for item in outcomes if item is not None)
            after_calls = (
                len(self._model.discovery_requests),
                len(self._model.hypothesis_requests),
            )
            frontier_replay = learning_compat.run_frontier_once(self._loop, frontier_request)
            replayed_seeds = tuple(
                learning_compat.run_next_seed(self._loop, request) for request in seed_requests
            )
            replay_call_free = (
                after_calls
                == (
                    len(self._model.discovery_requests),
                    len(self._model.hypothesis_requests),
                )
                and frontier_replay.replayed
                and all(item is not None and item.replayed for item in replayed_seeds)
            )
            phase_receipts.append(
                WorldModelLearningPhaseReceipt(
                    phase_id=phase.phase_id,
                    observed_state_versions=len(phase.state_versions),
                    frontier_disposition=frontier.disposition,
                    seed_dispositions=tuple(item.disposition for item in completed),
                    provider_calls=(after_calls[0] - before_calls[0])
                    + (after_calls[1] - before_calls[1]),
                    replay_call_free=replay_call_free,
                )
            )
            if phase.phase_id == "initial_pattern" and not any(
                item.disposition == "learned_belief" for item in completed
            ):
                break
        counts, lineage = self._inspect(tenant_id, objects[corpus.fallback_owner_key].object_id)
        phases = tuple(phase_receipts)
        expected_observed_versions = sum(len(phase.state_versions) for phase in corpus.phases)
        passed = all(
            (
                tuple(item.frontier_disposition for item in phases) == ("queued", "queued"),
                all("learned_belief" in item.seed_dispositions for item in phases),
                all(item.replay_call_free for item in phases),
                counts["assimilation_jobs"] == 0,
                counts["evidence_items"] == expected_observed_versions,
                counts["observed_state_versions"] == expected_observed_versions,
                counts["synthesized_state_versions"] >= 2,
                lineage["same_belief_lineage"],
                lineage["one_active_successor"] or lineage["belief_retired"],
            )
        )
        return ScientificLearningWorldModelReceipt(
            corpus_version=corpus.corpus_version,
            tenant_id=tenant_id,
            phases=phases,
            discovery_calls=len(self._model.discovery_requests),
            hypothesis_calls=len(self._model.hypothesis_requests),
            same_belief_lineage=lineage["same_belief_lineage"],
            one_active_successor=lineage["one_active_successor"],
            belief_retired=lineage["belief_retired"],
            passed=passed,
            assimilation_jobs=counts["assimilation_jobs"],
            evidence_items=counts["evidence_items"],
            observed_state_versions=counts["observed_state_versions"],
            synthesized_state_versions=counts["synthesized_state_versions"],
            investigation_count=counts["investigation_count"],
        )

    def _register_objects(
        self, corpus: ScientificLearningWorldModelCorpus, tenant_id: TenantId
    ) -> dict[str, Object]:
        return {
            item.object_key: self._application.objects.register(
                RegisterObjectRequest(
                    tenant_id=tenant_id,
                    kind=item.kind,
                    canonical_name=item.canonical_name,
                ),
                f"world-model-object-{item.object_key}",
            ).object
            for item in corpus.objects
        }

    def _seed_phase(
        self,
        corpus: ScientificLearningWorldModelCorpus,
        phase: WorldModelPhaseSpec,
        tenant_id: TenantId,
        principal: PrincipalContext,
        source_id: SourceInstanceId,
        objects: dict[str, Object],
    ) -> EvidenceId:
        latest_evidence_id: EvidenceId | None = None
        for ordinal, version in enumerate(phase.state_versions, start=1):
            owner = objects[version.object_key]
            source_key = f"{phase.phase_id}:{version.entry_key}:v{version.entry_version}"
            content = f"{owner.canonical_name}: {version.statement}"
            evidence = self._application.evidence.append(
                EvidenceCandidate(
                    tenant_id=tenant_id,
                    source_instance_id=source_id,
                    source_item_key=source_key,
                    revision_key="r1",
                    kind=EvidenceKind.EVENT,
                    content=content,
                    source_created_at=version.effective_at,
                    source_updated_at=version.effective_at,
                    source_locator=f"world-model://{source_key}",
                    access=AccessLabel(tenant_id=tenant_id),
                ),
                f"world-model-evidence-{source_key}",
            ).evidence
            latest_evidence_id = evidence.evidence_id
            start = content.index(owner.canonical_name)
            self._application.objects.bind(
                BindEvidenceRequest(
                    tenant_id=tenant_id,
                    evidence_id=evidence.evidence_id,
                    mention=Mention(
                        text=owner.canonical_name,
                        start=start,
                        end=start + len(owner.canonical_name),
                    ),
                    resolver_version="world-model-state-corpus-v1",
                    principal=principal,
                ),
                f"world-model-bind-{source_key}",
            )
            run_id = RunId(f"world-model-observed-{phase.phase_id}-{ordinal}")
            context = self._application.retrieval.bootstrap(
                tenant_id,
                principal,
                BootstrapRequest(
                    mode=BootstrapMode.ASSIMILATION,
                    scope_id=run_id,
                    trigger_evidence_id=evidence.evidence_id,
                ),
            )
            self._application.journal.begin_or_load(
                SemanticRunRequest(
                    tenant_id=tenant_id,
                    semantic_run_id=run_id,
                    principal=principal,
                    mode=RunMode.ASSIMILATE,
                    capabilities=frozenset({RunCapability.OBJECT_STATE}),
                    context=context,
                )
            )
            target = self._application.object_states.load(
                tenant_id, principal, context.snapshot, (owner.object_id,)
            ).targets[0]
            current = target.current
            predecessor = None
            if version.entry_version == 2:
                if current is None:
                    raise ValueError("world-model revision has no current State")
                predecessor = next(
                    (
                        item
                        for item in current.active_entries
                        if item.entry_id == _entry_id(version.entry_key)
                    ),
                    None,
                )
                if predecessor is None or predecessor.entry_version != 1:
                    raise ValueError("world-model revision has no active version-one predecessor")
            entry_version_id = _entry_version_id(version.entry_key, version.entry_version)
            mutation = make_object_local_state_entry_mutation(
                operation_ordinal=1,
                operation="add" if predecessor is None else "revise",
                dimension=version.dimension,
                entry_id=_entry_id(version.entry_key),
                entry_version=version.entry_version,
                entry_version_id=entry_version_id,
                statement=version.statement,
                basis_evidence_ids=(evidence.evidence_id,),
                grounded_object_ids=(owner.object_id,),
                predecessor_version_id=(
                    None if predecessor is None else predecessor.entry_version_id
                ),
                close_disposition=None,
                close_reason=None,
            )
            active_ids = set(() if current is None else current.active_entry_version_ids)
            if predecessor is not None:
                active_ids.remove(predecessor.entry_version_id)
            active_ids.add(entry_version_id)
            self._application.object_states.apply_effects(
                tenant_id,
                run_id,
                principal,
                (
                    make_object_local_state_entry_effect(
                        effect_ordinal=1,
                        object_id=owner.object_id,
                        expected_object_version=target.object_version,
                        expected_state_version=0 if current is None else current.state_version,
                        expected_prior_effect_digest=(
                            None if current is None else current.effect_digest
                        ),
                        supporting_evidence_ids=(evidence.evidence_id,),
                        grounded_object_ids=(owner.object_id,),
                        entry_mutations=(mutation,),
                        active_entry_version_ids=tuple(sorted(active_ids)),
                        access_scope_digest=context.snapshot.access_scope_digest,
                        formation_context=ObjectLocalStateFormationContext(
                            turn_request_digest=hashlib.sha256(source_key.encode()).hexdigest(),
                            model_evidence_ids=(evidence.evidence_id,),
                            trigger_evidence_ids=(evidence.evidence_id,),
                        ),
                    ),
                ),
            )
        if latest_evidence_id is None:
            raise ValueError("world-model phase must contain State")
        return latest_evidence_id

    def _learning_snapshot(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        phase_id: PhaseId,
        evidence_id: EvidenceId,
    ) -> RetrievalSnapshot:
        return self._application.retrieval.bootstrap(
            tenant_id,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=RunId(f"world-model-learning-snapshot-{phase_id}"),
                trigger_evidence_id=evidence_id,
            ),
        ).snapshot

    def _inspect(
        self, tenant_id: TenantId, fallback_owner_id: ObjectId
    ) -> tuple[dict[str, int], dict[str, bool]]:
        with self._connect() as connection:

            def count(query: str) -> int:
                row = connection.execute(query, (str(tenant_id),)).fetchone()
                if row is None:
                    raise RuntimeError("world-model count query returned no row")
                return cast(int, row[0])

            counts = {
                "assimilation_jobs": count(
                    "SELECT count(*) FROM workflow_assimilation.jobs WHERE tenant_id=%s"
                ),
                "evidence_items": count("SELECT count(*) FROM evidence.items WHERE tenant_id=%s"),
                "observed_state_versions": count(
                    """
                    SELECT count(*) FROM semantic_runs.object_local_state_entry_versions
                    WHERE tenant_id=%s AND formation_mode='observed'
                    """
                ),
                "synthesized_state_versions": count(
                    """
                    SELECT count(*) FROM semantic_runs.object_local_state_entry_versions
                    WHERE tenant_id=%s AND formation_mode='synthesized'
                    """
                ),
                "investigation_count": count(
                    "SELECT count(*) FROM semantic_runs.investigations WHERE tenant_id=%s"
                ),
            }
            synthesized = connection.execute(
                """
                SELECT entry_id, entry_version_id, entry_version, predecessor_version_id,
                       close_disposition
                FROM semantic_runs.object_local_state_entry_versions
                WHERE tenant_id=%s AND object_id=%s AND formation_mode='synthesized'
                ORDER BY entry_version
                """,
                (str(tenant_id), str(fallback_owner_id)),
            ).fetchall()
            effect = connection.execute(
                """
                SELECT active_entry_version_ids
                FROM semantic_runs.object_local_state_effects
                WHERE tenant_id=%s AND object_id=%s
                ORDER BY state_version DESC LIMIT 1
                """,
                (str(tenant_id), str(fallback_owner_id)),
            ).fetchone()
        active_ids = set() if effect is None else set(cast(list[str], effect[0]))
        by_entry: dict[str, list[tuple[object, ...]]] = {}
        for row in synthesized:
            by_entry.setdefault(cast(str, row[0]), []).append(row)
        lifecycle_pairs = []
        for versions in by_entry.values():
            ordered = sorted(versions, key=lambda row: cast(int, row[2]))
            for predecessor, successor in pairwise(ordered):
                if (
                    cast(int, successor[2]) == cast(int, predecessor[2]) + 1
                    and successor[3] == predecessor[1]
                ):
                    lifecycle_pairs.append((predecessor, successor))
        same_lineage = bool(lifecycle_pairs)
        one_active_successor = any(
            cast(str, successor[1]) in active_ids and cast(str, predecessor[1]) not in active_ids
            for predecessor, successor in lifecycle_pairs
        )
        belief_retired = any(
            successor[4] == "retracted"
            and cast(str, predecessor[1]) not in active_ids
            and cast(str, successor[1]) not in active_ids
            for predecessor, successor in lifecycle_pairs
        )
        return counts, {
            "same_belief_lineage": same_lineage,
            "one_active_successor": one_active_successor,
            "belief_retired": belief_retired,
        }


def _trajectory_text(trajectory: LearningTrajectory) -> str:
    return " ".join(item.statement for item in trajectory.entries)


def _request_pattern_family(
    request: LearningDiscoveryRequest | LearningHypothesisRequest,
) -> Literal["association", "temporal", "threshold"]:
    text = " ".join(
        item.statement
        for item in (
            request.frontier_entries
            if isinstance(request, LearningDiscoveryRequest)
            else tuple(entry for trajectory in request.trajectories for entry in trajectory.entries)
        )
    )
    if "interface contract" in text:
        return "temporal"
    if "unresolved critical dependencies" in text:
        return "threshold"
    return "association"


def _supports_family(
    trajectory: LearningTrajectory,
    family: Literal["association", "temporal", "threshold"],
) -> bool:
    text = _trajectory_text(trajectory)
    if family == "temporal":
        return "before implementation began" in text and "on schedule" in text
    if family == "threshold":
        return "at least three unresolved critical dependencies" in text and "required" in text
    return "no assigned rollback owner" in text and "required" in text


def _entry_id(entry_key: str) -> str:
    return f"world-model-entry-{entry_key}"


def _entry_version_id(entry_key: str, version: int) -> str:
    return f"{_entry_id(entry_key)}-v{version}"
