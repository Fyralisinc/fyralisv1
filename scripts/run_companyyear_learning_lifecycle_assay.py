#!/usr/bin/env python3
"""Qualify explicitly requested Learning lifecycle checkpoints over two three-record drains."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import tempfile
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from itertools import pairwise
from pathlib import Path
from typing import cast

import psycopg
from psycopg import Connection, sql

from fyralis.foundation import ObjectId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import (
    LearningDiscoveryOutput,
    LearningDiscoveryRequest,
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    RunCapability,
    render_learning_discovery_prompt,
    render_learning_hypothesis_prompt,
)
from fyralis_evaluation.companyyear import (
    CompanyYearCorpusExecutor,
    CorpusExecutionConfig,
    _worker_principal_from_state,
)
from fyralis_evaluation.companyyear_bundle import CorpusExecutionJournal, iter_execution_events
from scripts.migrate import apply_migrations
from tests.support.evaluation_companyyear_learning_lifecycle import (
    AutomaticLifecycleModel,
    _automatic_lifecycle_corpus,
)

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_ROOT = ROOT / "artifacts" / "evaluation" / "companyyear-learning-lifecycle-v2"
PREFLIGHT = ARTIFACT_ROOT / "provider-free-preflight-v1.json"
ASSAY_VERSION = "companyyear-learning-lifecycle-v2"


class RecordingLifecycleModel:
    def __init__(self, provider: CodexCliProvider) -> None:
        self._provider = provider
        self.calls: list[dict[str, object]] = []
        self.discovery_requests: list[LearningDiscoveryRequest] = []
        self.hypothesis_requests: list[LearningHypothesisRequest] = []

    def discover_learning(self, request: LearningDiscoveryRequest) -> LearningDiscoveryOutput:
        self.discovery_requests.append(request)
        return cast(
            LearningDiscoveryOutput,
            self._call(
                "discovery",
                request,
                render_learning_discovery_prompt(request),
                lambda: self._provider.discover_learning(request),
            ),
        )

    def test_learning_hypothesis(
        self, request: LearningHypothesisRequest
    ) -> LearningHypothesisOutput:
        self.hypothesis_requests.append(request)
        return cast(
            LearningHypothesisOutput,
            self._call(
                "hypothesis" if not request.search_rounds else "hypothesis_after_search",
                request,
                render_learning_hypothesis_prompt(request),
                lambda: self._provider.test_learning_hypothesis(request),
            ),
        )

    def _call(
        self,
        stage: str,
        request: LearningDiscoveryRequest | LearningHypothesisRequest,
        prompt: str,
        invoke: Callable[[], LearningDiscoveryOutput | LearningHypothesisOutput],
    ) -> LearningDiscoveryOutput | LearningHypothesisOutput:
        record: dict[str, object] = {
            "ordinal": len(self.calls) + 1,
            "stage": stage,
            "started_at": datetime.now(UTC).isoformat(),
            "prompt_characters": len(prompt),
            "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
            "request": request.model_dump(mode="json"),
        }
        self.calls.append(record)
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
            raise
        record.update(
            {
                "succeeded": True,
                "completed_at": datetime.now(UTC).isoformat(),
                "response": output.model_dump(mode="json"),
            }
        )
        return output


def _runtime_manifest() -> dict[str, object]:
    names = (
        "scripts/run_companyyear_learning_lifecycle_assay.py",
        "tests/app/test_companyyear_learning_lifecycle.py",
        "fyralis_evaluation/companyyear.py",
        "src/fyralis/providers/codex_cli.py",
        "src/fyralis/semantic_loop/scientific_learning.py",
    )
    return {
        "commit": _git("rev-parse", "HEAD"),
        "files": {name: _sha256(ROOT / name) for name in names},
    }


def _execute(
    connect: Callable[[], Connection[tuple[object, ...]]],
    database_url: str,
    root: Path,
    model: AutomaticLifecycleModel | RecordingLifecycleModel,
) -> dict[str, object]:
    corpus, company = _automatic_lifecycle_corpus(root)
    journal_path = root / "automatic-lifecycle-events.jsonl"
    state_path = root / "automatic-lifecycle-state.json"
    executor = CompanyYearCorpusExecutor.compose(
        connect,
        config=CorpusExecutionConfig(assimilation_batch_size=3),
        normal_write_capabilities=frozenset({RunCapability.OBJECT_STATE}),
        scientific_learning_model=model,
    )
    execution = {
        "runtime_digest": "e" * 64,
        "database_identity": hashlib.sha256(database_url.encode()).hexdigest(),
        "state_path": state_path,
        "execution_id": "automatic-companyyear-lifecycle-proof",
        "journal_path": journal_path,
    }

    def checkpoint(state):
        with connect() as connection:
            owner = connection.execute(
                "SELECT object_id FROM objects.objects WHERE tenant_id=%s "
                "AND object_kind='organization'",
                (str(state.tenant_id),),
            ).fetchone()
        assert owner is not None
        executor.run_learning_checkpoint(
            state,
            _worker_principal_from_state(state),
            CorpusExecutionJournal(journal_path, state.execution_id),
            fallback_owner_object_id=ObjectId(str(owner[0])),
            through_ordinal=state.next_ordinal - 1,
        )

    first = executor.execute_runtime(root, corpus, company, (), max_records=3, **execution)
    checkpoint(first)
    completed = executor.execute_runtime(root, corpus, company, (), **execution)
    checkpoint(completed)
    requests_before_replay = (
        len(model.discovery_requests),
        len(model.hypothesis_requests),
    )
    replayed = executor.execute_runtime(root, corpus, company, (), **execution)
    checkpoint(replayed)
    replay_zero_calls = requests_before_replay == (
        len(model.discovery_requests),
        len(model.hypothesis_requests),
    )
    events = tuple(iter_execution_events(journal_path))
    checkpoints = tuple(
        item for item in events if item.event_type == "automatic_learning_checkpoint"
    )
    with connect() as connection:
        synthesized = connection.execute(
            """
            SELECT entry_id, entry_version_id, entry_version, predecessor_version_id,
                   object_id, dimension, statement
            FROM semantic_runs.object_local_state_entry_versions
            WHERE tenant_id=%s AND formation_mode='synthesized'
            ORDER BY entry_version
            """,
            (str(completed.tenant_id),),
        ).fetchall()
        active_rows = connection.execute(
            """
            SELECT DISTINCT ON (object_id) object_id, active_entry_version_ids
            FROM semantic_runs.object_local_state_effects
            WHERE tenant_id=%s
            ORDER BY object_id, state_version DESC
            """,
            (str(completed.tenant_id),),
        ).fetchall()
        owner_rows = connection.execute(
            """
            SELECT object_id, object_kind FROM objects.objects WHERE tenant_id=%s
            """,
            (str(completed.tenant_id),),
        ).fetchall()
        investigations = connection.execute(
            "SELECT count(*) FROM semantic_runs.investigations WHERE tenant_id=%s",
            (str(completed.tenant_id),),
        ).fetchone()
    event_types = [item.event_type for item in events]
    drains_precede_checkpoints = all(
        "worker_drain" in event_types[: events.index(checkpoint)] for checkpoint in checkpoints
    )
    active_version_ids = {
        str(entry_version_id)
        for row in active_rows
        for entry_version_id in cast(list[object], row[1])
    }
    owner_kinds = {str(row[0]): row[1] for row in owner_rows}
    versions_by_entry: dict[str, list[tuple[object, ...]]] = {}
    for row in synthesized:
        versions_by_entry.setdefault(str(row[0]), []).append(row)
    revised_lineages = []
    for versions in versions_by_entry.values():
        ordered = sorted(versions, key=lambda row: cast(int, row[2]))
        for predecessor, successor in pairwise(ordered):
            if successor[3] == predecessor[1] and successor[4] == predecessor[4]:
                revised_lineages.append((predecessor, successor))
    active_companyyear_lineages = [
        (predecessor, successor)
        for predecessor, successor in revised_lineages
        if str(successor[1]) in active_version_ids
        and str(predecessor[1]) not in active_version_ids
        and owner_kinds.get(str(successor[4])) == "organization"
    ]
    same_lineage = bool(revised_lineages)
    one_active_successor = bool(active_companyyear_lineages)
    lifecycle_owner_kind = (
        None
        if not active_companyyear_lineages
        else owner_kinds.get(str(active_companyyear_lineages[0][1][4]))
    )
    summary = {
        "completed": completed.completed_at is not None,
        "next_ordinal": completed.next_ordinal,
        "replay_next_ordinal": replayed.next_ordinal,
        "learning_request_counts": list(requests_before_replay),
        "learning_replay_zero_calls": replay_zero_calls,
        "checkpoint_ordinals": [item.ordinal for item in checkpoints],
        "checkpoint_statuses": [item.status for item in checkpoints],
        "frontier_dispositions": [
            item.details.get("frontier", {}).get("disposition") for item in checkpoints
        ],
        "seed_dispositions": [
            [seed.get("disposition") for seed in item.details.get("seed_outcomes", [])]
            for item in checkpoints
        ],
        "drains_precede_checkpoints": drains_precede_checkpoints,
        "synthesized_entries": [
            {
                "entry_id": row[0],
                "entry_version_id": row[1],
                "entry_version": row[2],
                "predecessor_version_id": row[3],
                "object_id": row[4],
                "dimension": row[5],
                "statement": row[6],
            }
            for row in synthesized
        ],
        "same_lineage": same_lineage,
        "one_active_successor": one_active_successor,
        "owner_kind": lifecycle_owner_kind,
        "investigation_count": 0 if investigations is None else investigations[0],
    }
    summary["passed"] = all(
        (
            summary["completed"] is True,
            summary["next_ordinal"] == 7,
            summary["replay_next_ordinal"] == 7,
            cast(list[int], summary["learning_request_counts"])[0] == 2,
            cast(list[int], summary["learning_request_counts"])[1] >= 2,
            summary["learning_replay_zero_calls"] is True,
            summary["checkpoint_ordinals"] == [3, 6],
            summary["checkpoint_statuses"] == ["completed", "completed"],
            summary["frontier_dispositions"] == ["queued", "queued"],
            all(
                "learned_belief" in dispositions
                for dispositions in cast(list[list[str]], summary["seed_dispositions"])
            ),
            summary["drains_precede_checkpoints"] is True,
            summary["same_lineage"] is True,
            summary["one_active_successor"] is True,
            summary["owner_kind"] == "organization",
        )
    )
    return summary


def _run_database(
    model: AutomaticLifecycleModel | RecordingLifecycleModel,
) -> dict[str, object]:
    database = f"fyralis_learning_lifecycle_{uuid.uuid4().hex[:12]}"
    _create_database(database)
    database_url = f"postgresql:///{database}"
    try:
        with psycopg.connect(database_url) as migration_connection:
            apply_migrations(migration_connection)

        def connect() -> Connection[tuple[object, ...]]:
            return psycopg.connect(database_url)

        with tempfile.TemporaryDirectory(prefix="fyralis-learning-lifecycle-") as directory:
            return _execute(connect, database_url, Path(directory), model)
    finally:
        _drop_database(database)


def _preflight_payload() -> dict[str, object]:
    model = AutomaticLifecycleModel()
    summary = _run_database(model)
    return {
        "schema_version": 1,
        "kind": "companyyear-learning-lifecycle-provider-free-preflight",
        "assay_version": ASSAY_VERSION,
        "provider_free": True,
        "physical_model_calls": 0,
        "runtime": _runtime_manifest(),
        "bounds": {
            "durable_drains": 2,
            "assay_seed_limit": None,
            "assay_physical_call_limit": None,
            "production_discovery_max_seeds": 4,
            "production_search_rounds_per_seed": 1,
            "retries": 0,
        },
        "summary": summary,
        "passed": summary["passed"],
    }


def _validate_preflight(path: Path) -> None:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not all(
        (
            payload.get("provider_free") is True,
            payload.get("physical_model_calls") == 0,
            payload.get("passed") is True,
            payload.get("runtime") == _runtime_manifest(),
            payload.get("bounds", {}).get("assay_seed_limit") is None,
            payload.get("bounds", {}).get("assay_physical_call_limit") is None,
        )
    ):
        raise RuntimeError("automatic lifecycle live assay requires an exact passing preflight")


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    lane = parser.add_mutually_exclusive_group(required=True)
    lane.add_argument("--provider-free", action="store_true")
    lane.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--preflight", type=Path, default=PREFLIGHT)
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument(
        "--reasoning-effort", choices=("low", "medium", "high", "xhigh"), default="medium"
    )
    parser.add_argument("--timeout-seconds", type=float, default=90.0)
    args = parser.parse_args(argv)
    if args.provider_free:
        payload = _preflight_payload()
        rendered = json.dumps(payload, indent=2, sort_keys=True) + "\n"
        args.preflight.parent.mkdir(parents=True, exist_ok=True)
        if args.preflight.exists() and args.preflight.read_text(encoding="utf-8") != rendered:
            raise RuntimeError("refusing to overwrite an immutable automatic lifecycle preflight")
        args.preflight.write_text(rendered, encoding="utf-8")
        print(json.dumps({"passed": payload["passed"], "receipt": str(args.preflight)}))
        return 0 if payload["passed"] else 1

    _validate_preflight(args.preflight)
    model = RecordingLifecycleModel(
        CodexCliProvider(
            CodexCliConfig(
                model=args.model,
                reasoning_effort=args.reasoning_effort,
                timeout_seconds=args.timeout_seconds,
            )
        )
    )
    summary: dict[str, object] | None = None
    failure: dict[str, object] | None = None
    try:
        summary = _run_database(model)
    except Exception as error:
        failure = {
            "error_type": type(error).__name__,
            "error_message": str(error),
        }
    created_at = datetime.now(UTC)
    run_dir = ARTIFACT_ROOT / "runs" / created_at.strftime("%Y%m%dT%H%M%S%fZ")
    run_dir.mkdir(parents=True, exist_ok=False)
    passed = bool(failure is None and summary is not None and summary.get("passed") is True)
    receipt = {
        "schema_version": 1,
        "kind": "companyyear-learning-lifecycle-live-receipt",
        "assay_version": ASSAY_VERSION,
        "created_at": created_at.isoformat(),
        "runtime": _runtime_manifest(),
        "preflight": _display_path(args.preflight),
        "preflight_sha256": _sha256(args.preflight),
        "model": args.model,
        "reasoning_effort": args.reasoning_effort,
        "timeout_seconds": args.timeout_seconds,
        "assay_seed_limit": None,
        "assay_physical_call_limit": None,
        "production_discovery_max_seeds": 4,
        "production_search_rounds_per_seed": 1,
        "retries": 0,
        "physical_model_calls": len(model.calls),
        "calls": model.calls,
        "summary": summary,
        "failure": failure,
        "passed": passed,
    }
    receipt_path = run_dir / "receipt.json"
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "passed": passed,
                "physical_model_calls": len(model.calls),
                "receipt": str(receipt_path),
            }
        )
    )
    return 0 if passed else 1


def _create_database(database: str) -> None:
    with psycopg.connect("postgresql:///postgres", autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))


def _drop_database(database: str) -> None:
    with psycopg.connect("postgresql:///postgres", autocommit=True) as connection:
        connection.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
            "WHERE datname=%s AND pid<>pg_backend_pid()",
            (database,),
        )
        connection.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(database)))


def _display_path(path: Path) -> str:
    resolved = path.resolve() if path.is_absolute() else (ROOT / path).resolve()
    try:
        return str(resolved.relative_to(ROOT.resolve()))
    except ValueError:
        return str(resolved)


def _git(*args: str) -> str:
    return subprocess.run(
        ("git", *args), cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


if __name__ == "__main__":
    raise SystemExit(main())
