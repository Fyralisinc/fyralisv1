"""Run ten 20-signal assimilation batches through one explicitly authorized live model.

The assay uses only open synthetic Evidence, a disposable PostgreSQL database, and a hard physical
call limit derived from the per-batch Search and finalization budgets. Search and repair remain
enabled. This is a bounded live-quality assay, not provider selection, activation, deployment, or
production evidence.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import psycopg
from psycopg import sql

from fyralis.app import compose_runtime
from fyralis.evaluation import EvaluationOnlyModelAdapter
from fyralis.evidence import (
    EvidenceCandidate,
    EvidenceKind,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import (
    AccessLabel,
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
    SystemClock,
    TenantId,
)
from fyralis.objects import (
    BindEvidenceRequest,
    Mention,
    ObjectKind,
    RegisterObjectRequest,
)
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import RunCapability, SemanticExecutionConfig, TriggerSemanticDisposition
from fyralis.workflows import AssimilationBatchWorkResult
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]
BATCH_COUNT = 10
BATCH_SIZE = 20
SIGNAL_COUNT = BATCH_COUNT * BATCH_SIZE
MAX_SEARCH_ROUNDS = 2
MAX_PROTOCOL_CORRECTIONS = 1
MAX_SEMANTIC_REPAIRS = 1
SEARCH_MAX_RESULTS = 5
SEARCH_MAX_CHARACTERS = 5_000
MAX_CALLS_PER_BATCH = MAX_SEARCH_ROUNDS + 1 + MAX_PROTOCOL_CORRECTIONS + MAX_SEMANTIC_REPAIRS
PHYSICAL_CALL_LIMIT = BATCH_COUNT * MAX_CALLS_PER_BATCH
TENANT = TenantId("open-synthetic-live-batching-10x20")
SOURCE = SourceInstanceId("synthetic-deployment-registry")
RUNTIME_FILES = (
    "migrations/workflow_assimilation/002_batches.sql",
    "src/fyralis/app/compose.py",
    "src/fyralis/providers/codex_cli.py",
    "src/fyralis/retrieval/postgres.py",
    "src/fyralis/semantic_loop/admission.py",
    "src/fyralis/semantic_loop/prompts.py",
    "src/fyralis/semantic_loop/runtime.py",
    "src/fyralis/semantic_loop/types.py",
    "src/fyralis/workflows/batch_store.py",
    "src/fyralis/workflows/batching.py",
    "src/fyralis/workflows/ingest.py",
    "scripts/run_live_batching_10x20.py",
)


def _runtime_digest() -> str:
    digest = hashlib.sha256()
    for relative in RUNTIME_FILES:
        digest.update(relative.encode())
        digest.update(b"\0")
        digest.update((ROOT / relative).read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _git_head() -> str:
    return subprocess.run(
        ("git", "rev-parse", "HEAD"),
        cwd=ROOT,
        capture_output=True,
        check=True,
        text=True,
    ).stdout.strip()


def _register_source(application: Any) -> None:
    application.evidence.register_source(
        SourceDescriptor(
            tenant_id=TENANT,
            source_instance_id=SOURCE,
            descriptor_version=1,
            source_type="open_synthetic_record",
            semantic_role="independent project deployment-status facts",
            authority_notes="Authoritative only inside this open synthetic live batching assay.",
            freshness_notes="Generated immediately before the bounded live run.",
            revision_capability=RevisionCapability.IMMUTABLE_EVENT,
        )
    )


def _append_signals(application: Any, principal: PrincipalContext) -> tuple[str, ...]:
    evidence_ids: list[str] = []
    for index in range(SIGNAL_COUNT):
        batch_ordinal = index // BATCH_SIZE + 1
        member_ordinal = index % BATCH_SIZE + 1
        signal_id = f"B{batch_ordinal:02d}-S{member_ordinal:02d}"
        object_name = f"Project {signal_id}"
        application.objects.register(
            RegisterObjectRequest(
                tenant_id=TENANT,
                kind=ObjectKind.PROJECT,
                canonical_name=object_name,
            ),
            f"live-batching-register-{signal_id}",
        )
        content = (
            f"Authoritative deployment record {signal_id}: {object_name} currently has deployment "
            "status active."
        )
        evidence = application.evidence.append(
            EvidenceCandidate(
                tenant_id=TENANT,
                source_instance_id=SOURCE,
                source_item_key=signal_id,
                revision_key="r1",
                kind=EvidenceKind.EVENT,
                content=content,
                source_locator=f"synthetic://live-batching-10x20/{signal_id}",
                access=AccessLabel(tenant_id=TENANT),
            ),
            f"live-batching-append-{signal_id}",
        ).evidence
        start = content.index(object_name)
        application.objects.bind(
            BindEvidenceRequest(
                tenant_id=TENANT,
                evidence_id=evidence.evidence_id,
                mention=Mention(
                    text=object_name,
                    start=start,
                    end=start + len(object_name),
                ),
                resolver_version="exact-v1",
                principal=principal,
            ),
            f"live-batching-bind-{signal_id}",
        )
        evidence_ids.append(str(evidence.evidence_id))
    return tuple(evidence_ids)


def _batch_summary(
    ordinal: int,
    result: AssimilationBatchWorkResult,
    expected_members: tuple[str, ...],
) -> dict[str, Any]:
    outcome = result.batch.terminal_outcome
    contributed = 0
    accounting = 0
    created = 0
    semantic_calls = 0
    searches = 0
    repairs = 0
    disposition = None
    error_code = result.batch.last_error_code
    if outcome is not None:
        accounting = len(outcome.trigger_accounting)
        contributed = sum(
            item.disposition == TriggerSemanticDisposition.CONTRIBUTED
            for item in outcome.trigger_accounting
        )
        created = (
            0
            if outcome.memory_commit is None
            else len(outcome.memory_commit.created_proposition_ids)
        )
        semantic_calls = outcome.semantic_calls
        searches = outcome.searches
        repairs = outcome.repairs
        disposition = outcome.disposition.value
        error_code = outcome.error_code or error_code
    observed_members = tuple(str(item.evidence_id) for item in result.batch.members)
    return {
        "ordinal": ordinal,
        "batch_id": result.batch.batch_id,
        "status": result.batch.status.value,
        "acknowledged": result.acknowledged,
        "target_size": result.batch.target_size,
        "member_count": len(result.batch.members),
        "member_order_matches_expected": observed_members == expected_members,
        "disposition": disposition,
        "semantic_calls": semantic_calls,
        "searches": searches,
        "repairs": repairs,
        "trigger_accounting_count": accounting,
        "contributed_trigger_count": contributed,
        "created_proposition_count": created,
        "error_code": error_code,
    }


def _database_counts(connect: Any) -> dict[str, Any]:
    queries = {
        "durable_batches": (
            "SELECT count(*) FROM workflow_assimilation.batches WHERE tenant_id = %s"
        ),
        "batch_members": (
            "SELECT count(*) FROM workflow_assimilation.batch_members WHERE tenant_id = %s"
        ),
        "batch_attempts": (
            "SELECT count(*) FROM workflow_assimilation.batch_attempts WHERE tenant_id = %s"
        ),
        "semantic_runs": "SELECT count(*) FROM semantic_runs.runs WHERE tenant_id = %s",
        "semantic_attempts": "SELECT count(*) FROM semantic_runs.attempts WHERE tenant_id = %s",
        "memory_commits": "SELECT count(*) FROM memory.memory_commits WHERE tenant_id = %s",
        "propositions": "SELECT count(*) FROM memory.propositions WHERE tenant_id = %s",
    }
    with connect() as connection:
        counts: dict[str, Any] = {
            name: int(connection.execute(query, (str(TENANT),)).fetchone()[0])
            for name, query in queries.items()
        }
        counts["batch_statuses"] = {
            str(status): int(count)
            for status, count in connection.execute(
                """
                SELECT status, count(*) FROM workflow_assimilation.batches
                WHERE tenant_id = %s GROUP BY status ORDER BY status
                """,
                (str(TENANT),),
            ).fetchall()
        }
        counts["outbox_statuses"] = {
            str(status): int(count)
            for status, count in connection.execute(
                """
                SELECT status, count(*) FROM evidence.route_outbox
                WHERE tenant_id = %s GROUP BY status ORDER BY status
                """,
                (str(TENANT),),
            ).fetchall()
        }
    return counts


def _database_audit(connect: Any) -> dict[str, Any]:
    with connect() as connection:
        proposition_rows = connection.execute(
            """
            SELECT
                commit.semantic_version,
                proposition.proposition_id,
                proposition.meaning,
                proposition.proposition_version,
                proposition.created_by_run,
                COALESCE(
                    array_agg(DISTINCT object.canonical_name)
                        FILTER (WHERE object.canonical_name IS NOT NULL),
                    '{}'::text[]
                ) AS object_names,
                COALESCE(
                    array_agg(DISTINCT evidence.source_item_key)
                        FILTER (WHERE link.role = 'basis'),
                    '{}'::text[]
                ) AS basis_signal_ids,
                COALESCE(
                    array_agg(DISTINCT link.evidence_id)
                        FILTER (WHERE link.role = 'basis'),
                    '{}'::text[]
                ) AS basis_evidence_ids,
                count(DISTINCT link.evidence_id)
                    FILTER (WHERE link.role = 'corroborates') AS corroborating_evidence_count,
                NOT EXISTS (
                    SELECT 1 FROM memory.proposition_links lifecycle
                    WHERE lifecycle.tenant_id = proposition.tenant_id
                      AND lifecycle.predecessor_id = proposition.proposition_id
                ) AND NOT EXISTS (
                    SELECT 1 FROM memory.proposition_retirements retirement
                    WHERE retirement.tenant_id = proposition.tenant_id
                      AND retirement.proposition_id = proposition.proposition_id
                ) AS is_current
            FROM memory.propositions proposition
            JOIN memory.memory_commits commit
              ON commit.tenant_id = proposition.tenant_id
             AND commit.semantic_run_id = proposition.created_by_run
            LEFT JOIN memory.proposition_objects object_link
              ON object_link.tenant_id = proposition.tenant_id
             AND object_link.proposition_id = proposition.proposition_id
            LEFT JOIN objects.objects object
              ON object.tenant_id = object_link.tenant_id
             AND object.object_id = object_link.object_id
            LEFT JOIN memory.proposition_evidence link
              ON link.tenant_id = proposition.tenant_id
             AND link.proposition_id = proposition.proposition_id
            LEFT JOIN evidence.items evidence
              ON evidence.tenant_id = link.tenant_id
             AND evidence.evidence_id = link.evidence_id
            WHERE proposition.tenant_id = %s
            GROUP BY
                commit.semantic_version,
                proposition.tenant_id,
                proposition.proposition_id
            ORDER BY commit.semantic_version, proposition.proposition_id
            """,
            (str(TENANT),),
        ).fetchall()
        action_rows = connection.execute(
            """
            SELECT
                commit.semantic_version,
                commit.commit_id,
                commit.semantic_run_id,
                action.ordinal,
                action.edit_kind,
                action.target_proposition_id,
                action.created_proposition_id
            FROM memory.memory_commits commit
            JOIN memory.memory_commit_actions action
              ON action.tenant_id = commit.tenant_id
             AND action.commit_id = commit.commit_id
            WHERE commit.tenant_id = %s
            ORDER BY commit.semantic_version, action.ordinal
            """,
            (str(TENANT),),
        ).fetchall()
        search_rows = connection.execute(
            """
            SELECT
                commit.semantic_version,
                run.semantic_run_id,
                run.visible_handles,
                search.search_ordinal,
                search.attempt_number,
                search.request_json,
                search.result_summary,
                (
                    SELECT attempt.response_json
                    FROM semantic_runs.attempts attempt
                    WHERE attempt.tenant_id = run.tenant_id
                      AND attempt.semantic_run_id = run.semantic_run_id
                      AND attempt.status = 'completed'
                      AND attempt.response_json->'finalization' <> 'null'::jsonb
                    ORDER BY attempt.attempt_number DESC
                    LIMIT 1
                ) AS final_response
            FROM semantic_runs.runs run
            JOIN memory.memory_commits commit
              ON commit.tenant_id = run.tenant_id
             AND commit.semantic_run_id = run.semantic_run_id
            JOIN semantic_runs.searches search
              ON search.tenant_id = run.tenant_id
             AND search.semantic_run_id = run.semantic_run_id
            WHERE run.tenant_id = %s
            ORDER BY commit.semantic_version, search.search_ordinal
            """,
            (str(TENANT),),
        ).fetchall()
        lifecycle_counts = {
            "supersession_links": int(
                connection.execute(
                    "SELECT count(*) FROM memory.proposition_links WHERE tenant_id = %s",
                    (str(TENANT),),
                ).fetchone()[0]
            ),
            "retirements": int(
                connection.execute(
                    "SELECT count(*) FROM memory.proposition_retirements WHERE tenant_id = %s",
                    (str(TENANT),),
                ).fetchone()[0]
            ),
        }
    propositions: list[dict[str, Any]] = [
        {
            "batch_ordinal": int(row[0]),
            "proposition_id": str(row[1]),
            "meaning": str(row[2]),
            "proposition_version": int(row[3]),
            "created_by_run": str(row[4]),
            "object_names": [str(item) for item in row[5]],
            "basis_signal_ids": [str(item) for item in row[6]],
            "basis_evidence_ids": [str(item) for item in row[7]],
            "corroborating_evidence_count": int(row[8]),
            "is_current": bool(row[9]),
        }
        for row in proposition_rows
    ]
    actions: list[dict[str, Any]] = [
        {
            "batch_ordinal": int(row[0]),
            "commit_id": str(row[1]),
            "semantic_run_id": str(row[2]),
            "ordinal": int(row[3]),
            "edit_kind": str(row[4]),
            "target_proposition_id": None if row[5] is None else str(row[5]),
            "created_proposition_id": None if row[6] is None else str(row[6]),
        }
        for row in action_rows
    ]
    searches = [_search_audit_row(row) for row in search_rows]
    violations = _semantic_audit_violations(propositions, actions, lifecycle_counts)
    return {
        "summary": {
            "proposition_count": len(propositions),
            "action_count": len(actions),
            "remember_action_count": sum(action["edit_kind"] == "remember" for action in actions),
            "current_proposition_count": sum(
                proposition["is_current"] for proposition in propositions
            ),
            "distinct_basis_signal_count": len(
                {
                    signal
                    for proposition in propositions
                    for signal in proposition["basis_signal_ids"]
                }
            ),
            "search_count": len(searches),
            "searches_with_new_handles": sum(bool(search["new_handles"]) for search in searches),
            "searches_with_new_handles_referenced_by_finalization": sum(
                bool(search["new_handles_referenced_by_finalization"]) for search in searches
            ),
            **lifecycle_counts,
        },
        "search_utility_interpretation": (
            "A Search with no new handle referenced by finalization may still have supplied "
            "negative or coverage information; this receipt does not label it useless."
        ),
        "violations": violations,
        "propositions": propositions,
        "actions": actions,
        "searches": searches,
    }


def _search_audit_row(row: tuple[object, ...]) -> dict[str, Any]:
    initial_handles = {str(item) for item in cast(list[object], row[2])}
    request = cast(dict[str, Any], row[5])
    summary = cast(dict[str, Any], row[6])
    returned_handles = {
        str(handle)
        for key in (
            "evidence_handles",
            "object_handles",
            "proposition_handles",
            "source_handles",
            "counterevidence_handles",
        )
        for handle in summary.get(key, [])
    }
    new_handles = sorted(returned_handles - initial_handles)
    final_response = row[7]
    rendered_final = "" if final_response is None else json.dumps(final_response, sort_keys=True)
    referenced = [
        handle for handle in new_handles if handle.split(":", maxsplit=1)[-1] in rendered_final
    ]
    information_needs = list(summary.get("information_needs", []))
    return {
        "batch_ordinal": int(cast(Any, row[0])),
        "semantic_run_id": str(row[1]),
        "search_ordinal": int(cast(Any, row[3])),
        "attempt_number": int(cast(Any, row[4])),
        "questions": [str(item) for item in request.get("questions", [])],
        "budget": request.get("budget"),
        "result_count": int(summary.get("result_count", 0)),
        "returned_handle_count": len(returned_handles),
        "new_handles": new_handles,
        "new_handles_referenced_by_finalization": referenced,
        "relevant_handle_count": len(
            {
                str(handle)
                for need in information_needs
                for handle in need.get("relevant_handles", [])
            }
        ),
        "coverage": summary.get("coverage"),
        "utility_classification": (
            "direct_finalization_reference" if referenced else "context_or_coverage_only"
        ),
    }


def _semantic_audit_violations(
    propositions: list[dict[str, Any]],
    actions: list[dict[str, Any]],
    lifecycle_counts: dict[str, int],
) -> list[str]:
    violations: list[str] = []
    expected_signals = {
        f"B{batch:02d}-S{member:02d}"
        for batch in range(1, BATCH_COUNT + 1)
        for member in range(1, BATCH_SIZE + 1)
    }
    observed_signals: list[str] = []
    proposition_ids = {item["proposition_id"] for item in propositions}
    for proposition in propositions:
        proposition_id = proposition["proposition_id"]
        objects = proposition["object_names"]
        signals = proposition["basis_signal_ids"]
        if len(objects) != 1:
            violations.append(f"proposition {proposition_id} has {len(objects)} Objects")
        if len(signals) != 1:
            violations.append(f"proposition {proposition_id} has {len(signals)} basis signals")
            continue
        signal = signals[0]
        observed_signals.append(signal)
        expected_object = f"Project {signal}"
        if objects != [expected_object]:
            violations.append(
                f"proposition {proposition_id} Object mismatch: expected {expected_object!r}, "
                f"observed {objects!r}"
            )
        normalized_meaning = " ".join(proposition["meaning"].casefold().split())
        if expected_object.casefold() not in normalized_meaning:
            violations.append(f"proposition {proposition_id} omits its Project name")
        if "deployment status" not in normalized_meaning or "active" not in normalized_meaning:
            violations.append(f"proposition {proposition_id} loses active deployment status")
        if not proposition["is_current"]:
            violations.append(f"proposition {proposition_id} is not current")
        if proposition["proposition_version"] != 1:
            violations.append(f"proposition {proposition_id} is not version 1")
        if proposition["corroborating_evidence_count"] != 0:
            violations.append(f"proposition {proposition_id} has unexpected corroboration")
    if set(observed_signals) != expected_signals:
        missing = sorted(expected_signals - set(observed_signals))
        unexpected = sorted(set(observed_signals) - expected_signals)
        violations.append(
            f"basis signal coverage mismatch: missing={missing}, unexpected={unexpected}"
        )
    if len(observed_signals) != len(set(observed_signals)):
        violations.append("one or more synthetic signals support multiple Propositions")
    for action in actions:
        if action["edit_kind"] != "remember":
            violations.append(
                f"batch {action['batch_ordinal']} action {action['ordinal']} is "
                f"{action['edit_kind']}, not remember"
            )
        if action["target_proposition_id"] is not None:
            violations.append(
                f"batch {action['batch_ordinal']} action {action['ordinal']} has a target"
            )
        if action["created_proposition_id"] not in proposition_ids:
            violations.append(
                f"batch {action['batch_ordinal']} action {action['ordinal']} lacks its created "
                "Proposition"
            )
    created_by_actions = {
        action["created_proposition_id"]
        for action in actions
        if action["created_proposition_id"] is not None
    }
    if created_by_actions != proposition_ids:
        violations.append("remember actions do not cover exactly the created Propositions")
    for batch in range(1, BATCH_COUNT + 1):
        ordinals = [action["ordinal"] for action in actions if action["batch_ordinal"] == batch]
        if ordinals != list(range(BATCH_SIZE)):
            violations.append(f"batch {batch} action ordinals are not 0..{BATCH_SIZE - 1}")
    if lifecycle_counts["supersession_links"] != 0:
        violations.append("synthetic run unexpectedly created supersession links")
    if lifecycle_counts["retirements"] != 0:
        violations.append("synthetic run unexpectedly retired Propositions")
    return violations


def _run_assay(
    provider: EvaluationOnlyModelAdapter,
    config: SemanticExecutionConfig,
) -> dict[str, Any]:
    database = f"fyralis_live_batching_{uuid.uuid4().hex[:12]}"
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    database_url = f"postgresql:///{database}"
    try:
        with psycopg.connect(database_url) as connection:
            apply_migrations(connection)

        def connect() -> psycopg.Connection[tuple[object, ...]]:
            return psycopg.connect(database_url)

        principal = PrincipalContext(
            tenant_id=TENANT,
            principal_id=PrincipalId("live-batching-10x20-worker"),
            policy_version=1,
        )
        application = compose_runtime(
            connect,
            provider,
            clock=SystemClock(),
            semantic_config=config,
            workflow_max_attempts=1,
            assimilation_batch_size=BATCH_SIZE,
            normal_write_capabilities=frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
        )
        _register_source(application)
        evidence_ids = _append_signals(application, principal)
        summaries: list[dict[str, Any]] = []
        for batch_index in range(BATCH_COUNT):
            results = application.assimilation.run_once(
                TENANT,
                principal,
                "live-batching-10x20",
                limit=1,
            )
            if len(results) != 1 or not isinstance(results[0], AssimilationBatchWorkResult):
                raise RuntimeError(
                    f"batch {batch_index + 1} did not yield one durable batch result"
                )
            expected = evidence_ids[batch_index * BATCH_SIZE : (batch_index + 1) * BATCH_SIZE]
            summary = _batch_summary(batch_index + 1, results[0], expected)
            summaries.append(summary)
            print(
                f"batch {batch_index + 1}/{BATCH_COUNT}: "
                f"status={summary['status']} disposition={summary['disposition']} "
                f"members={summary['member_count']} created={summary['created_proposition_count']} "
                f"searches={summary['searches']} repairs={summary['repairs']} "
                f"physical_calls={len(provider.records)}",
                flush=True,
            )
        return {
            "batch_summaries": summaries,
            "batch_telemetry": application.assimilation_batches.telemetry(TENANT).model_dump(
                mode="json"
            ),
            "current_visible_propositions": len(application.memory.current(TENANT, principal)),
            "database_counts": _database_counts(connect),
            "semantic_audit": _database_audit(connect),
        }
    finally:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as cleanup:
            cleanup.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database))
            )


def _strict_violations(result: dict[str, Any], physical_calls: int) -> list[str]:
    summaries = result["batch_summaries"]
    counts = result["database_counts"]
    violations: list[str] = []
    expectations = {
        "batch summaries": (len(summaries), BATCH_COUNT),
        "durable batches": (counts["durable_batches"], BATCH_COUNT),
        "batch members": (counts["batch_members"], SIGNAL_COUNT),
        "batch attempts": (counts["batch_attempts"], BATCH_COUNT),
        "semantic runs": (counts["semantic_runs"], BATCH_COUNT),
        "semantic attempts": (counts["semantic_attempts"], physical_calls),
        "memory commits": (counts["memory_commits"], BATCH_COUNT),
        "propositions": (counts["propositions"], SIGNAL_COUNT),
        "visible current propositions": (
            result["current_visible_propositions"],
            SIGNAL_COUNT,
        ),
        "published outbox events": (counts["outbox_statuses"].get("published", 0), SIGNAL_COUNT),
    }
    for label, (observed, expected) in expectations.items():
        if observed != expected:
            violations.append(f"{label}: expected {expected}, observed {observed}")
    if not BATCH_COUNT <= physical_calls <= PHYSICAL_CALL_LIMIT:
        violations.append(
            f"physical calls: expected {BATCH_COUNT}..{PHYSICAL_CALL_LIMIT}, observed "
            f"{physical_calls}"
        )
    for summary in summaries:
        ordinal = summary["ordinal"]
        per_batch = {
            "status": (summary["status"], "complete"),
            "acknowledged": (summary["acknowledged"], True),
            "target size": (summary["target_size"], BATCH_SIZE),
            "member count": (summary["member_count"], BATCH_SIZE),
            "member order": (summary["member_order_matches_expected"], True),
            "disposition": (summary["disposition"], "completed_with_writes"),
            "trigger accounting": (summary["trigger_accounting_count"], BATCH_SIZE),
            "contributed triggers": (summary["contributed_trigger_count"], BATCH_SIZE),
            "created propositions": (summary["created_proposition_count"], BATCH_SIZE),
        }
        for label, (observed, expected_value) in per_batch.items():
            if observed != expected_value:
                violations.append(
                    f"batch {ordinal} {label}: expected {expected_value!r}, observed {observed!r}"
                )
        if not 1 <= summary["semantic_calls"] <= MAX_CALLS_PER_BATCH:
            violations.append(
                f"batch {ordinal} semantic calls: expected 1..{MAX_CALLS_PER_BATCH}, observed "
                f"{summary['semantic_calls']}"
            )
        if not 0 <= summary["searches"] <= MAX_SEARCH_ROUNDS:
            violations.append(
                f"batch {ordinal} searches: expected 0..{MAX_SEARCH_ROUNDS}, observed "
                f"{summary['searches']}"
            )
        if not 0 <= summary["repairs"] <= (MAX_PROTOCOL_CORRECTIONS + MAX_SEMANTIC_REPAIRS):
            violations.append(
                f"batch {ordinal} repairs: expected 0.."
                f"{MAX_PROTOCOL_CORRECTIONS + MAX_SEMANTIC_REPAIRS}, observed "
                f"{summary['repairs']}"
            )
    violations.extend(
        f"semantic audit: {violation}" for violation in result["semantic_audit"]["violations"]
    )
    return violations


def _call_records(
    provider: EvaluationOnlyModelAdapter,
    summaries: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    batch_by_call: dict[int, tuple[int, int]] = {}
    global_ordinal = 0
    for summary in summaries:
        for within_batch in range(1, int(summary["semantic_calls"]) + 1):
            global_ordinal += 1
            batch_by_call[global_ordinal] = (int(summary["ordinal"]), within_batch)
    records: list[dict[str, Any]] = []
    for record in provider.records:
        batch = batch_by_call.get(record.ordinal)
        records.append(
            {
                "ordinal": record.ordinal,
                "batch_ordinal": None if batch is None else batch[0],
                "call_within_batch": None if batch is None else batch[1],
                "semantic_phase": record.semantic_phase,
                "response_kind": record.response_kind,
                "semantic_request_characters": record.semantic_request_characters,
                "rendered_prompt_characters": record.rendered_prompt_characters,
                "rendering_overhead_characters": (
                    record.rendered_prompt_characters - record.semantic_request_characters
                ),
                "succeeded": record.succeeded,
                "token_counts_are_estimates": record.token_counts_are_estimates,
                "error_type": record.error_type,
                "usage": record.usage.model_dump(mode="json"),
            }
        )
    return records


def _call_accounting(provider: EvaluationOnlyModelAdapter) -> dict[str, Any]:
    records = provider.records
    semantic_request_characters = sum(item.semantic_request_characters for item in records)
    rendered_prompt_characters = sum(item.rendered_prompt_characters for item in records)
    return {
        "measurement": (
            "Exact serialized SemanticTurnRequest and exact rendered provider prompt characters; "
            "token counts are deterministic ceil(characters/4) estimates, not provider usage."
        ),
        "semantic_request_characters": semantic_request_characters,
        "semantic_request_estimated_tokens": (semantic_request_characters + 3) // 4,
        "rendered_prompt_characters": rendered_prompt_characters,
        "rendered_prompt_estimated_tokens": (rendered_prompt_characters + 3) // 4,
        "rendering_overhead_characters": (rendered_prompt_characters - semantic_request_characters),
        "search_response_calls": sum(item.response_kind == "search" for item in records),
        "finalization_response_calls": sum(
            item.response_kind == "finalization" for item in records
        ),
        "investigation_phase_calls": sum(
            item.semantic_phase == "investigation" for item in records
        ),
        "finalization_phase_calls": sum(item.semantic_phase == "finalization" for item in records),
    }


def _baseline_comparison(
    baseline_path: Path,
    provider: EvaluationOnlyModelAdapter,
    result: dict[str, Any],
) -> dict[str, Any]:
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    baseline_usage = baseline["usage"]
    accounting = _call_accounting(provider)
    new_calls = len(provider.records)
    old_calls = int(baseline["physical_calls"])
    old_request_characters = int(baseline_usage["input_characters"])
    new_request_characters = int(accounting["semantic_request_characters"])
    old_searches = sum(int(item["searches"]) for item in baseline["result"]["batch_summaries"])
    new_searches = sum(int(item["searches"]) for item in result["batch_summaries"])
    return {
        "baseline_path": str(baseline_path),
        "baseline_git_head": baseline.get("git_head"),
        "baseline_runtime_tree_digest": baseline.get("runtime_tree_digest"),
        "baseline_prompt_version": baseline.get("execution_config", {}).get("prompt_version"),
        "current_prompt_version": result["batch_summaries"]
        and SemanticExecutionConfig().prompt_version,
        "comparability_note": (
            "Physical calls, Searches, repairs, response JSON characters, and serialized semantic "
            "request characters are directly comparable. The baseline called semantic-request "
            "characters input usage; only the current run separately measures the larger exact "
            "rendered provider prompt."
        ),
        "physical_calls": _comparison(old_calls, new_calls),
        "searches": _comparison(old_searches, new_searches),
        "repairs": _comparison(
            sum(int(item["repairs"]) for item in baseline["result"]["batch_summaries"]),
            sum(int(item["repairs"]) for item in result["batch_summaries"]),
        ),
        "semantic_request_characters": _comparison(old_request_characters, new_request_characters),
        "semantic_request_estimated_tokens": _comparison(
            (old_request_characters + 3) // 4,
            int(accounting["semantic_request_estimated_tokens"]),
        ),
        "current_exact_rendered_prompt_characters": accounting["rendered_prompt_characters"],
        "current_exact_rendered_prompt_estimated_tokens": accounting[
            "rendered_prompt_estimated_tokens"
        ],
    }


def _comparison(baseline: int, current: int) -> dict[str, int | float | None]:
    return {
        "baseline": baseline,
        "current": current,
        "absolute_change": current - baseline,
        "percent_change": (
            None if baseline == 0 else round((current - baseline) * 100 / baseline, 2)
        ),
    }


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument(
        "--reasoning-effort",
        choices=("low", "medium", "high", "xhigh"),
        default="medium",
    )
    parser.add_argument("--timeout-seconds", type=float, default=120.0)
    parser.add_argument(
        "--baseline",
        type=Path,
        help="optional prior receipt for an explicitly labeled comparison",
    )
    args = parser.parse_args(argv)
    if not args.authorize_live:
        parser.error("live batching assay requires --authorize-live")
    output = args.output if args.output.is_absolute() else ROOT / args.output
    if output.exists():
        parser.error(f"refusing to overwrite existing receipt: {output}")
    args.output = output
    if args.baseline is not None:
        baseline = args.baseline if args.baseline.is_absolute() else ROOT / args.baseline
        if not baseline.is_file():
            parser.error(f"baseline receipt does not exist: {baseline}")
        args.baseline = baseline
    return args


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    started_at = datetime.now(UTC)
    model_config = CodexCliConfig(
        model=args.model,
        reasoning_effort=args.reasoning_effort,
        timeout_seconds=args.timeout_seconds,
    )
    provider = EvaluationOnlyModelAdapter(
        CodexCliProvider(model_config),
        physical_call_limit=PHYSICAL_CALL_LIMIT,
    )
    execution_config = SemanticExecutionConfig(
        provider_id="codex-cli-live-batching-10x20",
        model_version=model_config.model,
        max_search_rounds=MAX_SEARCH_ROUNDS,
        search_max_results=SEARCH_MAX_RESULTS,
        search_max_characters=SEARCH_MAX_CHARACTERS,
        max_protocol_corrections=MAX_PROTOCOL_CORRECTIONS,
        max_semantic_repairs=MAX_SEMANTIC_REPAIRS,
        max_actions_per_finalization=BATCH_SIZE,
        max_evidence_references_per_finalization=BATCH_SIZE,
        max_basis_evidence_per_action=BATCH_SIZE,
    )
    receipt: dict[str, Any] = {
        "kind": "open_synthetic_live_assimilation_batching_10x20",
        "claim_boundary": (
            "Ten bounded current-byte live-model assimilation batches over disposable PostgreSQL, "
            "with Search and repair enabled. This is not provider selection, activation, "
            "deployment, or production evidence."
        ),
        "started_at": started_at.isoformat(),
        "git_head": _git_head(),
        "runtime_tree_digest": _runtime_digest(),
        "model": model_config.model,
        "reasoning_effort": model_config.reasoning_effort,
        "timeout_seconds": model_config.timeout_seconds,
        "physical_call_limit": PHYSICAL_CALL_LIMIT,
        "max_calls_per_batch": MAX_CALLS_PER_BATCH,
        "batch_count": BATCH_COUNT,
        "batch_size": BATCH_SIZE,
        "signal_count": SIGNAL_COUNT,
        "execution_config": execution_config.model_dump(mode="json"),
        "data_classification": "open synthetic",
        "usage_accounting": (
            "Exact serialized request and rendered prompt character counts with deterministic "
            "ceil(characters/4) token estimates; provider-reported token usage is unavailable."
        ),
    }
    passed = False
    try:
        result = _run_assay(provider, execution_config)
        violations = _strict_violations(result, len(provider.records))
        receipt.update({"result": result, "strict_violations": violations})
        if args.baseline is not None:
            receipt["baseline_comparison"] = _baseline_comparison(args.baseline, provider, result)
        passed = not violations
    except Exception as error:
        receipt.update({"error_type": type(error).__name__, "error": str(error)})
    summaries = receipt.get("result", {}).get("batch_summaries", [])
    receipt.update(
        {
            "finished_at": datetime.now(UTC).isoformat(),
            "physical_calls": len(provider.records),
            "remaining_physical_calls": provider.remaining_calls,
            "usage": provider.usage.model_dump(mode="json"),
            "call_accounting": _call_accounting(provider),
            "provider_calls": _call_records(provider, summaries),
            "passed": passed,
        }
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2, sort_keys=True), flush=True)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
