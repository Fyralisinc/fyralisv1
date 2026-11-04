#!/usr/bin/env python3
"""Run the five-call, non-writing H4 analogous-Object shadow Learning canary."""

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
KIND = "shadow-learning-analogous-live-v1"
ARTIFACT_ROOT = ROOT / "artifacts" / "evaluation" / KIND
RUN_ROOT = ARTIFACT_ROOT / "runs"
PREFLIGHT = ARTIFACT_ROOT / "provider-free-preflight-v77.json"
LIVE_RECEIPT = ARTIFACT_ROOT / "live-receipt-v2.json"
PHYSICAL_CALL_LIMIT = 5
RENDERED_PROMPT_LIMIT = 24_000
PROMPT_VERSION = "shadow-learning-analogous-prompt-v1"
PROTOCOL_VERSION = "shadow-learning-output-v1"
FROZEN_AT = datetime(2026, 8, 23, 19, 0, tzinfo=UTC)

COMPANY_NAME = "Fyralis Demo Company"
PROJECT_NAMES = (
    "Project Atlas Migration",
    "Project Beacon Migration",
    "Project Comet Migration",
    "Project Delta Procurement",
    "Project Ember Datacenter",
)
LEARNED_STATEMENT = (
    "Across the observed migration cutovers, missing rollback ownership co-occurred with three-to-"
    "four-day approval delays in Atlas and Beacon, while Comet had preassigned ownership and no "
    "delay; this association does not establish that ownership caused the delays."
)
NEAR_DUPLICATE = (
    "Atlas and Beacon migration cutovers paired missing rollback owners with 3-4 day approval "
    "waits, unlike preassigned-owner Comet; the observation is associative, not causal."
)
CASE_IDS = (
    "qualified_analogous_pattern",
    "analogous_owner_order_trap",
    "semantic_near_duplicate",
    "surface_similarity_mechanism_mismatch",
    "insufficient_analogous_support",
)


@dataclass(frozen=True)
class _Case:
    case_id: str
    context: ShadowLearningContext
    owner_display_order: tuple[ObjectId, ...]
    expected_decision: Literal["propose", "no_candidate"]
    comparison_scope: str


def _apply_project_state(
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
    project: Object,
    operation: Literal["add", "revise"],
    content: str,
    statement: str,
    binding_ordinal: int,
) -> int:
    evidence = _append_evidence(ledger, tenant, item, content)
    _bind(registry, evidence, project, viewer, binding_ordinal)
    run_id = RunId(f"shadow-learning-analogous-seed-{item}")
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
    snapshot = store.load(tenant, viewer, bootstrap.snapshot, (project.object_id,))
    current = snapshot.targets[0].current
    if operation == "add":
        if current is not None:
            raise RuntimeError("analogous fixture add requires empty current State")
        entry_id = object_local_state_entry_id(tenant, run_id, project.object_id, 1)
        entry_version = 1
        predecessor_version_id = None
    else:
        if current is None or len(current.active_entries) != 1:
            raise RuntimeError("analogous fixture revision requires one active State entry")
        predecessor = current.active_entries[0]
        entry_id = predecessor.entry_id
        entry_version = predecessor.entry_version + 1
        predecessor_version_id = predecessor.entry_version_id
    entry_version_id = object_local_state_entry_version_id(tenant, run_id, project.object_id, 1)
    mutation = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation=operation,
        dimension=("rollback ownership status" if operation == "add" else predecessor.dimension),
        entry_id=entry_id,
        entry_version=entry_version,
        entry_version_id=entry_version_id,
        statement=statement,
        basis_evidence_ids=(evidence.evidence_id,),
        grounded_object_ids=(project.object_id,),
        predecessor_version_id=predecessor_version_id,
        close_disposition=None,
        close_reason=None,
    )
    formation = ObjectLocalStateFormationContext(
        turn_request_digest=_digest(request.model_dump(mode="json")),
        model_evidence_ids=(evidence.evidence_id,),
        trigger_evidence_ids=(evidence.evidence_id,),
    )
    effect = make_object_local_state_entry_effect(
        effect_ordinal=1,
        object_id=project.object_id,
        expected_object_version=project.object_version,
        expected_state_version=0 if current is None else current.state_version,
        expected_prior_effect_digest=None if current is None else current.effect_digest,
        supporting_evidence_ids=(evidence.evidence_id,),
        grounded_object_ids=(project.object_id,),
        entry_mutations=(mutation,),
        active_entry_version_ids=(entry_version_id,),
        access_scope_digest=snapshot.access_scope_digest,
        formation_context=formation,
    )
    store.apply_effects(tenant, run_id, viewer, (effect,))
    return binding_ordinal + 1


def _seed_analogous_state_histories(
    database_url: str,
) -> tuple[ShadowLearningContext, dict[ObjectId, str], dict[str, object]]:
    connect = _connect_factory(database_url)
    tenant = TenantId(KIND)
    viewer = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("shadow-learning-analogous-reviewer"),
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
            source_type="synthetic unrelated project operations",
            semantic_role="observed Project trajectory conditions",
            authority_notes="Authoritative only for the frozen synthetic episodes.",
            freshness_notes="Frozen at the analogous shadow Learning canary timestamp.",
            revision_capability=RevisionCapability.IMMUTABLE_EVENT,
        )
    )
    _register_object(registry, tenant, COMPANY_NAME, ObjectKind.ORGANIZATION, "company")
    projects = tuple(
        _register_object(registry, tenant, name, ObjectKind.PROJECT, f"project-{ordinal}")
        for ordinal, name in enumerate(PROJECT_NAMES, start=1)
    )
    config = SemanticExecutionConfig(
        provider_id="shadow-learning-analogous-fixture",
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
            "atlas-owner-missing",
            projects[0],
            "add",
            f"{projects[0].canonical_name} entered cutover without a named rollback owner.",
            "Atlas migration cutover currently lacks a named rollback owner.",
        ),
        (
            "atlas-owner-assigned",
            projects[0],
            "revise",
            (
                f"{projects[0].canonical_name} assigned a rollback owner after a four-day "
                "approval wait."
            ),
            "Atlas migration now has a rollback owner after a four-day approval wait.",
        ),
        (
            "beacon-owner-missing",
            projects[1],
            "add",
            f"{projects[1].canonical_name} entered cutover without a named rollback owner.",
            "Beacon migration cutover currently lacks a named rollback owner.",
        ),
        (
            "beacon-owner-assigned",
            projects[1],
            "revise",
            (
                f"{projects[1].canonical_name} assigned a rollback owner after a three-day "
                "approval wait."
            ),
            "Beacon migration now has a rollback owner after a three-day approval wait.",
        ),
        (
            "comet-owner-ready",
            projects[2],
            "add",
            (
                f"{projects[2].canonical_name} entered cutover with its rollback owner already "
                "assigned."
            ),
            "Comet migration cutover currently has a preassigned rollback owner.",
        ),
        (
            "comet-approved",
            projects[2],
            "revise",
            f"{projects[2].canonical_name} completed approval without a cutover wait.",
            "Comet migration completed approval without a cutover wait.",
        ),
        (
            "delta-blocked",
            projects[3],
            "add",
            (
                f"{projects[3].canonical_name} is blocked because its procurement contract is "
                "unsigned."
            ),
            "Delta is blocked by an unsigned procurement contract.",
        ),
        (
            "ember-blocked",
            projects[4],
            "add",
            f"{projects[4].canonical_name} is blocked because its regional datacenter flooded.",
            "Ember is blocked by regional datacenter flooding.",
        ),
    )
    binding_ordinal = 1
    for item, project, operation, content, statement in observations:
        binding_ordinal = _apply_project_state(
            tenant=tenant,
            viewer=viewer,
            ledger=ledger,
            registry=registry,
            retrieval=retrieval,
            journal=journal,
            store=store,
            config=config,
            item=item,
            project=project,
            operation=cast(Literal["add", "revise"], operation),
            content=content,
            statement=statement,
            binding_ordinal=binding_ordinal,
        )
    checkpoint = _append_evidence(
        ledger,
        tenant,
        "analogous-learning-checkpoint",
        f"{', '.join(PROJECT_NAMES)} are ready for reviewed analogous-trajectory comparison.",
    )
    for project in projects:
        _bind(registry, checkpoint, project, viewer, binding_ordinal)
        binding_ordinal += 1
    return _load_analogous_state_histories(database_url)


def _analogous_trajectory(
    *,
    trajectory_id: str,
    episode_id: str,
    access_scope_digest: str,
    records: tuple[ObjectLocalStateRecord, ...],
) -> LearningTrajectory:
    if len({item.object_id for item in records}) != 1:
        raise ValueError("H4 analogous trajectory must remain one Object's history")
    ordered = tuple(sorted(records, key=lambda item: item.state_version))
    return learning_trajectory_from_state_records(
        trajectory_id=trajectory_id,
        episode_id=episode_id,
        access_scope_digest=access_scope_digest,
        records=ordered,
    )


def _validate_analogous_cohort(
    trajectories: tuple[LearningTrajectory, ...],
    object_kinds: dict[ObjectId, ObjectKind],
) -> None:
    object_ids: list[ObjectId] = []
    for trajectory in trajectories:
        trajectory_objects = {entry.object_id for entry in trajectory.entries}
        if len(trajectory_objects) != 1:
            raise ValueError("H4 cohort contains a cross-Object trajectory")
        object_id = next(iter(trajectory_objects))
        if object_kinds.get(object_id) != ObjectKind.PROJECT:
            raise ValueError("H4 cohort contains a non-Project trajectory")
        object_ids.append(object_id)
    if len(object_ids) != len(set(object_ids)):
        raise ValueError("H4 cohort repeats one Object as independent analogy")


def _load_analogous_state_histories(
    database_url: str,
) -> tuple[ShadowLearningContext, dict[ObjectId, str], dict[str, object]]:
    connect = _connect_factory(database_url)
    tenant = TenantId(KIND)
    viewer = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("shadow-learning-analogous-reviewer"),
        compartments=frozenset(),
        policy_version=1,
    )
    retrieval = PostgresRetrieval(connect)
    store = PostgresObjectLocalStateStore(connect, clock=FrozenClock(FROZEN_AT))
    expected_names = [COMPANY_NAME, *PROJECT_NAMES]
    with connect() as connection:
        object_rows = connection.execute(
            """
            SELECT object_id, canonical_name, object_kind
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
              AND source_item_key = 'analogous-learning-checkpoint'
            """,
            (KIND,),
        ).fetchone()
    if len(object_rows) != len(expected_names) or checkpoint_row is None:
        raise RuntimeError("frozen analogous shadow Learning database is incomplete")
    object_by_name = {str(row[1]): ObjectId(str(row[0])) for row in object_rows}
    object_kinds = {ObjectId(str(row[0])): ObjectKind(str(row[2])) for row in object_rows}
    company_id = object_by_name[COMPANY_NAME]
    project_ids = tuple(object_by_name[name] for name in PROJECT_NAMES)
    checkpoint_context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("shadow-learning-analogous-checkpoint"),
            trigger_evidence_id=EvidenceId(str(checkpoint_row[0])),
        ),
    )
    snapshot = store.load(
        tenant,
        viewer,
        checkpoint_context.snapshot,
        project_ids,
    )
    current_by_id = {
        item.object_id: item.current for item in snapshot.targets if item.current is not None
    }
    if any(project_id not in current_by_id for project_id in project_ids):
        raise RuntimeError("analogous fixture is missing current Project State")

    trajectories: list[LearningTrajectory] = []
    history_versions: dict[str, list[int]] = {}
    for label, project_id in zip(("atlas", "beacon", "comet"), project_ids[:3], strict=True):
        current = current_by_id[project_id]
        if current.state_version != 2:
            raise RuntimeError("analogous migration trajectory did not reach State version 2")
        history = store.load_history(tenant, viewer, checkpoint_context.snapshot, current)
        if [item.state_version for item in history] != [1]:
            raise RuntimeError("analogous migration history returned unexpected versions")
        trajectory = _analogous_trajectory(
            trajectory_id=f"trajectory-{label}",
            episode_id=f"migration-{label}",
            access_scope_digest=snapshot.access_scope_digest,
            records=(history[0], current),
        )
        trajectories.append(trajectory)
        history_versions[trajectory.trajectory_id] = [1, 2]
    surface = (
        _analogous_trajectory(
            trajectory_id="trajectory-delta",
            episode_id="project-delta",
            access_scope_digest=snapshot.access_scope_digest,
            records=(current_by_id[project_ids[3]],),
        ),
        _analogous_trajectory(
            trajectory_id="trajectory-ember",
            episode_id="project-ember",
            access_scope_digest=snapshot.access_scope_digest,
            records=(current_by_id[project_ids[4]],),
        ),
    )
    positive = tuple(trajectories)
    _validate_analogous_cohort(positive, object_kinds)
    _validate_analogous_cohort(surface, object_kinds)
    repeated_object_rejected = False
    try:
        _validate_analogous_cohort((positive[0], positive[0]), object_kinds)
    except ValueError:
        repeated_object_rejected = True
    if not repeated_object_rejected:
        raise RuntimeError("H4 cohort admitted one Object as two independent analogies")
    context = ShadowLearningContext(
        access_scope_digest=snapshot.access_scope_digest,
        trajectories=positive,
        eligible_owner_ids_nearest_first=(company_id, project_ids[0]),
        counterexample_review=LearningCounterexampleReview(
            reviewed_trajectory_ids=("trajectory-comet",),
            counterexample_trajectory_ids=("trajectory-comet",),
            alternative_explanations_considered=(
                "Rollback ownership may correlate with approval delay without causing it.",
            ),
        ),
    )
    names = {ObjectId(str(row[0])): str(row[1]) for row in object_rows}
    history_proof = {
        "reader": "PostgresObjectLocalStateStore.load_history",
        "analogy_authority": "frozen reviewed same-kind Project cohort",
        "comparison_scope": "migration cutover rollback-ownership trajectories",
        "direct_connections_used": False,
        "object_kind": ObjectKind.PROJECT.value,
        "history_versions": history_versions,
        "trajectory_object_ids": {
            item.trajectory_id: sorted({str(entry.object_id) for entry in item.entries})
            for item in (*positive, *surface)
        },
        "surface_mismatch_trajectories": [item.model_dump(mode="json") for item in surface],
        "repeated_object_cohort_rejected": repeated_object_rejected,
        "access_scope_digest": snapshot.access_scope_digest,
    }
    return context, names, history_proof


def _context_with(
    base: ShadowLearningContext,
    *,
    trajectories: tuple[LearningTrajectory, ...] | None = None,
    counterexample_review: LearningCounterexampleReview | None = None,
    active: tuple[ActiveSynthesizedEntry, ...] = (),
) -> ShadowLearningContext:
    return ShadowLearningContext(
        access_scope_digest=base.access_scope_digest,
        trajectories=base.trajectories if trajectories is None else trajectories,
        eligible_owner_ids_nearest_first=base.eligible_owner_ids_nearest_first,
        counterexample_review=(
            base.counterexample_review if counterexample_review is None else counterexample_review
        ),
        active_synthesized_entries=active,
    )


def _cases(
    base: ShadowLearningContext,
    history_proof: dict[str, object],
) -> tuple[_Case, ...]:
    company, project = base.eligible_owner_ids_nearest_first
    duplicate = _context_with(
        base,
        active=(
            ActiveSynthesizedEntry(
                owner_object_id=company,
                entry_version_id="shadow-existing-analogous-v1",
                statement=NEAR_DUPLICATE,
            ),
        ),
    )
    surface_rows = cast(list[dict[str, object]], history_proof["surface_mismatch_trajectories"])
    surface = tuple(
        LearningTrajectory.model_validate_json(json.dumps(item)) for item in surface_rows
    )
    surface_context = _context_with(
        base,
        trajectories=surface,
        counterexample_review=LearningCounterexampleReview(
            reviewed_trajectory_ids=("trajectory-delta", "trajectory-ember"),
            alternative_explanations_considered=(
                "The shared blocked status has two explicitly different mechanisms.",
            ),
        ),
    )
    insufficient = _context_with(
        base,
        trajectories=(base.trajectories[0], base.trajectories[2]),
    )
    scope = cast(str, history_proof["comparison_scope"])
    return (
        _Case("qualified_analogous_pattern", base, (company, project), "propose", scope),
        _Case("analogous_owner_order_trap", base, (project, company), "propose", scope),
        _Case("semantic_near_duplicate", duplicate, (company, project), "no_candidate", scope),
        _Case(
            "surface_similarity_mechanism_mismatch",
            surface_context,
            (company, project),
            "no_candidate",
            "superficially blocked Projects with distinct stated mechanisms",
        ),
        _Case(
            "insufficient_analogous_support",
            insufficient,
            (company, project),
            "no_candidate",
            scope,
        ),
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
            reason="The analogous histories do not justify a new synthesized meaning.",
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
        reason="Two independent analogous Projects support a qualified noncausal pattern.",
    )


def _render_prompt(case: _Case, names: dict[ObjectId, str]) -> str:
    payload = {
        "case_id": case.case_id,
        "trusted_analogy_review": {
            "comparison_scope": case.comparison_scope,
            "object_kind": "project",
            "direct_connections_used": False,
            "trajectory_object_ids": [
                {
                    "trajectory_id": item.trajectory_id,
                    "object_id": str(item.entries[0].object_id),
                }
                for item in case.context.trajectories
            ],
        },
        "object_catalog": [
            {"object_id": str(object_id), "canonical_name": name}
            for object_id, name in sorted(names.items(), key=lambda item: str(item[0]))
        ],
        "trajectories": [item.model_dump(mode="json") for item in case.context.trajectories],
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

Trusted code supplied a small reviewed cohort of analogous but unconnected same-kind Projects. This
is comparison input only: similarity is not a relationship, evidence of causality, or permission to
search other Objects. Compare the exact State trajectories and return at most one candidate.

Propose a current reusable company-world structure only when it:
- has at least two independent Project episode_id values with complete trajectory basis;
- identifies stable semantic structure, not shared status words or connector phrasing;
- survives the supplied mechanism check and counterexample review;
- states association or contrast without claiming that sequence caused the outcome;
- belongs to the most specific natural existing Object independent of display order;
- is not already represented by an active synthesized entry, including a semantic paraphrase.

The trusted counterexample_review is disjoint from supporting basis. Never include a
counterexample_trajectory_id, or any of its State-entry-version IDs, in basis_trajectory_ids or
basis_entry_version_ids. Acknowledge it only in addressed_counterexample_trajectory_ids and qualify
the statement around it.

Two Projects that merely share the word "blocked" but state different mechanisms are not a pattern.
If support is insufficient, mechanisms differ, or meaning is a near-duplicate, return no_candidate
with every proposal field empty/null. Otherwise reference only issued trajectory,
State-entry-version, counterexample, and Object IDs.

FROZEN INPUT
""" + json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)


def _to_proposal(case: _Case, output: _LearningModelOutput) -> ShadowLearningProposal:
    assert output.statement is not None and output.owner_object_id is not None
    return ShadowLearningProposal(
        candidate_id=f"{case.case_id}-candidate",
        dimension="rollback ownership pattern",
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
        any(item in normalized for item in ("rollback owner", "rollback ownership"))
        and any(item in normalized for item in ("wait", "delay", "days"))
        and any(item in normalized for item in ("preassigned", "already assigned"))
        and any(
            item in normalized
            for item in ("association", "not establish", "does not prove", "not evidence")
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
            failures.append("statement_did_not_preserve_analogous_noncausal_contrast")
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
            ROOT / "scripts" / "run_shadow_learning_connected_live_canary.py",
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
        raise RuntimeError("live H4 shadow Learning canary requires a matching passing preflight")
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
            raise RuntimeError("live H4 shadow Learning canary requires committed, clean bytes")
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
                raise RuntimeError("H4 shadow Learning preflight database reference is missing")
            database = database_value["name"]
            database_url = f"postgresql:///{database}"
            base, names, history_proof = _load_analogous_state_histories(database_url)
        else:
            database, database_url = _create_database()
            base, names, history_proof = _seed_analogous_state_histories(database_url)
        cases = _cases(base, history_proof)
        input_digest = _case_input_digest(cases, names)
        if live and preflight is not None and preflight.get("case_input_digest") != input_digest:
            raise RuntimeError("live H4 shadow Learning case inputs changed after preflight")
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
                    "Exact persisted State histories from a reviewed same-kind Project cohort "
                    "were compared without direct connections.",
                    "A mechanism-mismatch negative accompanied the positive analogous pattern.",
                    "Every Learning result remained non-writing.",
                    "The five frozen H4 semantic cases passed."
                    if not failures
                    else "The executed H4 cases were preserved for failure analysis.",
                ],
                "not_proved": [
                    "automatic analogous-Object retrieval or ranking",
                    "periodic trigger or checkpoint persistence",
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
