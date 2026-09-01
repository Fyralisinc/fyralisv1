#!/usr/bin/env python3
"""Run the provider-free 18k State, Retrieval, Learning, and replay scale gate."""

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
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import psycopg
from psycopg import Connection, sql

from fyralis.app import compose_runtime
from fyralis.app.companyyear import (
    CompanyYearCorpusExecutor,
    CorpusExecutionConfig,
    CorpusExecutionState,
    MutableCorpusClock,
)
from fyralis.app.companyyear_bundle import (
    canonical_table_counts,
    dump_postgres_database,
    export_tenant_state,
    file_digest,
    json_digest,
    tenant_table_counts,
    write_atomic_json,
    write_immutable_json,
)
from fyralis.evaluation.corpus import CorpusPartition
from fyralis.evaluation.long_horizon import (
    LongHorizonCorpusManifest,
    LongHorizonMaterializedCorpus,
    MassiveCompanyGenerator,
    validate_materialized_corpus,
)
from fyralis.foundation import PrincipalContext, PrincipalId, RunId
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop import LearningRunRequest, RunCapability
from scripts.migrate import apply_migrations
from scripts.run_learning_end_to_end_canary import (
    _execute as execute_learning_probe,
)
from scripts.run_learning_end_to_end_canary import _ReferenceModel as ReferenceLearningModel
from scripts.run_state_only_companyyear_650 import MANIFEST as STATE_ONLY_MANIFEST
from scripts.run_state_only_companyyear_650 import (
    _ask_state_question,
    _postgres_metrics,
    _qualification_snapshot,
    _source_evidence_metrics,
    _state_quality_metrics,
    materialize_prefix_corpus,
)

ROOT = Path(__file__).resolve().parents[1]
KIND = "state-learning-companyyear-18k-v2"
SIGNAL_COUNT = 18_000
MANIFEST = STATE_ONLY_MANIFEST
ARTIFACT_ROOT = ROOT / "artifacts" / "evaluation" / KIND
CORPUS_DIR = ARTIFACT_ROOT / "corpus"
RUN_ROOT = ARTIFACT_ROOT / "runs"
RECEIPT = ARTIFACT_ROOT / "provider-free-receipt.json"
INVOCATION_LIMITS = (100, 900, 4_000, 5_000, 8_000)
EXPECTED_CURSORS = (101, 1_001, 5_001, 10_001, 18_001)
ConnectionFactory = Callable[[], Connection[Any]]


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
        corpus = materialize_prefix_corpus(
            manifest,
            args.corpus,
            signal_count=SIGNAL_COUNT,
            kind=KIND,
        )
    else:
        corpus = validate_materialized_corpus(manifest, args.corpus)
    _validate_corpus(corpus)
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
            raise RuntimeError("18k State-Learning qualification must start from a clean worktree")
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
            **result,
            "database": {
                "name": database,
                "identity": hashlib.sha256(database_url.encode()).hexdigest(),
                "retained": True,
            },
            "provider_calls": 0,
            "live_llm_tests_run": False,
            "proof_boundary": {
                "proved": [
                    "18,000 open-company signals complete through real CompanyYear "
                    "PostgreSQL paths",
                    "normal Assimilation and Reconciliation use only object_state writes",
                    "PostgreSQL Retrieval bootstraps every batch and answers one saved question "
                    "from Evidence at every checkpoint",
                    "late older and sole stale or ambiguous Evidence do not regress current State",
                    "periodic Learning checkpoints consume State sequences without calling on "
                    "one-sided cohorts",
                    "a companion-tenant grounded probe writes and replays one synthesized State "
                    "entry",
                    "a later probe turn receives that learned entry read only with exact "
                    "formation lineage",
                    "restart, terminal replay, export, and database dump preserve exact state",
                ],
                "not_proved": [
                    "18,000-signal live-model semantic quality",
                    "automatic analogous-Object discovery",
                    "embedding or vector-ranking quality",
                    "background scheduling",
                    "legacy Proposition migration, deployment, or production operation",
                ],
            },
            "started_at": started_at,
            "finished_at": datetime.now(UTC),
        }
        digest = json_digest(receipt)
        write_atomic_json(run_dir / "receipt.json", {**receipt, "receipt_digest": digest})
        target = args.receipt if not failed else run_dir / "failed-receipt.json"
        write_immutable_json(target, receipt, digest)
        print(
            json.dumps(
                {
                    "passed": not failed,
                    "failed_invariants": failed,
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
        print(json.dumps(failure, indent=2, default=str), file=sys.stderr)
        return 1


def _execute(
    database_url: str,
    *,
    corpus_dir: Path,
    corpus: LongHorizonMaterializedCorpus,
    run_dir: Path,
    invocation_limits: tuple[int, ...] = INVOCATION_LIMITS,
) -> dict[str, object]:
    if not invocation_limits or any(limit < 1 for limit in invocation_limits):
        raise ValueError("18k invocation limits must be positive")
    connect = _connect_factory(database_url)
    company = next(
        item for item in corpus.companies if item.company.partition == CorpusPartition.OPEN
    )
    config = CorpusExecutionConfig(
        assimilation_batch_size=10,
        search_before_finalization=False,
        provider_id="state-learning-companyyear-provider-free-v2",
        model_version="deterministic-temporal-project-state-v2",
    )
    capabilities = frozenset({RunCapability.OBJECT_STATE})
    runtime_digest = _runtime_digest()
    database_identity = hashlib.sha256(database_url.encode()).hexdigest()
    state_path = run_dir / "state.json"
    event_log = run_dir / "events.jsonl"
    invocations: list[CorpusExecutionState] = []
    learning_checkpoints: list[dict[str, object]] = []
    question_checkpoints: list[dict[str, object]] = []
    learning_probe: dict[str, object] | None = None
    for maximum in invocation_limits:
        executor = CompanyYearCorpusExecutor.compose(
            connect,
            config=config,
            clock=None if not invocations else MutableCorpusClock(invocations[-1].updated_at),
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
        learning_checkpoints.append(
            _run_no_candidate_learning_checkpoint(connect, config, capabilities, state)
        )
        question_run_id = RunId(f"{KIND}-question-{state.next_ordinal - 1}")
        question = _ask_state_question(
            executor,
            connect,
            state,
            question_run_id=question_run_id,
        )
        question_replay = _ask_state_question(
            executor,
            connect,
            state,
            question_run_id=question_run_id,
            question_snapshot=RetrievalSnapshot.model_validate_json(
                json.dumps(question["snapshot"], separators=(",", ":"))
            ),
        )
        question_checkpoints.append(
            {
                "after_ordinal": state.next_ordinal - 1,
                "question": question,
                "replay": question_replay,
                "exact_replay": (
                    not question["replayed"]
                    and question_replay["replayed"]
                    and question["question"] == question_replay["question"]
                    and question["answer"] == question_replay["answer"]
                    and question["cited_evidence_ids"] == question_replay["cited_evidence_ids"]
                ),
            }
        )
        if learning_probe is None:
            probe_model = ReferenceLearningModel()
            learning_probe = execute_learning_probe(database_url, probe_model)
        write_atomic_json(
            run_dir / "checkpoint-progress.json",
            {
                "invocation_next_ordinals": [item.next_ordinal for item in invocations],
                "periodic_learning": learning_checkpoints,
                "question_checkpoints": question_checkpoints,
                "learning_probe": learning_probe,
            },
        )

    state = invocations[-1]
    executor = CompanyYearCorpusExecutor.compose(
        connect,
        config=config,
        clock=MutableCorpusClock(state.updated_at),
        normal_write_capabilities=capabilities,
    )
    saved_question = cast(dict[str, object], question_checkpoints[-1]["question"])
    corpus_postgres = _postgres_metrics(connect, state.tenant_id)
    source_boundary = _source_evidence_metrics(connect, state.tenant_id)
    corpus_state_quality = _state_quality_metrics(connect, state.tenant_id)

    assert learning_probe is not None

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
    before_tenant_counts = cast(dict[str, object], snapshot_before["tenant_counts"])
    after_tenant_counts = cast(dict[str, object], snapshot_after["tenant_counts"])
    final_counts = {
        "canonical": canonical_table_counts(connect, state.tenant_id),
        "tenant": tenant_table_counts(connect, state.tenant_id),
    }
    portable = export_tenant_state(connect, state.tenant_id, run_dir / "tenant-state.jsonl.gz")
    database_dump = dump_postgres_database(database_url, run_dir / "database.dump")
    write_atomic_json(run_dir / "corpus-postgres.json", corpus_postgres)
    write_atomic_json(run_dir / "corpus-state-quality.json", corpus_state_quality)
    write_atomic_json(run_dir / "learning-checkpoints.json", {"items": learning_checkpoints})
    write_atomic_json(run_dir / "question-checkpoints.json", {"items": question_checkpoints})
    write_atomic_json(run_dir / "learning-probe.json", learning_probe)
    return {
        "composition": {
            "normal_write_capabilities": ["object_state"],
            "prompt_version": config.semantic_config(state_only=True).prompt_version,
            "protocol_version": config.semantic_config(state_only=True).protocol_version,
            "search_enabled_for_ingestion": False,
            "saved_question_retrieval_enabled": True,
            "periodic_learning_invoked": True,
            "investigations_enabled": False,
            "memory_writer_issued_tools": False,
        },
        "execution": {
            "invocation_limits": invocation_limits,
            "invocation_next_ordinals": [item.next_ordinal for item in invocations],
            "completed": state.completed_at is not None,
            "next_ordinal": state.next_ordinal,
            "total_ordinals": state.total_ordinals,
            "counters": state.counters.model_dump(mode="json"),
        },
        "corpus_postgres": corpus_postgres,
        "source_evidence_boundary": source_boundary,
        "corpus_state_quality": corpus_state_quality,
        "periodic_learning": learning_checkpoints,
        "question_checkpoints": question_checkpoints,
        "learning_probe": learning_probe,
        "saved_question": saved_question,
        "replay": {
            "next_ordinal": replayed.next_ordinal,
            "completed": replayed.completed_at is not None,
            "snapshot_before": json_digest(snapshot_before),
            "snapshot_after": json_digest(snapshot_after),
            "matched": snapshot_before == snapshot_after,
            "changed_sections": [
                key for key in snapshot_before if snapshot_before[key] != snapshot_after.get(key)
            ],
            "tenant_count_changes": {
                key: {
                    "before": before_tenant_counts.get(key),
                    "after": after_tenant_counts.get(key),
                }
                for key in before_tenant_counts
                if before_tenant_counts.get(key) != after_tenant_counts.get(key)
            },
        },
        "final_counts": final_counts,
        "artifacts": {
            "event_log": {"path": str(event_log.resolve()), "sha256": file_digest(event_log)},
            "state": {"path": str(state_path.resolve()), "sha256": file_digest(state_path)},
            "corpus_postgres": _artifact(run_dir / "corpus-postgres.json"),
            "corpus_state_quality": _artifact(run_dir / "corpus-state-quality.json"),
            "learning_checkpoints": _artifact(run_dir / "learning-checkpoints.json"),
            "question_checkpoints": _artifact(run_dir / "question-checkpoints.json"),
            "learning_probe": _artifact(run_dir / "learning-probe.json"),
            "portable_export": portable.model_dump(mode="json"),
            "database_dump": database_dump.model_dump(mode="json"),
        },
    }


def _run_no_candidate_learning_checkpoint(
    connect: ConnectionFactory,
    config: CorpusExecutionConfig,
    capabilities: frozenset[RunCapability],
    state: CorpusExecutionState,
) -> dict[str, object]:
    model = ReferenceLearningModel()
    app = compose_runtime(
        connect,
        model,
        clock=MutableCorpusClock(state.updated_at),
        semantic_config=config.semantic_config(state_only=True),
        normal_write_capabilities=capabilities,
        learning_model=model,
    )
    assert app.learning_loop is not None
    principal = PrincipalContext(
        tenant_id=state.tenant_id,
        principal_id=PrincipalId("companyyear-runtime-worker"),
        compartments=frozenset(state.worker_compartments),
        policy_version=1,
    )
    outcome = app.learning_loop.run(
        LearningRunRequest(
            tenant_id=state.tenant_id,
            learning_run_id=RunId(f"{KIND}-checkpoint-{state.next_ordinal - 1}"),
            learning_scope="company",
            principal=principal,
        )
    )
    if model.learning_requests:
        raise RuntimeError("one-sided CompanyYear State unexpectedly invoked the Learning model")
    return outcome.model_dump(mode="json")


def _failed_invariants(result: dict[str, object]) -> list[str]:
    execution = cast(dict[str, Any], result["execution"])
    postgres = cast(dict[str, Any], result["corpus_postgres"])
    boundary = cast(dict[str, Any], result["source_evidence_boundary"])
    quality = cast(dict[str, Any], result["corpus_state_quality"])
    periodic = cast(list[dict[str, Any]], result["periodic_learning"])
    questions = cast(list[dict[str, Any]], result["question_checkpoints"])
    probe = cast(dict[str, Any], result["learning_probe"])
    question = cast(dict[str, Any], result["saved_question"])
    replay = cast(dict[str, Any], result["replay"])
    checks = {
        "five_invocation_exact_cursor": tuple(execution["invocation_next_ordinals"])
        == EXPECTED_CURSORS,
        "all_18000_signals_completed": (
            execution["completed"]
            and execution["next_ordinal"] == SIGNAL_COUNT + 1
            and execution["total_ordinals"] == SIGNAL_COUNT
        ),
        "zero_legacy_memory": (
            postgres["propositions"] == 0
            and postgres["memory_commits"] == 0
            and postgres["investigations"] == 0
        ),
        "eighteen_hundred_bounded_batches": (
            postgres["assimilation_batches"] == SIGNAL_COUNT // 10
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
        "periodic_learning_checkpointed_without_false_candidate": (
            len(periodic) == len(INVOCATION_LIMITS)
            and all(item["disposition"] in {"no_candidate", "no_work"} for item in periodic)
            and any(item["disposition"] == "no_candidate" for item in periodic)
            and all(item["provider_calls"] == 0 for item in periodic)
            and all(
                item["through_learning_sequence"] >= item["from_learning_sequence"]
                for item in periodic
            )
        ),
        "checkpoint_questions_grounded_read_only_and_replayed": (
            len(questions) == len(INVOCATION_LIMITS)
            and all(item["question"]["cites_state_basis"] for item in questions)
            and all(item["question"]["read_only"] for item in questions)
            and all(item["replay"]["read_only"] for item in questions)
            and all(item["exact_replay"] for item in questions)
        ),
        "companion_learning_probe_passed": probe["failed_invariants"] == [],
        "companion_learning_probe_wrote_and_replayed": (
            probe["learning_outcome"]["disposition"] == "written"
            and probe["learning_replay"]["replayed"]
            and probe["downstream_replay"]["replayed"]
            and probe["metrics"]["learning_provider_calls"] == 1
            and probe["retrieval_probe"]["expected_evidence_retrieved"]
            and probe["retrieval_probe"]["read_only"]
        ),
        "saved_question_grounded_and_read_only": (
            question["cites_state_basis"] and question["read_only"]
        ),
        "completed_replay_is_exact": replay["completed"] and replay["matched"],
    }
    return [name for name, passed in checks.items() if not passed]


def _validate_corpus(corpus: LongHorizonMaterializedCorpus) -> None:
    if corpus.generator_version != MassiveCompanyGenerator.STATE_ONLY_TEMPORAL_VERSION:
        raise ValueError("18k State-Learning gate requires the temporal State-only corpus")
    if any(item.metrics.signal_count != SIGNAL_COUNT for item in corpus.companies):
        raise ValueError("18k State-Learning gate requires exactly 18,000 signals per company")


def _artifact(path: Path) -> dict[str, object]:
    return {"path": str(path.resolve()), "sha256": file_digest(path), "bytes": path.stat().st_size}


def _connect_factory(database_url: str) -> ConnectionFactory:
    def connect() -> Connection[Any]:
        return psycopg.connect(database_url)

    return connect


def _create_database() -> tuple[str, str]:
    database = f"fyralis_state_learning_18k_{uuid.uuid4().hex[:12]}"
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
    source_files.extend(
        (
            Path(__file__).resolve(),
            ROOT / "scripts" / "run_state_only_companyyear_650.py",
            ROOT / "scripts" / "run_learning_end_to_end_canary.py",
        )
    )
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
