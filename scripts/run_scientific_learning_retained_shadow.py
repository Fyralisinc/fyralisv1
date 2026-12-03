#!/usr/bin/env python3
"""Run one bounded scientific Learning shadow over the retained 10k-signal database."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg
from psycopg import Connection, sql

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import EvidenceId, PrincipalContext, PrincipalId, RunId, TenantId
from fyralis.objects import ObjectKind, ObjectRegistry, RegisterObjectRequest
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    LearningDiscoveryOutput,
    LearningDiscoveryRequest,
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    PostgresInvestigationStore,
    PostgresObjectLocalStateStore,
    PostgresScientificLearningLoop,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
    learning_compat,
    render_learning_discovery_prompt,
    render_learning_hypothesis_prompt,
)
from fyralis.semantic_loop.learning import PostgresLearningStateWriter
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = (
    ROOT / "artifacts" / "evaluation" / "companyyear-consequential-search-v21-10000x20-v2" / "run"
)
SOURCE_DUMP = SOURCE_ROOT / "database.dump"
SOURCE_STATE = SOURCE_ROOT / "execution-state.json"
EXPECTED_SOURCE_DUMP_SHA256 = "1bbb0ec539c6d3e260c56d614c0e1dddf8c4830ea42eeb302a107ebfa6cd48ff"
ARTIFACT_ROOT = ROOT / "artifacts" / "evaluation" / "scientific-learning-retained-10k-shadow-v1"
PREFLIGHT = ARTIFACT_ROOT / "provider-free-preflight-v7.json"
ASSAY_VERSION = "scientific-learning-retained-10k-shadow-v1"
DEFAULT_MAX_TRANSITIONS = 32
DEFAULT_MAX_SEEDS = 2
DEFAULT_CALL_LIMIT = 7


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _repository_path(path: Path) -> Path:
    return path.resolve() if path.is_absolute() else (ROOT / path).resolve()


def _receipt_preflight_reference(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()


def _runtime_manifest() -> dict[str, object]:
    names = (
        "scripts/run_scientific_learning_retained_shadow.py",
        "src/fyralis/providers/codex_cli.py",
        "src/fyralis/semantic_loop/scientific_learning.py",
        "src/fyralis/semantic_loop/learning.py",
        "migrations/manifest.json",
        "migrations/semantic_runs/016_scientific_learning.sql",
        "migrations/semantic_runs/017_scientific_learning_v4.sql",
        "migrations/semantic_runs/018_scientific_learning_v5.sql",
        "migrations/semantic_runs/019_scientific_learning_v6.sql",
        "migrations/semantic_runs/020_scientific_learning_v7.sql",
        "migrations/semantic_runs/021_scientific_learning_v8.sql",
        "migrations/semantic_runs/022_scientific_learning_v9.sql",
        "migrations/semantic_runs/023_scientific_learning_v10.sql",
        "migrations/semantic_runs/024_scientific_learning_v11.sql",
        "migrations/semantic_runs/025_investigation_question_capacity.sql",
        "migrations/retrieval/003_state_discovery.sql",
        "src/fyralis/semantic_loop/state_discovery.py",
        "src/fyralis/providers/openai_embeddings.py",
    )
    return {
        "commit": _git("rev-parse", "HEAD"),
        "files": {name: _sha256(ROOT / name) for name in names},
        "source_dump": str(SOURCE_DUMP.relative_to(ROOT)),
        "source_dump_sha256": _sha256(SOURCE_DUMP),
    }


def _preflight_payload() -> dict[str, object]:
    state = json.loads(SOURCE_STATE.read_text(encoding="utf-8"))
    runtime = _runtime_manifest()
    source_valid = all(
        (
            runtime["source_dump_sha256"] == EXPECTED_SOURCE_DUMP_SHA256,
            state.get("next_ordinal") == 10_001,
            state.get("counters", {}).get("evidence_appends") == 10_000,
            bool(state.get("tenant_id")),
            bool(state.get("worker_compartments")),
        )
    )
    return {
        "schema_version": 1,
        "kind": "scientific-learning-retained-shadow-preflight",
        "assay_version": ASSAY_VERSION,
        "provider_free": True,
        "physical_model_calls": 0,
        "runtime": runtime,
        "source": {
            "tenant_id": state["tenant_id"],
            "next_ordinal": state["next_ordinal"],
            "evidence_appends": state["counters"]["evidence_appends"],
            "worker_compartments": state["worker_compartments"],
        },
        "bounds": {
            "frontier_batches": 1,
            "max_transitions": DEFAULT_MAX_TRANSITIONS,
            "max_seeds": DEFAULT_MAX_SEEDS,
            "physical_call_limit": DEFAULT_CALL_LIMIT,
        },
        "passed": source_valid,
    }


def _validate_preflight(path: Path) -> None:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not all(
        (
            payload.get("provider_free") is True,
            payload.get("physical_model_calls") == 0,
            payload.get("passed") is True,
            payload.get("runtime") == _runtime_manifest(),
        )
    ):
        raise RuntimeError("retained Learning shadow requires a matching provider-free preflight")


class RecordingScientificModel:
    def __init__(self, provider: CodexCliProvider, *, call_limit: int) -> None:
        self.provider = provider
        self.call_limit = call_limit
        self.calls: list[dict[str, object]] = []

    def _call(
        self,
        stage: str,
        request: LearningDiscoveryRequest | LearningHypothesisRequest,
        prompt: str,
        invoke: Callable[[], LearningDiscoveryOutput | LearningHypothesisOutput],
    ) -> LearningDiscoveryOutput | LearningHypothesisOutput:
        if len(self.calls) >= self.call_limit:
            raise RuntimeError("scientific Learning retained-shadow call limit exhausted")
        record: dict[str, object] = {
            "ordinal": len(self.calls) + 1,
            "stage": stage,
            "started_at": datetime.now(UTC).isoformat(),
            "prompt_characters": len(prompt),
            "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
            "request": request.model_dump(mode="json"),
        }
        try:
            output = invoke()
        except Exception as error:
            record.update(
                {
                    "succeeded": False,
                    "completed_at": datetime.now(UTC).isoformat(),
                    "error_type": type(error).__name__,
                    "error_message": str(error),
                    "failure_category": getattr(error, "failure_category", None),
                    "diagnostic_response": (
                        getattr(error, "diagnostic_response_bytes", b"").decode(errors="replace")
                        if getattr(error, "diagnostic_response_bytes", None)
                        else None
                    ),
                }
            )
            self.calls.append(record)
            raise
        record.update(
            {
                "succeeded": True,
                "completed_at": datetime.now(UTC).isoformat(),
                "response": output.model_dump(mode="json"),
            }
        )
        self.calls.append(record)
        return output

    def discover_learning(self, request: LearningDiscoveryRequest) -> LearningDiscoveryOutput:
        output = self._call(
            "discovery",
            request,
            render_learning_discovery_prompt(request),
            lambda: self.provider.discover_learning(request),
        )
        assert isinstance(output, LearningDiscoveryOutput)
        return output

    def test_learning_hypothesis(
        self, request: LearningHypothesisRequest
    ) -> LearningHypothesisOutput:
        output = self._call(
            "hypothesis",
            request,
            render_learning_hypothesis_prompt(request),
            lambda: self.provider.test_learning_hypothesis(request),
        )
        assert isinstance(output, LearningHypothesisOutput)
        return output


def _create_database(database: str) -> None:
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        exists = admin.execute("SELECT 1 FROM pg_database WHERE datname=%s", (database,)).fetchone()
        if exists is not None:
            raise RuntimeError("refusing to replace an existing retained-shadow database")
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))


def _drop_database(database: str) -> None:
    if not database.startswith("fyralis_scientific_shadow_"):
        raise RuntimeError("refusing to drop a database outside the retained-shadow prefix")
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database)))


def _restore_database(database_url: str) -> None:
    subprocess.run(
        (
            "pg_restore",
            "--no-owner",
            "--no-privileges",
            "--dbname",
            database_url,
            str(SOURCE_DUMP),
        ),
        check=True,
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


def _counts(connection: Connection[Any], tenant_id: TenantId) -> dict[str, int]:
    statements = {
        "evidence": "SELECT count(*) FROM evidence.items WHERE tenant_id=%s",
        "observed_state_versions": (
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
            "WHERE tenant_id=%s AND formation_mode='observed'"
        ),
        "synthesized_state_versions": (
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
            "WHERE tenant_id=%s AND formation_mode='synthesized'"
        ),
        "investigations": "SELECT count(*) FROM semantic_runs.investigations WHERE tenant_id=%s",
        "learning_batches": (
            "SELECT count(*) FROM semantic_runs.learning_batches WHERE tenant_id=%s"
        ),
        "learning_seeds": "SELECT count(*) FROM semantic_runs.learning_seeds WHERE tenant_id=%s",
        "learning_searches": (
            "SELECT count(*) FROM semantic_runs.searches WHERE tenant_id=%s AND "
            "semantic_run_id LIKE 'scientific-retained-shadow-%%'"
        ),
    }
    result: dict[str, int] = {}
    for name, statement in statements.items():
        row = connection.execute(statement, (str(tenant_id),)).fetchone()
        assert row is not None
        result[name] = int(row[0])
    return result


def _new_rows(connection: Connection[Any], tenant_id: TenantId, run_id: RunId) -> dict[str, object]:
    batch = connection.execute(
        """
        SELECT learning_run_id, from_learning_sequence, through_learning_sequence,
               trigger_entry_version_ids, status, provider_calls, contract_version,
               terminal_outcome
        FROM semantic_runs.learning_batches WHERE tenant_id=%s AND learning_run_id=%s
        """,
        (str(tenant_id), str(run_id)),
    ).fetchone()
    seeds = connection.execute(
        """
        SELECT seed_id, seed_ordinal, seed_json, status, terminal_outcome
        FROM semantic_runs.learning_seeds WHERE tenant_id=%s AND learning_run_id=%s
        ORDER BY seed_ordinal
        """,
        (str(tenant_id), str(run_id)),
    ).fetchall()
    return {
        "batch": None
        if batch is None
        else {
            "learning_run_id": batch[0],
            "from_learning_sequence": batch[1],
            "through_learning_sequence": batch[2],
            "trigger_entry_version_ids": batch[3],
            "status": batch[4],
            "provider_calls": batch[5],
            "contract_version": batch[6],
            "terminal_outcome": batch[7],
        },
        "seeds": [
            {
                "seed_id": row[0],
                "seed_ordinal": row[1],
                "seed": row[2],
                "status": row[3],
                "terminal_outcome": row[4],
            }
            for row in seeds
        ],
    }


def _run_live(args: argparse.Namespace) -> int:
    _validate_preflight(args.preflight)
    source_state = json.loads(SOURCE_STATE.read_text(encoding="utf-8"))
    tenant_id = TenantId(source_state["tenant_id"])
    principal = PrincipalContext(
        tenant_id=tenant_id,
        principal_id=PrincipalId("companyyear-runtime-worker"),
        compartments=frozenset(source_state["worker_compartments"]),
        policy_version=1,
    )
    database = f"fyralis_scientific_shadow_{uuid.uuid4().hex[:12]}"
    database_url = f"postgresql:///{database}"
    destination = ARTIFACT_ROOT / "runs" / datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    destination.mkdir(parents=True, exist_ok=False)
    created = False
    model = RecordingScientificModel(
        CodexCliProvider(
            CodexCliConfig(
                model=args.model,
                reasoning_effort=args.reasoning_effort,
                timeout_seconds=args.timeout_seconds,
            )
        ),
        call_limit=args.call_limit,
    )
    started_at = datetime.now(UTC)
    error: dict[str, object] | None = None
    baseline: dict[str, int] | None = None
    final: dict[str, int] | None = None
    rows: dict[str, object] | None = None
    frontier_json: dict[str, object] | None = None
    outcomes: list[dict[str, object]] = []
    replay_verified = False
    passed = False
    try:
        _create_database(database)
        created = True
        _restore_database(database_url)

        def connect() -> Connection[Any]:
            return psycopg.connect(database_url)

        with connect() as connection:
            apply_migrations(connection)
            baseline = _counts(connection, tenant_id)
            trigger_row = connection.execute(
                """
                SELECT evidence_id FROM evidence.items WHERE tenant_id=%s
                ORDER BY evidence_sequence DESC LIMIT 1
                """,
                (str(tenant_id),),
            ).fetchone()
        if trigger_row is None:
            raise RuntimeError("retained corpus has no Evidence for a frozen snapshot")
        companyyear_object_id = (
            ObjectRegistry(connect, EvidenceLedger(connect))
            .register(
                RegisterObjectRequest(
                    tenant_id=tenant_id,
                    kind=ObjectKind.ORGANIZATION,
                    canonical_name=f"CompanyYear {source_state['company_id']}",
                ),
                f"companyyear-register-root-{source_state['company_id']}",
            )
            .object.object_id
        )
        retrieval = PostgresRetrieval(connect)
        scope_id = RunId(f"scientific-retained-shadow-snapshot-{uuid.uuid4().hex[:16]}")
        snapshot = retrieval.bootstrap(
            tenant_id,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=scope_id,
                trigger_evidence_id=EvidenceId(trigger_row[0]),
            ),
        ).snapshot
        states = PostgresObjectLocalStateStore(connect)
        loop = PostgresScientificLearningLoop(
            connect,
            model,
            states,
            PostgresLearningStateWriter(connect, states),
            PostgresInvestigationStore(connect),
        )
        learning_run_id = RunId(f"scientific-retained-shadow-{uuid.uuid4().hex[:20]}")
        frontier_request = ScientificLearningFrontierRequest(
            tenant_id=tenant_id,
            learning_run_id=learning_run_id,
            learning_scope=ASSAY_VERSION,
            principal=principal,
            min_meaningful_transitions=args.max_transitions,
            max_meaningful_transitions=args.max_transitions,
        )
        frontier = learning_compat.run_frontier_once(loop, frontier_request)
        frontier_json = frontier.model_dump(mode="json")
        calls_after_frontier = len(model.calls)
        replay = learning_compat.run_frontier_once(loop, frontier_request)
        if not replay.replayed or len(model.calls) != calls_after_frontier:
            raise RuntimeError("frontier replay contacted the model or changed identity")
        processed_seed_ids = frontier.seed_ids[: args.max_seeds]
        for seed_id in processed_seed_ids:
            seed_request = ScientificLearningSeedRequest(
                tenant_id=tenant_id,
                learning_scope=ASSAY_VERSION,
                principal=principal,
                snapshot=snapshot,
                seed_id=seed_id,
                fallback_owner_object_id=companyyear_object_id,
            )
            outcome = learning_compat.run_next_seed(loop, seed_request)
            if outcome is None:
                raise RuntimeError("queued Learning seed disappeared")
            outcomes.append(outcome.model_dump(mode="json"))
            calls_after_seed = len(model.calls)
            replayed = learning_compat.run_next_seed(loop, seed_request)
            if replayed is None or not replayed.replayed or len(model.calls) != calls_after_seed:
                raise RuntimeError("seed replay contacted the model or changed identity")
        replay_verified = True
        with connect() as connection:
            final = _counts(connection, tenant_id)
            rows = _new_rows(connection, tenant_id, learning_run_id)
    except Exception as caught:
        error = {
            "type": type(caught).__name__,
            "message": str(caught),
            "failure_category": getattr(caught, "failure_category", None),
        }
    finally:
        cleanup_error: str | None = None
        if created:
            try:
                _drop_database(database)
            except Exception as caught:
                cleanup_error = f"{type(caught).__name__}: {caught}"
        source_dump_after = _sha256(SOURCE_DUMP)
        passed = all(
            (
                error is None,
                cleanup_error is None,
                frontier_json is not None,
                replay_verified,
                source_dump_after == EXPECTED_SOURCE_DUMP_SHA256,
                len(model.calls) <= args.call_limit,
                all(bool(item.get("succeeded")) for item in model.calls),
            )
        )
        payload = {
            "schema_version": 1,
            "kind": "scientific-learning-retained-shadow-receipt",
            "assay_version": ASSAY_VERSION,
            "created_at": started_at.isoformat(),
            "completed_at": datetime.now(UTC).isoformat(),
            "runtime": _runtime_manifest(),
            "preflight": _receipt_preflight_reference(args.preflight),
            "preflight_sha256": _sha256(args.preflight),
            "source_dump_sha256_before": EXPECTED_SOURCE_DUMP_SHA256,
            "source_dump_sha256_after": source_dump_after,
            "source_database_modified": False,
            "clone_database": database,
            "clone_database_retained": cleanup_error is not None,
            "clone_reconstructable_from_source_dump": True,
            "clone_cleanup_error": cleanup_error,
            "model": args.model,
            "reasoning_effort": args.reasoning_effort,
            "timeout_seconds": args.timeout_seconds,
            "physical_call_limit": args.call_limit,
            "physical_model_calls": len(model.calls),
            "bounds": {
                "frontier_batches": 1,
                "max_transitions": args.max_transitions,
                "max_seeds": args.max_seeds,
            },
            "baseline_counts": baseline,
            "final_counts": final,
            "frontier": frontier_json,
            "seed_outcomes": outcomes,
            "replay_verified_without_model_calls": replay_verified,
            "new_rows": rows,
            "calls": model.calls,
            "error": error,
            "passed": passed,
        }
        receipt = destination / "receipt.json"
        receipt.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(
            json.dumps(
                {
                    "passed": passed,
                    "physical_model_calls": len(model.calls),
                    "frontier": frontier_json,
                    "seed_outcomes": outcomes,
                    "receipt": str(receipt),
                    "error": error,
                },
                sort_keys=True,
            )
        )
    return 0 if passed else 1


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    lane = parser.add_mutually_exclusive_group(required=True)
    lane.add_argument("--provider-free", action="store_true")
    lane.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--preflight", type=Path, default=PREFLIGHT)
    parser.add_argument("--max-transitions", type=int, default=DEFAULT_MAX_TRANSITIONS)
    parser.add_argument("--max-seeds", type=int, default=DEFAULT_MAX_SEEDS)
    parser.add_argument("--call-limit", type=int, default=DEFAULT_CALL_LIMIT)
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument(
        "--reasoning-effort", choices=("low", "medium", "high", "xhigh"), default="medium"
    )
    parser.add_argument("--timeout-seconds", type=float, default=240.0)
    args = parser.parse_args(argv)
    args.preflight = _repository_path(args.preflight)
    if not 3 <= args.max_transitions <= 64:
        parser.error("max transitions must be between 3 and 64")
    if not 0 <= args.max_seeds <= 4:
        parser.error("max seeds must be between 0 and 4")
    if args.call_limit < 1 + args.max_seeds * 3:
        parser.error("call limit must cover discovery plus three calls per selected seed")
    if args.provider_free:
        payload = _preflight_payload()
        rendered = json.dumps(payload, indent=2, sort_keys=True) + "\n"
        args.preflight.parent.mkdir(parents=True, exist_ok=True)
        if args.preflight.exists() and args.preflight.read_text(encoding="utf-8") != rendered:
            raise RuntimeError("refusing to overwrite an immutable retained-shadow preflight")
        args.preflight.write_text(rendered, encoding="utf-8")
        print(json.dumps({"passed": payload["passed"], "receipt": str(args.preflight)}))
        return 0 if payload["passed"] else 1
    return _run_live(args)


if __name__ == "__main__":
    raise SystemExit(main())
