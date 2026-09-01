#!/usr/bin/env python3
"""Run one bounded Fyralis world-model reliability case."""

from __future__ import annotations

import argparse
import hashlib
import json
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast

import psycopg
from psycopg import Connection, sql
from pydantic import JsonValue

from fyralis.app import compose_runtime
from fyralis.app.companyyear import MutableCorpusClock, ProviderFreeCorpusModel
from fyralis.evaluation.model_adapter import EvaluationCallRecord, EvaluationOnlyModelAdapter
from fyralis.evaluation.world_model_benchmark import WorldModelBenchmark
from fyralis.evaluation.world_model_reliability import (
    CompiledReliabilityCase,
    ReliabilityCaseKind,
    ReliabilityCheck,
    WorldModelReliabilitySuite,
    build_reliability_receipt,
    evaluate_reliability_case,
)
from fyralis.evaluation.world_model_runtime import (
    FyralisWorldModelLearningRunner,
    FyralisWorldModelRunner,
    ProviderFreeWorldModelLearningModel,
    WorldModelRunRequest,
    WorldModelRuntimeObservation,
    build_gold_blind_request,
)
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import (
    STATE_ONLY_PROMPT_VERSION,
    STATE_ONLY_PROTOCOL_VERSION,
    SemanticExecutionConfig,
    SemanticModel,
    SemanticTurnRequest,
    SemanticTurnResponse,
)
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BENCHMARK = ROOT / "benchmarks" / "world_model_v1"
DEFAULT_SUITE = ROOT / "benchmarks" / "world_model_reliability_v1"


class InjectedReliabilityCrash(RuntimeError):
    pass


class OneShotWorkflowFault:
    def __init__(self, point: str) -> None:
        self._point = point
        self._raised = False

    def hit(self, point: str) -> None:
        if point == self._point and not self._raised:
            self._raised = True
            raise InjectedReliabilityCrash(point)


class OneShotProviderFailure:
    def __init__(self, delegate: SemanticModel) -> None:
        self._delegate = delegate
        self._raised = False

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        if not self._raised:
            self._raised = True
            raise RuntimeError("injected reliability provider failure")
        return self._delegate.deliberate(request)


def main() -> None:
    args = _parse_args()
    benchmark = WorldModelBenchmark.load(args.benchmark_root)
    request = build_gold_blind_request(benchmark)
    suite = WorldModelReliabilitySuite.load(args.suite_root)
    if args.validate_only:
        compiled_cases = tuple(
            suite.compile(request, item.case_id, allow_large=False)
            for item in suite.manifest.cases
            if item.execution_tier.value != "large"
        )
        _write_json(
            args.output,
            {
                "suite_version": suite.manifest.suite_version,
                "suite_manifest_digest": suite.manifest_digest,
                "base_benchmark_version": suite.manifest.base_benchmark_version,
                "case_count": len(compiled_cases),
                "case_ids": [item.definition.case_id for item in compiled_cases],
                "coverage": [
                    item.model_dump(mode="json") for item in suite.manifest.coverage_areas
                ],
                "coverage_status_counts": {
                    status: sum(
                        item.status.value == status for item in suite.manifest.coverage_areas
                    )
                    for status in sorted(
                        {item.status.value for item in suite.manifest.coverage_areas}
                    )
                },
                "request_digests": {
                    item.definition.case_id: [_digest(request) for request in item.requests]
                    for item in compiled_cases
                },
                "large_tiers": [
                    item.model_dump(mode="json") for item in suite.manifest.long_horizon_tiers
                ],
                "large_tests_executed": False,
                "external_provider_calls": 0,
            },
        )
        return

    if args.case is None:
        raise SystemExit("--case is required unless --validate-only is set")
    compiled = suite.compile(request, args.case, allow_large=args.allow_large)
    definition = compiled.definition
    if args.provider == "codex-cli" and args.physical_call_limit < 1:
        raise SystemExit("Codex reliability execution requires a positive physical call limit")
    if args.provider == "provider-free" and args.physical_call_limit != 0:
        raise SystemExit("provider-free reliability execution requires call limit zero")
    if ReliabilityCheck.LEARNING_LOOP in definition.checks and args.provider != "provider-free":
        raise SystemExit("world-model Learning reliability is provider-free; use its live canary")

    model, provider_id, model_version, adapter = _model(args, definition.kind)
    config = _semantic_config(provider_id, model_version)
    observations = _execute_case(compiled, model, config)
    result = evaluate_reliability_case(suite, compiled, observations)
    call_records = (
        () if adapter is None else tuple(_jsonable_call_record(item) for item in adapter.records)
    )
    receipt = build_reliability_receipt(
        suite,
        compiled,
        observations,
        result,
        benchmark_manifest_digest=_sha256(args.benchmark_root / "manifest.json"),
        provider_id=provider_id,
        model_version=model_version,
        external_provider_calls_authorized=args.provider == "codex-cli",
        runtime_manifest=_runtime_manifest(),
        system_call_records=call_records,
    )
    _write_json(args.output, receipt.model_dump(mode="json"))
    if not result.passed:
        raise SystemExit(1)


def _execute_case(
    compiled: CompiledReliabilityCase,
    model: SemanticModel,
    config: SemanticExecutionConfig,
) -> tuple[WorldModelRuntimeObservation, ...]:
    definition = compiled.definition
    if definition.kind == ReliabilityCaseKind.CRASH_RECOVERY:
        baseline = _execute_disposable(
            compiled.requests[0],
            model,
            config,
            execution_id=f"{definition.case_id.lower()}-baseline",
            max_batches=definition.max_batches,
        )
        recovered = _execute_crash_recovery(
            compiled.requests[1],
            model,
            config,
            execution_id=f"{definition.case_id.lower()}-recovery",
            max_batches=definition.max_batches,
            fault_point=cast(str, definition.fault_point),
        )
        return baseline, recovered

    if definition.kind == ReliabilityCaseKind.METAMORPHIC:
        return tuple(
            _execute_disposable(
                request,
                model,
                config,
                execution_id=f"{definition.case_id.lower()}-{ordinal}",
                max_batches=definition.max_batches,
            )
            for ordinal, request in enumerate(compiled.requests, start=1)
        )

    if definition.kind == ReliabilityCaseKind.PROVIDER_RECOVERY:
        return (
            _execute_provider_recovery(
                compiled.requests[0],
                model,
                config,
                execution_id=f"{definition.case_id.lower()}-recovery",
                max_batches=definition.max_batches,
            ),
        )

    observation = _execute_disposable(
        compiled.requests[0],
        model,
        config,
        execution_id=definition.case_id.lower(),
        max_batches=definition.max_batches,
        enable_learning=ReliabilityCheck.LEARNING_LOOP in definition.checks,
    )
    return (observation,)


def _execute_provider_recovery(
    request: WorldModelRunRequest,
    model: SemanticModel,
    config: SemanticExecutionConfig,
    *,
    execution_id: str,
    max_batches: int | None,
) -> WorldModelRuntimeObservation:
    with _disposable_database() as connect:
        failed = _execute_on_database(
            request,
            model,
            config,
            connect,
            execution_id=execution_id,
            max_batches=max_batches,
        )
        recovered = _execute_on_database(
            request,
            model,
            config,
            connect,
            execution_id=execution_id,
            max_batches=max_batches,
            clock_start=datetime.now(UTC) - timedelta(seconds=1),
        )
    failed_workflows = {batch.after_evidence_id: batch.workflows for batch in failed.batches}
    merged_batches = tuple(
        batch.model_copy(
            update={
                "workflows": (
                    *failed_workflows.get(batch.after_evidence_id, ()),
                    *batch.workflows,
                )
            }
        )
        for batch in recovered.batches
    )
    return recovered.model_copy(update={"batches": merged_batches})


def _execute_disposable(
    request: WorldModelRunRequest,
    model: SemanticModel,
    config: SemanticExecutionConfig,
    *,
    execution_id: str,
    max_batches: int | None,
    enable_learning: bool = False,
) -> WorldModelRuntimeObservation:
    with _disposable_database() as connect:
        return _execute_on_database(
            request,
            model,
            config,
            connect,
            execution_id=execution_id,
            max_batches=max_batches,
            enable_learning=enable_learning,
        )


def _execute_crash_recovery(
    request: WorldModelRunRequest,
    model: SemanticModel,
    config: SemanticExecutionConfig,
    *,
    execution_id: str,
    max_batches: int | None,
    fault_point: str,
) -> WorldModelRuntimeObservation:
    with _disposable_database() as connect:
        try:
            _execute_on_database(
                request,
                model,
                config,
                connect,
                execution_id=execution_id,
                max_batches=max_batches,
                fault=OneShotWorkflowFault(fault_point),
            )
        except InjectedReliabilityCrash:
            pass
        else:
            raise RuntimeError(f"reliability fault point {fault_point} was not reached")
        return _execute_on_database(
            request,
            model,
            config,
            connect,
            execution_id=execution_id,
            max_batches=max_batches,
            clock_start=datetime.now(UTC) - timedelta(seconds=1),
        )


def _execute_on_database(
    request: WorldModelRunRequest,
    model: SemanticModel,
    config: SemanticExecutionConfig,
    connect: Callable[[], Connection[tuple[object, ...]]],
    *,
    execution_id: str,
    max_batches: int | None,
    fault: OneShotWorkflowFault | None = None,
    clock_start: datetime | None = None,
    enable_learning: bool = False,
) -> WorldModelRuntimeObservation:
    clock = MutableCorpusClock(clock_start or datetime.now(UTC) - timedelta(minutes=10))
    learning_model = ProviderFreeWorldModelLearningModel() if enable_learning else None
    application = compose_runtime(
        connect,
        model,
        clock=clock,
        semantic_config=config,
        assimilation_batch_size=_fixed_batch_size(request),
        assimilation_fault_injector=fault,
        learning_model=learning_model,
    )
    learning_runner = (
        None
        if learning_model is None
        else FyralisWorldModelLearningRunner(application, config, learning_model)
    )
    runner = FyralisWorldModelRunner(
        application,
        connect,
        clock,
        semantic_config=config,
        learning_runner=learning_runner,
    )
    return runner.execute(
        request,
        execution_id=execution_id,
        max_batches=max_batches,
        ask_questions=True,
    )


@contextmanager
def _disposable_database() -> Iterator[Callable[[], Connection[tuple[object, ...]]]]:
    database = f"fyralis_world_reliability_{uuid.uuid4().hex[:12]}"
    try:
        admin = psycopg.connect("postgresql:///postgres", autocommit=True)
    except psycopg.OperationalError as error:
        raise RuntimeError("world-model reliability requires local PostgreSQL") from error
    with admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    database_url = f"postgresql:///{database}"
    try:
        with psycopg.connect(database_url) as connection:
            apply_migrations(connection)

        def connect() -> Connection[tuple[object, ...]]:
            return psycopg.connect(database_url)

        yield connect
    finally:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as cleanup:
            cleanup.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database))
            )


def _model(
    args: argparse.Namespace,
    kind: ReliabilityCaseKind,
) -> tuple[SemanticModel, str, str, EvaluationOnlyModelAdapter | None]:
    if args.provider == "provider-free":
        delegate: SemanticModel = ProviderFreeCorpusModel(search_before_finalization=False)
        provider_id = "world-model-reliability-provider-free"
        model_version = "native-runtime-mirror-v1"
    else:
        config = CodexCliConfig(
            model=args.model,
            reasoning_effort=args.reasoning_effort,
            timeout_seconds=args.timeout_seconds,
            executable=args.codex_executable,
        )
        delegate = CodexCliProvider(config)
        provider_id = "codex-cli"
        model_version = config.model
    if kind == ReliabilityCaseKind.PROVIDER_RECOVERY:
        delegate = OneShotProviderFailure(delegate)
    if args.provider == "provider-free":
        return delegate, provider_id, model_version, None
    adapter = EvaluationOnlyModelAdapter(
        delegate,
        physical_call_limit=args.physical_call_limit,
        rendered_prompt_character_limit=args.rendered_prompt_character_limit,
    )
    return adapter, provider_id, model_version, adapter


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


def _fixed_batch_size(request: WorldModelRunRequest) -> int:
    sizes: list[int] = []
    current: str | None = None
    count = 0
    for item in request.evidence:
        if current is not None and item.batch_id != current:
            sizes.append(count)
            count = 0
        current = item.batch_id
        count += 1
    sizes.append(count)
    if len(set(sizes)) != 1:
        raise ValueError("reliability execution requires one fixed batch size")
    return sizes[0]


def _runtime_manifest() -> dict[str, str]:
    paths = sorted((ROOT / "src" / "fyralis").rglob("*.py"))
    paths.extend(sorted((ROOT / "migrations").rglob("*.sql")))
    paths.extend(
        path
        for path in (
            ROOT / "migrations" / "manifest.json",
            ROOT / "scripts" / "migrate.py",
            ROOT / "scripts" / "run_fyralis_world_model_benchmark.py",
            ROOT / "scripts" / "run_world_model_reliability_suite.py",
            ROOT / "uv.lock",
        )
        if path.exists()
    )
    return {str(path.relative_to(ROOT)): _sha256(path) for path in paths}


def _jsonable_call_record(record: EvaluationCallRecord) -> dict[str, JsonValue]:
    payload = json.loads(
        json.dumps(
            asdict(record),
            default=lambda item: item.model_dump(mode="json"),
        )
    )
    return cast(dict[str, JsonValue], payload)


def _digest(value: WorldModelRunRequest) -> str:
    return hashlib.sha256(
        json.dumps(
            value.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark-root", type=Path, default=DEFAULT_BENCHMARK)
    parser.add_argument("--suite-root", type=Path, default=DEFAULT_SUITE)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--case")
    parser.add_argument("--allow-large", action="store_true")
    parser.add_argument(
        "--provider",
        choices=("provider-free", "codex-cli"),
        default="provider-free",
    )
    parser.add_argument("--physical-call-limit", type=int, default=0)
    parser.add_argument("--rendered-prompt-character-limit", type=int, default=100_000)
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument("--reasoning-effort", default="medium")
    parser.add_argument("--timeout-seconds", type=float, default=180.0)
    parser.add_argument("--codex-executable", default="codex")
    args = parser.parse_args()
    if args.physical_call_limit < 0:
        parser.error("--physical-call-limit cannot be negative")
    if args.validate_only and args.case is not None:
        parser.error("--validate-only cannot be combined with --case")
    if args.allow_large and args.case is None:
        parser.error("--allow-large requires --case")
    return args


if __name__ == "__main__":
    main()
