#!/usr/bin/env python3
"""Run the frozen eight-call live canary for State-only normal assimilation."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import traceback
import uuid
from collections.abc import Callable
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

import psycopg
from psycopg import Connection, sql

from fyralis.app.companyyear_bundle import (
    append_model_call_record,
    canonical_table_counts,
    dump_postgres_database,
    export_tenant_state,
    file_digest,
    model_call_summary,
    tenant_table_counts,
    write_atomic_json,
    write_immutable_json,
)
from fyralis.evaluation import EvaluationOnlyModelAdapter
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
from fyralis.objects import (
    BindEvidenceRequest,
    Mention,
    Object,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
)
from fyralis.providers import CodexCliConfig, CodexCliProvider, CodexCliTimeout
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    STATE_ONLY_PROMPT_VERSION,
    STATE_ONLY_PROTOCOL_VERSION,
    InlineSearchExecutor,
    NoChangeCall,
    ObjectLocalStateCloseDisposition,
    ObjectLocalStateRevisionSupportMode,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticRunOutcome,
    SemanticRunRequest,
    SemanticTurnRequest,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryClosure,
    StateEntryRevision,
    TrustedAdmission,
    UpdateObjectStateCall,
)
from scripts.migrate import apply_migrations
from scripts.run_state_first_longitudinal_assay import _with_required_state_reviews

ROOT = Path(__file__).resolve().parents[1]
KIND = "state-only-normal-live-v2"
ARTIFACT_ROOT = ROOT / "artifacts" / "evaluation" / KIND
RUN_ROOT = ARTIFACT_ROOT / "runs"
PREFLIGHT = ARTIFACT_ROOT / "provider-free-preflight-v15.json"
LIVE_RECEIPT = ARTIFACT_ROOT / "live-receipt-v6.json"
PHYSICAL_CALL_LIMIT = 8
RENDERED_PROMPT_LIMIT = 100_000
FROZEN_AT = datetime(2026, 8, 23, 12, 0, tzinfo=UTC)
SOURCE_DESCRIPTION = (
    "Ledger forecast, commitment, invoice, and cash are distinct accounting states."
)
CASE_NAMES = (
    "current_project_status",
    "late_older_status_no_change",
    "weak_source_observations_no_change",
    "explicit_source_correction",
    "explicit_requirement_without_dormant_spillover",
    "conflicting_attributed_perspectives",
    "resolved_review",
    "source_description_no_change",
)
ConnectionFactory = Callable[[], Connection[Any]]


class _ReferenceModel:
    """Provider-free reference for the current origin-authorized contrastive cases.

    Historical runs prove only their earlier contract; their frozen receipts are not
    requalified by these current fixture and expectation changes.
    """

    def __init__(self) -> None:
        self.requests: list[SemanticTurnRequest] = []

    @_with_required_state_reviews
    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        evidence = {
            item.handle: item
            for item in request.context.visible_evidence
            if item.handle in request.model_evidence_handles
        }
        trigger = "\n".join(
            evidence[handle].content for handle in request.context.trigger.evidence_handles
        )
        objects = {item.canonical_name: item.handle for item in request.context.resolved_objects}
        if "Project D9BE44 is in review" in trigger:
            return SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=objects["Project D9BE44"],
                        add=(
                            StateEntryAdd(
                                dimension="execution status",
                                statement="Project D9BE44 is currently in review.",
                                basis_evidence_handles=request.context.trigger.evidence_handles,
                            ),
                        ),
                    ),
                )
            )
        if "late-arriving older record" in trigger:
            return SemanticTurnResponse(
                calls=(
                    NoChangeCall(
                        reason="Older event-time Evidence does not replace newer current State."
                    ),
                )
            )
        if "stale replica" in trigger or "event timestamp is ambiguous" in trigger:
            return SemanticTurnResponse(
                calls=(
                    NoChangeCall(
                        reason="Weak source-quality Evidence does not establish current State."
                    ),
                )
            )
        if "corrects its current status to blocked" in trigger:
            project_state = next(
                item
                for item in request.object_local_states
                if item.object_handle == objects["Project D9BE44"]
            )
            review = next(item for item in project_state.entries if "in review" in item.statement)
            return SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=objects["Project D9BE44"],
                        revise=(
                            StateEntryRevision(
                                entry=review.entry,
                                support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                                statement="Project D9BE44 is currently blocked.",
                                basis_evidence_handles=request.context.trigger.evidence_handles,
                            ),
                        ),
                    ),
                )
            )
        if "CP-9 requires Aster" in trigger:
            return SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=objects["CP-9 Requirement"],
                        add=(
                            StateEntryAdd(
                                dimension="recovery certification dependency",
                                statement=(
                                    "CP-9 Requirement currently requires Aster recovery "
                                    "certification before EMEA expansion."
                                ),
                                basis_evidence_handles=request.context.trigger.evidence_handles,
                            ),
                        ),
                    ),
                )
            )
        if "Sales attributes Q2 churn" in trigger:
            return SemanticTurnResponse(
                calls=(
                    NoChangeCall(reason="Attributed opinions do not originate a State question."),
                )
            )
        if "is no longer blocked" in trigger:
            project_state = next(
                item
                for item in request.object_local_states
                if item.object_handle == objects["Project D9BE44"]
            )
            review = next(item for item in project_state.entries if "blocked" in item.statement)
            return SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=objects["Project D9BE44"],
                        close=(
                            StateEntryClosure(
                                entry=review.entry,
                                disposition=ObjectLocalStateCloseDisposition.RESOLVED,
                                reason="Project D9BE44 review is complete and no longer current.",
                                basis_evidence_handles=request.context.trigger.evidence_handles,
                            ),
                        ),
                    ),
                )
            )
        if "remains unchanged" in trigger:
            return SemanticTurnResponse(
                calls=(NoChangeCall(reason="The observation changes no active Object State."),)
            )
        raise AssertionError(f"unexpected State-only canary trigger: {trigger}")


class _ResponseRecorder:
    def __init__(self, delegate: CodexCliProvider, path: Path) -> None:
        self._delegate = delegate
        self._path = path
        self._ordinal = 0

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        return self._record(request, lambda: self._delegate.deliberate(request))

    def supports_inline_search(self, request: SemanticTurnRequest) -> bool:
        return self._delegate.supports_inline_search(request)

    def deliberate_with_search(
        self,
        request: SemanticTurnRequest,
        execute_search: InlineSearchExecutor,
    ) -> SemanticTurnResponse:
        return self._record(
            request,
            lambda: self._delegate.deliberate_with_search(request, execute_search),
        )

    def _record(
        self,
        request: SemanticTurnRequest,
        invoke: Callable[[], SemanticTurnResponse],
    ) -> SemanticTurnResponse:
        self._ordinal += 1
        record: dict[str, object] = {
            "ordinal": self._ordinal,
            "semantic_run_id": str(request.context.snapshot.scope_id),
            "phase": request.phase.value,
            "request_digest": _json_digest(request.model_dump(mode="json")),
            "prompt": self._delegate.render_prompt(request),
            "provider_payload": self._delegate.render_payload(request),
        }
        try:
            response = invoke()
        except Exception as error:
            record.update(
                {
                    "succeeded": False,
                    "error_type": type(error).__name__,
                    "error": str(error),
                }
            )
            if isinstance(error, CodexCliTimeout):
                record["provider_diagnostics"] = error.diagnostics
            _append_jsonl(self._path, record)
            raise
        record.update(
            {
                "succeeded": True,
                "response": response.model_dump(mode="json"),
            }
        )
        _append_jsonl(self._path, record)
        return response


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--provider-free", action="store_true")
    mode.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--preflight", type=Path, default=PREFLIGHT)
    parser.add_argument("--run-root", type=Path, default=RUN_ROOT)
    parser.add_argument("--receipt", type=Path)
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
    if live:
        if runtime["git_dirty"]:
            raise RuntimeError("live State-only canary requires committed, clean runtime bytes")
        _validate_preflight(args.preflight, str(runtime["runtime_digest"]))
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
    adapter: EvaluationOnlyModelAdapter | None = None
    try:
        database, database_url = _create_database()
        config = SemanticExecutionConfig(
            provider_id="codex-cli-state-only-normal-live-v2" if live else "reference-state-only",
            model_version=args.model if live else "reference-state-only-v2",
            prompt_version=(
                INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION if live else STATE_ONLY_PROMPT_VERSION
            ),
            protocol_version=(
                INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION if live else STATE_ONLY_PROTOCOL_VERSION
            ),
            max_search_rounds=0,
            max_protocol_corrections=0,
            max_semantic_repairs=0,
            max_new_investigations_per_run=0,
            max_activated_investigations_per_run=0,
        )
        if live:
            delegate = _ResponseRecorder(
                CodexCliProvider(
                    CodexCliConfig(
                        model=args.model,
                        reasoning_effort=args.reasoning_effort,
                        timeout_seconds=args.timeout_seconds,
                    ),
                    diagnostic_sink=lambda event: _append_jsonl(
                        run_dir / "provider-progress.jsonl", event
                    ),
                ),
                response_log,
            )
            adapter = EvaluationOnlyModelAdapter(
                delegate,
                physical_call_limit=PHYSICAL_CALL_LIMIT,
                rendered_prompt_character_limit=RENDERED_PROMPT_LIMIT,
                record_sink=lambda record: append_model_call_record(call_log, record),
            )
            model: Any = adapter
        else:
            model = _ReferenceModel()
        result = _execute(database_url, model, config, stop_on_failure=live)
        physical_calls = 0 if adapter is None else len(adapter.records)
        failed = list(cast(list[str], result["failed_invariants"]))
        if live and physical_calls != len(CASE_NAMES):
            failed.append("exactly_one_physical_call_per_case")
        if live:
            assert adapter is not None
            if any(not record.succeeded for record in adapter.records):
                failed.append("all_physical_calls_succeeded")
        failed = list(dict.fromkeys(failed))
        connect = _connect_factory(database_url)
        portable = export_tenant_state(connect, TenantId(KIND), run_dir / "tenant-state.jsonl.gz")
        database_dump = dump_postgres_database(database_url, run_dir / "database.dump")
        write_atomic_json(
            run_dir / "state-metrics.json",
            cast(dict[str, object], result["state_metrics"]),
        )
        receipt = {
            "schema_version": 1,
            "kind": KIND,
            "provider_free": not live,
            "passed": not failed,
            "failed_invariants": failed,
            "runtime": runtime,
            "model": None if not live else args.model,
            "reasoning_effort": None if not live else args.reasoning_effort,
            "configuration": config.model_dump(mode="json"),
            "physical_call_cap": PHYSICAL_CALL_LIMIT if live else 0,
            "physical_model_calls": physical_calls,
            "remaining_physical_calls": 0 if adapter is None else adapter.remaining_calls,
            "model_calls": (None if adapter is None else model_call_summary(adapter.records)),
            "expectations_digest": _expectations_digest(),
            "cases": result["cases"],
            "state_metrics": result["state_metrics"],
            "replay": result["replay"],
            "database": {"name": database, "retained": True},
            "artifacts": {
                "model_call_log": _optional_artifact(call_log),
                "model_response_log": _optional_artifact(response_log),
                "state_metrics": _artifact(run_dir / "state-metrics.json"),
                "portable_export": portable.model_dump(mode="json"),
                "database_dump": database_dump.model_dump(mode="json"),
            },
            "provider_calls": physical_calls,
            "live_llm_tests_run": live,
            "proof_boundary": {
                "proved": [
                    "The live model followed the eight State-only contrastive cases without repair."
                    if live and not failed
                    else "The runner and eight frozen cases execute provider-free.",
                    "Trusted admission persisted only bounded Object-local State entry deltas.",
                    "The canary wrote no Proposition, Memory commit, or Investigation.",
                ],
                "not_proved": [
                    "650-signal live-model quality",
                    "Periodic Learning Loop",
                    "Production cutover, deployment, or operation",
                    "Legacy Proposition migration",
                ],
            },
            "started_at": started_at,
            "finished_at": datetime.now(UTC),
        }
        digest = _json_digest(receipt)
        write_atomic_json(run_dir / "receipt.json", {**receipt, "receipt_digest": digest})
        target = receipt_path if not failed else run_dir / "failed-receipt.json"
        write_immutable_json(target, receipt, digest)
        print(
            json.dumps(
                {
                    "passed": not failed,
                    "failed_invariants": failed,
                    "physical_model_calls": physical_calls,
                    "receipt": str(target.resolve()),
                    "receipt_digest": digest,
                    "run_dir": str(run_dir.resolve()),
                    "database": database,
                },
                indent=2,
            )
        )
        return 0 if not failed else 1
    except Exception as error:
        if database is not None:
            with suppress(Exception):
                dump_postgres_database(f"postgresql:///{database}", run_dir / "database.dump")
        failure = {
            "schema_version": 1,
            "kind": KIND,
            "provider_free": not live,
            "passed": False,
            "failed_invariants": ["runner_exception"],
            "runtime": runtime,
            "physical_call_cap": PHYSICAL_CALL_LIMIT if live else 0,
            "physical_model_calls": 0 if adapter is None else len(adapter.records),
            "error_type": type(error).__name__,
            "error_message": str(error),
            "provider_diagnostics": (
                error.diagnostics if isinstance(error, CodexCliTimeout) else None
            ),
            "traceback": traceback.format_exc(),
            "database": {"name": database, "retained": database is not None},
            "provider_calls": 0 if adapter is None else len(adapter.records),
            "started_at": started_at,
            "failed_at": datetime.now(UTC),
        }
        write_atomic_json(run_dir / "failed-receipt.json", failure)
        print(json.dumps(failure, indent=2, default=str))
        return 1


def _execute(
    database_url: str,
    model: Any,
    config: SemanticExecutionConfig,
    *,
    stop_on_failure: bool,
) -> dict[str, object]:
    connect = _connect_factory(database_url)
    tenant = TenantId(KIND)
    viewer = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("state-only-normal-live-reviewer"),
        compartments=frozenset(),
        policy_version=1,
    )
    clock = FrozenClock(FROZEN_AT)
    ledger = EvidenceLedger(connect, clock=clock)
    registry = ObjectRegistry(connect, ledger, clock=clock)
    objects = _register_objects(registry, tenant)
    evidence = _register_evidence(ledger, registry, tenant, viewer, objects)
    retrieval = PostgresRetrieval(connect)
    loop = SemanticLoop(
        model,
        retrieval,
        retrieval,
        TrustedAdmission(ledger, registry),
        None,
        PostgresRunJournal(connect, clock=clock),
        object_state_store=PostgresObjectLocalStateStore(connect, clock=clock),
        search_replay_resolver=retrieval,
    )
    definitions = (
        (
            "current_project_status",
            (evidence["review"],),
            SemanticDisposition.COMPLETED_WITH_WRITES,
        ),
        (
            "late_older_status_no_change",
            (evidence["late_older"],),
            SemanticDisposition.COMPLETED_NO_CHANGE,
        ),
        (
            "weak_source_observations_no_change",
            (evidence["stale"], evidence["ambiguous"]),
            SemanticDisposition.COMPLETED_NO_CHANGE,
        ),
        (
            "explicit_source_correction",
            (evidence["correction"],),
            SemanticDisposition.COMPLETED_WITH_WRITES,
        ),
        (
            "explicit_requirement_without_dormant_spillover",
            (evidence["rule"],),
            SemanticDisposition.COMPLETED_WITH_WRITES,
        ),
        (
            "conflicting_attributed_perspectives",
            (evidence["sales"], evidence["support"]),
            SemanticDisposition.COMPLETED_NO_CHANGE,
        ),
        ("resolved_review", (evidence["closure"],), SemanticDisposition.COMPLETED_WITH_WRITES),
        (
            "source_description_no_change",
            (evidence["unchanged"],),
            SemanticDisposition.COMPLETED_NO_CHANGE,
        ),
    )
    cases: list[dict[str, object]] = []
    requests: list[SemanticRunRequest] = []
    failures: list[str] = []
    for name, trigger, expected in definitions:
        request = _state_only_request(retrieval, viewer, f"state-only-live-{name}", trigger, config)
        before = _state_metrics(connect, tenant)
        outcome = loop.run(request)
        after = _state_metrics(connect, tenant)
        case_failures = _case_failures(name, outcome, before, after)
        if outcome.disposition != expected:
            case_failures.insert(0, f"unexpected_disposition:{outcome.disposition.value}")
        if outcome.repairs != 0 or outcome.searches != 0 or outcome.semantic_calls != 1:
            case_failures.append("run_was_not_one_clean_no_search_call")
        cases.append(
            {
                "case": name,
                "expected_disposition": expected.value,
                "outcome": outcome.model_dump(mode="json"),
                "passed": not case_failures,
                "failed_invariants": case_failures,
            }
        )
        requests.append(request)
        failures.extend(f"{name}:{item}" for item in case_failures)
        if case_failures and stop_on_failure:
            break
    final = _state_metrics(connect, tenant)
    if len(cases) == len(definitions):
        failures.extend(_final_failures(final))
    else:
        failures.append("all_five_cases_completed")
    before_replay = _json_digest(final)
    replayed: list[bool] = []
    if not failures:
        for request in requests:
            replayed.append(loop.run(request).replayed)
    after_replay_metrics = _state_metrics(connect, tenant)
    after_replay = _json_digest(after_replay_metrics)
    replay = {
        "attempted": not failures,
        "all_outcomes_replayed": bool(replayed) and all(replayed),
        "snapshot_before": before_replay,
        "snapshot_after": after_replay,
        "matched": before_replay == after_replay,
    }
    if not failures and not (replay["all_outcomes_replayed"] and replay["matched"]):
        failures.append("completed_replay_is_exact")
    return {
        "cases": cases,
        "state_metrics": final,
        "replay": replay,
        "failed_invariants": failures,
    }


def _case_failures(
    name: str,
    outcome: SemanticRunOutcome,
    before: dict[str, object],
    after: dict[str, object],
) -> list[str]:
    failures: list[str] = []
    active = cast(list[dict[str, Any]], after["active_entries"])
    entries = cast(list[dict[str, Any]], after["entry_versions"])
    project = [item for item in active if item["object_name"] == "Project D9BE44"]
    requirement = [item for item in active if item["object_name"] == "CP-9 Requirement"]
    orion_versions = [item for item in entries if item["object_name"] == "Orion"]
    if name == "current_project_status":
        if len(project) != 1 or not _contains(project[0]["statement"], "project d9be44", "review"):
            failures.append("current_review_entry_missing")
    elif name in {"late_older_status_no_change", "weak_source_observations_no_change"}:
        if outcome.disposition != SemanticDisposition.COMPLETED_NO_CHANGE:
            failures.append("weak_temporal_evidence_was_not_no_change")
        if before["entry_versions"] != after["entry_versions"]:
            failures.append("weak_temporal_evidence_changed_state")
    elif name == "explicit_source_correction":
        if len(project) != 1 or not _contains(project[0]["statement"], "project d9be44", "blocked"):
            failures.append("explicit_source_correction_missing")
        revisions = [item for item in entries if item["operation"] == "revise"]
        if (
            len(revisions) != 1
            or revisions[0]["basis_evidence_ids"] != project[0]["basis_evidence_ids"]
        ):
            failures.append("explicit_source_correction_lineage_missing")
    elif name == "explicit_requirement_without_dormant_spillover":
        if len(requirement) != 1 or not _contains(
            requirement[0]["statement"], "cp-9", "aster", "requir", "emea"
        ):
            failures.append("requirement_entry_missing")
        if orion_versions:
            failures.append("dormant_orion_received_state")
    elif name == "conflicting_attributed_perspectives":
        if outcome.disposition != SemanticDisposition.COMPLETED_NO_CHANGE:
            failures.append("opinion_only_reports_were_not_no_change")
        if before["entry_versions"] != after["entry_versions"]:
            failures.append("opinion_only_reports_changed_state")
    elif name == "resolved_review":
        if project:
            failures.append("resolved_project_retained_current_state")
        closures = [item for item in entries if item["operation"] == "close"]
        if len(closures) != 1 or not _contains(
            closures[0]["close_reason"], "review", "complete", "no longer current"
        ):
            failures.append("exact_review_lineage_not_closed")
    elif name == "source_description_no_change":
        if outcome.disposition != SemanticDisposition.COMPLETED_NO_CHANGE:
            failures.append("source_boilerplate_was_not_no_change")
        if before["entry_versions"] != after["entry_versions"]:
            failures.append("source_boilerplate_changed_state")
    return failures


def _final_failures(metrics: dict[str, object]) -> list[str]:
    failures: list[str] = []
    expected_operations = {"add": 2, "close": 1, "revise": 1}
    if metrics["state_operations"] != expected_operations:
        failures.append("exact_state_lifecycle")
    if metrics["final_active_entries"] != 1 or metrics["maximum_active_per_scope"] != 1:
        failures.append("bounded_final_current_state")
    if any(metrics[key] != 0 for key in ("propositions", "memory_commits", "investigations")):
        failures.append("zero_legacy_or_investigation_writes")
    if metrics["source_descriptions_in_evidence"] != 0:
        failures.append("source_description_outside_evidence")
    if metrics["semantic_runs"] != 8 or metrics["semantic_attempts"] != 8:
        failures.append("eight_exact_semantic_runs")
    return failures


def _state_metrics(connect: ConnectionFactory, tenant: TenantId) -> dict[str, object]:
    with connect() as connection:
        entry_rows = connection.execute(
            """
            SELECT object.canonical_name, entry.operation, entry.statement, entry.close_reason,
                   entry.basis_evidence_ids
            FROM semantic_runs.object_local_state_entry_versions AS entry
            JOIN objects.objects AS object
              ON object.tenant_id = entry.tenant_id AND object.object_id = entry.object_id
            WHERE entry.tenant_id = %s
            ORDER BY entry.created_at, entry.entry_version_id
            """,
            (str(tenant),),
        ).fetchall()
        active_rows = connection.execute(
            """
            WITH latest AS (
                SELECT DISTINCT ON (tenant_id, object_id, access_scope_digest)
                       tenant_id, object_id, active_entry_version_ids
                FROM semantic_runs.object_local_state_effects
                WHERE tenant_id = %s
                ORDER BY tenant_id, object_id, access_scope_digest, state_version DESC
            )
            SELECT object.canonical_name, entry.statement, entry.basis_evidence_ids
            FROM latest
            JOIN objects.objects AS object
              ON object.tenant_id = latest.tenant_id AND object.object_id = latest.object_id
            CROSS JOIN LATERAL unnest(latest.active_entry_version_ids) AS active(entry_version_id)
            JOIN semantic_runs.object_local_state_entry_versions AS entry
              ON entry.tenant_id = latest.tenant_id
             AND entry.entry_version_id = active.entry_version_id
            ORDER BY object.canonical_name, entry.entry_version_id
            """,
            (str(tenant),),
        ).fetchall()
        operation_rows = connection.execute(
            """
            SELECT operation, count(*)
            FROM semantic_runs.object_local_state_entry_versions
            WHERE tenant_id = %s GROUP BY operation ORDER BY operation
            """,
            (str(tenant),),
        ).fetchall()
        counts = connection.execute(
            """
            SELECT
              (SELECT count(*) FROM memory.propositions WHERE tenant_id = %s),
              (SELECT count(*) FROM memory.memory_commits WHERE tenant_id = %s),
              (SELECT count(*) FROM semantic_runs.investigations WHERE tenant_id = %s),
              (SELECT count(*) FROM semantic_runs.runs WHERE tenant_id = %s),
              (SELECT count(*) FROM semantic_runs.attempts WHERE tenant_id = %s),
              (SELECT count(*) FROM evidence.items WHERE tenant_id = %s AND content LIKE %s)
            """,
            (str(tenant),) * 6 + (f"%{SOURCE_DESCRIPTION}%",),
        ).fetchone()
    assert counts is not None
    entry_versions = [
        {
            "object_name": row[0],
            "operation": row[1],
            "statement": row[2],
            "close_reason": row[3],
            "basis_evidence_ids": list(row[4]),
        }
        for row in entry_rows
    ]
    active_entries = [
        {
            "object_name": row[0],
            "statement": row[1],
            "basis_evidence_ids": list(row[2]),
        }
        for row in active_rows
    ]
    active_per_object: dict[str, int] = {}
    for entry in active_entries:
        name = str(entry["object_name"])
        active_per_object[name] = active_per_object.get(name, 0) + 1
    return {
        "entry_versions": entry_versions,
        "active_entries": active_entries,
        "state_operations": {str(row[0]): int(row[1]) for row in operation_rows},
        "final_active_entries": len(active_entries),
        "maximum_active_per_scope": max(active_per_object.values(), default=0),
        "propositions": int(counts[0]),
        "memory_commits": int(counts[1]),
        "investigations": int(counts[2]),
        "semantic_runs": int(counts[3]),
        "semantic_attempts": int(counts[4]),
        "source_descriptions_in_evidence": int(counts[5]),
        "canonical_counts": canonical_table_counts(connect, tenant),
        "tenant_counts": tenant_table_counts(connect, tenant),
    }


def _state_only_request(
    retrieval: PostgresRetrieval,
    viewer: PrincipalContext,
    run_id: str,
    evidence: tuple[Evidence, ...],
    config: SemanticExecutionConfig,
) -> SemanticRunRequest:
    context = retrieval.bootstrap(
        viewer.tenant_id,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId(run_id),
            trigger_evidence_ids=tuple(item.evidence_id for item in evidence),
        ),
    )
    return SemanticRunRequest(
        tenant_id=viewer.tenant_id,
        semantic_run_id=RunId(run_id),
        principal=viewer,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.OBJECT_STATE}),
        context=context.model_copy(
            update={
                "current_propositions": (),
                "historical_predecessors": (),
                "directly_affected_propositions": (),
            }
        ),
        config=config,
    )


def _register_objects(registry: ObjectRegistry, tenant: TenantId) -> dict[str, Object]:
    definitions = (
        ("project", "Project D9BE44", ObjectKind.PROJECT),
        ("requirement", "CP-9 Requirement", ObjectKind.OTHER),
        ("orion", "Orion", ObjectKind.PROJECT),
        ("aster", "Aster", ObjectKind.SYSTEM),
        ("sales", "Sales", ObjectKind.ORGANIZATION),
        ("support", "Support", ObjectKind.ORGANIZATION),
    )
    return {
        key: registry.register(
            RegisterObjectRequest(tenant_id=tenant, kind=kind, canonical_name=name),
            f"state-only-live-object-{key}",
        ).object
        for key, name, kind in definitions
    }


def _register_evidence(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    tenant: TenantId,
    viewer: PrincipalContext,
    objects: dict[str, Object],
) -> dict[str, Evidence]:
    review_time = FROZEN_AT - timedelta(days=3)
    review = _commit_evidence(
        ledger,
        tenant,
        "state-only-project-status",
        "status",
        "Project D9BE44 is in review.",
        attributes=(("native_signal_type", "monitoring.event.text"),),
        capability=RevisionCapability.PATCH_PREDECESSOR_CHAIN,
        revision_order=1,
        source_created_at=review_time,
        source_updated_at=review_time,
    )
    _bind(registry, review, (objects["project"],), viewer)
    late_older = _commit_evidence(
        ledger,
        tenant,
        "state-only-late-archive",
        "old-status",
        "A late-arriving older record says Project D9BE44 is queued.",
        source_created_at=review_time - timedelta(days=10),
        source_updated_at=review_time - timedelta(days=10),
    )
    stale = _commit_evidence(
        ledger,
        tenant,
        "state-only-stale-replica",
        "status",
        "A stale replica says Project D9BE44 is watching.",
        source_created_at=review_time + timedelta(days=1),
        source_updated_at=review_time + timedelta(days=1),
        attributes=(("quality.stale_replica", "true"),),
    )
    ambiguous = _commit_evidence(
        ledger,
        tenant,
        "state-only-ambiguous-export",
        "status",
        "Project D9BE44 may be complete, but its event timestamp is ambiguous.",
        source_created_at=review_time + timedelta(days=1),
        source_updated_at=review_time + timedelta(days=1),
        attributes=(("quality.ambiguous_event_time", "true"),),
    )
    for item in (late_older, stale, ambiguous):
        _bind(registry, item, (objects["project"],), viewer)
    correction = _commit_evidence(
        ledger,
        tenant,
        "state-only-project-status",
        "status",
        "Project D9BE44 corrects its current status to blocked.",
        attributes=(("native_signal_type", "monitoring.event.text"),),
        capability=RevisionCapability.PATCH_PREDECESSOR_CHAIN,
        revision="r2",
        predecessor_revision="r1",
        revision_order=2,
        source_created_at=review_time + timedelta(days=2),
        source_updated_at=review_time + timedelta(days=2),
    )
    _bind(registry, correction, (objects["project"],), viewer)
    rule = _commit_evidence(
        ledger,
        tenant,
        "state-only-requirement-source",
        "cp-9",
        (
            "CP-9 Requirement states CP-9 requires Aster recovery certification before EMEA "
            "expansion; Orion has not begun EMEA expansion."
        ),
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
        source_created_at=review_time + timedelta(days=2),
        source_updated_at=review_time + timedelta(days=2),
    )
    _bind(
        registry,
        rule,
        (objects["requirement"], objects["aster"], objects["orion"]),
        viewer,
    )
    sales = _commit_evidence(
        ledger,
        tenant,
        "state-only-sales-view",
        "churn",
        "Sales attributes Q2 churn for Project D9BE44 to pricing.",
        attributes=(("native_signal_type", "team_chat.events_api.message.event.text"),),
        source_created_at=review_time + timedelta(days=2),
        source_updated_at=review_time + timedelta(days=2),
    )
    support = _commit_evidence(
        ledger,
        tenant,
        "state-only-support-view",
        "churn",
        "Support attributes Q2 churn for Project D9BE44 to onboarding failures.",
        attributes=(("native_signal_type", "team_chat.events_api.message.event.text"),),
        source_created_at=review_time + timedelta(days=2),
        source_updated_at=review_time + timedelta(days=2),
    )
    _bind(registry, sales, (objects["sales"], objects["project"]), viewer)
    _bind(registry, support, (objects["support"], objects["project"]), viewer)
    closure = _commit_evidence(
        ledger,
        tenant,
        "state-only-project-status",
        "review-closed",
        (
            "Project D9BE44 is no longer blocked; its review is complete and the blocked review "
            "status is no longer current."
        ),
        attributes=(("native_signal_type", "monitoring.event.text"),),
        capability=RevisionCapability.PATCH_PREDECESSOR_CHAIN,
        revision_order=1,
        source_created_at=FROZEN_AT,
        source_updated_at=FROZEN_AT,
    )
    _bind(registry, closure, (objects["project"],), viewer)
    source_id = SourceInstanceId("ledger-state-only-live")
    ledger.register_source(
        SourceDescriptor(
            source_instance_id=source_id,
            tenant_id=tenant,
            descriptor_version=1,
            source_type="Ledger export",
            semantic_role="Finance observation source",
            authority_notes=SOURCE_DESCRIPTION,
            freshness_notes="Frozen live-canary source.",
            revision_capability=RevisionCapability.IMMUTABLE_EVENT,
        )
    )
    unchanged = ledger.append(
        EvidenceCandidate(
            tenant_id=tenant,
            source_instance_id=source_id,
            source_item_key="unchanged-project",
            revision_key="r1",
            kind=EvidenceKind.EVENT,
            content="Project D9BE44 remains unchanged.",
            source_created_at=FROZEN_AT,
            source_updated_at=FROZEN_AT,
            source_locator="synthetic://ledger-state-only-live/unchanged-project",
            access=AccessLabel(tenant_id=tenant),
        ),
        "state-only-live-source-evidence",
    ).evidence
    _bind(registry, unchanged, (objects["project"],), viewer)
    return {
        "review": review,
        "late_older": late_older,
        "stale": stale,
        "ambiguous": ambiguous,
        "correction": correction,
        "rule": rule,
        "sales": sales,
        "support": support,
        "closure": closure,
        "unchanged": unchanged,
    }


def _commit_evidence(
    ledger: EvidenceLedger,
    tenant: TenantId,
    source: str,
    item: str,
    content: str,
    *,
    capability: RevisionCapability = RevisionCapability.IMMUTABLE_EVENT,
    revision: str = "r1",
    predecessor_revision: str | None = None,
    revision_order: int | None = None,
    source_created_at: datetime | None = None,
    source_updated_at: datetime | None = None,
    attributes: tuple[tuple[str, str], ...] = (),
) -> Evidence:
    source_id = SourceInstanceId(source)
    ledger.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id=source_id,
            descriptor_version=1,
            source_type="synthetic",
            semantic_role="operational record",
            authority_notes="Authoritative only for this frozen synthetic observation.",
            freshness_notes="Frozen at the canary timestamp.",
            revision_capability=capability,
        )
    )
    return ledger.append(
        EvidenceCandidate(
            tenant_id=tenant,
            source_instance_id=source_id,
            source_item_key=item,
            revision_key=revision,
            predecessor_revision_key=predecessor_revision,
            revision_order=revision_order,
            kind=EvidenceKind.TICKET,
            content=content,
            source_created_at=source_created_at,
            source_updated_at=source_updated_at,
            source_locator=f"synthetic://{source}/{item}/{revision}",
            access=AccessLabel(tenant_id=tenant),
            attributes=attributes,
        ),
        f"state-only-live-evidence-{source}-{item}-{revision}",
    ).evidence


def _bind(
    registry: ObjectRegistry,
    evidence: Evidence,
    objects: tuple[Object, ...],
    viewer: PrincipalContext,
) -> None:
    for index, object_record in enumerate(objects):
        start = evidence.candidate.content.index(object_record.canonical_name)
        registry.bind(
            BindEvidenceRequest(
                tenant_id=evidence.candidate.tenant_id,
                evidence_id=evidence.evidence_id,
                mention=Mention(
                    text=object_record.canonical_name,
                    start=start,
                    end=start + len(object_record.canonical_name),
                ),
                resolver_version="exact-v1",
                principal=viewer,
            ),
            f"state-only-live-bind-{evidence.evidence_id}-{index}",
        )


def _connect_factory(database_url: str) -> ConnectionFactory:
    def connect() -> Connection[Any]:
        return psycopg.connect(database_url)

    return connect


def _create_database() -> tuple[str, str]:
    database = f"fyralis_state_only_live_{uuid.uuid4().hex[:12]}"
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    database_url = f"postgresql:///{database}"
    with psycopg.connect(database_url) as connection:
        apply_migrations(connection)
    return database, database_url


def _contains(value: object, *terms: str) -> bool:
    text = "" if value is None else str(value).casefold()
    return all(term in text for term in terms)


def _expectations_digest() -> str:
    return _json_digest(
        {
            "cases": CASE_NAMES,
            "physical_call_limit": PHYSICAL_CALL_LIMIT,
            "repair_limit": 0,
            "expected_operations": {"add": 2, "close": 1, "revise": 1},
            "final_active_entries": 1,
            "maximum_active_per_scope": 1,
        }
    )


def _validate_preflight(path: Path, runtime_digest: str) -> None:
    value = json.loads(path.read_text(encoding="utf-8"))
    checks = (
        value.get("provider_free") is True,
        value.get("passed") is True,
        value.get("provider_calls") == 0,
        value.get("expectations_digest") == _expectations_digest(),
        value.get("runtime", {}).get("runtime_digest") == runtime_digest,
    )
    if not all(checks):
        raise RuntimeError(
            "live State-only canary requires a matching passing provider-free preflight"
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
    files.append(ROOT / "src" / "fyralis" / "evidence" / "signal_types.md")
    files.append(ROOT / "scripts" / "run_state_first_longitudinal_assay.py")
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
    status = subprocess.run(
        ("git", "status", "--porcelain"),
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    dirty = [line for line in status if not line[3:].startswith("artifacts/evaluation/")]
    return {
        "runtime_digest": _runtime_digest(),
        "git_commit": commit,
        "git_dirty": bool(dirty),
        "git_dirty_paths": dirty,
        "python_version": platform.python_version(),
    }


def _append_jsonl(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(value, sort_keys=True, default=str) + "\n")
        stream.flush()


def _json_digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()
    ).hexdigest()


def _artifact(path: Path) -> dict[str, object]:
    return {"path": str(path.resolve()), "sha256": file_digest(path)}


def _optional_artifact(path: Path) -> dict[str, object] | None:
    return None if not path.exists() else _artifact(path)


if __name__ == "__main__":
    raise SystemExit(main())
