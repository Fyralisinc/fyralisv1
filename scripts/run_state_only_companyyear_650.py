#!/usr/bin/env python3
"""Qualify temporal State-only CompanyYear maintenance on a 650-signal prefix.

This runner is provider-free by construction. It materializes generator v7, executes the real
CompanyYear ingestion, Assimilation, Reconciliation, State-entry, question, replay, export, and
PostgreSQL paths, and rejects temporal regression, weak-source State, Proposition writes, and
source-description leakage.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import re
import subprocess
import traceback
import uuid
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg
from psycopg import Connection, sql

from fyralis.foundation import RunId, TenantId
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop import RunCapability
from fyralis_evaluation.companyyear import (
    CompanyYearCorpusExecutor,
    CorpusExecutionConfig,
    CorpusExecutionState,
    MutableCorpusClock,
)
from fyralis_evaluation.companyyear_bundle import (
    canonical_table_counts,
    dump_postgres_database,
    export_tenant_state,
    file_digest,
    json_digest,
    tenant_table_counts,
    write_atomic_json,
    write_immutable_json,
)
from fyralis_evaluation.corpus import CorpusPartition
from fyralis_evaluation.long_horizon import (
    _SOURCE_CATEGORY_DESCRIPTIONS,
    GeneratedLongHorizonCompany,
    LongHorizonCheckpoint,
    LongHorizonCorpusManifest,
    LongHorizonFact,
    LongHorizonMaterializedCompany,
    LongHorizonMaterializedCorpus,
    LongHorizonOracleEvent,
    LongHorizonQuestion,
    LongHorizonSignal,
    MassiveCompanyGenerator,
    OracleOperation,
    _materialized_corpus_digest,
    _metrics,
    _records_digest,
    _write_jsonl_gzip,
    assert_long_horizon_minimums,
    validate_generated_long_horizon_company,
    validate_materialized_corpus,
)
from fyralis_evaluation.native_sources import native_source_profiles
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]
KIND = "state-only-companyyear-650-v2"
SIGNAL_COUNT = 650
MANIFEST = ROOT / "fyralis_evaluation" / "state_only_companyyear_650_manifest_v2.json"
ARTIFACT_ROOT = ROOT / "artifacts" / "evaluation" / KIND
CORPUS_DIR = ARTIFACT_ROOT / "corpus"
RUN_ROOT = ARTIFACT_ROOT / "runs"
RECEIPT = ARTIFACT_ROOT / "provider-free-receipt.json"
ConnectionFactory = Callable[[], Connection[Any]]
_PROJECT_STATUS = re.compile(
    r"\b(Project [A-F0-9]{6}) is "
    r"(queued|in review|blocked|watching|complete|needs follow-up)\b"
)
_OPERATIONAL_METRIC = re.compile(r"\bOperational metric (\d+)\b")


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--corpus", type=Path, default=CORPUS_DIR)
    parser.add_argument("--run-root", type=Path, default=RUN_ROOT)
    parser.add_argument("--receipt", type=Path, default=RECEIPT)
    parser.add_argument("--materialize", action="store_true")
    parser.add_argument("--materialize-only", action="store_true")
    args = parser.parse_args(argv)

    manifest = LongHorizonCorpusManifest.load(args.manifest)
    if args.materialize or not (args.corpus / "manifest.json").exists():
        corpus = materialize_prefix_corpus(manifest, args.corpus)
    else:
        corpus = validate_materialized_corpus(manifest, args.corpus)
    if args.materialize_only:
        print(
            json.dumps(
                {
                    "corpus_digest": corpus.corpus_digest,
                    "signals_per_company": SIGNAL_COUNT,
                },
                indent=2,
            )
        )
        return 0

    runtime = _runtime_manifest()
    run_id = f"provider-free-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}"
    run_dir = args.run_root / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    started_at = datetime.now(UTC)
    database: str | None = None
    try:
        if runtime["git_dirty"]:
            raise RuntimeError("State-only qualification must start from a clean worktree")
        database, database_url = _create_database()
        result = _execute(
            database_url,
            corpus_dir=args.corpus,
            corpus=corpus,
            run_dir=run_dir,
        )
        failed = _failed_invariants(result)
        receipt = {
            "schema_version": 1,
            "kind": KIND,
            "passed": not failed,
            "failed_invariants": failed,
            "runtime": runtime,
            "corpus": {
                "generator_version": corpus.generator_version,
                "manifest_digest": corpus.manifest_digest,
                "corpus_digest": corpus.corpus_digest,
                "signals_per_company": SIGNAL_COUNT,
                "source_channel_count": corpus.source_channel_count,
                "path": str(args.corpus.resolve()),
            },
            "composition": result["composition"],
            "execution": result["execution"],
            "postgres": result["postgres"],
            "source_evidence_boundary": result["source_evidence_boundary"],
            "state_quality": result["state_quality"],
            "saved_question": result["saved_question"],
            "replay": result["replay"],
            "artifacts": result["artifacts"],
            "database": {
                "name": database,
                "identity": hashlib.sha256(database_url.encode()).hexdigest(),
                "retained": True,
            },
            "provider_calls": 0,
            "live_llm_tests_run": False,
            "system_quality_claim": False,
            "proof_boundary": {
                "proved": [
                    "The v7 650-signal prefix completes through real CompanyYear PostgreSQL paths.",
                    "Normal Assimilation and Reconciliation use only the object_state capability.",
                    "Project status uses bounded entry lifecycle with no Proposition write path.",
                    "Late older Evidence and sole stale or ambiguous Evidence cannot regress "
                    "current State.",
                    "Source descriptions remain outside Evidence and State statements.",
                    "A saved read-only question is answered from authorized Evidence.",
                    "A completed execution replays without canonical or semantic drift.",
                ],
                "not_proved": [
                    "Live-model semantic quality",
                    "Periodic Learning Loop",
                    "Synthesized State-entry formation lineage",
                    "Legacy Proposition migration or read-only cutover",
                    "Deployment or production operation",
                ],
            },
            "started_at": started_at,
            "finished_at": datetime.now(UTC),
        }
        digest = json_digest(receipt)
        write_atomic_json(run_dir / "receipt.json", {**receipt, "receipt_digest": digest})
        if failed:
            write_immutable_json(run_dir / "failed-receipt.json", receipt, digest)
        else:
            write_immutable_json(args.receipt, receipt, digest)
        print(
            json.dumps(
                {
                    "passed": not failed,
                    "failed_invariants": failed,
                    "receipt": str(args.receipt.resolve()),
                    "receipt_digest": digest,
                    "run_dir": str(run_dir.resolve()),
                    "database": database,
                },
                indent=2,
            )
        )
        return 0 if not failed else 1
    except Exception as error:
        failure = {
            "schema_version": 1,
            "kind": KIND,
            "passed": False,
            "failed_invariants": ["runner_exception"],
            "error_type": type(error).__name__,
            "error_message": str(error),
            "traceback": traceback.format_exc(),
            "provider_calls": 0,
            "database": database,
            "started_at": started_at,
            "failed_at": datetime.now(UTC),
        }
        write_atomic_json(run_dir / "failed-receipt.json", failure)
        print(json.dumps(failure, indent=2, default=str), file=__import__("sys").stderr)
        return 1


def materialize_prefix_corpus(
    manifest: LongHorizonCorpusManifest,
    output_dir: Path,
    *,
    signal_count: int = SIGNAL_COUNT,
    kind: str = KIND,
) -> LongHorizonMaterializedCorpus:
    if signal_count < 1:
        raise ValueError("signal_count must be positive")
    output_dir.mkdir(parents=True, exist_ok=True)
    runtime_dir = output_dir / "runtime"
    oracle_dir = output_dir / "oracle"
    manifest_digest = _records_digest((manifest,))
    profile_file = _write_jsonl_gzip(
        runtime_dir / "native-source-profiles.jsonl.gz",
        native_source_profiles(),
        output_dir,
    )
    companies: list[LongHorizonMaterializedCompany] = []
    generator = MassiveCompanyGenerator()
    structure: dict[str, object] = {}
    for spec in manifest.companies:
        full = generator.generate(manifest, spec)
        if len(full.signals) < signal_count:
            raise ValueError(f"{spec.company_id} has fewer than {signal_count} signals")
        selected_signals = full.signals[:signal_count]
        selected_ids = {item.signal_id for item in selected_signals}
        native_by_id = {item.delivery_id: item for item in full.native_records}
        native_records = tuple(native_by_id[item.signal_id] for item in selected_signals)
        oracle = tuple(
            item
            for item in full.oracle
            if item.signal_id in selected_ids and set(item.fact.basis_signal_ids) <= selected_ids
        )
        checkpoint = _prefix_checkpoint(full, selected_signals, oracle, signal_count=signal_count)
        checkpoints = (checkpoint,)
        metrics = _metrics(
            spec,
            full.sources,
            full.entities,
            native_records,
            selected_signals,
            oracle,
            checkpoints,
        )
        reduced = GeneratedLongHorizonCompany(
            spec=spec,
            sources=full.sources,
            entities=full.entities,
            native_records=native_records,
            signals=selected_signals,
            oracle=oracle,
            checkpoints=checkpoints,
            metrics=metrics,
        )
        validate_generated_long_horizon_company(reduced)
        assert_long_horizon_minimums(metrics, manifest.minimums)
        prefix = spec.partition.value
        files = {
            "sources": _write_jsonl_gzip(
                runtime_dir / f"{prefix}-sources.jsonl.gz", reduced.sources, output_dir
            ),
            "entities": _write_jsonl_gzip(
                runtime_dir / f"{prefix}-entities.jsonl.gz", reduced.entities, output_dir
            ),
            "native_records": _write_jsonl_gzip(
                runtime_dir / f"{prefix}-native-records.jsonl.gz",
                reduced.native_records,
                output_dir,
            ),
            "signals": _write_jsonl_gzip(
                runtime_dir / f"{prefix}-signals.jsonl.gz", reduced.signals, output_dir
            ),
            "oracle": _write_jsonl_gzip(
                oracle_dir / f"{prefix}-oracle.jsonl.gz", reduced.oracle, output_dir
            ),
            "checkpoints": _write_jsonl_gzip(
                oracle_dir / f"{prefix}-checkpoints.jsonl.gz",
                reduced.checkpoints,
                output_dir,
            ),
        }
        companies.append(LongHorizonMaterializedCompany(company=spec, metrics=metrics, **files))
        trajectory = [_trajectory_record(item) for item in selected_signals]
        structure_details: dict[str, object] = {
            "signal_count": len(selected_signals),
            "role_counts": {key.value: value for key, value in metrics.role_counts.items()},
            "signal_structure_digest": json_digest(trajectory),
        }
        if spec.partition == CorpusPartition.OPEN:
            legacy_manifest = manifest.model_copy(
                update={"generator_version": MassiveCompanyGenerator.VERSION}
            )
            legacy = generator.generate(legacy_manifest, spec)
            legacy_trajectory = [_trajectory_record(item) for item in legacy.signals[:signal_count]]
            if trajectory != legacy_trajectory:
                raise ValueError("v6 prefix trajectory differs structurally from frozen v5")
            structure_details["matches_v5_650_trajectory"] = True
            structure_details["v5_signal_structure_digest"] = json_digest(legacy_trajectory)
        structure[prefix] = structure_details
    frozen = tuple(companies)
    corpus = LongHorizonMaterializedCorpus(
        generator_version=manifest.generator_version,
        manifest_digest=manifest_digest,
        native_profiles=profile_file,
        source_channel_count=len(native_source_profiles()),
        companies=frozen,
        total_signals=sum(item.metrics.signal_count for item in frozen),
        total_native_records=sum(item.metrics.native_record_count for item in frozen),
        total_semantic_events=sum(item.metrics.semantic_event_count for item in frozen),
        total_questions=sum(item.metrics.question_count for item in frozen),
        corpus_digest=_materialized_corpus_digest(manifest_digest, profile_file, frozen),
    )
    write_atomic_json(output_dir / "manifest.json", corpus.model_dump(mode="json"))
    write_atomic_json(
        output_dir / "selection.json",
        {
            "schema_version": 1,
            "kind": kind,
            "generator_version": manifest.generator_version,
            "manifest_digest": manifest_digest,
            "corpus_digest": corpus.corpus_digest,
            "signals_per_company": signal_count,
            "companies": structure,
        },
    )
    return validate_materialized_corpus(manifest, output_dir)


def _trajectory_record(signal: LongHorizonSignal) -> dict[str, object]:
    return {
        "ordinal": signal.ordinal,
        "source_key": signal.source_key,
        "role": signal.role,
        "entity_ids": signal.entity_ids,
        "occurred_at": signal.occurred_at,
        "arrived_at": signal.arrived_at,
    }


def _prefix_checkpoint(
    generated: GeneratedLongHorizonCompany,
    signals: tuple[LongHorizonSignal, ...],
    oracle: tuple[LongHorizonOracleEvent, ...],
    *,
    signal_count: int = SIGNAL_COUNT,
) -> LongHorizonCheckpoint:
    events_by_ordinal: dict[int, list[LongHorizonOracleEvent]] = {}
    for event in oracle:
        events_by_ordinal.setdefault(event.signal_ordinal, []).append(event)
    current: dict[str, LongHorizonFact] = {}
    for signal in signals:
        for event in events_by_ordinal.get(signal.ordinal, ()):
            if event.operation == OracleOperation.RETIRE:
                current.pop(event.fact.fact_key, None)
            else:
                current[event.fact.fact_key] = event.fact
    facts = tuple(sorted(current.values(), key=lambda item: item.fact_key))
    if not facts:
        raise ValueError("signal prefix has no current oracle fact for its sealed checkpoint")
    focus = next((item for item in facts if not item.required_compartments), facts[0])
    entity = next(item for item in generated.entities if item.entity_id == focus.subject_id)
    question = LongHorizonQuestion(
        question_id=f"{generated.spec.company_id}-state-only-{signal_count}-question",
        after_ordinal=signal_count,
        as_of=signals[-1].arrived_at,
        principal_compartments=focus.required_compartments,
        question=f"What current information is recorded about {entity.canonical_name}?",
        required_fact_keys=(focus.fact_key,),
        required_fragments=(entity.canonical_name,),
    )
    visible: Counter[str] = Counter()
    public = 0
    for fact in facts:
        if not fact.required_compartments:
            public += 1
        for compartment in fact.required_compartments:
            visible[compartment] += 1
    return LongHorizonCheckpoint(
        checkpoint_id=f"{generated.spec.company_id}-state-only-{signal_count}-checkpoint",
        after_ordinal=signal_count,
        as_of=signals[-1].arrived_at,
        current_facts=facts,
        current_fact_digest=_records_digest(facts),
        public_fact_count=public,
        compartment_fact_counts=dict(sorted(visible.items())),
        questions=(question,),
    )


def _execute(
    database_url: str,
    *,
    corpus_dir: Path,
    corpus: LongHorizonMaterializedCorpus,
    run_dir: Path,
) -> dict[str, object]:
    connect = _connect_factory(database_url)
    company = next(
        item for item in corpus.companies if item.company.partition == CorpusPartition.OPEN
    )
    config = CorpusExecutionConfig(
        assimilation_batch_size=10,
        search_before_finalization=False,
        provider_id="state-only-companyyear-provider-free-v2",
        model_version="deterministic-temporal-project-state-v2",
    )
    capabilities = frozenset({RunCapability.OBJECT_STATE})
    runtime_digest = _runtime_digest()
    database_identity = hashlib.sha256(database_url.encode()).hexdigest()
    state_path = run_dir / "state.json"
    event_log = run_dir / "events.jsonl"
    invocations: list[CorpusExecutionState] = []
    for maximum in (250, 200, 200):
        executor = CompanyYearCorpusExecutor.compose(
            connect,
            config=config,
            clock=(None if not invocations else MutableCorpusClock(invocations[-1].updated_at)),
            normal_write_capabilities=capabilities,
        )
        state = executor.execute_runtime(
            corpus_dir,
            corpus,
            company,
            (),
            runtime_digest=runtime_digest,
            database_identity=database_identity,
            state_path=state_path,
            execution_id=KIND,
            max_records=maximum,
            journal_path=event_log,
        )
        invocations.append(state)
    state = invocations[-1]
    executor = CompanyYearCorpusExecutor.compose(
        connect,
        config=config,
        clock=MutableCorpusClock(state.updated_at),
        normal_write_capabilities=capabilities,
    )
    question = _ask_state_question(executor, connect, state)
    snapshot_before = _qualification_snapshot(connect, state.tenant_id)
    replayed = executor.execute_runtime(
        corpus_dir,
        corpus,
        company,
        (),
        runtime_digest=runtime_digest,
        database_identity=database_identity,
        state_path=state_path,
        execution_id=KIND,
        max_records=1,
        journal_path=event_log,
    )
    snapshot_after = _qualification_snapshot(connect, state.tenant_id)
    postgres = _postgres_metrics(connect, state.tenant_id)
    boundary = _source_evidence_metrics(connect, state.tenant_id)
    state_quality = _state_quality_metrics(connect, state.tenant_id)
    portable = export_tenant_state(connect, state.tenant_id, run_dir / "tenant-state.jsonl.gz")
    database_dump = dump_postgres_database(database_url, run_dir / "database.dump")
    write_atomic_json(run_dir / "postgres.json", postgres)
    write_atomic_json(run_dir / "state-quality.json", state_quality)
    return {
        "composition": {
            "normal_write_capabilities": ["object_state"],
            "prompt_version": config.semantic_config(state_only=True).prompt_version,
            "protocol_version": config.semantic_config(state_only=True).protocol_version,
            "search_enabled": False,
            "investigations_enabled": False,
            "memory_writer_issued_tools": False,
        },
        "execution": {
            "invocation_next_ordinals": [item.next_ordinal for item in invocations],
            "completed": state.completed_at is not None,
            "next_ordinal": state.next_ordinal,
            "total_ordinals": state.total_ordinals,
            "counters": state.counters.model_dump(mode="json"),
        },
        "postgres": postgres,
        "source_evidence_boundary": boundary,
        "state_quality": state_quality,
        "saved_question": question,
        "replay": {
            "next_ordinal": replayed.next_ordinal,
            "completed": replayed.completed_at is not None,
            "snapshot_before": json_digest(snapshot_before),
            "snapshot_after": json_digest(snapshot_after),
            "matched": snapshot_before == snapshot_after,
        },
        "artifacts": {
            "event_log": {
                "path": str(event_log.resolve()),
                "sha256": file_digest(event_log),
            },
            "state": {"path": str(state_path.resolve()), "sha256": file_digest(state_path)},
            "portable_export": portable.model_dump(mode="json"),
            "database_dump": database_dump.model_dump(mode="json"),
        },
    }


def _ask_state_question(
    executor: CompanyYearCorpusExecutor,
    connect: ConnectionFactory,
    state: CorpusExecutionState,
    *,
    question_run_id: RunId | None = None,
    question_snapshot: RetrievalSnapshot | None = None,
) -> dict[str, object]:
    with connect() as connection:
        sample = connection.execute(
            """
            WITH latest AS (
                SELECT DISTINCT ON (effect.object_id, effect.access_scope_digest)
                       effect.tenant_id, effect.object_id, effect.active_entry_version_ids
                FROM semantic_runs.object_local_state_effects AS effect
                WHERE effect.tenant_id = %s
                ORDER BY effect.object_id, effect.access_scope_digest, effect.state_version DESC
            )
            SELECT object.canonical_name, entry.statement, entry.basis_evidence_ids[1],
                   evidence.content
            FROM latest
            CROSS JOIN LATERAL unnest(latest.active_entry_version_ids) AS active(entry_version_id)
            JOIN semantic_runs.object_local_state_entry_versions AS entry
              ON entry.tenant_id = latest.tenant_id
             AND entry.entry_version_id = active.entry_version_id
            JOIN objects.objects AS object
              ON object.tenant_id = latest.tenant_id AND object.object_id = latest.object_id
            JOIN evidence.items AS evidence
              ON evidence.tenant_id = latest.tenant_id
             AND evidence.evidence_id = entry.basis_evidence_ids[1]
            WHERE cardinality(evidence.access_compartments) = 0
            ORDER BY object.canonical_name
            LIMIT 1
            """,
            (str(state.tenant_id),),
        ).fetchone()
    if sample is None:
        raise RuntimeError("State-only qualification produced no public active status entry")
    project_name, statement, basis_evidence_id, evidence_content = sample
    match = _PROJECT_STATUS.search(str(evidence_content))
    if match is None:
        raise RuntimeError("sample State basis has no Project status")
    status = match.group(2)
    metric = _OPERATIONAL_METRIC.search(str(evidence_content))
    if metric is None:
        raise RuntimeError("sample State basis has no operational metric")
    question = (
        f'Which visible Evidence contains "{project_name} is {status}" and '
        f'"Operational metric {metric.group(1)}"?'
    )
    before = canonical_table_counts(connect, state.tenant_id)
    answer = executor.ask_saved_question(
        state,
        question,
        principal_compartments=(),
        question_run_id=question_run_id or RunId("state-only-companyyear-650-saved-question"),
        snapshot=question_snapshot,
    )
    after = canonical_table_counts(connect, state.tenant_id)
    cited = tuple(
        str(citation.evidence_id) for segment in answer.segments for citation in segment.citations
    )
    return {
        "question": question,
        "expected_project": str(project_name),
        "expected_status": status,
        "state_statement": str(statement),
        "state_basis_evidence_id": str(basis_evidence_id),
        "answer": answer.rendered_text,
        "cited_evidence_ids": cited,
        "cites_state_basis": str(basis_evidence_id) in cited,
        "read_only": before == after,
        "replayed": answer.replayed,
        "snapshot": answer.snapshot.model_dump(mode="json"),
    }


def _postgres_metrics(connect: ConnectionFactory, tenant_id: TenantId) -> dict[str, object]:
    with connect() as connection:
        proposition_row = connection.execute(
            "SELECT count(*) FROM memory.propositions WHERE tenant_id = %s",
            (str(tenant_id),),
        ).fetchone()
        commit_row = connection.execute(
            "SELECT count(*) FROM memory.memory_commits WHERE tenant_id = %s",
            (str(tenant_id),),
        ).fetchone()
        investigation_row = connection.execute(
            "SELECT count(*) FROM semantic_runs.investigations WHERE tenant_id = %s",
            (str(tenant_id),),
        ).fetchone()
        batches = connection.execute(
            """
            SELECT count(*), min(cardinality(ordinals)), max(cardinality(ordinals)),
                   sum(cardinality(ordinals))
            FROM (
                SELECT array_agg(member.ordinal ORDER BY member.ordinal) AS ordinals
                FROM workflow_assimilation.batches AS batch
                JOIN workflow_assimilation.batch_members AS member
                  ON member.tenant_id = batch.tenant_id AND member.batch_id = batch.batch_id
                WHERE batch.tenant_id = %s
                GROUP BY batch.batch_id
            ) AS membership
            """,
            (str(tenant_id),),
        ).fetchone()
        run_versions = connection.execute(
            """
            SELECT mode, prompt_version, protocol_version, count(*)
            FROM semantic_runs.runs
            WHERE tenant_id = %s
            GROUP BY mode, prompt_version, protocol_version
            ORDER BY mode, prompt_version, protocol_version
            """,
            (str(tenant_id),),
        ).fetchall()
    assert proposition_row is not None
    assert commit_row is not None
    assert investigation_row is not None
    assert batches is not None
    return {
        "canonical_counts": canonical_table_counts(connect, tenant_id),
        "tenant_counts": tenant_table_counts(connect, tenant_id),
        "propositions": int(proposition_row[0]),
        "memory_commits": int(commit_row[0]),
        "investigations": int(investigation_row[0]),
        "assimilation_batches": int(batches[0]),
        "minimum_batch_size": int(batches[1]),
        "maximum_batch_size": int(batches[2]),
        "assimilation_batch_members": int(batches[3]),
        "semantic_run_contracts": [
            {
                "mode": row[0],
                "prompt_version": row[1],
                "protocol_version": row[2],
                "count": int(row[3]),
            }
            for row in run_versions
        ],
    }


def _source_evidence_metrics(
    connect: ConnectionFactory,
    tenant_id: TenantId,
) -> dict[str, object]:
    descriptions = tuple(_SOURCE_CATEGORY_DESCRIPTIONS.values())
    with connect() as connection:
        evidence = tuple(
            row[0]
            for row in connection.execute(
                "SELECT content FROM evidence.items WHERE tenant_id = %s",
                (str(tenant_id),),
            ).fetchall()
        )
        sources = tuple(
            row[0]
            for row in connection.execute(
                "SELECT authority_notes FROM evidence.source_descriptors WHERE tenant_id = %s",
                (str(tenant_id),),
            ).fetchall()
        )
        state_text = tuple(
            value
            for row in connection.execute(
                """
                SELECT statement, close_reason
                FROM semantic_runs.object_local_state_entry_versions
                WHERE tenant_id = %s
                """,
                (str(tenant_id),),
            ).fetchall()
            for value in row
            if value is not None
        )
    evidence_leaks = sum(
        any(description in text for description in descriptions) for text in evidence
    )
    state_leaks = sum(
        any(description in text for description in descriptions) for text in state_text
    )
    described_sources = sum(
        any(description in text for description in descriptions) for text in sources
    )
    return {
        "source_descriptors": len(sources),
        "source_descriptors_with_category_description": described_sources,
        "evidence_rows": len(evidence),
        "source_description_evidence_rows": evidence_leaks,
        "source_description_state_rows": state_leaks,
    }


def _state_quality_metrics(
    connect: ConnectionFactory,
    tenant_id: TenantId,
) -> dict[str, object]:
    with connect() as connection:
        operations = connection.execute(
            """
            SELECT operation, count(*)
            FROM semantic_runs.object_local_state_entry_versions
            WHERE tenant_id = %s
            GROUP BY operation
            ORDER BY operation
            """,
            (str(tenant_id),),
        ).fetchall()
        cardinality = connection.execute(
            """
            SELECT COALESCE(max(cardinality(active_entry_version_ids)), 0),
                   count(DISTINCT object_id), count(*)
            FROM semantic_runs.object_local_state_effects
            WHERE tenant_id = %s
            """,
            (str(tenant_id),),
        ).fetchone()
        current_cardinality = connection.execute(
            """
            WITH latest AS (
                SELECT DISTINCT ON (tenant_id, object_id, access_scope_digest)
                       active_entry_version_ids
                FROM semantic_runs.object_local_state_effects
                WHERE tenant_id = %s
                ORDER BY tenant_id, object_id, access_scope_digest, state_version DESC
            )
            SELECT count(*) FILTER (WHERE cardinality(active_entry_version_ids) > 0),
                   COALESCE(sum(cardinality(active_entry_version_ids)), 0),
                   COALESCE(max(cardinality(active_entry_version_ids)), 0)
            FROM latest
            """,
            (str(tenant_id),),
        ).fetchone()
        duplicate_revision_row = connection.execute(
            """
            SELECT count(*)
            FROM semantic_runs.object_local_state_entry_versions AS revision
            JOIN semantic_runs.object_local_state_entry_versions AS predecessor
              ON predecessor.tenant_id = revision.tenant_id
             AND predecessor.entry_version_id = revision.predecessor_version_id
            WHERE revision.tenant_id = %s AND revision.operation = 'revise'
              AND revision.statement = predecessor.statement
            """,
            (str(tenant_id),),
        ).fetchone()
        non_project_row = connection.execute(
            """
            SELECT count(*)
            FROM semantic_runs.object_local_state_entry_versions AS entry
            JOIN objects.objects AS object
              ON object.tenant_id = entry.tenant_id AND object.object_id = entry.object_id
            WHERE entry.tenant_id = %s AND object.object_kind <> 'project'
            """,
            (str(tenant_id),),
        ).fetchone()
        statements = tuple(
            row[0]
            for row in connection.execute(
                """
                SELECT statement
                FROM semantic_runs.object_local_state_entry_versions
                WHERE tenant_id = %s AND statement IS NOT NULL
                """,
                (str(tenant_id),),
            ).fetchall()
        )
        entry_rows = connection.execute(
            """
            SELECT entry.entry_version_id, entry.operation, entry.predecessor_version_id,
                   entry.basis_evidence_ids, predecessor.basis_evidence_ids
            FROM semantic_runs.object_local_state_entry_versions AS entry
            LEFT JOIN semantic_runs.object_local_state_entry_versions AS predecessor
              ON predecessor.tenant_id = entry.tenant_id
             AND predecessor.entry_version_id = entry.predecessor_version_id
            WHERE entry.tenant_id = %s
            ORDER BY entry.entry_version_id
            """,
            (str(tenant_id),),
        ).fetchall()
        evidence_ids = sorted(
            {
                str(evidence_id)
                for row in entry_rows
                for basis in (row[3], row[4] or ())
                for evidence_id in basis
            }
        )
        evidence_rows = connection.execute(
            """
            SELECT evidence_id, source_instance_id, source_item_key, revision_key,
                   predecessor_revision_key, source_created_at, source_updated_at, attributes
            FROM evidence.items
            WHERE tenant_id = %s AND evidence_id = ANY(%s)
            """,
            (str(tenant_id), evidence_ids),
        ).fetchall()
    assert cardinality is not None
    assert current_cardinality is not None
    assert duplicate_revision_row is not None
    assert non_project_row is not None
    expected = re.compile(
        r"^Project [A-F0-9]{6} (?:is currently (?:queued|in review|blocked|watching)|"
        r"currently needs follow-up) according to the latest visible Evidence\.$"
    )
    evidence: dict[str, dict[str, Any]] = {
        str(row[0]): {
            "source_instance_id": str(row[1]),
            "source_item_key": str(row[2]),
            "revision_key": str(row[3]),
            "predecessor_revision_key": None if row[4] is None else str(row[4]),
            "source_created_at": row[5],
            "source_updated_at": row[6],
            "quality_flags": _quality_flags_from_attributes(row[7]),
        }
        for row in evidence_rows
    }
    temporal_regressions = 0
    stale_only_entry_versions = 0
    ambiguous_only_adds = 0
    direct_source_revisions = 0
    for _, operation, predecessor_version_id, basis_ids, predecessor_basis_ids in entry_rows:
        basis = [evidence[str(evidence_id)] for evidence_id in basis_ids]
        predecessor_basis = [
            evidence[str(evidence_id)] for evidence_id in (predecessor_basis_ids or ())
        ]
        if basis and all("stale_replica" in item["quality_flags"] for item in basis):
            stale_only_entry_versions += 1
        if (
            operation == "add"
            and basis
            and all("ambiguous_event_time" in item["quality_flags"] for item in basis)
        ):
            ambiguous_only_adds += 1
        if predecessor_version_id is None:
            continue
        direct_revision = any(
            candidate["source_instance_id"] == prior["source_instance_id"]
            and candidate["source_item_key"] == prior["source_item_key"]
            and candidate["predecessor_revision_key"] == prior["revision_key"]
            for candidate in basis
            for prior in predecessor_basis
        )
        if direct_revision:
            direct_source_revisions += 1
            continue
        candidate_effective_at = _reliable_effective_at(basis)
        predecessor_effective_at = _reliable_effective_at(predecessor_basis)
        if predecessor_effective_at is not None and (
            candidate_effective_at is None or candidate_effective_at < predecessor_effective_at
        ):
            temporal_regressions += 1
    return {
        "operations": {str(row[0]): int(row[1]) for row in operations},
        "state_effects": int(cardinality[2]),
        "objects_with_state": int(cardinality[1]),
        "maximum_active_entries_per_effect": int(cardinality[0]),
        "final_active_scopes": int(current_cardinality[0]),
        "final_active_entries": int(current_cardinality[1]),
        "final_maximum_active_entries_per_scope": int(current_cardinality[2]),
        "duplicate_revisions": int(duplicate_revision_row[0]),
        "non_project_entry_versions": int(non_project_row[0]),
        "observed_status_statement_count": len(statements),
        "unexpected_statement_count": sum(not expected.fullmatch(item) for item in statements),
        "temporal_regressions": temporal_regressions,
        "stale_only_entry_versions": stale_only_entry_versions,
        "ambiguous_only_adds": ambiguous_only_adds,
        "direct_source_revisions": direct_source_revisions,
    }


def _quality_flags_from_attributes(attributes: Any) -> frozenset[str]:
    return frozenset(
        str(key).removeprefix("quality.")
        for key, value in attributes
        if str(key).startswith("quality.") and str(value).casefold() in {"1", "true", "yes"}
    )


def _reliable_effective_at(evidence: list[dict[str, Any]]) -> datetime | None:
    values = [
        effective_at
        for item in evidence
        if "ambiguous_event_time" not in item["quality_flags"]
        and (effective_at := item["source_updated_at"] or item["source_created_at"]) is not None
    ]
    return max(values, default=None)


def _qualification_snapshot(
    connect: ConnectionFactory,
    tenant_id: TenantId,
) -> dict[str, object]:
    with connect() as connection:
        effects = connection.execute(
            """
            SELECT effect_digest, active_entry_set_digest
            FROM semantic_runs.object_local_state_effects
            WHERE tenant_id = %s
            ORDER BY object_id, access_scope_digest, state_version
            """,
            (str(tenant_id),),
        ).fetchall()
        entries = connection.execute(
            """
            SELECT entry_version_digest
            FROM semantic_runs.object_local_state_entry_versions
            WHERE tenant_id = %s
            ORDER BY object_id, access_scope_digest, entry_id, entry_version
            """,
            (str(tenant_id),),
        ).fetchall()
    return {
        "canonical_counts": canonical_table_counts(connect, tenant_id),
        "tenant_counts": tenant_table_counts(connect, tenant_id),
        "effects": effects,
        "entries": entries,
    }


def _failed_invariants(result: dict[str, object]) -> list[str]:
    failures: list[str] = []
    execution = result["execution"]
    postgres = result["postgres"]
    boundary = result["source_evidence_boundary"]
    quality = result["state_quality"]
    question = result["saved_question"]
    replay = result["replay"]
    assert isinstance(execution, dict)
    assert isinstance(postgres, dict)
    assert isinstance(boundary, dict)
    assert isinstance(quality, dict)
    assert isinstance(question, dict)
    assert isinstance(replay, dict)
    checks = {
        "three_invocation_exact_cursor": execution["invocation_next_ordinals"] == [251, 451, 651],
        "all_650_signals_completed": execution["completed"] and execution["next_ordinal"] == 651,
        "zero_propositions": postgres["propositions"] == 0 and postgres["memory_commits"] == 0,
        "zero_investigations": postgres["investigations"] == 0,
        "sixty_five_bounded_batches": (
            postgres["assimilation_batches"] == 65
            and postgres["minimum_batch_size"] > 0
            and postgres["maximum_batch_size"] <= 10
            and postgres["assimilation_batch_members"]
            == execution["counters"]["assimilation_routes"]
        ),
        "source_description_outside_evidence": (
            boundary["source_descriptors"] == 48
            and boundary["source_descriptors_with_category_description"] == 48
            and boundary["source_description_evidence_rows"] == 0
            and boundary["source_description_state_rows"] == 0
        ),
        "bounded_project_state": (
            quality["maximum_active_entries_per_effect"] <= 1
            and quality["final_maximum_active_entries_per_scope"] <= 1
            and quality["final_active_entries"] == quality["final_active_scopes"]
            and quality["non_project_entry_versions"] == 0
            and quality["unexpected_statement_count"] == 0
            and quality["duplicate_revisions"] == 0
        ),
        "temporal_and_source_quality_guarded": (
            quality["temporal_regressions"] == 0
            and quality["stale_only_entry_versions"] == 0
            and quality["ambiguous_only_adds"] == 0
        ),
        "state_lifecycle_exercised": all(
            quality["operations"].get(operation, 0) > 0 for operation in ("add", "revise", "close")
        ),
        "saved_question_grounded_and_read_only": (
            question["cites_state_basis"] and question["read_only"]
        ),
        "completed_replay_is_exact": replay["completed"] and replay["matched"],
    }
    failures.extend(name for name, passed in checks.items() if not passed)
    return failures


def _connect_factory(database_url: str) -> ConnectionFactory:
    def connect() -> Connection[Any]:
        return psycopg.connect(database_url)

    return connect


def _create_database() -> tuple[str, str]:
    database = f"fyralis_state_only_650_{uuid.uuid4().hex[:12]}"
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    database_url = f"postgresql:///{database}"
    with psycopg.connect(database_url) as connection:
        apply_migrations(connection)
    return database, database_url


def _runtime_digest() -> str:
    digest = hashlib.sha256()
    roots = (ROOT / "src" / "fyralis", ROOT / "migrations")
    source_files = [
        source_file
        for root in roots
        for source_file in root.rglob("*")
        if source_file.is_file() and source_file.suffix in {".json", ".py", ".sql"}
    ]
    source_files.append(Path(__file__).resolve())
    for source_file in sorted(source_files):
        digest.update(str(source_file.relative_to(ROOT)).encode())
        digest.update(b"\0")
        digest.update(source_file.read_bytes())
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


if __name__ == "__main__":
    raise SystemExit(main())
