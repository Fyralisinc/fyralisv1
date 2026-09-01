#!/usr/bin/env python3
"""Run one provider-shaped CompanyYear partition through the real Fyralis runtime.

The default lane is provider-free. Live execution requires ``--authorize-live``, is hard-capped,
and keeps durable per-call accounting. Local PostgreSQL state is resumable and retained by default.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import sys
import traceback
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg
from psycopg import Connection, sql
from pydantic import JsonValue

from fyralis.app.companyyear import (
    CompanyYearCorpusExecutor,
    CorpusExecutionConfig,
    CorpusExecutionState,
    ProviderFreeCorpusModel,
    companyyear_bootstrap_preflight,
    corpus_execution_receipt,
    runtime_checkpoint_schedule,
    score_corpus_execution,
    score_state_corpus_execution,
)
from fyralis.app.companyyear_bundle import (
    CompanyYearFailureReceipt,
    CompanyYearRunManifest,
    DatabaseSnapshotReceipt,
    PortableStateReceipt,
    append_model_call_record,
    authoritative_database_semantics,
    canary_batch_observations,
    diagnostic_report,
    dump_postgres_database,
    export_tenant_state,
    load_model_call_records,
    model_call_summary,
    safe_database_url,
    tenant_table_counts,
    write_atomic_json,
    write_immutable_json,
)
from fyralis.evaluation import (
    CanaryQualityThresholds,
    EvaluationOnlyModelAdapter,
    UsageAccounting,
    assess_canary_quality,
)
from fyralis.evaluation.belief_churn import load_belief_churn_report
from fyralis.evaluation.corpus import CorpusPartition
from fyralis.evaluation.long_horizon import (
    LongHorizonCorpusManifest,
    validate_materialized_corpus,
)
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import ReconciliationSemanticModel, RunCapability
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CORPUS = ROOT / "artifacts" / "evaluation" / "phase9-long-horizon-v3"
DEFAULT_MANIFEST = ROOT / "src" / "fyralis" / "evaluation" / "phase9_long_horizon_manifest_v3.json"
DEFAULT_EXECUTIONS = ROOT / "artifacts" / "evaluation" / "companyyear-executions"
COMPANYYEAR_RENDERED_PROMPT_CHARACTER_LIMIT = 100_000
ConnectionFactory = Callable[[], Connection[Any]]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--partition", choices=("open", "sealed"), default="open")
    parser.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--database-url")
    parser.add_argument("--state", type=Path)
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--run-dir", type=Path)
    parser.add_argument("--execution-id")
    parser.add_argument(
        "--batch-size",
        type=int,
        default=CorpusExecutionConfig().assimilation_batch_size,
    )
    parser.add_argument(
        "--bootstrap-max-characters",
        type=int,
        default=CorpusExecutionConfig().bootstrap_max_characters,
    )
    parser.add_argument(
        "--search-max-results",
        type=int,
        default=CorpusExecutionConfig().search_max_results,
    )
    parser.add_argument(
        "--search-max-characters",
        type=int,
        default=CorpusExecutionConfig().search_max_characters,
    )
    parser.add_argument("--max-records", type=int)
    parser.add_argument("--no-search", action="store_true")
    parser.add_argument(
        "--state-only",
        action="store_true",
        help="issue Object State writes instead of the legacy Proposition/Memory capability",
    )
    parser.add_argument(
        "--belief-reconciliation",
        action="store_true",
        help="use the Object-belief reconciliation adapter for live State-only assimilation",
    )
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument(
        "--reasoning-effort",
        choices=("low", "medium", "high", "xhigh"),
        default="medium",
    )
    parser.add_argument("--timeout-seconds", type=float, default=120.0)
    parser.add_argument("--physical-call-limit", type=int, default=12_000)
    parser.add_argument(
        "--rendered-prompt-character-limit",
        type=int,
        default=COMPANYYEAR_RENDERED_PROMPT_CHARACTER_LIMIT,
    )
    parser.add_argument(
        "--quality-advisory-only",
        action="store_true",
        help=(
            "record and assess rolling semantic quality without stopping the corpus; "
            "the rendered-prompt safety limit remains enforced"
        ),
    )
    parser.add_argument(
        "--drop-local-database-on-success",
        action="store_true",
        help="explicitly delete the auto-created local database after writing the receipt",
    )
    args = parser.parse_args()
    if args.drop_local_database_on_success and args.database_url:
        parser.error("--drop-local-database-on-success cannot target --database-url")
    if args.belief_reconciliation and not args.state_only:
        parser.error("--belief-reconciliation requires --state-only")
    if args.belief_reconciliation and not args.authorize_live:
        parser.error("--belief-reconciliation currently requires --authorize-live")

    state_path = args.state or DEFAULT_EXECUTIONS / f"{args.partition}-state.json"
    execution_id = _execution_id(state_path, args.execution_id)
    run_dir = args.run_dir or DEFAULT_EXECUTIONS / f"{args.partition}-{execution_id}"
    run_manifest_path = run_dir / "run.json"
    event_log_path = run_dir / "events.jsonl"
    portable_state_path = run_dir / "tenant-state.jsonl.gz"
    database_snapshot_path = run_dir / "database.dump"
    analysis_path = run_dir / "analysis.json"
    query_directory = run_dir / "queries"
    model_call_log_path = run_dir / "model-calls.jsonl"
    config = CorpusExecutionConfig(
        assimilation_batch_size=args.batch_size,
        bootstrap_max_characters=args.bootstrap_max_characters,
        search_max_results=args.search_max_results,
        search_max_characters=args.search_max_characters,
        search_before_finalization=not args.no_search,
        provider_id=(
            (
                (
                    "codex-cli-companyyear-belief-reconciliation-live"
                    if args.belief_reconciliation
                    else "codex-cli-companyyear-state-only-live"
                )
                if args.state_only
                else "codex-cli-companyyear-live"
            )
            if args.authorize_live
            else (
                "companyyear-state-only-provider-free-control"
                if args.state_only
                else "phase9-provider-free-corpus-control"
            )
        ),
        model_version=args.model if args.authorize_live else "provider-free-evidence-only-v1",
        live_model_enabled=args.authorize_live,
        reasoning_effort=args.reasoning_effort if args.authorize_live else None,
        provider_timeout_seconds=args.timeout_seconds,
        physical_call_limit=args.physical_call_limit if args.authorize_live else 0,
        continue_after_semantic_failure=args.authorize_live,
        canary_quality=(
            CanaryQualityThresholds(
                rendered_prompt_character_limit=args.rendered_prompt_character_limit
            )
            if args.authorize_live
            else None
        ),
        enforce_quality_stops=not args.quality_advisory_only,
    )

    manifest = LongHorizonCorpusManifest.load(args.manifest)
    corpus = validate_materialized_corpus(manifest, args.corpus)
    partition = CorpusPartition(args.partition)
    company = next(item for item in corpus.companies if item.company.partition == partition)
    schedule = runtime_checkpoint_schedule(args.corpus, company)
    bootstrap_preflight = companyyear_bootstrap_preflight(
        args.corpus,
        company,
        schedule,
        batch_size=config.assimilation_batch_size,
        configured_max_characters=config.bootstrap_max_characters,
    )
    database_url, local_database = _database(args.database_url, state_path)
    database_identity = hashlib.sha256(database_url.encode()).hexdigest()
    runtime_digest = _runtime_digest()
    now = datetime.now(UTC)
    run_manifest = CompanyYearRunManifest(
        execution_id=execution_id,
        status="starting",
        partition=args.partition,
        company_id=company.company.company_id,
        corpus_digest=corpus.corpus_digest,
        runtime_digest=runtime_digest,
        configuration=config.model_dump(mode="json"),
        configuration_digest=config.digest(),
        database_identity=database_identity,
        database_url=safe_database_url(database_url),
        database_retained=True,
        environment=_environment(),
        state_path=str(state_path.resolve()),
        event_log_path=str(event_log_path.resolve()),
        portable_state_path=str(portable_state_path.resolve()),
        database_snapshot_path=str(database_snapshot_path.resolve()),
        analysis_path=str(analysis_path.resolve()),
        query_directory=str(query_directory.resolve()),
        model_call_log_path=(str(model_call_log_path.resolve()) if args.authorize_live else None),
        bootstrap_preflight=bootstrap_preflight.model_dump(mode="json"),
        total_ordinals=company.metrics.signal_count,
        created_at=now,
        updated_at=now,
    )
    if run_manifest_path.exists():
        previous = CompanyYearRunManifest.model_validate_json(
            run_manifest_path.read_text(encoding="utf-8")
        )
        if (
            previous.execution_id,
            previous.corpus_digest,
            previous.runtime_digest,
            previous.configuration_digest,
            previous.database_identity,
        ) != (
            run_manifest.execution_id,
            run_manifest.corpus_digest,
            run_manifest.runtime_digest,
            run_manifest.configuration_digest,
            run_manifest.database_identity,
        ):
            raise RuntimeError("run bundle manifest does not match this execution")
        run_manifest = run_manifest.model_copy(
            update={
                "created_at": previous.created_at,
                "tenant_id": previous.tenant_id,
                "next_ordinal": previous.next_ordinal,
                "last_receipt_path": previous.last_receipt_path,
                "last_failure_path": previous.last_failure_path,
                "portable_state": previous.portable_state,
                "database_snapshot": previous.database_snapshot,
            }
        )
    write_atomic_json(run_manifest_path, run_manifest)

    def connect() -> Connection[Any]:
        return psycopg.connect(database_url)

    state: CorpusExecutionState | None = None
    portable: PortableStateReceipt | None = None
    database_snapshot: DatabaseSnapshotReceipt | None = None
    stage = "database_migrations"
    receipt_path: Path | None = None
    live_adapter: EvaluationOnlyModelAdapter | None = None
    provider_free_model: ProviderFreeCorpusModel | None = None
    if args.authorize_live:
        provider = CodexCliProvider(
            CodexCliConfig(
                model=args.model,
                reasoning_effort=args.reasoning_effort,
                timeout_seconds=args.timeout_seconds,
            )
        )
        live_model = (
            ReconciliationSemanticModel(provider, provider)
            if args.belief_reconciliation
            else provider
        )
        live_adapter = EvaluationOnlyModelAdapter(
            live_model,
            physical_call_limit=args.physical_call_limit,
            prior_records=load_model_call_records(model_call_log_path),
            record_sink=lambda record: append_model_call_record(model_call_log_path, record),
            rendered_prompt_character_limit=(
                None
                if config.canary_quality is None
                else config.canary_quality.rendered_prompt_character_limit
            ),
        )
    else:
        provider_free_model = ProviderFreeCorpusModel(
            search_before_finalization=config.search_before_finalization,
            memory_writes=False,
        )
    try:
        with psycopg.connect(database_url) as connection:
            apply_migrations(connection)
        run_manifest = run_manifest.model_copy(
            update={"status": "running", "updated_at": datetime.now(UTC)}
        )
        write_atomic_json(run_manifest_path, run_manifest)

        stage = "runtime_execution"
        executor = CompanyYearCorpusExecutor.compose(
            connect,
            config=config,
            model=live_adapter or provider_free_model,
            normal_write_capabilities=(
                frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE})
                if args.state_only
                else frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT})
            ),
        )
        state = executor.execute_runtime(
            args.corpus,
            corpus,
            company,
            schedule,
            runtime_digest=runtime_digest,
            database_identity=database_identity,
            state_path=state_path,
            execution_id=execution_id,
            max_records=args.max_records,
            journal_path=event_log_path,
        )
        stage = "post_runtime_scoring"
        scores = score_corpus_execution(executor, args.corpus, company, state)
        state_scores = (
            score_state_corpus_execution(executor, args.corpus, company, state)
            if args.belief_reconciliation
            else ()
        )
        receipt = corpus_execution_receipt(
            state,
            config,
            scores,
            external_model_calls=0 if live_adapter is None else len(live_adapter.records),
            model_usage=None if live_adapter is None else live_adapter.usage,
            model_call_log_path=(
                None if live_adapter is None else str(model_call_log_path.resolve())
            ),
        )
        receipt_path = args.receipt or (
            run_dir / "receipts" / f"runtime-{state.next_ordinal:06d}-{receipt.digest()[:12]}.json"
        )
        write_immutable_json(receipt_path, receipt, receipt.digest())

        stage = "state_preservation"
        portable = export_tenant_state(connect, state.tenant_id, portable_state_path)
        if local_database is not None:
            database_snapshot = dump_postgres_database(database_url, database_snapshot_path)
        table_rows = tenant_table_counts(connect, state.tenant_id)
        database_semantics = authoritative_database_semantics(connect, state.tenant_id)
        quality_batches = canary_batch_observations(
            event_log_path,
            model_call_records=() if live_adapter is None else live_adapter.records,
        )
        quality_assessment = (
            None
            if config.canary_quality is None
            else assess_canary_quality(
                quality_batches,
                config.canary_quality,
                next_ordinal=state.next_ordinal,
            )
        )
        belief_churn = (
            load_belief_churn_report(connect, state.tenant_id)
            if args.belief_reconciliation
            else None
        )
        write_atomic_json(
            analysis_path,
            {
                "schema_version": 1,
                "execution_id": execution_id,
                "bootstrap_preflight": bootstrap_preflight.model_dump(mode="json"),
                "state": state.model_dump(mode="json"),
                "runtime_receipt": receipt.model_dump(mode="json"),
                "state_checkpoint_scores": [item.model_dump(mode="json") for item in state_scores],
                "portable_state": portable.model_dump(mode="json"),
                "database_snapshot": (
                    None if database_snapshot is None else database_snapshot.model_dump(mode="json")
                ),
                "diagnostics": diagnostic_report(
                    event_log_path,
                    table_rows=table_rows,
                    database_semantics=database_semantics,
                ),
                "model_calls": (
                    None if live_adapter is None else model_call_summary(live_adapter.records)
                ),
                "canary_quality": {
                    "batches": [item.model_dump(mode="json") for item in quality_batches],
                    "assessment": (
                        None
                        if quality_assessment is None
                        else quality_assessment.model_dump(mode="json")
                    ),
                },
                "belief_churn": (
                    None if belief_churn is None else belief_churn.model_dump(mode="json")
                ),
                "generated_at": datetime.now(UTC),
            },
        )

        retained = True
        if args.drop_local_database_on_success:
            assert local_database is not None
            _drop_local_database(local_database)
            retained = False
        run_manifest = run_manifest.model_copy(
            update={
                "status": "complete" if receipt.completed else "partial",
                "database_retained": retained,
                "tenant_id": str(state.tenant_id),
                "next_ordinal": state.next_ordinal,
                "last_receipt_path": str(receipt_path.resolve()),
                "portable_state": portable,
                "database_snapshot": database_snapshot,
                "updated_at": datetime.now(UTC),
            }
        )
        write_atomic_json(run_manifest_path, run_manifest)
        summary = {
            "execution_id": execution_id,
            "partition": args.partition,
            "completed": receipt.completed,
            "next_ordinal": receipt.next_ordinal,
            "total_ordinals": receipt.total_ordinals,
            "checkpoint_scores": len(receipt.checkpoints),
            "passed_checkpoint_scores": sum(item.passed for item in receipt.checkpoints),
            "state_checkpoint_scores": len(state_scores),
            "passed_state_checkpoint_scores": sum(item.passed for item in state_scores),
            "external_model_calls": receipt.external_model_calls,
            "live_llm_tests_run": receipt.live_llm_tests_run,
            "normal_write_capabilities": (
                ["search", "object_state"] if args.state_only else ["search", "memory_edit"]
            ),
            "model": config.model_version,
            "reasoning_effort": config.reasoning_effort,
            "physical_call_limit": config.physical_call_limit,
            "remaining_physical_calls": (
                None if live_adapter is None else live_adapter.remaining_calls
            ),
            "model_call_log": (
                None if live_adapter is None else str(model_call_log_path.resolve())
            ),
            "run_bundle": str(run_dir.resolve()),
            "run_manifest": str(run_manifest_path.resolve()),
            "state": str(state_path.resolve()),
            "events": str(event_log_path.resolve()),
            "portable_state": str(portable_state_path.resolve()),
            "database_snapshot": (
                None if database_snapshot is None else str(database_snapshot_path.resolve())
            ),
            "analysis": str(analysis_path.resolve()),
            "receipt": str(receipt_path.resolve()),
            "local_database": local_database,
            "database_retained": retained,
            "quality_stop": (
                None if state.quality_stop is None else state.quality_stop.model_dump(mode="json")
            ),
            "quality_stops_enforced": config.enforce_quality_stops,
            "high_churn_lineages": (
                None if belief_churn is None else belief_churn.high_churn_lineage_count
            ),
            "query_command": (
                "PYTHONPATH=src:. uv run --no-sync python "
                f"scripts/query_companyyear_state.py --run-dir {run_dir.resolve()} "
                "--question 'YOUR QUESTION'"
            ),
        }
        print(json.dumps(summary, indent=2, sort_keys=True))
        return 0
    except Exception as error:
        preservation_errors: list[str] = []
        if state is None and state_path.exists():
            try:
                state = CorpusExecutionState.model_validate_json(
                    state_path.read_text(encoding="utf-8")
                )
            except Exception as state_error:
                preservation_errors.append(
                    f"saved state could not be read: {type(state_error).__name__}: {state_error}"
                )
        if state is not None:
            try:
                portable = export_tenant_state(connect, state.tenant_id, portable_state_path)
            except Exception as preservation_error:
                preservation_errors.append(
                    "tenant export failed: "
                    f"{type(preservation_error).__name__}: {preservation_error}"
                )
        if local_database is not None:
            try:
                database_snapshot = dump_postgres_database(database_url, database_snapshot_path)
            except Exception as preservation_error:
                preservation_errors.append(
                    "database snapshot failed: "
                    f"{type(preservation_error).__name__}: {preservation_error}"
                )
        failed_at = datetime.now(UTC)
        failure = CompanyYearFailureReceipt(
            execution_id=execution_id,
            partition=args.partition,
            company_id=company.company.company_id,
            corpus_digest=corpus.corpus_digest,
            runtime_digest=runtime_digest,
            configuration_digest=config.digest(),
            database_identity=database_identity,
            stage=stage,
            error_type=type(error).__name__,
            error_message=str(error),
            traceback=traceback.format_exc(),
            next_ordinal=None if state is None else state.next_ordinal,
            counters=None if state is None else state.counters.model_dump(mode="json"),
            state_saved=state is not None and state_path.exists(),
            database_retained=True,
            portable_state=portable,
            database_snapshot=database_snapshot,
            preservation_errors=tuple(preservation_errors),
            failed_at=failed_at,
            external_model_calls=0 if live_adapter is None else len(live_adapter.records),
            live_llm_tests_run=args.authorize_live,
            model_usage=UsageAccounting() if live_adapter is None else live_adapter.usage,
            model_call_log_path=(
                None if live_adapter is None else str(model_call_log_path.resolve())
            ),
            physical_call_limit=config.physical_call_limit,
        )
        failure_path = run_dir / "failures" / f"failure-{failure.digest()[:12]}.json"
        write_immutable_json(failure_path, failure, failure.digest())
        table_rows = (
            {} if state is None else _best_effort_table_counts(connect, state, preservation_errors)
        )
        write_atomic_json(
            analysis_path,
            {
                "schema_version": 1,
                "execution_id": execution_id,
                "bootstrap_preflight": bootstrap_preflight.model_dump(mode="json"),
                "state": None if state is None else state.model_dump(mode="json"),
                "failure": failure.model_dump(mode="json"),
                "diagnostics": diagnostic_report(event_log_path, table_rows=table_rows),
                "model_calls": (
                    None if live_adapter is None else model_call_summary(live_adapter.records)
                ),
                "generated_at": failed_at,
            },
        )
        run_manifest = run_manifest.model_copy(
            update={
                "status": "failed",
                "tenant_id": None if state is None else str(state.tenant_id),
                "next_ordinal": 1 if state is None else state.next_ordinal,
                "last_receipt_path": (
                    None if receipt_path is None else str(receipt_path.resolve())
                ),
                "last_failure_path": str(failure_path.resolve()),
                "portable_state": portable,
                "database_snapshot": database_snapshot,
                "updated_at": failed_at,
            }
        )
        write_atomic_json(run_manifest_path, run_manifest)
        print(
            json.dumps(
                {
                    "execution_id": execution_id,
                    "status": "failed",
                    "stage": stage,
                    "error_type": type(error).__name__,
                    "error_message": str(error),
                    "failure_receipt": str(failure_path.resolve()),
                    "run_manifest": str(run_manifest_path.resolve()),
                    "database_retained": True,
                },
                indent=2,
                sort_keys=True,
            ),
            file=sys.stderr,
        )
        return 1


def _execution_id(state_path: Path, explicit: str | None) -> str:
    if state_path.exists():
        state = CorpusExecutionState.model_validate_json(state_path.read_text(encoding="utf-8"))
        if explicit is not None and explicit != state.execution_id:
            raise RuntimeError("explicit execution ID differs from the saved state")
        return state.execution_id
    return explicit or f"run-{uuid.uuid4().hex[:16]}"


def _database(explicit_url: str | None, state_path: Path) -> tuple[str, str | None]:
    if explicit_url:
        return explicit_url, None
    suffix = hashlib.sha256(str(state_path.resolve()).encode()).hexdigest()[:12]
    database = f"fyralis_companyyear_{suffix}"
    try:
        admin = psycopg.connect("postgresql:///postgres", autocommit=True)
    except psycopg.OperationalError as error:
        raise RuntimeError(
            "CompanyYear execution requires local PostgreSQL or --database-url"
        ) from error
    with admin:
        exists = admin.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (database,)
        ).fetchone()
        if exists is None:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    return f"postgresql:///{database}", database


def _drop_local_database(database: str) -> None:
    if not database.startswith("fyralis_companyyear_"):
        raise RuntimeError("refusing to drop a database outside the CompanyYear namespace")
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database)))


def _runtime_digest() -> str:
    digest = hashlib.sha256()
    roots = (ROOT / "src" / "fyralis", ROOT / "migrations")
    paths = [
        path
        for root in roots
        for path in root.rglob("*")
        if path.is_file() and path.suffix in {".json", ".py", ".sql"}
    ]
    paths.append(Path(__file__).resolve())
    for path in sorted(paths):
        relative = path.relative_to(ROOT)
        digest.update(str(relative).encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _best_effort_table_counts(
    connect: ConnectionFactory,
    state: CorpusExecutionState,
    errors: list[str],
) -> dict[str, int]:
    try:
        return tenant_table_counts(connect, state.tenant_id)
    except Exception as error:
        errors.append(f"table counts failed: {type(error).__name__}: {error}")
        return {}


def _environment() -> dict[str, JsonValue]:
    commit = subprocess.run(
        ("git", "rev-parse", "HEAD"),
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    status = subprocess.run(
        ("git", "status", "--porcelain"),
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    dirty_paths = [line for line in status.stdout.splitlines() if line]
    return {
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "git_commit": commit.stdout.strip() if commit.returncode == 0 else None,
        "git_dirty_path_count": len(dirty_paths) if status.returncode == 0 else None,
        "pg_dump_version": _command_version(("pg_dump", "--version")),
    }


def _command_version(command: tuple[str, ...]) -> str | None:
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        return None
    return result.stdout.strip()


if __name__ == "__main__":
    raise SystemExit(main())
