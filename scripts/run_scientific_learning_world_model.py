#!/usr/bin/env python3
"""Run the direct observed-State Scientific Learning corpus."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import psycopg
from psycopg import Connection, sql

from fyralis.app import compose_runtime
from fyralis.app.companyyear import ProviderFreeCorpusModel
from fyralis.evaluation.scientific_learning_world_model import (
    ProviderFreeWorldModelScientificLearningModel,
    ScientificLearningWorldModelCorpus,
    ScientificLearningWorldModelReceipt,
    ScientificLearningWorldModelRunner,
)
from fyralis.foundation import FrozenClock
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
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CORPUS = (
    ROOT / "benchmarks" / "scientific_learning_world_model_v2" / "corpus.json"
)
ARTIFACT_ROOT = (
    ROOT
    / "artifacts"
    / "evaluation"
    / "scientific-learning-world-model-v2"
)
DEFAULT_PREFLIGHT = ARTIFACT_ROOT / "provider-free-preflight-v1.json"
RUNTIME_SOURCE_FILES = (
    "scripts/run_scientific_learning_world_model.py",
    "src/fyralis/evaluation/scientific_learning_world_model.py",
    "src/fyralis/providers/codex_cli.py",
    "src/fyralis/semantic_loop/scientific_learning.py",
)


class RecordingLiveWorldModel:
    def __init__(self, provider: CodexCliProvider) -> None:
        self._provider = provider
        self.discovery_requests: list[LearningDiscoveryRequest] = []
        self.hypothesis_requests: list[LearningHypothesisRequest] = []
        self.calls: list[dict[str, object]] = []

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


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS)
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--preflight", type=Path, default=DEFAULT_PREFLIGHT)
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument(
        "--reasoning-effort", choices=("low", "medium", "high", "xhigh"), default="medium"
    )
    parser.add_argument("--timeout-seconds", type=float, default=90.0)
    args = parser.parse_args(argv)

    corpus = ScientificLearningWorldModelCorpus.load(args.corpus)
    if args.authorize_live:
        _validate_preflight(args.preflight, args.corpus)
        model: ProviderFreeWorldModelScientificLearningModel | RecordingLiveWorldModel = (
            RecordingLiveWorldModel(
                CodexCliProvider(
                    CodexCliConfig(
                        model=args.model,
                        reasoning_effort=args.reasoning_effort,
                        timeout_seconds=args.timeout_seconds,
                    )
                )
            )
        )
    else:
        model = ProviderFreeWorldModelScientificLearningModel()
    database = f"fyralis_learning_world_model_{uuid.uuid4().hex[:12]}"
    started_at = datetime.now(UTC)
    monotonic_started = time.monotonic()
    result: ScientificLearningWorldModelReceipt | None = None
    failure: dict[str, str] | None = None
    _create_database(database)
    try:
        database_url = f"postgresql:///{database}"
        with psycopg.connect(database_url) as migration_connection:
            apply_migrations(migration_connection)

        def connect() -> Connection[tuple[object, ...]]:
            return psycopg.connect(database_url)

        application = compose_runtime(
            connect,
            ProviderFreeCorpusModel(search_before_finalization=False),
            clock=FrozenClock(datetime(2026, 3, 1, tzinfo=UTC)),
            normal_write_capabilities=frozenset({RunCapability.OBJECT_STATE}),
            scientific_learning_model=model,
        )
        result = ScientificLearningWorldModelRunner(application, model, connect).run(corpus)
    except Exception as error:
        failure = {"error_type": type(error).__name__, "error_message": str(error)}
    finally:
        _drop_database(database)

    calls = [] if not isinstance(model, RecordingLiveWorldModel) else model.calls
    database_removed = not _database_exists(database)
    receipt_path = args.receipt
    if receipt_path is None:
        receipt_path = (
            ARTIFACT_ROOT
            / "runs"
            / datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
            / "receipt.json"
            if args.authorize_live
            else args.preflight
        )
    receipt = {
        "receipt_version": "scientific-learning-world-model-run-v2",
        "started_at": started_at.isoformat(),
        "elapsed_seconds": round(time.monotonic() - monotonic_started, 6),
        "provider_free": not args.authorize_live,
        "model": None if not args.authorize_live else args.model,
        "reasoning_effort": None if not args.authorize_live else args.reasoning_effort,
        "timeout_seconds": None if not args.authorize_live else args.timeout_seconds,
        "retries": 0,
        "physical_model_calls": len(calls),
        "calls": calls,
        "runtime": _runtime_manifest(args.corpus),
        "corpus_sha256": _sha256(args.corpus),
        "preflight": None if not args.authorize_live else _display_path(args.preflight),
        "preflight_sha256": None if not args.authorize_live else _sha256(args.preflight),
        "result": None if result is None else result.model_dump(mode="json"),
        "failure": failure,
        "database_removed": database_removed,
        "passed": failure is None and result is not None and result.passed and database_removed,
    }
    rendered = json.dumps(receipt, indent=2, sort_keys=True) + "\n"
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    if receipt_path.exists() and receipt_path.read_text(encoding="utf-8") != rendered:
        raise RuntimeError("refusing to overwrite an immutable world-model receipt")
    receipt_path.write_text(rendered, encoding="utf-8")
    print(
        json.dumps(
            {
                "passed": receipt["passed"],
                "elapsed_seconds": receipt["elapsed_seconds"],
                "physical_model_calls": len(calls),
                "receipt": str(receipt_path),
            }
        )
    )
    return 0 if receipt["passed"] else 1


def _validate_preflight(path: Path, corpus_path: Path) -> None:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not all(
        (
            payload.get("provider_free") is True,
            payload.get("physical_model_calls") == 0,
            payload.get("passed") is True,
            payload.get("runtime") == _runtime_manifest(corpus_path),
            payload.get("corpus_sha256") == _sha256(corpus_path),
        )
    ):
        raise RuntimeError("live World Model Learning requires an exact passing preflight")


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


def _database_exists(database: str) -> bool:
    with psycopg.connect("postgresql:///postgres") as connection:
        return (
            connection.execute(
                "SELECT 1 FROM pg_database WHERE datname=%s", (database,)
            ).fetchone()
            is not None
        )


def _runtime_manifest(corpus_path: Path) -> dict[str, object]:
    corpus_name = _display_path(corpus_path)
    return {
        "commit": _git("rev-parse", "HEAD"),
        "files": {
            corpus_name: _sha256(corpus_path),
            **{name: _sha256(ROOT / name) for name in RUNTIME_SOURCE_FILES},
        },
    }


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
