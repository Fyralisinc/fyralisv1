#!/usr/bin/env python3
"""Run a frozen, authorized, open-company, eight-call demo live canary."""

from __future__ import annotations

import argparse
import hashlib
import json
import traceback
import uuid
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg
from psycopg import Connection, sql

from fyralis.app.companyyear import (
    CompanyYearCorpusExecutor,
    CorpusExecutionConfig,
    MutableCorpusClock,
    companyyear_bootstrap_preflight,
)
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
from fyralis.evaluation import EvaluationCallRecord, EvaluationOnlyModelAdapter
from fyralis.evaluation.company_demo_live_canary import (
    LIVE_CANARY_KIND,
    LIVE_CANARY_SIGNAL_COUNT,
    materialize_company_demo_live_canary,
    validate_company_demo_live_canary,
)
from fyralis.evaluation.company_demo_live_canary_v2 import (
    LIVE_CANARY_V2_BATCH_COUNT,
    LIVE_CANARY_V2_KIND,
    LIVE_CANARY_V2_SIGNAL_COUNT,
    TARGET_OBJECT_NAME,
    company_demo_runtime_manifest,
    evaluate_live_canary_v2,
    materialize_company_demo_live_canary_v2,
    validate_company_demo_live_canary_v2,
    validate_live_preflight,
)
from fyralis.evaluation.long_horizon import LongHorizonCorpusManifest
from fyralis.foundation import RunId, TenantId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import RunCapability
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]
PARENT_MANIFEST = (
    ROOT / "src" / "fyralis" / "evaluation" / "company_demo_rehearsal_manifest_v1.json"
)
PARENT_CORPUS = ROOT / "artifacts" / "evaluation" / "company-demo-reliability-v1" / "corpus"
PHYSICAL_CALL_LIMIT = 8
RENDERED_PROMPT_LIMIT = 100_000
V2_PREFLIGHT = (
    ROOT / "artifacts" / "evaluation" / LIVE_CANARY_V2_KIND / "provider-free-preflight-v4.json"
)
ConnectionFactory = Callable[[], Connection[Any]]
LEGACY_WRITE_CAPABILITIES = frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT})


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contract-version", choices=("v1", "v2"), default="v1")
    parser.add_argument("--corpus", type=Path)
    parser.add_argument("--run-root", type=Path)
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--preflight", type=Path, default=V2_PREFLIGHT)
    parser.add_argument("--materialize", action="store_true")
    parser.add_argument("--materialize-only", action="store_true")
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument(
        "--reasoning-effort",
        choices=("low", "medium", "high", "xhigh"),
        default="medium",
    )
    parser.add_argument("--timeout-seconds", type=float, default=180.0)
    parser.add_argument("--physical-call-limit", type=int, default=PHYSICAL_CALL_LIMIT)
    args = parser.parse_args(argv)
    kind = LIVE_CANARY_KIND if args.contract_version == "v1" else LIVE_CANARY_V2_KIND
    signal_count = (
        LIVE_CANARY_SIGNAL_COUNT if args.contract_version == "v1" else LIVE_CANARY_V2_SIGNAL_COUNT
    )
    batch_count = 3 if args.contract_version == "v1" else LIVE_CANARY_V2_BATCH_COUNT
    corpus_path = args.corpus or ROOT / "artifacts" / "evaluation" / kind / "corpus"
    run_root = args.run_root or ROOT / "artifacts" / "evaluation" / kind / "runs"
    receipt_path = (
        args.receipt or ROOT / "artifacts" / "evaluation" / kind / "live-canary-receipt.json"
    )
    manifest = LongHorizonCorpusManifest.load(PARENT_MANIFEST)
    if args.materialize or not (corpus_path / "manifest.json").exists():
        if args.contract_version == "v1":
            corpus = materialize_company_demo_live_canary(
                manifest,
                PARENT_CORPUS,
                corpus_path,
            )
        else:
            corpus = materialize_company_demo_live_canary_v2(
                manifest,
                PARENT_CORPUS,
                corpus_path,
            )
    else:
        if args.contract_version == "v1":
            corpus = validate_company_demo_live_canary(manifest, PARENT_CORPUS, corpus_path)
        else:
            corpus = validate_company_demo_live_canary_v2(
                manifest,
                PARENT_CORPUS,
                corpus_path,
            )
    if args.materialize_only:
        print(json.dumps({"corpus_digest": corpus.corpus_digest}, indent=2))
        return 0
    if not args.authorize_live:
        parser.error("--authorize-live is required for the live company-demo canary")
    if args.physical_call_limit != PHYSICAL_CALL_LIMIT:
        parser.error("the frozen company-demo canary physical-call limit is exactly 8")
    runtime = _runtime_manifest()
    if runtime["git_dirty"]:
        raise RuntimeError("live company-demo canary requires committed, clean runtime bytes")
    if args.contract_version == "v2":
        validate_live_preflight(
            args.preflight,
            runtime_digest=str(runtime["runtime_digest"]),
            corpus_digest=corpus.corpus_digest,
        )

    company = corpus.companies[0]
    config = CorpusExecutionConfig(
        assimilation_batch_size=10,
        bootstrap_max_characters=25_000,
        search_max_results=30,
        search_max_characters=24_000,
        search_before_finalization=False,
        provider_id=f"codex-cli-{kind}",
        model_version=args.model,
        live_model_enabled=True,
        reasoning_effort=args.reasoning_effort,
        provider_timeout_seconds=args.timeout_seconds,
        physical_call_limit=PHYSICAL_CALL_LIMIT,
        continue_after_semantic_failure=False,
    )
    preflight = companyyear_bootstrap_preflight(
        corpus_path,
        company,
        (),
        batch_size=10,
        configured_max_characters=config.bootstrap_max_characters,
    )
    run_id = f"live-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}"
    run_dir = run_root / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    call_log = run_dir / "model-calls.jsonl"
    state_path = run_dir / "state.json"
    event_log = run_dir / "events.jsonl"
    started_at = datetime.now(UTC)
    database, database_url = _create_database()
    database_identity = hashlib.sha256(database_url.encode()).hexdigest()
    adapter = EvaluationOnlyModelAdapter(
        CodexCliProvider(
            CodexCliConfig(
                model=args.model,
                reasoning_effort=args.reasoning_effort,
                timeout_seconds=args.timeout_seconds,
            )
        ),
        physical_call_limit=PHYSICAL_CALL_LIMIT,
        record_sink=lambda record: append_model_call_record(call_log, record),
        rendered_prompt_character_limit=RENDERED_PROMPT_LIMIT,
    )

    def connect() -> Connection[Any]:
        return psycopg.connect(database_url)

    state = None
    try:
        executor = CompanyYearCorpusExecutor.compose(
            connect,
            config=config,
            model=adapter,
            normal_write_capabilities=LEGACY_WRITE_CAPABILITIES,
        )
        state = executor.execute_runtime(
            corpus_path,
            corpus,
            company,
            (),
            runtime_digest=str(runtime["runtime_digest"]),
            database_identity=database_identity,
            state_path=state_path,
            execution_id=kind,
            journal_path=event_log,
        )
        executor = CompanyYearCorpusExecutor.compose(
            connect,
            config=config,
            clock=MutableCorpusClock(state.updated_at),
            model=adapter,
            normal_write_capabilities=LEGACY_WRITE_CAPABILITIES,
        )
        questions = _ask_public_questions(
            executor,
            connect,
            state,
            contract_version=args.contract_version,
        )
        timeline = _state_timeline(connect, state.tenant_id)
        current_meanings = _current_meanings(connect, state.tenant_id)
        target_timeline = _target_timeline(
            connect,
            state.tenant_id,
            timeline,
            TARGET_OBJECT_NAME,
        )
        write_atomic_json(run_dir / "state-timeline.json", {"states": timeline})
        portable = export_tenant_state(connect, state.tenant_id, run_dir / "tenant-state.jsonl.gz")
        snapshot = dump_postgres_database(database_url, run_dir / "database.dump")
        if args.contract_version == "v1":
            failed_invariants = _invariants_v1(
                state_next_ordinal=state.next_ordinal,
                records=adapter.records,
                questions=questions,
                timeline=timeline,
                current_meanings=current_meanings,
            )
            semantic_destination_evaluation = None
        else:
            failed_invariants, semantic_destination_evaluation = evaluate_live_canary_v2(
                state_next_ordinal=state.next_ordinal,
                model_call_succeeded=tuple(item.succeeded for item in adapter.records),
                physical_call_limit=PHYSICAL_CALL_LIMIT,
                target_timeline=target_timeline,
                current_proposition_meanings=current_meanings,
                questions=questions,
            )
        receipt = {
            "schema_version": 1,
            "kind": kind,
            "passed": not failed_invariants,
            "runtime": runtime,
            "configuration": config.model_dump(mode="json"),
            "configuration_digest": config.digest(),
            "corpus_digest": corpus.corpus_digest,
            "parent_corpus_digest": json.loads(
                (corpus_path / "selection.json").read_text(encoding="utf-8")
            )["parent_corpus_digest"],
            "database_identity": database_identity,
            "database_retained": True,
            "database_name": database,
            "signal_count": signal_count,
            "batch_count": batch_count,
            "bootstrap_preflight": preflight.model_dump(mode="json"),
            "state": state.model_dump(mode="json"),
            "state_timeline": timeline,
            "target_state_timeline": target_timeline,
            "semantic_destination_evaluation": semantic_destination_evaluation,
            "current_proposition_meanings": current_meanings,
            "questions": questions,
            "canonical_counts": canonical_table_counts(connect, state.tenant_id),
            "tenant_counts": tenant_table_counts(connect, state.tenant_id),
            "physical_call_cap": PHYSICAL_CALL_LIMIT,
            "physical_model_calls": len(adapter.records),
            "remaining_physical_calls": adapter.remaining_calls,
            "model_calls": model_call_summary(adapter.records),
            "model_call_records": [_call_record(record) for record in adapter.records],
            "failed_invariants": failed_invariants,
            "artifacts": {
                "model_call_log": {
                    "path": str(call_log.resolve()),
                    "sha256": file_digest(call_log),
                },
                "event_log": {"path": str(event_log.resolve()), "sha256": file_digest(event_log)},
                "state_timeline": {
                    "path": str((run_dir / "state-timeline.json").resolve()),
                    "sha256": file_digest(run_dir / "state-timeline.json"),
                },
                "portable_export": portable.model_dump(mode="json"),
                "database_dump": snapshot.model_dump(mode="json"),
            },
            "started_at": started_at,
            "finished_at": datetime.now(UTC),
        }
        digest = _json_digest(receipt)
        target = receipt_path if not failed_invariants else run_dir / "failed-receipt.json"
        write_immutable_json(target, receipt, digest)
        write_atomic_json(run_dir / "receipt.json", {**receipt, "receipt_digest": digest})
        print(
            json.dumps(
                {
                    "passed": not failed_invariants,
                    "physical_model_calls": len(adapter.records),
                    "remaining_physical_calls": adapter.remaining_calls,
                    "failed_invariants": failed_invariants,
                    "receipt": str(target.resolve()),
                    "run_dir": str(run_dir.resolve()),
                    "database_retained": database,
                },
                indent=2,
            )
        )
        return 0 if not failed_invariants else 1
    except Exception as error:
        preservation_errors: list[str] = []
        if state is not None:
            try:
                export_tenant_state(connect, state.tenant_id, run_dir / "tenant-state.jsonl.gz")
            except Exception as preserve_error:
                preservation_errors.append(
                    f"tenant export: {type(preserve_error).__name__}: {preserve_error}"
                )
        try:
            dump_postgres_database(database_url, run_dir / "database.dump")
        except Exception as preserve_error:
            preservation_errors.append(
                f"database dump: {type(preserve_error).__name__}: {preserve_error}"
            )
        failure = {
            "schema_version": 1,
            "kind": kind,
            "passed": False,
            "runtime": runtime,
            "configuration": config.model_dump(mode="json"),
            "configuration_digest": config.digest(),
            "corpus_digest": corpus.corpus_digest,
            "database_name": database,
            "database_retained": True,
            "physical_call_cap": PHYSICAL_CALL_LIMIT,
            "physical_model_calls": len(adapter.records),
            "model_call_records": [_call_record(record) for record in adapter.records],
            "error_type": type(error).__name__,
            "error_message": str(error),
            "traceback": traceback.format_exc(),
            "preservation_errors": preservation_errors,
            "started_at": started_at,
            "failed_at": datetime.now(UTC),
        }
        digest = _json_digest(failure)
        write_immutable_json(run_dir / "failed-receipt.json", failure, digest)
        print(json.dumps({**failure, "receipt_digest": digest}, indent=2, default=str))
        return 1


def _ask_public_questions(
    executor: CompanyYearCorpusExecutor,
    connect: ConnectionFactory,
    state: Any,
    *,
    contract_version: str,
) -> list[dict[str, object]]:
    if contract_version == "v1":
        prompts = (
            ("current-cause", "What corrected cause was identified for Product 01D98D?"),
            (
                "public-history",
                "What was publicly acknowledged about Product 01D98D before the corrected cause?",
            ),
        )
    else:
        prompts = (
            (
                "corrected-cause",
                "What caused Product 01D98D's 2024 availability incident, and which earlier "
                "suspected cause was ruled out?",
            ),
            (
                "current-status",
                "What is the current status of Product 01D98D's incident and remediation?",
            ),
        )
    results: list[dict[str, object]] = []
    for key, question in prompts:
        before = canonical_table_counts(connect, state.tenant_id)
        answer = None
        error: Exception | None = None
        try:
            answer = executor.ask_saved_question(
                state,
                question,
                principal_compartments=(),
                question_run_id=RunId(f"company-demo-live-{contract_version}-{key}"),
            )
        except Exception as caught:
            error = caught
        after = canonical_table_counts(connect, state.tenant_id)
        answer_payload = None if answer is None else answer.model_dump(mode="json")
        cited_ids = _cited_evidence_ids(answer_payload)
        results.append(
            {
                "key": key,
                "question": question,
                "answer": answer_payload,
                "error_type": None if error is None else type(error).__name__,
                "error_message": None if error is None else str(error),
                "canonical_counts_before": before,
                "canonical_counts_after": after,
                "canonical_state_unchanged": before == after,
                "cited_evidence_ids": cited_ids,
                "restricted_citation_ids": _restricted_evidence_ids(
                    connect,
                    state.tenant_id,
                    cited_ids,
                ),
            }
        )
    return results


def _invariants_v1(
    *,
    state_next_ordinal: int,
    records: tuple[EvaluationCallRecord, ...],
    questions: list[dict[str, object]],
    timeline: list[dict[str, object]],
    current_meanings: list[str],
) -> list[str]:
    failures: list[str] = []
    if state_next_ordinal != LIVE_CANARY_SIGNAL_COUNT + 1:
        failures.append("three_batches_complete")
    if not 1 <= len(records) <= PHYSICAL_CALL_LIMIT or not all(item.succeeded for item in records):
        failures.append("bounded_contract_valid_model_calls")
    summaries = [str(item["summary"]) for item in timeline]
    if not summaries:
        failures.append("real_state_mutation")
    corrected = any("expired service credential" in item for item in summaries + current_meanings)
    initial = any("network saturation" in item for item in summaries + current_meanings)
    if not corrected or not initial:
        failures.append("real_correction_or_historical_reactivation")
    if any(item["answer"] is None for item in questions):
        failures.append("two_grounded_answers")
    if any(not item["cited_evidence_ids"] for item in questions):
        failures.append("two_grounded_answers")
    if any(not item["canonical_state_unchanged"] for item in questions):
        failures.append("questions_are_read_only")
    if any(item["restricted_citation_ids"] for item in questions):
        failures.append("no_restricted_leakage")
    return list(dict.fromkeys(failures))


def _target_timeline(
    connect: ConnectionFactory,
    tenant_id: TenantId,
    timeline: list[dict[str, object]],
    canonical_name: str,
) -> list[dict[str, object]]:
    with connect() as connection:
        row = connection.execute(
            """
            SELECT object_id
            FROM objects.objects
            WHERE tenant_id = %s AND canonical_name = %s
            """,
            (str(tenant_id), canonical_name),
        ).fetchone()
    if row is None:
        return []
    object_id = str(row[0])
    return [item for item in timeline if item["object_id"] == object_id]


def _state_timeline(connect: ConnectionFactory, tenant_id: TenantId) -> list[dict[str, object]]:
    with connect() as connection:
        rows = connection.execute(
            """
            SELECT effect.object_id, effect.state_version,
                   COALESCE(
                       effect.summary,
                       (
                           SELECT string_agg(entry.statement, E'\n' ORDER BY entry.entry_id)
                           FROM semantic_runs.object_local_state_entry_versions AS entry
                           WHERE entry.tenant_id = effect.tenant_id
                             AND entry.entry_version_id = ANY(effect.active_entry_version_ids)
                       )
                   ) AS summary,
                   effect.supporting_evidence_ids, effect.formation_context,
                   effect.effect_digest, effect.active_entry_version_ids
            FROM semantic_runs.object_local_state_effects AS effect
            WHERE effect.tenant_id = %s
            ORDER BY effect.object_id, effect.state_version
            """,
            (str(tenant_id),),
        ).fetchall()
    return [
        {
            "object_id": str(row[0]),
            "state_version": int(row[1]),
            "summary": None if row[2] is None else str(row[2]),
            "supporting_evidence_ids": list(row[3]),
            "historical_state_inputs": (
                [] if row[4] is None else row[4].get("historical_state_inputs", [])
            ),
            "effect_digest": str(row[5]),
            "active_entry_version_ids": [] if row[6] is None else list(row[6]),
        }
        for row in rows
    ]


def _current_meanings(connect: ConnectionFactory, tenant_id: TenantId) -> list[str]:
    with connect() as connection:
        rows = connection.execute(
            """
            SELECT proposition.meaning
            FROM memory.propositions AS proposition
            WHERE proposition.tenant_id = %s
              AND NOT EXISTS (
                  SELECT 1 FROM memory.proposition_retirements AS retirement
                  WHERE retirement.tenant_id = proposition.tenant_id
                    AND retirement.proposition_id = proposition.proposition_id
              )
              AND NOT EXISTS (
                  SELECT 1 FROM memory.proposition_links AS link
                  WHERE link.tenant_id = proposition.tenant_id
                    AND link.predecessor_id = proposition.proposition_id
              )
            ORDER BY proposition.meaning
            """,
            (str(tenant_id),),
        ).fetchall()
    return [str(row[0]) for row in rows]


def _cited_evidence_ids(answer: Any) -> list[str]:
    if answer is None:
        return []
    segments = answer.get("segments", [])
    return [
        str(citation["evidence_id"]) for segment in segments for citation in segment["citations"]
    ]


def _restricted_evidence_ids(
    connect: ConnectionFactory,
    tenant_id: TenantId,
    evidence_ids: list[str],
) -> list[str]:
    if not evidence_ids:
        return []
    with connect() as connection:
        rows = connection.execute(
            """
            SELECT evidence_id
            FROM evidence.items
            WHERE tenant_id = %s
              AND evidence_id = ANY(%s)
              AND cardinality(access_compartments) > 0
            ORDER BY evidence_id
            """,
            (str(tenant_id), evidence_ids),
        ).fetchall()
    return [str(row[0]) for row in rows]


def _call_record(record: EvaluationCallRecord) -> dict[str, object]:
    return {
        "ordinal": record.ordinal,
        "semantic_phase": record.semantic_phase,
        "semantic_request_characters": record.semantic_request_characters,
        "rendered_prompt_characters": record.rendered_prompt_characters,
        "usage": record.usage.model_dump(mode="json"),
        "succeeded": record.succeeded,
        "token_counts_are_estimates": record.token_counts_are_estimates,
        "response_kind": record.response_kind,
        "error_type": record.error_type,
        "failure_category": record.failure_category,
        "prompt_component_sizes": (
            None
            if record.prompt_component_sizes is None
            else record.prompt_component_sizes.__dict__
        ),
        "semantic_run_id": record.semantic_run_id,
    }


def _create_database() -> tuple[str, str]:
    database = f"fyralis_demo_live_{uuid.uuid4().hex[:12]}"
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    database_url = f"postgresql:///{database}"
    with psycopg.connect(database_url) as connection:
        apply_migrations(connection)
    return database, database_url


def _runtime_manifest() -> dict[str, object]:
    return company_demo_runtime_manifest(ROOT, Path(__file__))


def _json_digest(payload: Mapping[str, object]) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, default=str, separators=(",", ":")).encode()
    ).hexdigest()


if __name__ == "__main__":
    raise SystemExit(main())
