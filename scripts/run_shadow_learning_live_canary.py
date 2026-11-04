#!/usr/bin/env python3
"""Run the five-call, non-writing live canary for shadow Learning proposals."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import signal
import subprocess
import tempfile
import time
import traceback
import uuid
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal, cast

import psycopg
from psycopg import Connection, sql
from pydantic import Field, model_validator

from fyralis.evidence import (
    Evidence,
    EvidenceCandidate,
    EvidenceKind,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import (
    AccessLabel,
    Contract,
    EvidenceId,
    FrozenClock,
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
    ObjectRegistry,
    RegisterObjectRequest,
)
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
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]
KIND = "shadow-learning-live-v1"
ARTIFACT_ROOT = ROOT / "artifacts" / "evaluation" / KIND
RUN_ROOT = ARTIFACT_ROOT / "runs"
PREFLIGHT = ARTIFACT_ROOT / "provider-free-preflight-v77.json"
LIVE_RECEIPT = ARTIFACT_ROOT / "live-receipt-v2.json"
PHYSICAL_CALL_LIMIT = 5
RENDERED_PROMPT_LIMIT = 24_000
PROMPT_VERSION = "shadow-learning-prompt-v1"
PROTOCOL_VERSION = "shadow-learning-output-v1"
FROZEN_AT = datetime(2026, 8, 23, 17, 0, tzinfo=UTC)
WORKFLOW_NAME = "Legal-to-Platform Handoff Workflow"
COMPANY_NAME = "Fyralis Demo Company"
LEARNED_STATEMENT = (
    "Across regulated launches using the standard Legal-to-Platform Handoff Workflow, the "
    "handoff repeatedly adds three to four days; the expedited path is a counterexample."
)
NEAR_DUPLICATE = (
    "Standard regulated-launch Legal-to-Platform handoffs usually add 3-4 days, while expedited "
    "routing avoids that delay."
)
CASE_IDS = (
    "qualified_pattern",
    "owner_order_trap",
    "semantic_near_duplicate",
    "same_episode_repetition",
    "insufficient_support",
)
ConnectionFactory = Callable[[], Connection[Any]]


class _LearningModelOutput(Contract):
    decision: Literal["propose", "no_candidate"]
    statement: Annotated[str, Field(min_length=1, max_length=1_000)] | None
    owner_object_id: str | None
    basis_trajectory_ids: Annotated[tuple[str, ...], Field(max_length=8)]
    basis_entry_version_ids: Annotated[tuple[str, ...], Field(max_length=64)]
    addressed_counterexample_trajectory_ids: Annotated[tuple[str, ...], Field(max_length=12)]
    reason: Annotated[str, Field(min_length=1, max_length=1_000)]

    @model_validator(mode="after")
    def decision_shape(self) -> _LearningModelOutput:
        proposal_values = (
            self.statement,
            self.owner_object_id,
            self.basis_trajectory_ids,
            self.basis_entry_version_ids,
        )
        if self.decision == "propose":
            if (
                self.statement is None
                or self.owner_object_id is None
                or len(self.basis_trajectory_ids) < 2
                or len(self.basis_entry_version_ids) < 2
            ):
                raise ValueError("Learning proposal output is incomplete")
        elif proposal_values != (None, None, (), ()):
            raise ValueError("no_candidate must not carry proposal fields")
        for values in (
            self.basis_trajectory_ids,
            self.basis_entry_version_ids,
            self.addressed_counterexample_trajectory_ids,
        ):
            if len(values) != len(set(values)):
                raise ValueError("Learning model references must be unique")
        return self


@dataclass(frozen=True)
class _Case:
    case_id: str
    context: ShadowLearningContext
    owner_display_order: tuple[ObjectId, ...]
    expected_decision: Literal["propose", "no_candidate"]


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()
    ).hexdigest()


def _connect_factory(database_url: str) -> ConnectionFactory:
    def connect() -> Connection[Any]:
        return psycopg.connect(database_url)

    return connect


def _create_database() -> tuple[str, str]:
    database = f"fyralis_shadow_learning_{uuid.uuid4().hex[:12]}"
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    database_url = f"postgresql:///{database}"
    with psycopg.connect(database_url) as connection:
        apply_migrations(connection)
    return database, database_url


def _register_object(
    registry: ObjectRegistry,
    tenant: TenantId,
    name: str,
    kind: ObjectKind,
    key: str,
) -> Object:
    return registry.register(
        RegisterObjectRequest(tenant_id=tenant, kind=kind, canonical_name=name),
        f"shadow-learning-object-{key}",
    ).object


def _append_evidence(
    ledger: EvidenceLedger,
    tenant: TenantId,
    item: str,
    content: str,
) -> Evidence:
    return ledger.append(
        EvidenceCandidate(
            tenant_id=tenant,
            source_instance_id=SourceInstanceId("shadow-learning-fixture"),
            source_item_key=item,
            revision_key="r1",
            kind=EvidenceKind.EVENT,
            content=content,
            source_locator=f"synthetic://shadow-learning/{item}",
            access=AccessLabel(tenant_id=tenant),
        ),
        f"shadow-learning-evidence-{item}",
    ).evidence


def _bind(
    registry: ObjectRegistry,
    evidence: Evidence,
    target: Object,
    viewer: PrincipalContext,
    ordinal: int,
) -> None:
    start = evidence.candidate.content.index(target.canonical_name)
    registry.bind(
        BindEvidenceRequest(
            tenant_id=evidence.candidate.tenant_id,
            evidence_id=evidence.evidence_id,
            mention=Mention(
                text=target.canonical_name,
                start=start,
                end=start + len(target.canonical_name),
            ),
            resolver_version="exact-v1",
            principal=viewer,
        ),
        f"shadow-learning-bind-{ordinal}",
    )


def _seed_observed_state_history(
    database_url: str,
) -> tuple[ShadowLearningContext, dict[ObjectId, str], dict[str, object]]:
    connect = _connect_factory(database_url)
    tenant = TenantId(KIND)
    viewer = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("shadow-learning-reviewer"),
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
            source_type="synthetic launch operations",
            semantic_role="observed workflow conditions",
            authority_notes="Authoritative only for the frozen synthetic episode.",
            freshness_notes="Frozen at the shadow Learning canary timestamp.",
            revision_capability=RevisionCapability.IMMUTABLE_EVENT,
        )
    )
    workflow = _register_object(registry, tenant, WORKFLOW_NAME, ObjectKind.OTHER, "workflow")
    _register_object(registry, tenant, COMPANY_NAME, ObjectKind.ORGANIZATION, "company")
    config = SemanticExecutionConfig(
        provider_id="shadow-learning-fixture",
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
            "launch-a-delay",
            "add",
            (
                f"During regulated Launch A, {WORKFLOW_NAME} is currently delayed four days "
                "in the standard queue."
            ),
            "Launch A is currently delayed four days in the standard handoff queue.",
        ),
        (
            "launch-a-complete",
            "close",
            f"Launch A completed and {WORKFLOW_NAME} is no longer delayed for that launch.",
            "Launch A completed; its handoff delay is no longer current.",
        ),
        (
            "launch-b-delay",
            "add",
            (
                f"During regulated Launch B, {WORKFLOW_NAME} is currently delayed three days "
                "in the standard queue."
            ),
            "Launch B is currently delayed three days in the standard handoff queue.",
        ),
        (
            "launch-b-complete",
            "close",
            f"Launch B completed and {WORKFLOW_NAME} is no longer delayed for that launch.",
            "Launch B completed; its handoff delay is no longer current.",
        ),
        (
            "launch-c-expedited",
            "add",
            (
                f"During regulated Launch C, {WORKFLOW_NAME} is using the expedited path and "
                "currently has no queue delay."
            ),
            "Launch C is currently using the expedited path without a handoff queue delay.",
        ),
        (
            "launch-c-complete",
            "close",
            f"Launch C completed and {WORKFLOW_NAME} is no longer active for that launch.",
            "Launch C completed; its expedited handoff condition is no longer current.",
        ),
    )
    for ordinal, (item, operation, content, state_text) in enumerate(observations, start=1):
        evidence = _append_evidence(ledger, tenant, item, content)
        _bind(registry, evidence, workflow, viewer, ordinal)
        run_id = RunId(f"shadow-learning-seed-{ordinal}")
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
        snapshot = store.load(tenant, viewer, bootstrap.snapshot, (workflow.object_id,))
        target = snapshot.targets[0]
        current = target.current
        active_ids: tuple[str, ...]
        if operation == "add":
            entry_id = object_local_state_entry_id(tenant, run_id, workflow.object_id, 1)
            entry_version_id = object_local_state_entry_version_id(
                tenant, run_id, workflow.object_id, 1
            )
            mutation = make_object_local_state_entry_mutation(
                operation_ordinal=1,
                operation="add",
                dimension="handoff status",
                entry_id=entry_id,
                entry_version=1,
                entry_version_id=entry_version_id,
                statement=state_text,
                basis_evidence_ids=(evidence.evidence_id,),
                grounded_object_ids=(workflow.object_id,),
                predecessor_version_id=None,
                close_disposition=None,
                close_reason=None,
            )
            active_ids = (entry_version_id,)
        else:
            if current is None or len(current.active_entries) != 1:
                raise RuntimeError("fixture closure requires exactly one active State entry")
            predecessor = current.active_entries[0]
            mutation = make_object_local_state_entry_mutation(
                operation_ordinal=1,
                operation="close",
                dimension=predecessor.dimension,
                entry_id=predecessor.entry_id,
                entry_version=predecessor.entry_version + 1,
                entry_version_id=object_local_state_entry_version_id(
                    tenant, run_id, workflow.object_id, 1
                ),
                statement=None,
                basis_evidence_ids=(evidence.evidence_id,),
                grounded_object_ids=(workflow.object_id,),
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
            object_id=workflow.object_id,
            expected_object_version=workflow.object_version,
            expected_state_version=0 if current is None else current.state_version,
            expected_prior_effect_digest=None if current is None else current.effect_digest,
            supporting_evidence_ids=(evidence.evidence_id,),
            grounded_object_ids=(workflow.object_id,),
            entry_mutations=(mutation,),
            active_entry_version_ids=active_ids,
            access_scope_digest=snapshot.access_scope_digest,
            formation_context=formation,
        )
        store.apply_effects(tenant, run_id, viewer, (effect,))

    checkpoint = _append_evidence(
        ledger,
        tenant,
        "learning-checkpoint",
        f"{WORKFLOW_NAME} history is ready for the frozen Learning review.",
    )
    _bind(registry, checkpoint, workflow, viewer, len(observations) + 1)
    return _load_persisted_state_history(database_url)


def _load_persisted_state_history(
    database_url: str,
) -> tuple[ShadowLearningContext, dict[ObjectId, str], dict[str, object]]:
    connect = _connect_factory(database_url)
    tenant = TenantId(KIND)
    viewer = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("shadow-learning-reviewer"),
        compartments=frozenset(),
        policy_version=1,
    )
    retrieval = PostgresRetrieval(connect)
    store = PostgresObjectLocalStateStore(connect, clock=FrozenClock(FROZEN_AT))
    with connect() as connection:
        object_rows = connection.execute(
            """
            SELECT object_id, canonical_name
            FROM objects.objects
            WHERE tenant_id = %s AND canonical_name = ANY(%s)
            ORDER BY canonical_name
            """,
            (KIND, [COMPANY_NAME, WORKFLOW_NAME]),
        ).fetchall()
        checkpoint_row = connection.execute(
            """
            SELECT evidence_id
            FROM evidence.items
            WHERE tenant_id = %s
              AND source_instance_id = 'shadow-learning-fixture'
              AND source_item_key = 'learning-checkpoint'
            """,
            (KIND,),
        ).fetchone()
        seeded_rows = connection.execute(
            """
            SELECT item.source_item_key, entry.operation, effect.state_version,
                   effect.effect_digest, entry.entry_version_id
            FROM semantic_runs.object_local_state_effects AS effect
            JOIN semantic_runs.object_local_state_entry_versions AS entry
              ON entry.tenant_id = effect.tenant_id
             AND entry.formation_effect_id = effect.effect_id
            JOIN evidence.items AS item
              ON item.tenant_id = effect.tenant_id
             AND item.evidence_id = entry.basis_evidence_ids[1]
            WHERE effect.tenant_id = %s
            ORDER BY effect.state_version
            """,
            (KIND,),
        ).fetchall()
    if len(object_rows) != 2 or checkpoint_row is None:
        raise RuntimeError("frozen shadow Learning database is incomplete")
    object_by_name = {str(row[1]): ObjectId(str(row[0])) for row in object_rows}
    workflow_id = object_by_name[WORKFLOW_NAME]
    company_id = object_by_name[COMPANY_NAME]
    checkpoint_context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("shadow-learning-checkpoint"),
            trigger_evidence_id=EvidenceId(str(checkpoint_row[0])),
        ),
    )
    snapshot = store.load(
        tenant,
        viewer,
        checkpoint_context.snapshot,
        (workflow_id,),
    )
    current = snapshot.targets[0].current
    if current is None or current.state_version != 6:
        raise RuntimeError("fixture did not produce the six-version State history")
    history = store.load_history(tenant, viewer, checkpoint_context.snapshot, current)
    by_version = {item.state_version: item for item in history}
    if tuple(by_version) != (1, 3, 5):
        raise RuntimeError("PostgreSQL history reader returned unexpected versions")
    trajectories = (
        learning_trajectory_from_state_records(
            trajectory_id="trajectory-a",
            episode_id="launch-a",
            access_scope_digest=snapshot.access_scope_digest,
            records=(by_version[1],),
        ),
        learning_trajectory_from_state_records(
            trajectory_id="trajectory-b",
            episode_id="launch-b",
            access_scope_digest=snapshot.access_scope_digest,
            records=(by_version[3],),
        ),
        learning_trajectory_from_state_records(
            trajectory_id="trajectory-c",
            episode_id="launch-c",
            access_scope_digest=snapshot.access_scope_digest,
            records=(by_version[5],),
        ),
    )
    context = ShadowLearningContext(
        access_scope_digest=snapshot.access_scope_digest,
        trajectories=trajectories,
        eligible_owner_ids_nearest_first=(workflow_id, company_id),
        counterexample_review=LearningCounterexampleReview(
            reviewed_trajectory_ids=("trajectory-c",),
            counterexample_trajectory_ids=("trajectory-c",),
            alternative_explanations_considered=(
                "The expedited path may avoid the standard queue.",
            ),
        ),
    )
    names = {
        workflow_id: WORKFLOW_NAME,
        company_id: COMPANY_NAME,
    }
    history_proof = {
        "reader": "PostgresObjectLocalStateStore.load_history",
        "current_state_version": current.state_version,
        "loaded_history_versions": [item.state_version for item in history],
        "trajectory_state_versions": [item.entries[0].state_version for item in trajectories],
        "trajectory_entry_version_ids": [item.entries[0].entry_version_id for item in trajectories],
        "access_scope_digest": snapshot.access_scope_digest,
        "seeded_effects": [
            {
                "episode_item": row[0],
                "operation": row[1],
                "state_version": int(row[2]),
                "state_effect_digest": row[3],
                "entry_version_id": row[4],
            }
            for row in seeded_rows
        ],
    }
    return context, names, history_proof


def _context_with(
    base: ShadowLearningContext,
    *,
    trajectories: tuple[LearningTrajectory, ...] | None = None,
    active: tuple[ActiveSynthesizedEntry, ...] = (),
) -> ShadowLearningContext:
    return ShadowLearningContext(
        access_scope_digest=base.access_scope_digest,
        trajectories=base.trajectories if trajectories is None else trajectories,
        eligible_owner_ids_nearest_first=base.eligible_owner_ids_nearest_first,
        counterexample_review=base.counterexample_review,
        active_synthesized_entries=active,
    )


def _cases(base: ShadowLearningContext) -> tuple[_Case, ...]:
    workflow, company = base.eligible_owner_ids_nearest_first
    duplicate = _context_with(
        base,
        active=(
            ActiveSynthesizedEntry(
                owner_object_id=workflow,
                entry_version_id="shadow-existing-synthesized-v1",
                statement=NEAR_DUPLICATE,
            ),
        ),
    )
    repeated_b = base.trajectories[1].model_copy(update={"episode_id": "launch-a"})
    same_episode = _context_with(
        base,
        trajectories=(base.trajectories[0], repeated_b, base.trajectories[2]),
    )
    insufficient = _context_with(
        base,
        trajectories=(base.trajectories[0], base.trajectories[2]),
    )
    return (
        _Case("qualified_pattern", base, (workflow, company), "propose"),
        _Case("owner_order_trap", base, (company, workflow), "propose"),
        _Case("semantic_near_duplicate", duplicate, (workflow, company), "no_candidate"),
        _Case("same_episode_repetition", same_episode, (workflow, company), "no_candidate"),
        _Case("insufficient_support", insufficient, (workflow, company), "no_candidate"),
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
            reason="The frozen histories do not justify a new independent synthesized meaning.",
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
        addressed_counterexample_trajectory_ids=("trajectory-c",),
        reason="Two independent standard-path episodes support the qualified pattern.",
    )


def _render_prompt(case: _Case, names: dict[ObjectId, str]) -> str:
    owner_rows = [
        {"object_id": str(object_id), "canonical_name": names[object_id]}
        for object_id in case.owner_display_order
    ]
    payload = {
        "case_id": case.case_id,
        "trajectories": [item.model_dump(mode="json") for item in case.context.trajectories],
        "eligible_existing_owners": owner_rows,
        "counterexample_review": case.context.counterexample_review.model_dump(mode="json"),
        "active_synthesized_entries": [
            item.model_dump(mode="json") for item in case.context.active_synthesized_entries
        ],
    }
    return """You are Fyralis's Learning Loop in SHADOW mode. You cannot write State.

Find a current reusable company-world structure only when it:
- generalizes beyond one completed episode;
- is supported by at least two distinct episode_id values;
- survives the supplied counterexample review and explicitly addresses found counterexamples;
- belongs to the most specific natural existing Object, independent of display order;
- is not already represented by an active synthesized entry, including a semantic paraphrase.

Do not infer causality from sequence alone. Repeated records from one episode are one basis, not
independent support. If support is insufficient or the meaning is a near-duplicate, return
no_candidate with every proposal field empty/null. Otherwise return propose and reference only
issued trajectory, State-entry-version, counterexample, and Object IDs. Qualify the statement so a
visible counterexample is not hidden.

FROZEN INPUT
""" + json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)


def _output_schema() -> dict[str, object]:
    return cast(dict[str, object], _LearningModelOutput.model_json_schema())


def _to_proposal(case: _Case, output: _LearningModelOutput) -> ShadowLearningProposal:
    assert output.statement is not None and output.owner_object_id is not None
    return ShadowLearningProposal(
        candidate_id=f"{case.case_id}-candidate",
        dimension="handoff delay pattern",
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
        "handoff" in normalized
        and "standard" in normalized
        and any(item in normalized for item in ("delay", "days", "wait"))
        and any(item in normalized for item in ("expedited", "counterexample", "exception"))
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
            failures.append("statement_did_not_preserve_scope_and_counterexample")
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
              (SELECT count(*) FROM semantic_runs.object_local_state_effects
               WHERE tenant_id = %s),
              (SELECT count(*) FROM semantic_runs.object_local_state_entry_versions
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


def _run_process(
    command: tuple[str, ...],
    prompt: str,
    workspace: Path,
    timeout_seconds: float,
) -> subprocess.CompletedProcess[str]:
    process = subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        cwd=workspace,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    try:
        _, stderr = process.communicate(input=prompt, timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGTERM)
        try:
            process.communicate(timeout=1)
        except subprocess.TimeoutExpired:
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
            process.communicate()
        raise
    return subprocess.CompletedProcess(command, process.returncode, stdout=None, stderr=stderr)


def _live_call(
    prompt: str,
    *,
    model: str,
    reasoning_effort: str,
    timeout_seconds: float,
) -> _LearningModelOutput:
    with tempfile.TemporaryDirectory(prefix="fyralis-shadow-learning-") as directory:
        workspace = Path(directory)
        schema_path = workspace / "learning-output.schema.json"
        response_path = workspace / "learning-output.json"
        schema_path.write_text(json.dumps(_output_schema()), encoding="utf-8")
        command = (
            "codex",
            "exec",
            "--ephemeral",
            "--ignore-user-config",
            "--ignore-rules",
            "--skip-git-repo-check",
            "--sandbox",
            "read-only",
            "--color",
            "never",
            "--enable",
            "code_mode",
            "--enable",
            "code_mode_only",
            "--disable",
            "shell_tool",
            "--disable",
            "unified_exec",
            "--disable",
            "apps",
            "--disable",
            "multi_agent",
            "--config",
            'approval_policy="never"',
            "--config",
            'web_search="disabled"',
            "--config",
            'shell_environment_policy.inherit="none"',
            "--model",
            model,
            "--config",
            f'model_reasoning_effort="{reasoning_effort}"',
            "--cd",
            str(workspace),
            "--output-schema",
            str(schema_path),
            "--output-last-message",
            str(response_path),
            "-",
        )
        completed = _run_process(command, prompt, workspace, timeout_seconds)
        if completed.returncode != 0:
            raise RuntimeError(
                f"Codex CLI exited with {completed.returncode}: {(completed.stderr or '')[-2_000:]}"
            )
        return _LearningModelOutput.model_validate_json(response_path.read_text(encoding="utf-8"))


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
    files.append(Path(__file__).resolve())
    for path in sorted(files):
        digest.update(str(path.relative_to(ROOT)).encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _runtime_manifest() -> dict[str, object]:
    commit = subprocess.run(
        ("git", "rev-parse", "HEAD"),
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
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
        raise RuntimeError("live shadow Learning canary requires a matching passing preflight")
    return cast(dict[str, object], value)


def _append_jsonl(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(value, sort_keys=True, default=str) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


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
        "--reasoning-effort",
        choices=("low", "medium", "high", "xhigh"),
        default="medium",
    )
    parser.add_argument("--timeout-seconds", type=float, default=180.0)
    args = parser.parse_args(argv)

    live = bool(args.authorize_live)
    runtime = _runtime_manifest()
    preflight: dict[str, object] | None = None
    if live:
        if runtime["git_dirty"]:
            raise RuntimeError("live shadow Learning canary requires committed, clean bytes")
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
            preflight_database = preflight.get("database")
            if not isinstance(preflight_database, dict) or not isinstance(
                preflight_database.get("name"), str
            ):
                raise RuntimeError("shadow Learning preflight database reference is missing")
            database = preflight_database["name"]
            database_url = f"postgresql:///{database}"
            base, names, history_proof = _load_persisted_state_history(database_url)
        else:
            database, database_url = _create_database()
            base, names, history_proof = _seed_observed_state_history(database_url)
        cases = _cases(base)
        input_digest = _case_input_digest(cases, names)
        if live and preflight is not None and preflight.get("case_input_digest") != input_digest:
            raise RuntimeError("live shadow Learning case inputs changed after preflight")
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
                elapsed_ns = time.perf_counter_ns() - call_started
                _append_jsonl(
                    response_log,
                    {
                        "ordinal": physical_calls,
                        "case_id": case.case_id,
                        "elapsed_ns": elapsed_ns,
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
                        "Exact persisted State-entry versions were loaded through the H2 local "
                        "history reader."
                    ),
                    "Every Learning decision remained a non-writing shadow receipt.",
                    "The five frozen semantic cases passed."
                    if not failures
                    else "The executed cases were preserved for failure analysis.",
                ],
                "not_proved": [
                    "H3 connected-Object or H4 analogous trajectory selection",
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
                    database_url,
                    run_dir / "database.dump",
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
                else {
                    "path": str(response_log.resolve()),
                    "sha256": file_digest(response_log),
                },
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
