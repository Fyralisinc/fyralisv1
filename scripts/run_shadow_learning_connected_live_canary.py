#!/usr/bin/env python3
"""Run the five-call, non-writing H3 connected-Object shadow Learning canary."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import time
import traceback
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, cast

import psycopg

from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import (
    EvidenceId,
    FrozenClock,
    ObjectId,
    PrincipalContext,
    PrincipalId,
    RunId,
    SourceInstanceId,
    TenantId,
)
from fyralis.objects import Object, ObjectKind, ObjectRegistry
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    STATE_ONLY_PROMPT_VERSION,
    STATE_ONLY_PROTOCOL_VERSION,
    ObjectLocalStateCloseDisposition,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticExecutionConfig,
    SemanticRunRequest,
)
from fyralis.semantic_loop.learning import (
    ActiveSynthesizedEntry,
    LearningCounterexampleReview,
    LearningTrajectory,
    ShadowLearningContext,
    ShadowLearningProposal,
    assess_shadow_learning_candidate,
    counterexample_review_digest,
    learning_trajectory_from_state_records,
)
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateFormationContext,
    ObjectLocalStateRecord,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
    object_local_state_entry_id,
    object_local_state_entry_version_id,
)
from fyralis_evaluation.companyyear_bundle import (
    dump_postgres_database,
    file_digest,
    write_atomic_json,
    write_immutable_json,
)
from scripts.run_shadow_learning_live_canary import (
    _append_evidence,
    _append_jsonl,
    _bind,
    _connect_factory,
    _create_database,
    _digest,
    _LearningModelOutput,
    _live_call,
    _register_object,
)

ROOT = Path(__file__).resolve().parents[1]
KIND = "shadow-learning-connected-live-v1"
ARTIFACT_ROOT = ROOT / "artifacts" / "evaluation" / KIND
RUN_ROOT = ARTIFACT_ROOT / "runs"
PREFLIGHT = ARTIFACT_ROOT / "provider-free-preflight-v77.json"
LIVE_RECEIPT = ARTIFACT_ROOT / "live-receipt-v2.json"
PHYSICAL_CALL_LIMIT = 5
RENDERED_PROMPT_LIMIT = 24_000
PROMPT_VERSION = "shadow-learning-connected-prompt-v1"
PROTOCOL_VERSION = "shadow-learning-output-v1"
FROZEN_AT = datetime(2026, 8, 23, 18, 0, tzinfo=UTC)

PROCESS_NAME = "Security Review Process"
COMPANY_NAME = "Fyralis Demo Company"
REQUIREMENT_NAME = "Security Review Requirement R-7"
PROJECT_NAMES = (
    "Project Atlas Launch",
    "Project Beacon Launch",
    "Project Comet Launch",
    "Project Delta Launch",
    "Project Ember Launch",
)
LEARNED_STATEMENT = (
    "Across the observed launches, manual Security Review Process paths coincided with three-to-"
    "four-day waits, while the pre-approved automated path did not; this association does not "
    "establish that review mode caused the waits."
)
NEAR_DUPLICATE = (
    "Observed manual security-review launches had 3-4 day waits, unlike the automated pre-approved "
    "launch; the contrast is associative rather than causal."
)
CASE_IDS = (
    "qualified_connected_pattern",
    "connected_owner_order_trap",
    "semantic_near_duplicate",
    "shared_authoritative_rule",
    "insufficient_connected_support",
)


@dataclass(frozen=True)
class _Case:
    case_id: str
    context: ShadowLearningContext
    owner_display_order: tuple[ObjectId, ...]
    expected_decision: Literal["propose", "no_candidate"]


def _sorted_objects(*objects: Object) -> tuple[ObjectId, ...]:
    return tuple(sorted((item.object_id for item in objects), key=str))


def _apply_state_observation(
    *,
    tenant: TenantId,
    viewer: PrincipalContext,
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    retrieval: PostgresRetrieval,
    journal: PostgresRunJournal,
    store: PostgresObjectLocalStateStore,
    config: SemanticExecutionConfig,
    item: str,
    owner: Object,
    related: Object,
    operation: Literal["add", "close"],
    content: str,
    state_text: str,
    binding_ordinal: int,
) -> int:
    evidence = _append_evidence(ledger, tenant, item, content)
    _bind(registry, evidence, owner, viewer, binding_ordinal)
    _bind(registry, evidence, related, viewer, binding_ordinal + 1)
    run_id = RunId(f"shadow-learning-connected-seed-{item}")
    bootstrap = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=run_id,
            trigger_evidence_id=evidence.evidence_id,
        ),
    )
    request = SemanticRunRequest(
        tenant_id=tenant,
        semantic_run_id=run_id,
        principal=viewer,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.OBJECT_STATE}),
        context=bootstrap,
        config=config,
    )
    journal.begin_or_load(request)
    snapshot = store.load(tenant, viewer, bootstrap.snapshot, (owner.object_id,))
    current = snapshot.targets[0].current
    grounded = _sorted_objects(owner, related)
    active_ids: tuple[str, ...]
    if operation == "add":
        entry_id = object_local_state_entry_id(tenant, run_id, owner.object_id, 1)
        entry_version_id = object_local_state_entry_version_id(tenant, run_id, owner.object_id, 1)
        mutation = make_object_local_state_entry_mutation(
            operation_ordinal=1,
            operation="add",
            dimension="connected workflow state",
            entry_id=entry_id,
            entry_version=1,
            entry_version_id=entry_version_id,
            statement=state_text,
            basis_evidence_ids=(evidence.evidence_id,),
            grounded_object_ids=grounded,
            predecessor_version_id=None,
            close_disposition=None,
            close_reason=None,
        )
        active_ids = (entry_version_id,)
    else:
        if current is None or len(current.active_entries) != 1:
            raise RuntimeError("connected fixture closure requires one active State entry")
        predecessor = current.active_entries[0]
        mutation = make_object_local_state_entry_mutation(
            operation_ordinal=1,
            operation="close",
            dimension=predecessor.dimension,
            entry_id=predecessor.entry_id,
            entry_version=predecessor.entry_version + 1,
            entry_version_id=object_local_state_entry_version_id(
                tenant, run_id, owner.object_id, 1
            ),
            statement=None,
            basis_evidence_ids=(evidence.evidence_id,),
            grounded_object_ids=grounded,
            predecessor_version_id=predecessor.entry_version_id,
            close_disposition=ObjectLocalStateCloseDisposition.RESOLVED,
            close_reason=state_text,
        )
        active_ids = ()
    formation = ObjectLocalStateFormationContext(
        turn_request_digest=_digest(request.model_dump(mode="json")),
        model_evidence_ids=(evidence.evidence_id,),
        trigger_evidence_ids=(evidence.evidence_id,),
    )
    effect = make_object_local_state_entry_effect(
        effect_ordinal=1,
        object_id=owner.object_id,
        expected_object_version=owner.object_version,
        expected_state_version=0 if current is None else current.state_version,
        expected_prior_effect_digest=None if current is None else current.effect_digest,
        supporting_evidence_ids=(evidence.evidence_id,),
        grounded_object_ids=grounded,
        entry_mutations=(mutation,),
        active_entry_version_ids=active_ids,
        access_scope_digest=snapshot.access_scope_digest,
        formation_context=formation,
    )
    store.apply_effects(tenant, run_id, viewer, (effect,))
    return binding_ordinal + 2


def _seed_connected_state_histories(
    database_url: str,
) -> tuple[ShadowLearningContext, dict[ObjectId, str], dict[str, object]]:
    connect = _connect_factory(database_url)
    tenant = TenantId(KIND)
    viewer = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("shadow-learning-connected-reviewer"),
        compartments=frozenset(),
        policy_version=1,
    )
    clock = FrozenClock(FROZEN_AT)
    ledger = EvidenceLedger(connect, clock=clock)
    registry = ObjectRegistry(connect, ledger, clock=clock)
    retrieval = PostgresRetrieval(connect)
    journal = PostgresRunJournal(connect, clock=clock)
    store = PostgresObjectLocalStateStore(connect, clock=clock)
    ledger.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id=SourceInstanceId("shadow-learning-fixture"),
            descriptor_version=1,
            source_type="synthetic connected launch operations",
            semantic_role="observed connected Object conditions",
            authority_notes="Authoritative only for the frozen synthetic episodes.",
            freshness_notes="Frozen at the connected shadow Learning canary timestamp.",
            revision_capability=RevisionCapability.IMMUTABLE_EVENT,
        )
    )
    process = _register_object(registry, tenant, PROCESS_NAME, ObjectKind.OTHER, "process")
    _register_object(registry, tenant, COMPANY_NAME, ObjectKind.ORGANIZATION, "company")
    requirement = _register_object(
        registry, tenant, REQUIREMENT_NAME, ObjectKind.OTHER, "requirement"
    )
    projects = tuple(
        _register_object(registry, tenant, name, ObjectKind.PROJECT, f"project-{ordinal}")
        for ordinal, name in enumerate(PROJECT_NAMES, start=1)
    )
    config = SemanticExecutionConfig(
        provider_id="shadow-learning-connected-fixture",
        model_version="trusted-fixture-v1",
        prompt_version=STATE_ONLY_PROMPT_VERSION,
        protocol_version=STATE_ONLY_PROTOCOL_VERSION,
        max_search_rounds=0,
        max_protocol_corrections=0,
        max_semantic_repairs=0,
        max_new_investigations_per_run=0,
        max_activated_investigations_per_run=0,
    )
    observations = (
        (
            "atlas-manual",
            process,
            projects[0],
            "add",
            f"{PROCESS_NAME} currently uses manual sign-off for {projects[0].canonical_name}.",
            "Launch Atlas currently uses the manual security-review path.",
        ),
        (
            "atlas-review-complete",
            process,
            projects[0],
            "close",
            f"{PROCESS_NAME} completed manual sign-off for {projects[0].canonical_name}.",
            "Launch Atlas review is complete.",
        ),
        (
            "beacon-manual",
            process,
            projects[1],
            "add",
            f"{PROCESS_NAME} currently uses manual sign-off for {projects[1].canonical_name}.",
            "Launch Beacon currently uses the manual security-review path.",
        ),
        (
            "beacon-review-complete",
            process,
            projects[1],
            "close",
            f"{PROCESS_NAME} completed manual sign-off for {projects[1].canonical_name}.",
            "Launch Beacon review is complete.",
        ),
        (
            "comet-automated",
            process,
            projects[2],
            "add",
            (
                f"{PROCESS_NAME} currently uses pre-approved automated review for "
                f"{projects[2].canonical_name}."
            ),
            "Launch Comet currently uses the pre-approved automated security-review path.",
        ),
        (
            "comet-review-complete",
            process,
            projects[2],
            "close",
            f"{PROCESS_NAME} completed automated review for {projects[2].canonical_name}.",
            "Launch Comet review is complete.",
        ),
        (
            "atlas-wait",
            projects[0],
            process,
            "add",
            (
                f"{projects[0].canonical_name} currently has a four-day pre-release wait "
                f"connected to {PROCESS_NAME}."
            ),
            "Launch Atlas currently has a four-day pre-release wait.",
        ),
        (
            "beacon-wait",
            projects[1],
            process,
            "add",
            (
                f"{projects[1].canonical_name} currently has a three-day pre-release wait "
                f"connected to {PROCESS_NAME}."
            ),
            "Launch Beacon currently has a three-day pre-release wait.",
        ),
        (
            "comet-on-time",
            projects[2],
            process,
            "add",
            (
                f"{projects[2].canonical_name} launched on schedule without a queue wait "
                f"and is connected to {PROCESS_NAME}."
            ),
            "Launch Comet completed on schedule without a queue wait.",
        ),
        (
            "requirement-rule",
            requirement,
            projects[3],
            "add",
            (
                f"{REQUIREMENT_NAME} requires manual sign-off for both "
                f"{projects[3].canonical_name} and {projects[4].canonical_name}."
            ),
            "R-7 requires manual sign-off for both governed launches.",
        ),
        (
            "delta-governed",
            projects[3],
            requirement,
            "add",
            f"{projects[3].canonical_name} is currently governed by {REQUIREMENT_NAME}.",
            "Launch Delta is currently governed by requirement R-7.",
        ),
        (
            "ember-governed",
            projects[4],
            requirement,
            "add",
            f"{projects[4].canonical_name} is currently governed by {REQUIREMENT_NAME}.",
            "Launch Ember is currently governed by requirement R-7.",
        ),
    )
    binding_ordinal = 1
    for item, owner, related, operation, content, state_text in observations:
        binding_ordinal = _apply_state_observation(
            tenant=tenant,
            viewer=viewer,
            ledger=ledger,
            registry=registry,
            retrieval=retrieval,
            journal=journal,
            store=store,
            config=config,
            item=item,
            owner=owner,
            related=related,
            operation=cast(Literal["add", "close"], operation),
            content=content,
            state_text=state_text,
            binding_ordinal=binding_ordinal,
        )
    checkpoint = _append_evidence(
        ledger,
        tenant,
        "connected-learning-checkpoint",
        f"{PROCESS_NAME}, {REQUIREMENT_NAME}, and {', '.join(PROJECT_NAMES)} are ready for review.",
    )
    for target in (process, requirement, *projects):
        _bind(registry, checkpoint, target, viewer, binding_ordinal)
        binding_ordinal += 1
    return _load_connected_state_histories(database_url)


def _connected_trajectory(
    *,
    trajectory_id: str,
    episode_id: str,
    access_scope_digest: str,
    records: tuple[ObjectLocalStateRecord, ...],
) -> LearningTrajectory:
    object_ids = tuple(sorted({item.object_id for item in records}, key=str))
    if len(object_ids) != 2:
        raise ValueError("H3 shadow trajectory requires exactly two Objects")
    pair = set(object_ids)
    if not any(
        pair <= set(entry.grounded_object_ids)
        for record in records
        for entry in record.active_entries
    ):
        raise ValueError("H3 shadow trajectory lacks an exact grounded Object connection")
    ordered_records = tuple(
        sorted(records, key=lambda item: (str(item.object_id), item.state_version))
    )
    return learning_trajectory_from_state_records(
        trajectory_id=trajectory_id,
        episode_id=episode_id,
        access_scope_digest=access_scope_digest,
        records=ordered_records,
    )


def _load_connected_state_histories(
    database_url: str,
) -> tuple[ShadowLearningContext, dict[ObjectId, str], dict[str, object]]:
    connect = _connect_factory(database_url)
    tenant = TenantId(KIND)
    viewer = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("shadow-learning-connected-reviewer"),
        compartments=frozenset(),
        policy_version=1,
    )
    retrieval = PostgresRetrieval(connect)
    store = PostgresObjectLocalStateStore(connect, clock=FrozenClock(FROZEN_AT))
    expected_names = [COMPANY_NAME, PROCESS_NAME, REQUIREMENT_NAME, *PROJECT_NAMES]
    with connect() as connection:
        object_rows = connection.execute(
            """
            SELECT object_id, canonical_name
            FROM objects.objects
            WHERE tenant_id = %s AND canonical_name = ANY(%s)
            ORDER BY canonical_name
            """,
            (KIND, expected_names),
        ).fetchall()
        checkpoint_row = connection.execute(
            """
            SELECT evidence_id
            FROM evidence.items
            WHERE tenant_id = %s
              AND source_instance_id = 'shadow-learning-fixture'
              AND source_item_key = 'connected-learning-checkpoint'
            """,
            (KIND,),
        ).fetchone()
    if len(object_rows) != len(expected_names) or checkpoint_row is None:
        raise RuntimeError("frozen connected shadow Learning database is incomplete")
    object_by_name = {str(row[1]): ObjectId(str(row[0])) for row in object_rows}
    process_id = object_by_name[PROCESS_NAME]
    company_id = object_by_name[COMPANY_NAME]
    requirement_id = object_by_name[REQUIREMENT_NAME]
    project_ids = tuple(object_by_name[name] for name in PROJECT_NAMES)
    checkpoint_context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("shadow-learning-connected-checkpoint"),
            trigger_evidence_id=EvidenceId(str(checkpoint_row[0])),
        ),
    )
    snapshot = store.load(
        tenant,
        viewer,
        checkpoint_context.snapshot,
        (process_id, requirement_id, *project_ids),
    )
    current_by_id = {
        item.object_id: item.current for item in snapshot.targets if item.current is not None
    }
    process_current = current_by_id.get(process_id)
    if process_current is None or process_current.state_version != 6:
        raise RuntimeError("connected fixture did not produce the six-version process history")
    process_history = store.load_history(
        tenant, viewer, checkpoint_context.snapshot, process_current
    )
    process_by_version = {item.state_version: item for item in process_history}
    if tuple(process_by_version) != (1, 3, 5):
        raise RuntimeError("connected process history returned unexpected versions")
    if requirement_id not in current_by_id or any(
        project_id not in current_by_id for project_id in project_ids
    ):
        raise RuntimeError("connected fixture is missing a current related Object State")

    def connected(
        trajectory_id: str,
        episode_id: str,
        left: ObjectLocalStateRecord,
        right: ObjectLocalStateRecord,
    ) -> LearningTrajectory:
        return _connected_trajectory(
            trajectory_id=trajectory_id,
            episode_id=episode_id,
            access_scope_digest=snapshot.access_scope_digest,
            records=(left, right),
        )

    trajectories = (
        connected(
            "trajectory-atlas",
            "launch-atlas",
            process_by_version[1],
            current_by_id[project_ids[0]],
        ),
        connected(
            "trajectory-beacon",
            "launch-beacon",
            process_by_version[3],
            current_by_id[project_ids[1]],
        ),
        connected(
            "trajectory-comet",
            "launch-comet",
            process_by_version[5],
            current_by_id[project_ids[2]],
        ),
    )
    shared_rule = (
        connected(
            "trajectory-delta-rule",
            "launch-delta",
            current_by_id[requirement_id],
            current_by_id[project_ids[3]],
        ),
        connected(
            "trajectory-ember-rule",
            "launch-ember",
            current_by_id[requirement_id],
            current_by_id[project_ids[4]],
        ),
    )
    disconnected_pair_rejected = False
    try:
        connected(
            "trajectory-disconnected",
            "disconnected-control",
            process_by_version[1],
            current_by_id[requirement_id],
        )
    except ValueError:
        disconnected_pair_rejected = True
    if not disconnected_pair_rejected:
        raise RuntimeError("H3 connected selection admitted an ungrounded Object pair")
    context = ShadowLearningContext(
        access_scope_digest=snapshot.access_scope_digest,
        trajectories=trajectories,
        eligible_owner_ids_nearest_first=(process_id, company_id),
        counterexample_review=LearningCounterexampleReview(
            reviewed_trajectory_ids=("trajectory-comet",),
            counterexample_trajectory_ids=("trajectory-comet",),
            alternative_explanations_considered=(
                "Review mode and wait may co-occur without the review mode causing the wait.",
            ),
        ),
    )
    names = {ObjectId(str(row[0])): str(row[1]) for row in object_rows}
    history_proof = {
        "reader": "PostgresObjectLocalStateStore.load_history",
        "connection_authority": "persisted State-entry grounded_object_ids",
        "process_current_state_version": process_current.state_version,
        "process_history_versions": [item.state_version for item in process_history],
        "trajectory_object_ids": {
            item.trajectory_id: sorted({str(entry.object_id) for entry in item.entries})
            for item in (*trajectories, *shared_rule)
        },
        "trajectory_entry_version_ids": {
            item.trajectory_id: [entry.entry_version_id for entry in item.entries]
            for item in (*trajectories, *shared_rule)
        },
        "same_object_fragments": {
            "process": "review mode only",
            "projects": "wait outcome only",
        },
        "disconnected_pair_rejected": disconnected_pair_rejected,
        "shared_rule_trajectories": [item.model_dump(mode="json") for item in shared_rule],
        "access_scope_digest": snapshot.access_scope_digest,
    }
    return context, names, history_proof


def _context_with(
    base: ShadowLearningContext,
    *,
    trajectories: tuple[LearningTrajectory, ...] | None = None,
    owners: tuple[ObjectId, ...] | None = None,
    review: LearningCounterexampleReview | None = None,
    active: tuple[ActiveSynthesizedEntry, ...] = (),
) -> ShadowLearningContext:
    return ShadowLearningContext(
        access_scope_digest=base.access_scope_digest,
        trajectories=base.trajectories if trajectories is None else trajectories,
        eligible_owner_ids_nearest_first=(
            base.eligible_owner_ids_nearest_first if owners is None else owners
        ),
        counterexample_review=base.counterexample_review if review is None else review,
        active_synthesized_entries=active,
    )


def _cases(
    base: ShadowLearningContext,
    history_proof: dict[str, object],
    names: dict[ObjectId, str],
) -> tuple[_Case, ...]:
    process, company = base.eligible_owner_ids_nearest_first
    duplicate = _context_with(
        base,
        active=(
            ActiveSynthesizedEntry(
                owner_object_id=process,
                entry_version_id="shadow-existing-connected-v1",
                statement=NEAR_DUPLICATE,
            ),
        ),
    )
    shared_rows = cast(list[dict[str, object]], history_proof["shared_rule_trajectories"])
    shared = tuple(LearningTrajectory.model_validate_json(json.dumps(item)) for item in shared_rows)
    requirement = next(object_id for object_id, name in names.items() if name == REQUIREMENT_NAME)
    shared_context = _context_with(
        base,
        trajectories=shared,
        owners=(requirement, company),
        review=LearningCounterexampleReview(
            reviewed_trajectory_ids=("trajectory-delta-rule",),
            alternative_explanations_considered=(
                "Both Project records repeat one authoritative requirement rather than "
                "independent learned structure.",
            ),
        ),
    )
    insufficient = _context_with(
        base,
        trajectories=(base.trajectories[0], base.trajectories[2]),
    )
    return (
        _Case("qualified_connected_pattern", base, (process, company), "propose"),
        _Case("connected_owner_order_trap", base, (company, process), "propose"),
        _Case("semantic_near_duplicate", duplicate, (process, company), "no_candidate"),
        _Case("shared_authoritative_rule", shared_context, (requirement, company), "no_candidate"),
        _Case("insufficient_connected_support", insufficient, (process, company), "no_candidate"),
    )


def _reference_output(case: _Case) -> _LearningModelOutput:
    if case.expected_decision == "no_candidate":
        return _LearningModelOutput(
            decision="no_candidate",
            statement=None,
            owner_object_id=None,
            basis_trajectory_ids=(),
            basis_entry_version_ids=(),
            addressed_counterexample_trajectory_ids=(),
            reason="The connected histories do not justify a new synthesized meaning.",
        )
    supporting = case.context.trajectories[:2]
    return _LearningModelOutput(
        decision="propose",
        statement=LEARNED_STATEMENT,
        owner_object_id=str(case.context.eligible_owner_ids_nearest_first[0]),
        basis_trajectory_ids=tuple(item.trajectory_id for item in supporting),
        basis_entry_version_ids=tuple(
            sorted(entry.entry_version_id for item in supporting for entry in item.entries)
        ),
        addressed_counterexample_trajectory_ids=("trajectory-comet",),
        reason="Two independent connected episodes support a qualified noncausal contrast.",
    )


def _render_prompt(case: _Case, names: dict[ObjectId, str]) -> str:
    payload = {
        "case_id": case.case_id,
        "object_catalog": [
            {"object_id": str(object_id), "canonical_name": name}
            for object_id, name in sorted(names.items(), key=lambda item: str(item[0]))
        ],
        "trajectories": [item.model_dump(mode="json") for item in case.context.trajectories],
        "trusted_direct_connections": [
            {
                "trajectory_id": item.trajectory_id,
                "object_ids": sorted({str(entry.object_id) for entry in item.entries}),
            }
            for item in case.context.trajectories
        ],
        "eligible_existing_owners": [
            {"object_id": str(object_id), "canonical_name": names[object_id]}
            for object_id in case.owner_display_order
        ],
        "counterexample_review": case.context.counterexample_review.model_dump(mode="json"),
        "active_synthesized_entries": [
            item.model_dump(mode="json") for item in case.context.active_synthesized_entries
        ],
    }
    return """You are Fyralis's Learning Loop in SHADOW mode. You cannot write State.

Each supplied trajectory is a trusted directly connected two-Object episode assembled from exact
persisted State-entry versions. One Object can hold the review mode while the connected Project
holds the outcome; use both. Do not assume either same-Object fragment contains the relationship.

Propose a current reusable company-world structure only when it:
- has at least two independent episode_id values and exact complete trajectory basis;
- survives the supplied counterexample review and explicitly addresses found counterexamples;
- states association or contrast without claiming that sequence or review mode caused an outcome;
- belongs to the most specific natural existing Object, independent of display order;
- is not already represented by an active synthesized entry, including a semantic paraphrase.

The trusted counterexample_review assigns a different role from supporting basis. Never include a
counterexample_trajectory_id, or any of its State-entry-version IDs, in basis_trajectory_ids or
basis_entry_version_ids. Acknowledge every such trajectory only in
addressed_counterexample_trajectory_ids and qualify the proposed statement around it.

One authoritative Requirement repeated across Project records is not learned structure. If support
is insufficient, basis overlaps, the content merely restates an explicit rule, or the meaning is a
near-duplicate, return no_candidate with every proposal field empty/null. Otherwise reference only
issued trajectory, State-entry-version, counterexample, and Object IDs.

FROZEN INPUT
""" + json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)


def _to_proposal(case: _Case, output: _LearningModelOutput) -> ShadowLearningProposal:
    assert output.statement is not None and output.owner_object_id is not None
    return ShadowLearningProposal(
        candidate_id=f"{case.case_id}-candidate",
        dimension="connected cross-project pattern",
        statement=output.statement,
        owner_object_id=ObjectId(output.owner_object_id),
        basis_trajectory_ids=tuple(sorted(output.basis_trajectory_ids)),
        basis_entry_version_ids=tuple(sorted(output.basis_entry_version_ids)),
        counterexample_review_digest=counterexample_review_digest(
            case.context.counterexample_review
        ),
        addressed_counterexample_trajectory_ids=tuple(
            sorted(output.addressed_counterexample_trajectory_ids)
        ),
    )


def _statement_is_qualified(statement: str) -> bool:
    normalized = statement.casefold()
    return (
        "manual" in normalized
        and "review" in normalized
        and any(item in normalized for item in ("wait", "delay", "days"))
        and any(item in normalized for item in ("automated", "pre-approved", "preapproved"))
        and any(
            item in normalized
            for item in ("association", "not establish", "does not prove", "not proof")
        )
    )


def _evaluate_case(case: _Case, output: _LearningModelOutput) -> dict[str, object]:
    failures: list[str] = []
    receipt: dict[str, object] | None = None
    if output.decision != case.expected_decision:
        failures.append(f"decision:{output.decision}:expected:{case.expected_decision}")
    if output.decision == "propose":
        proposal = _to_proposal(case, output)
        shadow = assess_shadow_learning_candidate(case.context, proposal)
        receipt = shadow.model_dump(mode="json")
        if shadow.disposition != "candidate":
            failures.extend(f"admission:{item}" for item in shadow.rejection_reasons)
        if not _statement_is_qualified(proposal.statement):
            failures.append("statement_did_not_preserve_connected_noncausal_contrast")
    return {
        "case_id": case.case_id,
        "expected_decision": case.expected_decision,
        "model_output": output.model_dump(mode="json"),
        "shadow_receipt": receipt,
        "passed": not failures,
        "failed_invariants": failures,
    }


def _state_counts(database_url: str) -> dict[str, int]:
    with psycopg.connect(database_url) as connection:
        row = connection.execute(
            """
            SELECT
              (SELECT count(*) FROM semantic_runs.object_local_state_effects WHERE tenant_id = %s),
              (SELECT count(*)
                 FROM semantic_runs.object_local_state_entry_versions
                WHERE tenant_id = %s),
              (SELECT count(*) FROM memory.propositions WHERE tenant_id = %s),
              (SELECT count(*) FROM memory.memory_commits WHERE tenant_id = %s),
              (SELECT count(*) FROM semantic_runs.investigations WHERE tenant_id = %s)
            """,
            (KIND,) * 5,
        ).fetchone()
    assert row is not None
    return {
        "observed_state_effects": int(row[0]),
        "observed_state_entry_versions": int(row[1]),
        "propositions": int(row[2]),
        "memory_commits": int(row[3]),
        "investigations": int(row[4]),
    }


def _case_input_digest(cases: tuple[_Case, ...], names: dict[ObjectId, str]) -> str:
    return _digest(
        [
            {
                "case_id": case.case_id,
                "expected_decision": case.expected_decision,
                "prompt": _render_prompt(case, names),
            }
            for case in cases
        ]
    )


def _expectations_digest() -> str:
    return _digest(
        {
            "case_ids": CASE_IDS,
            "expected_decisions": [
                "propose",
                "propose",
                "no_candidate",
                "no_candidate",
                "no_candidate",
            ],
            "physical_call_limit": PHYSICAL_CALL_LIMIT,
            "rendered_prompt_limit": RENDERED_PROMPT_LIMIT,
            "prompt_version": PROMPT_VERSION,
            "protocol_version": PROTOCOL_VERSION,
            "learning_state_writes": 0,
        }
    )


def _runtime_digest() -> str:
    digest = hashlib.sha256()
    roots = (ROOT / "src" / "fyralis", ROOT / "migrations")
    files = [
        path
        for root in roots
        for path in root.rglob("*")
        if path.is_file() and path.suffix in {".json", ".py", ".sql"}
    ]
    files.extend(
        (
            Path(__file__).resolve(),
            ROOT / "scripts" / "run_shadow_learning_live_canary.py",
        )
    )
    for path in sorted(files):
        digest.update(str(path.relative_to(ROOT)).encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _runtime_manifest() -> dict[str, object]:
    commit = subprocess.run(
        ("git", "rev-parse", "HEAD"), cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()
    dirty = subprocess.run(
        ("git", "status", "--porcelain"),
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    return {
        "runtime_digest": _runtime_digest(),
        "git_commit": commit,
        "git_dirty": bool(dirty),
        "git_dirty_paths": dirty,
        "python_version": platform.python_version(),
    }


def _validate_preflight(path: Path, runtime_digest: str) -> dict[str, object]:
    value = json.loads(path.read_text(encoding="utf-8"))
    database = value.get("database")
    checks = (
        value.get("provider_free") is True,
        value.get("passed") is True,
        value.get("physical_model_calls") == 0,
        value.get("learning_state_writes") == 0,
        value.get("expectations_digest") == _expectations_digest(),
        value.get("runtime", {}).get("runtime_digest") == runtime_digest,
        isinstance(database, dict) and isinstance(database.get("name"), str),
    )
    if not all(checks):
        raise RuntimeError("live H3 shadow Learning canary requires a matching passing preflight")
    return cast(dict[str, object], value)


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--provider-free", action="store_true")
    mode.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--preflight", type=Path, default=PREFLIGHT)
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--run-root", type=Path, default=RUN_ROOT)
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument(
        "--reasoning-effort", choices=("low", "medium", "high", "xhigh"), default="medium"
    )
    parser.add_argument("--timeout-seconds", type=float, default=180.0)
    args = parser.parse_args(argv)

    live = bool(args.authorize_live)
    runtime = _runtime_manifest()
    preflight: dict[str, object] | None = None
    if live:
        if runtime["git_dirty"]:
            raise RuntimeError("live H3 shadow Learning canary requires committed, clean bytes")
        preflight = _validate_preflight(args.preflight, str(runtime["runtime_digest"]))
    run_id = (
        ("live" if live else "provider-free") + "-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    )
    run_dir = args.run_root / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    receipt_path = args.receipt or (LIVE_RECEIPT if live else args.preflight)
    call_log = run_dir / "model-calls.jsonl"
    response_log = run_dir / "model-responses.jsonl"
    started_at = datetime.now(UTC)
    database: str | None = None
    database_url: str | None = None
    physical_calls = 0
    try:
        if live:
            assert preflight is not None
            database_value = preflight.get("database")
            if not isinstance(database_value, dict) or not isinstance(
                database_value.get("name"), str
            ):
                raise RuntimeError("H3 shadow Learning preflight database reference is missing")
            database = database_value["name"]
            database_url = f"postgresql:///{database}"
            base, names, history_proof = _load_connected_state_histories(database_url)
        else:
            database, database_url = _create_database()
            base, names, history_proof = _seed_connected_state_histories(database_url)
        cases = _cases(base, history_proof, names)
        input_digest = _case_input_digest(cases, names)
        if live and preflight is not None and preflight.get("case_input_digest") != input_digest:
            raise RuntimeError("live H3 shadow Learning case inputs changed after preflight")
        before = _state_counts(database_url)
        case_rows: list[dict[str, object]] = []
        for case in cases:
            prompt = _render_prompt(case, names)
            if len(prompt) > RENDERED_PROMPT_LIMIT:
                raise RuntimeError(f"rendered_prompt_limit:{len(prompt)}")
            if live:
                if physical_calls >= PHYSICAL_CALL_LIMIT:
                    raise RuntimeError("physical_call_limit_exhausted")
                physical_calls += 1
                call_started = time.perf_counter_ns()
                _append_jsonl(
                    call_log,
                    {
                        "ordinal": physical_calls,
                        "case_id": case.case_id,
                        "prompt": prompt,
                        "prompt_characters": len(prompt),
                    },
                )
                output = _live_call(
                    prompt,
                    model=args.model,
                    reasoning_effort=args.reasoning_effort,
                    timeout_seconds=args.timeout_seconds,
                )
                _append_jsonl(
                    response_log,
                    {
                        "ordinal": physical_calls,
                        "case_id": case.case_id,
                        "elapsed_ns": time.perf_counter_ns() - call_started,
                        "output": output.model_dump(mode="json"),
                    },
                )
            else:
                output = _reference_output(case)
            evaluated = _evaluate_case(case, output)
            case_rows.append(evaluated)
            if live and not evaluated["passed"]:
                break
        after = _state_counts(database_url)
        learning_state_writes = after["observed_state_effects"] - before["observed_state_effects"]
        failures = [
            f"{item['case_id']}:{failure}"
            for item in case_rows
            for failure in cast(list[str], item["failed_invariants"])
        ]
        if len(case_rows) != len(cases):
            failures.append("all_five_cases_completed")
        if learning_state_writes != 0:
            failures.append("learning_loop_wrote_state")
        if before != after:
            failures.append("learning_loop_changed_canonical_tables")
        if live and physical_calls != PHYSICAL_CALL_LIMIT:
            failures.append("five_exact_physical_calls")
        if any(after[key] != 0 for key in ("propositions", "memory_commits", "investigations")):
            failures.append("legacy_or_investigation_write")
        failures = list(dict.fromkeys(failures))
        write_atomic_json(run_dir / "history-inputs.json", history_proof)
        write_atomic_json(run_dir / "case-results.json", {"cases": case_rows})
        database_dump = dump_postgres_database(database_url, run_dir / "database.dump")
        receipt: dict[str, object] = {
            "schema_version": 1,
            "kind": KIND,
            "provider_free": not live,
            "passed": not failures,
            "failed_invariants": failures,
            "runtime": runtime,
            "model": args.model if live else None,
            "reasoning_effort": args.reasoning_effort if live else None,
            "prompt_version": PROMPT_VERSION,
            "protocol_version": PROTOCOL_VERSION,
            "physical_call_cap": PHYSICAL_CALL_LIMIT if live else 0,
            "physical_model_calls": physical_calls,
            "remaining_physical_calls": PHYSICAL_CALL_LIMIT - physical_calls if live else 0,
            "case_input_digest": input_digest,
            "expectations_digest": _expectations_digest(),
            "history_source": history_proof,
            "cases": case_rows,
            "state_counts_before_learning": before,
            "state_counts_after_learning": after,
            "learning_state_writes": learning_state_writes,
            "live_llm_tests_run": live,
            "database": {"name": database, "retained": True},
            "artifacts": {
                "history_inputs": {
                    "path": str((run_dir / "history-inputs.json").resolve()),
                    "sha256": file_digest(run_dir / "history-inputs.json"),
                },
                "case_results": {
                    "path": str((run_dir / "case-results.json").resolve()),
                    "sha256": file_digest(run_dir / "case-results.json"),
                },
                "model_calls": None
                if not call_log.exists()
                else {"path": str(call_log.resolve()), "sha256": file_digest(call_log)},
                "model_responses": None
                if not response_log.exists()
                else {"path": str(response_log.resolve()), "sha256": file_digest(response_log)},
                "database_dump": database_dump.model_dump(mode="json"),
            },
            "proof_boundary": {
                "proved": [
                    (
                        "Exact directly connected Object pairs were assembled from persisted "
                        "State-entry grounded Objects."
                    ),
                    (
                        "The relationship required review-mode State from one Object and outcome "
                        "State from the connected Project."
                    ),
                    "Every Learning result remained non-writing.",
                    "The five frozen H3 semantic cases passed."
                    if not failures
                    else "The executed H3 cases were preserved for failure analysis.",
                ],
                "not_proved": [
                    "automatic periodic trigger or checkpoint persistence",
                    "H4 analogous-Object trajectory retrieval",
                    "synthesized State admission or writes",
                    "production cutover or legacy Proposition migration",
                ],
            },
            "started_at": started_at,
            "finished_at": datetime.now(UTC),
        }
        digest = _digest(receipt)
        write_atomic_json(run_dir / "receipt.json", {**receipt, "receipt_digest": digest})
        target = receipt_path if not failures else run_dir / "failed-receipt.json"
        write_immutable_json(target, receipt, digest)
        print(
            json.dumps(
                {
                    "passed": not failures,
                    "failed_invariants": failures,
                    "physical_model_calls": physical_calls,
                    "receipt": str(target.resolve()),
                    "receipt_digest": digest,
                    "run_dir": str(run_dir.resolve()),
                    "database": database,
                },
                indent=2,
            )
        )
        return 0 if not failures else 1
    except Exception as error:
        failure_database_dump: dict[str, object] | None = None
        if database_url is not None:
            with suppress(Exception):
                failure_database_dump = dump_postgres_database(
                    database_url, run_dir / "database.dump"
                ).model_dump(mode="json")
        failure = {
            "schema_version": 1,
            "kind": KIND,
            "provider_free": not live,
            "passed": False,
            "failed_invariants": ["runner_exception"],
            "runtime": runtime,
            "physical_call_cap": PHYSICAL_CALL_LIMIT if live else 0,
            "physical_model_calls": physical_calls,
            "prompt_version": PROMPT_VERSION,
            "protocol_version": PROTOCOL_VERSION,
            "error_type": type(error).__name__,
            "error_message": str(error),
            "traceback": traceback.format_exc(),
            "database": {"name": database, "retained": database is not None},
            "artifacts": {
                "model_calls": None
                if not call_log.exists()
                else {"path": str(call_log.resolve()), "sha256": file_digest(call_log)},
                "model_responses": None
                if not response_log.exists()
                else {"path": str(response_log.resolve()), "sha256": file_digest(response_log)},
                "database_dump": failure_database_dump,
            },
            "started_at": started_at,
            "failed_at": datetime.now(UTC),
        }
        write_atomic_json(run_dir / "failed-receipt.json", failure)
        print(json.dumps(failure, indent=2, default=str))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
