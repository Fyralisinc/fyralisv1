#!/usr/bin/env python3
"""Run frozen world-model v1 through Fyralis, then optionally project and score it."""

from __future__ import annotations

import argparse
import hashlib
import json
import uuid
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast

import psycopg
from psycopg import sql
from pydantic import JsonValue

from fyralis.app import compose_runtime
from fyralis.app.companyyear import MutableCorpusClock, ProviderFreeCorpusModel
from fyralis.evaluation.model_adapter import EvaluationCallRecord, EvaluationOnlyModelAdapter
from fyralis.evaluation.world_model_benchmark import (
    BenchmarkSubmission,
    WorldModelBenchmark,
    score_submission,
)
from fyralis.evaluation.world_model_runtime import (
    CodexWorldModelProjector,
    CodexWorldModelProjectorConfig,
    FyralisWorldModelRunner,
    ProjectionFidelityIssue,
    WorldModelRunRequest,
    WorldModelRuntimeObservation,
    benchmark_receipt,
    build_gold_blind_request,
    diagnose_submission,
    project_and_score,
    validate_projection_fidelity,
)
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import (
    STATE_ONLY_PROMPT_VERSION,
    STATE_ONLY_PROTOCOL_VERSION,
    SemanticExecutionConfig,
    SemanticModel,
)
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BENCHMARK = ROOT / "benchmarks" / "world_model_v1"


def main() -> None:
    args = _parse_args()
    benchmark = WorldModelBenchmark.load(args.root)
    request = build_gold_blind_request(benchmark)
    if args.validate_only:
        _write_json(
            args.output,
            {
                "benchmark_version": request.benchmark_version,
                "gold_blind_request_validated": True,
                "object_count": len(request.objects),
                "source_count": len(request.sources),
                "evidence_count": len(request.evidence),
                "batch_count": len({item.batch_id for item in request.evidence}),
                "question_count": len(request.questions),
                "relationship_vocabulary_count": len(request.relationship_vocabulary),
                "learning_trajectory_count": len(request.learning_trajectories),
            },
        )
        return

    if args.max_batches is not None and (args.projector != "none" or args.submission is not None):
        raise SystemExit("partial runtime execution cannot be projected or scored")
    if args.skip_questions and (args.projector != "none" or args.submission is not None):
        raise SystemExit("a scored runtime execution cannot skip checkpoint questions")

    execution_id = args.execution_id or f"wm-{uuid.uuid4().hex[:16]}"
    delegate, provider_id, model_version = _system_model(args)
    call_adapter: EvaluationOnlyModelAdapter | None = None
    model: SemanticModel = delegate
    if args.provider == "codex-cli":
        call_adapter = EvaluationOnlyModelAdapter(
            delegate,
            physical_call_limit=args.physical_call_limit,
            rendered_prompt_character_limit=args.rendered_prompt_character_limit,
        )
        model = call_adapter
    config = _semantic_config(provider_id, model_version)
    observation = _execute_runtime(
        request,
        model,
        config,
        execution_id=execution_id,
        max_batches=args.max_batches,
        ask_questions=not args.skip_questions,
    )

    submission: BenchmarkSubmission | None = None
    score = None
    projector_call_count = 0
    projection_fidelity_checked = False
    projection_fidelity_issues: tuple[ProjectionFidelityIssue, ...] = ()
    projection_mode = "none"
    gold_blind_projection: bool | None = None
    if args.submission is not None:
        submission = BenchmarkSubmission.load(args.submission)
        score = score_submission(benchmark, submission)
        projection_mode = "external_submission"
    elif args.projector == "codex-cli":
        if args.projector_call_limit != 1:
            raise SystemExit("Codex projection requires --projector-call-limit 1")
        projector = CodexWorldModelProjector(
            CodexWorldModelProjectorConfig(
                model=args.projector_model,
                reasoning_effort=args.projector_reasoning_effort,
                timeout_seconds=args.projector_timeout_seconds,
                executable=args.codex_executable,
            )
        )
        submission, score = project_and_score(benchmark, request, observation, projector)
        projector_call_count = projector.call_count
        projection_mode = "codex_cli_gold_blind"
        gold_blind_projection = True
        projection_fidelity_checked = True
        projection_fidelity_issues = validate_projection_fidelity(
            request,
            observation,
            submission,
        )

    call_records = (
        ()
        if call_adapter is None
        else tuple(_jsonable_call_record(item) for item in call_adapter.records)
    )
    receipt = benchmark_receipt(
        request=request,
        observation=observation,
        provider_id=provider_id,
        model_version=model_version,
        projection_mode=projection_mode,
        gold_blind_projection=gold_blind_projection,
        benchmark_manifest_digest=_sha256(args.root / "manifest.json"),
        runtime_manifest=_runtime_manifest(),
        submission=submission,
        score=score,
        divergences=(() if submission is None else diagnose_submission(benchmark, submission)),
        system_call_records=call_records,
        projector_call_count=projector_call_count,
        projection_fidelity_checked=projection_fidelity_checked,
        projection_fidelity_issues=projection_fidelity_issues,
    )
    _write_json(args.output, receipt.model_dump(mode="json"))
    if score is not None and not score.passed:
        raise SystemExit(1)


def _execute_runtime(
    request: WorldModelRunRequest,
    model: SemanticModel,
    config: SemanticExecutionConfig,
    *,
    execution_id: str,
    max_batches: int | None,
    ask_questions: bool,
) -> WorldModelRuntimeObservation:
    database = f"fyralis_world_model_{uuid.uuid4().hex[:12]}"
    try:
        admin = psycopg.connect("postgresql:///postgres", autocommit=True)
    except psycopg.OperationalError as error:
        raise RuntimeError("world-model runtime requires local PostgreSQL") from error
    with admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    database_url = f"postgresql:///{database}"
    try:
        with psycopg.connect(database_url) as connection:
            apply_migrations(connection)

        def connect() -> psycopg.Connection[tuple[object, ...]]:
            return psycopg.connect(database_url)

        clock = MutableCorpusClock(datetime.now(UTC) - timedelta(seconds=1))
        application = compose_runtime(
            connect,
            model,
            clock=clock,
            semantic_config=config,
            assimilation_batch_size=5,
        )
        runner = FyralisWorldModelRunner(
            application,
            connect,
            clock,
            semantic_config=config,
        )
        return runner.execute(
            request,
            execution_id=execution_id,
            max_batches=max_batches,
            ask_questions=ask_questions,
        )
    finally:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as cleanup:
            cleanup.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database))
            )


def _system_model(args: argparse.Namespace) -> tuple[SemanticModel, str, str]:
    if args.provider == "provider-free":
        if args.physical_call_limit != 0:
            raise SystemExit("provider-free execution requires --physical-call-limit 0")
        return (
            ProviderFreeCorpusModel(search_before_finalization=False),
            "world-model-provider-free-control",
            "native-runtime-mirror-v1",
        )
    if args.physical_call_limit < 1:
        raise SystemExit("Codex execution requires a positive --physical-call-limit")
    config = CodexCliConfig(
        model=args.model,
        reasoning_effort=args.reasoning_effort,
        timeout_seconds=args.timeout_seconds,
        executable=args.codex_executable,
    )
    return CodexCliProvider(config), "codex-cli", config.model


def _semantic_config(provider_id: str, model_version: str) -> SemanticExecutionConfig:
    return SemanticExecutionConfig(
        provider_id=provider_id,
        model_version=model_version,
        prompt_version=STATE_ONLY_PROMPT_VERSION,
        protocol_version=STATE_ONLY_PROTOCOL_VERSION,
        bootstrap_max_characters=100_000,
        max_search_rounds=2,
        max_questions_per_search=2,
        search_max_results=12,
        search_max_characters=12_000,
        max_protocol_corrections=1,
        max_semantic_repairs=1,
        max_actions_per_finalization=16,
        max_evidence_references_per_finalization=64,
    )


def _jsonable_call_record(record: EvaluationCallRecord) -> dict[str, JsonValue]:
    payload = json.loads(
        json.dumps(
            asdict(record),
            default=lambda item: item.model_dump(mode="json"),
        )
    )
    return cast(dict[str, JsonValue], payload)


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _runtime_manifest() -> dict[str, str]:
    paths = sorted((ROOT / "src" / "fyralis").rglob("*.py"))
    paths.extend(sorted((ROOT / "migrations").rglob("*.sql")))
    paths.extend(
        path
        for path in (
            ROOT / "migrations" / "manifest.json",
            ROOT / "scripts" / "migrate.py",
            ROOT / "scripts" / "run_fyralis_world_model_benchmark.py",
            ROOT / "uv.lock",
        )
        if path.exists()
    )
    return {str(path.relative_to(ROOT)): _sha256(path) for path in paths}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_BENCHMARK)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--execution-id")
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--max-batches", type=int)
    parser.add_argument("--skip-questions", action="store_true")
    parser.add_argument(
        "--provider",
        choices=("provider-free", "codex-cli"),
        default="provider-free",
    )
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument("--reasoning-effort", default="medium")
    parser.add_argument("--timeout-seconds", type=float, default=180.0)
    parser.add_argument("--physical-call-limit", type=int, default=0)
    parser.add_argument("--rendered-prompt-character-limit", type=int, default=100_000)
    parser.add_argument("--codex-executable", default="codex")
    projection = parser.add_mutually_exclusive_group()
    projection.add_argument("--submission", type=Path)
    projection.add_argument(
        "--projector",
        choices=("none", "codex-cli"),
        default="none",
    )
    parser.add_argument("--projector-call-limit", type=int, default=0)
    parser.add_argument("--projector-model", default="gpt-5.6-sol")
    parser.add_argument("--projector-reasoning-effort", default="medium")
    parser.add_argument("--projector-timeout-seconds", type=float, default=300.0)
    args = parser.parse_args()
    if args.physical_call_limit < 0:
        parser.error("--physical-call-limit cannot be negative")
    if args.projector_call_limit not in {0, 1}:
        parser.error("--projector-call-limit must be 0 or 1")
    if args.projector == "none" and args.projector_call_limit:
        parser.error("--projector-call-limit requires --projector codex-cli")
    return args


if __name__ == "__main__":
    main()
