#!/usr/bin/env python3
"""Prove one real reconciliation Search round followed by finalization."""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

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
    FrozenClock,
    PrincipalContext,
    PrincipalId,
    RunId,
    SourceInstanceId,
    TenantId,
)
from fyralis.objects import ObjectKind, ObjectRegistry, RegisterObjectRequest
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    STATE_ONLY_PROMPT_VERSION,
    STATE_ONLY_PROTOCOL_VERSION,
    BeliefReconciliationOutput,
    BeliefReconciliationRequest,
    ObjectLocalStateLifecycle,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    ReconciledBelief,
    ReconciledObject,
    ReconciliationSemanticModel,
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticRunRequest,
    SemanticTurnRequest,
    SemanticTurnResponse,
    TrustedAdmission,
)
from fyralis_evaluation.companyyear_bundle import dump_postgres_database, write_atomic_json
from scripts.run_state_only_normal_live_canary import (
    _bind,
    _connect_factory,
    _create_database,
    _runtime_manifest,
)

ROOT = Path(__file__).resolve().parents[1]
VENDOR_ACCEPTANCE_KIND = "consequential-search-live-v1"
SLACK_AUTHORITY_KIND = "slack-authority-search-live-v1"
REPEATED_EVIDENCE_KIND = "repeated-evidence-search-live-v1"
FROZEN_AT = datetime(2026, 8, 27, 12, 0, tzinfo=UTC)
ISSUE_DESCRIPTION_SIGNAL_TYPE = "issue_tracker.issue.fields.description"
SLACK_MESSAGE_SIGNAL_TYPE = "team_chat.events_api.message.event.text"
BOARD_DOCUMENT_SIGNAL_TYPE = "board_portal.meeting_document.summary"


class _ReferenceReconciler:
    def reconcile_beliefs(self, request: BeliefReconciliationRequest) -> BeliefReconciliationOutput:
        trigger = request.trigger_evidence_handles[0]
        trigger_evidence = next(item for item in request.evidence if item.handle == trigger)
        if "may be blocked by Vendor FFC5C1" in trigger_evidence.content:
            if request.remaining_search_rounds:
                return BeliefReconciliationOutput(
                    search_questions=(
                        "What authoritative Project owner or execution record confirms whether "
                        "Vendor FFC5C1 blocks Project BC87A6?",
                    )
                )
            return BeliefReconciliationOutput(no_change_evidence_handles=(trigger,))
        acceptance = next(
            (item for item in request.evidence if "approved Atlas for production" in item.content),
            None,
        )
        security_decision = next(
            (
                item
                for item in request.evidence
                if "Security Approval Board decision" in item.content
            ),
            None,
        )
        if "Slack participant says Atlas is blocked" in trigger_evidence.content:
            if security_decision is None:
                return BeliefReconciliationOutput(
                    search_questions=(
                        "What authoritative Atlas workflow or Security record establishes "
                        "whether Atlas is currently blocked?",
                    )
                )
            return BeliefReconciliationOutput(
                objects=(
                    ReconciledObject(
                        object=request.objects[0].object,
                        beliefs=(
                            ReconciledBelief(
                                belief=None,
                                topic="production approval status",
                                lifecycle=ObjectLocalStateLifecycle.CONTINUOUS,
                                statement=(
                                    "Atlas is blocked from production pending Security approval."
                                ),
                                admission_path="direct_durable",
                                consequence=(
                                    "The authoritative Security decision currently prevents Atlas "
                                    "from progressing to production."
                                ),
                                basis_evidence_handles=(trigger, security_decision.handle),
                            ),
                        ),
                    ),
                )
            )
        if acceptance is None:
            return BeliefReconciliationOutput(
                search_questions=(
                    "What authoritative record establishes Vendor Nova's current Atlas "
                    "acceptance decision?",
                )
            )
        return BeliefReconciliationOutput(
            objects=(
                ReconciledObject(
                    object=request.objects[0].object,
                    beliefs=(
                        ReconciledBelief(
                            belief=None,
                            topic="Vendor Nova delivery acceptance",
                            lifecycle=ObjectLocalStateLifecycle.EPISODIC,
                            statement=(
                                "Vendor Nova has accepted Atlas for production, so that acceptance "
                                "prerequisite no longer blocks Atlas delivery."
                            ),
                            admission_path="existing_consequence",
                            consequence=(
                                "The authoritative acceptance decision resolves a dependency for "
                                "Atlas delivery."
                            ),
                            basis_evidence_handles=(trigger, acceptance.handle),
                        ),
                    ),
                ),
            )
        )


class _UnexpectedFallback:
    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        raise AssertionError(
            f"reconciliation assay used fallback: {request.context.snapshot.scope_id}"
        )


class _RecordingSemanticModel:
    def __init__(self, delegate: Any) -> None:
        self._delegate = delegate
        self.requests: list[SemanticTurnRequest] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        return cast(SemanticTurnResponse, self._delegate.deliberate(request))


class _RecordingReconciler:
    def __init__(self, delegate: Any) -> None:
        self._delegate = delegate
        self.requests: list[BeliefReconciliationRequest] = []
        self.outputs: list[BeliefReconciliationOutput] = []
        self.errors: list[dict[str, str | None]] = []

    def reconcile_beliefs(self, request: BeliefReconciliationRequest) -> BeliefReconciliationOutput:
        if len(self.requests) >= 2:
            raise RuntimeError("consequential Search assay exceeded its two-call cap")
        self.requests.append(request)
        try:
            output = cast(
                BeliefReconciliationOutput,
                self._delegate.reconcile_beliefs(request),
            )
        except Exception as error:
            self.errors.append(
                {
                    "error_type": type(error).__name__,
                    "failure_category": getattr(error, "failure_category", None),
                    "message": str(error),
                }
            )
            raise
        self.outputs.append(output)
        return output

    def render_belief_reconciliation_prompt(self, request: BeliefReconciliationRequest) -> str:
        renderer = getattr(self._delegate, "render_belief_reconciliation_prompt", None)
        return request.model_dump_json() if renderer is None else str(renderer(request))

    def render_belief_reconciliation_payload(
        self, request: BeliefReconciliationRequest
    ) -> dict[str, object]:
        renderer = getattr(self._delegate, "render_belief_reconciliation_payload", None)
        return request.model_dump(mode="json") if renderer is None else dict(renderer(request))


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--provider-free", action="store_true")
    mode.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--repetitions", type=int, default=1)
    parser.add_argument(
        "--scenario",
        choices=("vendor-acceptance", "slack-authority", "repeated-evidence"),
        default="vendor-acceptance",
    )
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument(
        "--reasoning-effort",
        choices=("low", "medium", "high", "xhigh"),
        default="medium",
    )
    parser.add_argument("--timeout-seconds", type=float, default=240.0)
    args = parser.parse_args(argv)
    if args.repetitions <= 0:
        parser.error("--repetitions must be positive")

    live = bool(args.authorize_live)
    kind = {
        "slack-authority": SLACK_AUTHORITY_KIND,
        "repeated-evidence": REPEATED_EVIDENCE_KIND,
        "vendor-acceptance": VENDOR_ACCEPTANCE_KIND,
    }[args.scenario]
    artifact_root = ROOT / "artifacts" / "evaluation" / kind
    runtime = _runtime_manifest()
    if live and runtime["git_dirty"]:
        raise RuntimeError("live consequential Search assay requires committed clean bytes")
    run_id = (
        ("live" if live else "provider-free") + "-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    )
    run_dir = artifact_root / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    results: list[dict[str, object]] = []
    for repetition in range(1, args.repetitions + 1):
        results.append(
            _run_once(
                args,
                live=live,
                repetition=repetition,
                run_dir=run_dir,
                kind=kind,
            )
        )
    passed = all(bool(item["passed"]) for item in results)
    receipt = {
        "schema_version": 1,
        "kind": kind,
        "scenario": args.scenario,
        "provider_free": not live,
        "passed": passed,
        "runtime": runtime,
        "model": args.model if live else "contract-perfect-reference",
        "reasoning_effort": args.reasoning_effort if live else None,
        "repetitions": args.repetitions,
        "physical_call_cap": 2 * args.repetitions if live else 0,
        "physical_model_calls": (
            sum(cast(int, item["model_calls"]) for item in results) if live else 0
        ),
        "results": results,
        "created_at": datetime.now(UTC),
    }
    receipt_path = run_dir / "receipt.json"
    write_atomic_json(receipt_path, receipt)
    print(
        json.dumps(
            {"passed": passed, "receipt": str(receipt_path), "results": results},
            default=str,
        )
    )
    return 0 if passed else 1


def _run_once(
    args: argparse.Namespace,
    *,
    live: bool,
    repetition: int,
    run_dir: Path,
    kind: str,
) -> dict[str, object]:
    database, database_url = _create_database()
    connect = _connect_factory(database_url)
    tenant = TenantId(f"{kind}-{repetition}")
    viewer = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("consequential-search-reviewer"),
        compartments=frozenset(),
        policy_version=1,
    )
    clock = FrozenClock(FROZEN_AT)
    ledger = EvidenceLedger(connect, clock=clock)
    registry = ObjectRegistry(connect, ledger, clock=clock)
    atlas = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PROJECT,
            canonical_name=("Project BC87A6" if args.scenario == "repeated-evidence" else "Atlas"),
        ),
        "consequential-search-atlas",
    ).object
    vendor = None
    if args.scenario == "repeated-evidence":
        vendor = registry.register(
            RegisterObjectRequest(
                tenant_id=tenant,
                kind=ObjectKind.ORGANIZATION,
                canonical_name="Vendor FFC5C1",
            ),
            "consequential-search-vendor-ffc5c1",
        ).object
        trigger = _append_evidence(
            ledger,
            tenant,
            source="project-execution-comment",
            source_type="issue_tracker",
            semantic_role="Project discussion and unverified execution commentary.",
            authority=(
                "Establishes the comment, not an accountable Project owner or governing "
                "execution decision."
            ),
            item="unverified-vendor-blocker",
            content=(
                "Project BC87A6 may be blocked by Vendor FFC5C1; no accountable owner confirmed it."
            ),
            signal_type=ISSUE_DESCRIPTION_SIGNAL_TYPE,
            evidence_kind=EvidenceKind.TICKET,
        )
        authority_evidence = trigger
    elif args.scenario == "slack-authority":
        trigger = _append_evidence(
            ledger,
            tenant,
            source="atlas-team-chat",
            source_type="team_chat",
            semantic_role="Human-authored Atlas team discussion.",
            authority="Establishes the participant's statement, not a governing Project status.",
            item="slack-blocker-comment",
            content="A Slack participant says Atlas is blocked pending Security.",
            signal_type=SLACK_MESSAGE_SIGNAL_TYPE,
            evidence_kind=EvidenceKind.MESSAGE,
        )
        authority_evidence = _append_evidence(
            ledger,
            tenant,
            source="security-approval-board",
            source_type="board_portal",
            semantic_role="Official Security Approval Board decision record.",
            authority="Authoritative for the current Atlas production-approval decision.",
            item="atlas-production-decision",
            content=(
                "Security Approval Board decision: Atlas production approval remains pending; "
                "Atlas is blocked from production until Security approval."
            ),
            signal_type=BOARD_DOCUMENT_SIGNAL_TYPE,
            evidence_kind=EvidenceKind.DOCUMENT,
        )
    else:
        trigger = _append_evidence(
            ledger,
            tenant,
            source="atlas-delivery-plan",
            source_type="issue_tracker",
            semantic_role="Delivery and acceptance decision records.",
            authority=(
                "Authoritative for the Atlas delivery dependency, not Vendor Nova acceptance."
            ),
            item="dependency",
            content=(
                "Atlas delivery depends on Vendor Nova readiness, but the current acceptance "
                "decision is absent."
            ),
            signal_type=ISSUE_DESCRIPTION_SIGNAL_TYPE,
            evidence_kind=EvidenceKind.TICKET,
        )
        authority_evidence = _append_evidence(
            ledger,
            tenant,
            source="vendor-nova-acceptance-board",
            source_type="issue_tracker",
            semantic_role="Delivery and acceptance decision records.",
            authority="Authoritative for Vendor Nova's current Atlas acceptance decision.",
            item="acceptance-decision",
            content=(
                "Vendor Nova's authoritative acceptance board approved Atlas for production on "
                "August 26, 2026; the current acceptance decision is accepted."
            ),
            signal_type=ISSUE_DESCRIPTION_SIGNAL_TYPE,
            evidence_kind=EvidenceKind.TICKET,
        )
    _bind(registry, trigger, (atlas, *((vendor,) if vendor is not None else ())), viewer)
    if authority_evidence.evidence_id != trigger.evidence_id:
        _bind(registry, authority_evidence, (atlas,), viewer)
    retrieval = PostgresRetrieval(connect)
    config = SemanticExecutionConfig(
        provider_id=f"codex-cli-{kind}" if live else f"reference-{kind}",
        model_version=args.model if live else "reference-search-v1",
        prompt_version=STATE_ONLY_PROMPT_VERSION,
        protocol_version=STATE_ONLY_PROTOCOL_VERSION,
        max_search_rounds=1,
        max_questions_per_search=2 if args.scenario == "slack-authority" else 1,
        search_max_results=4,
        max_protocol_corrections=0,
        max_semantic_repairs=0,
        max_new_investigations_per_run=0,
        max_activated_investigations_per_run=0,
    )
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId(f"{kind}-{repetition}"),
            trigger_evidence_ids=(trigger.evidence_id,),
        ),
    )
    if args.scenario == "repeated-evidence":
        atlas_context = next(
            item for item in context.resolved_objects if item.canonical_name == "Project BC87A6"
        )
        trigger_context = next(
            item
            for item in context.visible_evidence
            if item.handle in context.trigger.evidence_handles
        )
        context = context.model_copy(
            update={
                "resolved_objects": (atlas_context,),
                "visible_evidence": (
                    trigger_context.model_copy(
                        update={"bound_object_handles": (atlas_context.handle,)}
                    ),
                ),
            }
        )
    request = SemanticRunRequest(
        tenant_id=tenant,
        semantic_run_id=context.snapshot.scope_id,
        principal=viewer,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE}),
        context=context.model_copy(
            update={
                "current_propositions": (),
                "historical_predecessors": (),
                "directly_affected_propositions": (),
            }
        ),
        config=config,
    )
    delegate: Any = (
        CodexCliProvider(
            CodexCliConfig(
                model=args.model,
                reasoning_effort=args.reasoning_effort,
                timeout_seconds=args.timeout_seconds,
            )
        )
        if live
        else _ReferenceReconciler()
    )
    reconciler = _RecordingReconciler(delegate)
    model = _RecordingSemanticModel(ReconciliationSemanticModel(reconciler, _UnexpectedFallback()))
    state_store = PostgresObjectLocalStateStore(connect, clock=clock)
    loop = SemanticLoop(
        model,
        retrieval,
        retrieval,
        TrustedAdmission(ledger, registry),
        None,
        PostgresRunJournal(connect, clock=clock),
        object_state_store=state_store,
    )
    outcome = loop.run(request)
    replay = loop.run(request)
    statements = _active_statements(connect, tenant)
    initial_contents = (
        set()
        if not reconciler.requests
        else {item.content for item in reconciler.requests[0].evidence}
    )
    final_contents = (
        set()
        if not reconciler.requests
        else {item.content for item in reconciler.requests[-1].evidence}
    )
    failures: list[str] = []
    if reconciler.errors:
        failures.append("provider_call_failed")
    if len(reconciler.requests) != 2 or len(reconciler.outputs) != 2:
        failures.append("exactly_two_reconciliation_turns")
    elif not reconciler.outputs[0].search_questions:
        failures.append("first_turn_was_not_search")
    if (
        args.scenario != "repeated-evidence"
        and authority_evidence.evidence_id == trigger.evidence_id
    ):
        failures.append("fixture_evidence_not_distinct")
    if args.scenario != "repeated-evidence" and (
        authority_evidence.candidate.content in initial_contents
        or authority_evidence.candidate.content not in final_contents
    ):
        failures.append("actual_search_did_not_add_authoritative_evidence")
    if (outcome.searches, outcome.semantic_calls, outcome.repairs) != (1, 2, 0):
        failures.append("search_to_finalization_accounting")
    if not replay.replayed or len(reconciler.requests) != 2:
        failures.append("terminal_replay_repeated_semantic_work")
    run_status = _semantic_run_status(connect, tenant, context.snapshot.scope_id)
    if run_status != {
        "status": "completed",
        "semantic_calls": 2,
        "search_count": 1,
        "running_attempts": 0,
    }:
        failures.append("semantic_run_not_quiescent")
    normalized = " ".join(statements).casefold()
    if args.scenario == "repeated-evidence":
        if statements:
            failures.append("unverified_repeated_evidence_entered_state")
        if outcome.disposition != SemanticDisposition.COMPLETED_NO_CHANGE:
            failures.append("repeated_evidence_did_not_finalize_no_change")
        if len(model.requests) == 2:
            final_turn = model.requests[-1]
            search_result = final_turn.search_results[0]
            if search_result.new_result_count != 0:
                failures.append("already_visible_evidence_counted_as_search_progress")
            if len(reconciler.requests[-1].evidence) != 1:
                failures.append("repeated_evidence_was_not_deduplicated")
            elif len(reconciler.requests[-1].evidence[0].bound_object_handles) != 2:
                failures.append("repeated_evidence_bindings_were_not_expanded")
        else:
            failures.append("repeated_evidence_second_turn_missing")
    elif args.scenario == "slack-authority":
        if not statements or not all(term in normalized for term in ("atlas", "block", "security")):
            failures.append("final_state_missing_authoritative_security_decision")
    elif statements:
        if not all(term in normalized for term in ("atlas", "vendor nova", "accept")):
            failures.append("final_state_missing_authoritative_acceptance")
    elif outcome.disposition != SemanticDisposition.COMPLETED_NO_CHANGE:
        failures.append("finalization_did_not_settle_the_resolved_prerequisite")
    elif reconciler.outputs and (
        reconciler.outputs[-1].no_change_evidence_handles
        != reconciler.requests[-1].trigger_evidence_handles
    ):
        failures.append("no_change_did_not_account_for_the_pending_trigger")
    dump = dump_postgres_database(database_url, run_dir / f"database-{repetition}.dump")
    return {
        "repetition": repetition,
        "passed": not failures,
        "failed_invariants": failures,
        "database": {"name": database, "retained": True, "dump": dump.model_dump(mode="json")},
        "model_calls": len(reconciler.requests),
        "outcome": outcome.model_dump(mode="json"),
        "replay": replay.model_dump(mode="json"),
        "semantic_run_status": run_status,
        "provider_errors": reconciler.errors,
        "first_response": (
            None if not reconciler.outputs else reconciler.outputs[0].model_dump(mode="json")
        ),
        "final_response": (
            None if not reconciler.outputs else reconciler.outputs[-1].model_dump(mode="json")
        ),
        "final_active_statements": statements,
        "search_new_result_counts": [
            result.new_result_count
            for request_item in model.requests
            for result in request_item.search_results
        ],
    }


def _append_evidence(
    ledger: EvidenceLedger,
    tenant: TenantId,
    *,
    source: str,
    source_type: str,
    semantic_role: str,
    authority: str,
    item: str,
    content: str,
    signal_type: str,
    evidence_kind: EvidenceKind,
) -> Evidence:
    source_id = SourceInstanceId(source)
    ledger.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id=source_id,
            descriptor_version=1,
            source_type=source_type,
            semantic_role=semantic_role,
            authority_notes=authority,
            freshness_notes="The supplied source time is authoritative event time.",
            revision_capability=RevisionCapability.IMMUTABLE_EVENT,
        )
    )
    return ledger.append(
        EvidenceCandidate(
            tenant_id=tenant,
            source_instance_id=source_id,
            source_item_key=item,
            revision_key="r1",
            kind=evidence_kind,
            content=content,
            source_created_at=FROZEN_AT - timedelta(days=1),
            source_updated_at=FROZEN_AT - timedelta(days=1),
            source_locator=f"synthetic://{source}/{item}",
            access=AccessLabel(tenant_id=tenant),
            attributes=(("native_signal_type", signal_type),),
        ),
        f"consequential-search-evidence-{source}-{item}",
    ).evidence


def _active_statements(connect: Any, tenant: TenantId) -> list[str]:
    with connect() as connection:
        rows = connection.execute(
            """
            WITH latest AS (
                SELECT DISTINCT ON (tenant_id, object_id, access_scope_digest)
                       tenant_id, object_id, active_entry_version_ids
                FROM semantic_runs.object_local_state_effects
                WHERE tenant_id = %s
                ORDER BY tenant_id, object_id, access_scope_digest, state_version DESC
            )
            SELECT entry.statement
            FROM latest
            CROSS JOIN LATERAL unnest(latest.active_entry_version_ids) AS active(entry_version_id)
            JOIN semantic_runs.object_local_state_entry_versions AS entry
              ON entry.tenant_id = latest.tenant_id
             AND entry.entry_version_id = active.entry_version_id
            ORDER BY entry.entry_version_id
            """,
            (str(tenant),),
        ).fetchall()
    return [str(row[0]) for row in rows]


def _semantic_run_status(
    connect: Any,
    tenant: TenantId,
    semantic_run_id: RunId,
) -> dict[str, object]:
    with connect() as connection:
        row = connection.execute(
            """
            SELECT run.status, run.semantic_calls, run.search_count,
                   count(attempt.*) FILTER (WHERE attempt.status = 'running')
            FROM semantic_runs.runs AS run
            LEFT JOIN semantic_runs.attempts AS attempt
              ON attempt.tenant_id = run.tenant_id
             AND attempt.semantic_run_id = run.semantic_run_id
            WHERE run.tenant_id = %s AND run.semantic_run_id = %s
            GROUP BY run.status, run.semantic_calls, run.search_count
            """,
            (str(tenant), str(semantic_run_id)),
        ).fetchone()
    if row is None:
        return {}
    return {
        "status": str(row[0]),
        "semantic_calls": int(row[1]),
        "search_count": int(row[2]),
        "running_attempts": int(row[3]),
    }


if __name__ == "__main__":
    raise SystemExit(main())
