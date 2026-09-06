#!/usr/bin/env python3
"""Run the frozen world-model benchmark through the real PostgreSQL State runtime."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
import traceback
import uuid
from collections.abc import Callable
from contextlib import suppress
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import psycopg
from psycopg import Connection, sql

from fyralis.answering import QuestionRequest
from fyralis.app import compose_runtime
from fyralis.app.companyyear import CorpusExecutionConfig, MutableCorpusClock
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
from fyralis.evaluation import EvaluationOnlyModelAdapter
from fyralis.evaluation.world_model_live import (
    WorldModelRuntimeInput,
    assemble_submission,
    compile_runtime_projection,
)
from fyralis.evidence import (
    EvidenceCandidate,
    EvidenceKind,
    RevisionCapability,
    SemanticRoute,
    SourceDescriptor,
)
from fyralis.evidence.payload import route_event_id
from fyralis.foundation import (
    AccessLabel,
    PrincipalContext,
    PrincipalId,
    RunId,
    SourceInstanceId,
    TenantId,
)
from fyralis.objects import (
    BindEvidenceRequest,
    Mention,
    Object,
    ObjectKind,
    RegisterObjectRequest,
    SourceReferenceInput,
)
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    LearningModelRequest,
    NoChangeCall,
    RunCapability,
    SemanticTurnRequest,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryKeep,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.learning import LearningStateEntryVersion, LearningTrajectory
from fyralis.workflows import AssimilationStatus, ReconciliationStatus
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]
BENCHMARK_ROOT = ROOT / "benchmarks" / "world_model_v1"
BINDING_CORRECTIONS_ROOT = ROOT / "benchmarks" / "world_model_binding_v2"
KIND = "world-model-live-v1"
ARTIFACT_ROOT = ROOT / "artifacts" / "evaluation" / KIND
RUN_ROOT = ARTIFACT_ROOT / "runs"
PREFLIGHT = ARTIFACT_ROOT / "provider-free-preflight-v23.json"
SEMANTIC_CALL_LIMIT = 180
PROJECTION_CALL_LIMIT = 0
RENDERED_PROMPT_LIMIT = 100_000
EVALUATION_WORKFLOW_LEASE = timedelta(seconds=1)
RETRYABLE_ROUTE_POLL_SECONDS = 0.25
CHECKPOINT_ORDINALS = (20, 40, 60, 80, 100)
SECURITY_COMPARTMENT = "security_confidential"
ConnectionFactory = Callable[[], Connection[Any]]


class _ProviderFreeProbeModel:
    """Provider-free control with one write/read probe for frozen-snapshot visibility."""

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        if request.context.trigger.question is not None:
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text="No current answer was produced by the provider-free control.",
                                factual=False,
                            ),
                        ),
                        coverage_statement="Provider-free infrastructure control only.",
                    ),
                )
            )
        trigger_text = "\n".join(
            item.content
            for item in request.context.visible_evidence
            if item.handle in request.context.trigger.evidence_handles
        )
        if "Alice moves Orion from planned to queued" in trigger_text:
            orion = next(
                item.handle
                for item in request.context.resolved_objects
                if item.canonical_name == "Orion"
            )
            return SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=orion,
                        add=(
                            StateEntryAdd(

                                dimension="provider-free clock visibility probe",
                                statement="Orion has a provider-free State visibility probe.",
                                basis_evidence_handles=request.context.trigger.evidence_handles,
                            ),
                        ),
                    ),
                )
            )
        if "earliest feasible Orion delivery date" in trigger_text and not any(
            entry.dimension == "provider-free clock visibility probe"
            for state in request.object_local_states
            for entry in state.entries
        ):
            raise RuntimeError(
                "provider-free State write is not visible through the next PostgreSQL snapshot"
            )
        required = set(request.required_state_review_entry_handles)
        reviews = tuple(
            UpdateObjectStateCall(
                object=state.object_handle,
                keep=tuple(
                    StateEntryKeep(
                        entry=entry.entry,
                        reason="The provider-free control preserves this unchanged current answer.",
                    )
                    for entry in state.entries
                    if entry.entry in required
                ),
            )
            for state in request.object_local_states
            if any(entry.entry in required for entry in state.entries)
        )
        if reviews:
            return SemanticTurnResponse(calls=reviews)
        return SemanticTurnResponse(calls=(NoChangeCall(reason="Provider-free control."),))


class _TraceModel:
    """Keep compact model-visible receipts without serializing the full database trace."""

    def __init__(self, delegate: CodexCliProvider, path: Path) -> None:
        self._delegate = delegate
        self._path = path
        self.records: list[dict[str, Any]] = []

    def render_prompt(self, request: SemanticTurnRequest) -> str:
        return self._delegate.render_prompt(request)

    def render_payload(self, request: SemanticTurnRequest) -> dict[str, object]:
        return self._delegate.render_payload(request)

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        response = self._delegate.deliberate(request)
        record = {
            "semantic_run_id": str(request.context.snapshot.scope_id),
            "phase": request.phase.value,
            "question": request.context.trigger.question,
            "trigger_evidence_handles": [
                str(item) for item in request.context.trigger.evidence_handles
            ],
            "model_evidence_handles": [str(item) for item in request.model_evidence_handles],
            "evidence_catalog": [
                {
                    "handle": str(item.handle),
                    "content": item.content,
                }
                for item in request.context.visible_evidence
                if item.handle in request.model_evidence_handles
            ],
            "object_states": [
                {
                    "object_handle": str(state.object_handle),
                    "entries": [
                        {
                            "entry_version_id": entry.entry_version_id,
                            "dimension": entry.dimension,
                            "statement": entry.statement,
                            "supporting_evidence_handles": [
                                str(item) for item in entry.supporting_evidence_handles
                            ],
                        }
                        for entry in state.entries
                    ],
                }
                for state in request.object_local_states
            ],
            "response": response.model_dump(mode="json"),
        }
        self._record(record)
        return response

    def _record(self, record: dict[str, Any]) -> None:
        self.records.append(record)
        with self._path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n")


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    lane = parser.add_mutually_exclusive_group(required=True)
    lane.add_argument("--provider-free", action="store_true")
    lane.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--benchmark", type=Path, default=BENCHMARK_ROOT)
    parser.add_argument(
        "--binding-corrections", type=Path, default=BINDING_CORRECTIONS_ROOT
    )
    parser.add_argument("--run-root", type=Path, default=RUN_ROOT)
    parser.add_argument("--preflight", type=Path, default=PREFLIGHT)
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument(
        "--reasoning-effort", choices=("low", "medium", "high", "xhigh"), default="medium"
    )
    parser.add_argument("--timeout-seconds", type=float, default=240.0)
    parser.add_argument("--semantic-call-limit", type=int, default=SEMANTIC_CALL_LIMIT)
    parser.add_argument("--projection-call-limit", type=int, default=PROJECTION_CALL_LIMIT)
    args = parser.parse_args(argv)
    live = args.authorize_live
    if live and (
        args.semantic_call_limit != SEMANTIC_CALL_LIMIT
        or args.projection_call_limit != PROJECTION_CALL_LIMIT
    ):
        parser.error("the frozen live limits are 180 semantic calls and zero projection calls")

    runtime_input, binding_contract = _apply_binding_corrections(
        WorldModelRuntimeInput.load(args.benchmark), args.binding_corrections
    )
    _validate_bitemporal_input(runtime_input)
    runtime = _runtime_manifest()
    if live:
        if runtime["git_dirty"]:
            raise RuntimeError("live world-model execution requires committed clean runtime bytes")
        _validate_preflight(
            args.preflight,
            runtime,
            args.benchmark,
            args.binding_corrections,
        )
    run_id = (
        ("live" if live else "provider-free") + "-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    )
    run_dir = args.run_root / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    call_log = run_dir / "model-calls.jsonl"
    trace_log = run_dir / "model-traces.jsonl"
    raw_path = run_dir / "raw-runtime.json"
    projection_path = run_dir / "projection.json"
    submission_path = run_dir / "submission.json"
    score_path = run_dir / "score.json"
    started_at = datetime.now(UTC)
    database: str | None = None
    adapter: EvaluationOnlyModelAdapter | None = None
    try:
        database, database_url = _create_database()
        connect = _connect_factory(database_url)
        clock = MutableCorpusClock()
        semantic_config = CorpusExecutionConfig(
            assimilation_batch_size=1,
            bootstrap_max_characters=25_000,
            search_max_results=8,
            search_max_characters=8_000,
            search_before_finalization=True,
            provider_id=("world-model-live" if live else "world-model-provider-free"),
            model_version=(args.model if live else "world-model-no-change-control-v1"),
            live_model_enabled=live,
            reasoning_effort=(args.reasoning_effort if live else None),
            provider_timeout_seconds=args.timeout_seconds,
            physical_call_limit=(args.semantic_call_limit if live else 0),
            continue_after_semantic_failure=True,
        ).semantic_config(state_only=True)
        trace_model: _TraceModel | None = None
        if live:
            trace_model = _TraceModel(
                CodexCliProvider(
                    CodexCliConfig(
                        model=args.model,
                        reasoning_effort=args.reasoning_effort,
                        timeout_seconds=args.timeout_seconds,
                    )
                ),
                trace_log,
            )
            adapter = EvaluationOnlyModelAdapter(
                trace_model,
                physical_call_limit=args.semantic_call_limit,
                record_sink=lambda record: append_model_call_record(call_log, record),
                rendered_prompt_character_limit=RENDERED_PROMPT_LIMIT,
            )
            model: Any = adapter
        else:
            model = _ProviderFreeProbeModel()
        application = compose_runtime(
            connect,
            model,
            clock=clock,
            semantic_config=semantic_config,
            assimilation_batch_size=1,
            normal_write_capabilities=frozenset({RunCapability.OBJECT_STATE}),
            workflow_lease_duration=EVALUATION_WORKFLOW_LEASE,
        )
        tenant = TenantId(f"world-model-{uuid.uuid4().hex[:16]}")
        privileged = PrincipalContext(
            tenant_id=tenant,
            principal_id=PrincipalId("world-model-live-worker"),
            compartments=frozenset({SECURITY_COMPARTMENT}),
            policy_version=1,
        )
        objects = _register_catalog(application, runtime_input, tenant)
        raw = _execute_runtime(
            application,
            connect,
            runtime_input,
            tenant,
            privileged,
            objects,
            trace_model,
            adapter,
            clock,
        )
        learning_output = None
        if live:
            learning_output = _run_learning_call(
                runtime_input,
                objects,
                args.model,
                args.reasoning_effort,
                args.timeout_seconds,
                run_dir,
            )
        raw["learning"] = learning_output
        write_atomic_json(raw_path, raw)

        projection_started = time.perf_counter_ns()
        projection = compile_runtime_projection(runtime_input, raw)
        projection_call: dict[str, Any] = {
            "succeeded": True,
            "kind": "deterministic_runtime_projection",
            "physical_calls": 0,
            "elapsed_ms": (time.perf_counter_ns() - projection_started) / 1_000_000,
        }
        write_atomic_json(run_dir / "projection-call.json", projection_call)
        write_atomic_json(projection_path, projection.model_dump(mode="json"))
        submission = assemble_submission(runtime_input, raw, projection)
        write_atomic_json(submission_path, submission.model_dump(mode="json"))
        score, scorer_returncode, scorer_stderr = _score_submission(args.benchmark, submission_path)
        write_atomic_json(score_path, score)

        portable = export_tenant_state(connect, tenant, run_dir / "tenant-state.jsonl.gz")
        database_dump = dump_postgres_database(database_url, run_dir / "database.dump")
        physical_calls = 0 if adapter is None else len(adapter.records)
        infrastructure_failures = _infrastructure_failures(
            raw,
            runtime_input,
            physical_calls=physical_calls,
            live=live,
            projection_call=projection_call,
        )
        receipt = {
            "schema_version": 1,
            "kind": KIND,
            "run_id": run_id,
            "provider_free": not live,
            "infrastructure_passed": not infrastructure_failures,
            "benchmark_passed": bool(score.get("passed")),
            "failed_infrastructure_invariants": infrastructure_failures,
            "runtime": runtime,
            "benchmark_version": runtime_input.benchmark_version,
            "benchmark_manifest_sha256": file_digest(args.benchmark / "manifest.json"),
            "binding_contract": binding_contract,
            "model": args.model if live else None,
            "reasoning_effort": args.reasoning_effort if live else None,
            "semantic_call_cap": args.semantic_call_limit if live else 0,
            "physical_semantic_calls": physical_calls,
            "physical_learning_calls": 1 if live else 0,
            "projection_call_cap": args.projection_call_limit if live else 0,
            "projection_call": projection_call,
            "model_calls": None if adapter is None else model_call_summary(adapter.records),
            "runtime_counts": raw["counts"],
            "score": score,
            "scorer_returncode": scorer_returncode,
            "scorer_stderr": scorer_stderr,
            "database": {"name": database, "retained": True},
            "artifacts": {
                "raw_runtime": _artifact(raw_path),
                "projection": _artifact(projection_path),
                "submission": _artifact(submission_path),
                "score": _artifact(score_path),
                "model_calls": _optional_artifact(call_log),
                "model_traces": _optional_artifact(trace_log),
                "portable_export": portable.model_dump(mode="json"),
                "database_dump": database_dump.model_dump(mode="json"),
            },
            "proof_boundary": {
                "proved": [
                    "The frozen 100-event stream traversed Evidence, exact pre-resolved Object "
                    "binding, durable workflow routing, State admission, PostgreSQL persistence, "
                    "checkpoint questions, and immutable export.",
                    "The scorer process began only after the gold-blind submission was persisted.",
                ],
                "not_proved": [
                    "Production deployment or operation",
                    "Scale beyond the frozen 100-event semantic world",
                    "Canonical relationship persistence; relationships are submission-time "
                    "projections from actual State",
                    "Learning-loop persistence; the benchmark mini-world uses the existing live "
                    "Learning model contract only",
                ],
            },
            "started_at": started_at,
            "finished_at": datetime.now(UTC),
        }
        digest = _json_digest(receipt)
        write_atomic_json(run_dir / "receipt.json", {**receipt, "receipt_digest": digest})
        target = _receipt_target(
            live=live,
            preflight=args.preflight,
            run_dir=run_dir,
            infrastructure_failures=infrastructure_failures,
            benchmark_passed=bool(score.get("passed")),
        )
        write_immutable_json(target, receipt, digest)
        print(
            json.dumps(
                {
                    "infrastructure_passed": not infrastructure_failures,
                    "benchmark_passed": bool(score.get("passed")),
                    "metrics": score.get("metrics"),
                    "physical_semantic_calls": physical_calls,
                    "receipt": str(target.resolve()),
                    "run_dir": str(run_dir.resolve()),
                    "database": database,
                },
                indent=2,
            )
        )
        return 0 if not infrastructure_failures else 1
    except (Exception, KeyboardInterrupt) as error:
        if database is not None:
            with suppress(Exception):
                dump_postgres_database(f"postgresql:///{database}", run_dir / "database.dump")
        failure = {
            "schema_version": 1,
            "kind": KIND,
            "run_id": run_id,
            "provider_free": not live,
            "infrastructure_passed": False,
            "benchmark_passed": False,
            "runtime": runtime,
            "database": {"name": database, "retained": database is not None},
            "physical_semantic_calls": 0 if adapter is None else len(adapter.records),
            "error_type": type(error).__name__,
            "error_message": str(error),
            "traceback": traceback.format_exc(),
            "started_at": started_at,
            "failed_at": datetime.now(UTC),
        }
        write_atomic_json(run_dir / "failed-receipt.json", failure)
        print(json.dumps(failure, indent=2, default=str))
        return 130 if isinstance(error, KeyboardInterrupt) else 1


def _register_catalog(
    application: Any,
    runtime_input: WorldModelRuntimeInput,
    tenant: TenantId,
) -> dict[str, Object]:
    catalog_source = SourceInstanceId("world-model-catalog")
    application.evidence.register_source(
        SourceDescriptor(
            source_instance_id=catalog_source,
            tenant_id=tenant,
            descriptor_version=1,
            source_type="Frozen world-model Object catalog",
            semantic_role="Pre-resolved benchmark identity catalog",
            authority_notes="Provides identity only; it is not company Evidence.",
            freshness_notes="Frozen by the world-model v1 manifest.",
            revision_capability=RevisionCapability.IMMUTABLE_EVENT,
        )
    )
    source_by_id = {item.source_id: item for item in runtime_input.sources}
    for source_id, source in source_by_id.items():
        application.evidence.register_source(
            SourceDescriptor(
                source_instance_id=SourceInstanceId(f"world-model-{source_id}"),
                tenant_id=tenant,
                descriptor_version=1,
                source_type=source.name,
                semantic_role=source.semantics,
                authority_notes=source.authority_notes,
                freshness_notes="Event and arrival times are frozen per benchmark Evidence.",
                revision_capability=RevisionCapability.PATCH_PREDECESSOR_CHAIN,
            )
        )
    objects: dict[str, Object] = {}
    for item in runtime_input.objects:
        result = application.objects.register(
            RegisterObjectRequest(
                tenant_id=tenant,
                kind=_object_kind(item.kind),
                canonical_name=item.name,
                source_reference=SourceReferenceInput(
                    source_instance_id=catalog_source,
                    namespace="benchmark_object_id",
                    value=item.object_id,
                ),
            ),
            f"world-model-object-{item.object_id}",
        )
        objects[item.object_id] = result.object
    return objects


def _execute_runtime(
    application: Any,
    connect: ConnectionFactory,
    runtime_input: WorldModelRuntimeInput,
    tenant: TenantId,
    privileged: PrincipalContext,
    objects: dict[str, Object],
    trace_model: _TraceModel | None,
    adapter: EvaluationOnlyModelAdapter | None,
    clock: MutableCorpusClock,
) -> dict[str, Any]:
    raw: dict[str, Any] = {
        "objects": [
            {
                "benchmark_object_id": item.object_id,
                "runtime_object_id": str(objects[item.object_id].object_id),
                "name": item.name,
                "kind": item.kind,
            }
            for item in runtime_input.objects
        ],
        "evidence": [],
        "operations": [],
        "checkpoints": [],
        "questions": [],
        "workflow": [],
    }
    evidence_map: dict[str, str] = {}
    previous_revision: dict[tuple[str, str], tuple[str, int]] = {}
    known_entry_versions: set[str] = set()
    checkpoint_by_ordinal = {int(value): f"E{value:03d}" for value in CHECKPOINT_ORDINALS}
    questions_by_checkpoint: dict[str, list[Any]] = {}
    for question in runtime_input.questions:
        questions_by_checkpoint.setdefault(question.checkpoint_id, []).append(question)

    for event in runtime_input.evidence:
        clock.advance_to(event.arrival_time)
        source_key = (event.source_id, event.source_item_id)
        prior = previous_revision.get(source_key)
        append = application.evidence.append(
            EvidenceCandidate(
                tenant_id=tenant,
                source_instance_id=SourceInstanceId(f"world-model-{event.source_id}"),
                source_item_key=event.source_item_id,
                revision_key=event.evidence_id,
                predecessor_revision_key=None if prior is None else prior[0],
                revision_order=1 if prior is None else prior[1] + 1,
                kind=_evidence_kind(event.source_id),
                content=event.content,
                source_created_at=event.event_time,
                source_updated_at=event.event_time,
                source_locator=f"world-model://{event.source_id}/{event.source_item_id}/{event.evidence_id}",
                access=AccessLabel(
                    tenant_id=tenant,
                    required_compartments=(
                        frozenset()
                        if event.access_scope == "company_all"
                        else frozenset({SECURITY_COMPARTMENT})
                    ),
                ),
                attributes=(
                    ("native_signal_type", _signal_type(event.source_id)),
                    ("benchmark.evidence_id", event.evidence_id),
                    ("benchmark.batch_id", event.batch_id),
                    ("benchmark.tests", ",".join(event.tests)),
                ),
            ),
            f"world-model-append-{event.evidence_id}",
        )
        previous_revision[source_key] = (event.evidence_id, 1 if prior is None else prior[1] + 1)
        runtime_evidence_id = str(append.evidence.evidence_id)
        evidence_map[runtime_evidence_id] = event.evidence_id
        raw["evidence"].append(
            {
                "benchmark_evidence_id": event.evidence_id,
                "runtime_evidence_id": runtime_evidence_id,
                "ordinal": event.ordinal,
                "batch_id": event.batch_id,
                "access_scope": event.access_scope,
                "semantic_route": append.semantic_route.value,
                "content": event.content,
                "event_time": event.event_time.isoformat(),
                "arrival_time": event.arrival_time.isoformat(),
                "recorded_at": append.evidence.recorded_at.isoformat(),
            }
        )
        _bind_event(application, append.evidence, event.bound_object_ids, objects, privileged)
        workflow = _drain_event(application, tenant, privileged, append, event.evidence_id)
        raw["workflow"].append(workflow)
        entry_versions = _entry_versions(connect, tenant)
        created = [
            item for item in entry_versions if item["entry_version_id"] not in known_entry_versions
        ]
        _validate_event_effect_attribution(created, runtime_evidence_id, event.evidence_id)
        known_entry_versions.update(item["entry_version_id"] for item in created)
        raw["operations"].append(
            {
                "benchmark_evidence_id": event.evidence_id,
                "semantic_run_ids": sorted({item["semantic_run_id"] for item in created}),
                "effects": [
                    _operation_effect(item, entry_versions, evidence_map, raw["evidence"])
                    for item in created
                ],
            }
        )
        if (
            adapter is not None
            and len(adapter.records) >= 3
            and not any(item.succeeded for item in adapter.records[-3:])
        ):
            raise RuntimeError("three consecutive provider calls failed")

        checkpoint_evidence = checkpoint_by_ordinal.get(event.ordinal)
        if checkpoint_evidence is None:
            continue
        checkpoint_id = f"CP-{event.ordinal:03d}"
        barrier = _workflow_barrier(application, tenant)
        if not barrier["quiescent"]:
            raise RuntimeError(
                f"checkpoint {checkpoint_id} reached with unsettled eligible workflow work"
            )
        raw["checkpoints"].append(
            {
                "after_evidence_id": checkpoint_evidence,
                "workflow_barrier": barrier,
                "active_entries": _active_entries(
                    connect, tenant, entry_versions, evidence_map, raw["evidence"]
                ),
            }
        )
        for question in questions_by_checkpoint.get(checkpoint_id, []):
            trace_start = 0 if trace_model is None else len(trace_model.records)
            before = canonical_table_counts(connect, tenant)
            answer_text: str | None = None
            cited: list[str] = []
            error_type: str | None = None
            error_message: str | None = None
            semantic_calls = 0
            searches = 0
            try:
                answer = application.answering.ask(
                    QuestionRequest(
                        tenant_id=tenant,
                        question_run_id=RunId(f"world-model-{question.question_id.lower()}"),
                        principal=PrincipalContext(
                            tenant_id=tenant,
                            principal_id=PrincipalId(
                                f"world-model-question-{question.question_id.lower()}"
                            ),
                            compartments=(
                                frozenset()
                                if question.principal_scope == "company_all"
                                else frozenset({SECURITY_COMPARTMENT})
                            ),
                            policy_version=1,
                        ),
                        question=question.question,
                        config=CorpusExecutionConfig(
                            assimilation_batch_size=1,
                            bootstrap_max_characters=25_000,
                            search_max_results=8,
                            search_max_characters=8_000,
                            search_before_finalization=True,
                        ).semantic_config(),
                    )
                )
                answer_text = answer.rendered_text
                cited = [
                    evidence_map.get(str(citation.evidence_id), str(citation.evidence_id))
                    for segment in answer.segments
                    for citation in segment.citations
                ]
                semantic_calls = answer.semantic_calls
                searches = answer.searches
            except Exception as error:
                error_type = type(error).__name__
                error_message = str(error)
            after = canonical_table_counts(connect, tenant)
            traces = [] if trace_model is None else trace_model.records[trace_start:]
            selected_versions = sorted(
                {
                    entry["entry_version_id"]
                    for trace in traces
                    for state in trace["object_states"]
                    for entry in state["entries"]
                    if entry["entry_version_id"] is not None
                }
            )
            raw["questions"].append(
                {
                    "question_id": question.question_id,
                    "checkpoint_id": question.checkpoint_id,
                    "after_evidence_id": checkpoint_evidence,
                    "principal_scope": question.principal_scope,
                    "question": question.question,
                    "answer": answer_text,
                    "cited_evidence_ids": sorted(set(cited)),
                    "selected_entry_version_ids": selected_versions,
                    "semantic_calls": semantic_calls,
                    "searches": searches,
                    "error_type": error_type,
                    "error_message": error_message,
                    "canonical_state_unchanged": before == after,
                }
            )
    raw["counts"] = {
        "canonical": canonical_table_counts(connect, tenant),
        "tenant": tenant_table_counts(connect, tenant),
        "evidence_events": len(raw["evidence"]),
        "operation_records": len(raw["operations"]),
        "checkpoints": len(raw["checkpoints"]),
        "questions": len(raw["questions"]),
        "entry_versions": len(_entry_versions(connect, tenant)),
    }
    return raw


def _drain_event(
    application: Any,
    tenant: TenantId,
    principal: PrincipalContext,
    append: Any,
    benchmark_evidence_id: str,
) -> dict[str, Any]:
    """Drain exactly the route produced by one benchmark Evidence event to terminal state."""

    runtime_evidence_id = append.evidence.evidence_id
    assimilation: list[dict[str, Any]] = []
    routed: list[dict[str, Any]] = []
    reconciliation: list[dict[str, Any]] = []
    if append.semantic_route == SemanticRoute.ASSIMILATE:
        event_id = route_event_id(
            str(tenant), str(runtime_evidence_id), SemanticRoute.ASSIMILATE.value
        )
        for _ in range(10):
            job = application.assimilation_jobs.get_job(tenant, event_id)
            if job is not None and job.status in {
                AssimilationStatus.COMPLETE,
                AssimilationStatus.FAILED,
            }:
                break
            results = application.assimilation.run_once(
                tenant,
                principal,
                f"world-model-assimilation-{benchmark_evidence_id}",
                limit=1,
                drain=True,
            )
            if not results:
                job = application.assimilation_jobs.get_job(tenant, event_id)
                if job is not None and job.status == AssimilationStatus.RETRYABLE:
                    time.sleep(RETRYABLE_ROUTE_POLL_SECONDS)
                    continue
                raise RuntimeError(
                    f"assimilation route for {benchmark_evidence_id} made no terminal progress"
                )
            if any(item.job.event_id != event_id for item in results if hasattr(item, "job")):
                raise RuntimeError("assimilation worker claimed an earlier undrained event")
            assimilation.extend(item.model_dump(mode="json") for item in results)
            job = application.assimilation_jobs.get_job(tenant, event_id)
            if job is not None and job.status in {
                AssimilationStatus.COMPLETE,
                AssimilationStatus.FAILED,
            }:
                break
        else:
            raise RuntimeError(f"assimilation route for {benchmark_evidence_id} did not settle")
    elif append.semantic_route == SemanticRoute.RECONCILE:
        scope = application.reconciliation.route_evidence_once(
            tenant,
            principal,
            f"world-model-reconcile-route-{benchmark_evidence_id}",
        )
        if scope is None or scope.new_head_evidence_id != runtime_evidence_id:
            raise RuntimeError("reconciliation worker claimed an earlier undrained event")
        routed.append(scope.model_dump(mode="json"))
        for _ in range(10):
            current = application.reconciliation_store.get_scope(tenant, scope.scope_id, principal)
            if current is None:
                raise RuntimeError("reconciliation scope disappeared while draining")
            if current.status in {ReconciliationStatus.COMPLETE, ReconciliationStatus.FAILED}:
                break
            results = application.reconciliation.work_once(
                tenant,
                principal,
                f"world-model-reconcile-work-{benchmark_evidence_id}",
                limit=100,
            )
            if not results:
                raise RuntimeError(
                    f"reconciliation route for {benchmark_evidence_id} made no terminal progress"
                )
            reconciliation.extend(item.model_dump(mode="json") for item in results)
            current = application.reconciliation_store.get_scope(tenant, scope.scope_id, principal)
            if current is not None and current.status in {
                ReconciliationStatus.COMPLETE,
                ReconciliationStatus.FAILED,
            }:
                break
        else:
            raise RuntimeError(f"reconciliation route for {benchmark_evidence_id} did not settle")

    barrier = _workflow_barrier(application, tenant)
    if not barrier["quiescent"]:
        raise RuntimeError(
            f"Evidence {benchmark_evidence_id} left unsettled eligible workflow work"
        )
    return {
        "benchmark_evidence_id": benchmark_evidence_id,
        "semantic_route": append.semantic_route.value,
        "assimilation": assimilation,
        "reconciliation_routes": routed,
        "reconciliation": reconciliation,
        "barrier": barrier,
    }


def _workflow_barrier(application: Any, tenant: TenantId) -> dict[str, Any]:
    assimilation = application.assimilation_jobs.telemetry(tenant)
    reconciliation = application.reconciliation_store.telemetry(tenant)
    quiescent = (
        assimilation.running_jobs == 0
        and assimilation.retryable_jobs == 0
        and reconciliation.pending_scopes == 0
        and reconciliation.running_scopes == 0
    )
    return {
        "quiescent": quiescent,
        "assimilation": assimilation.model_dump(mode="json"),
        "reconciliation": reconciliation.model_dump(mode="json"),
    }


def _validate_event_effect_attribution(
    created: list[dict[str, Any]],
    runtime_evidence_id: str,
    benchmark_evidence_id: str,
) -> None:
    for item in created:
        formation = item.get("formation_context") or {}
        trigger_ids = set(formation.get("trigger_evidence_ids") or ())
        if runtime_evidence_id not in trigger_ids:
            raise RuntimeError(
                "State effect attribution drifted from "
                f"{benchmark_evidence_id} to semantic run {item['semantic_run_id']}"
            )


def _bind_event(
    application: Any,
    evidence: Any,
    bound_object_ids: tuple[str, ...],
    objects: dict[str, Object],
    principal: PrincipalContext,
) -> None:
    positions = [
        index
        for index, character in enumerate(evidence.candidate.content)
        if not character.isspace()
    ]
    if len(positions) < len(bound_object_ids):
        raise ValueError("Evidence lacks enough distinct binding anchors")
    for ordinal, benchmark_object_id in enumerate(bound_object_ids):
        position = positions[ordinal]
        application.objects.bind(
            BindEvidenceRequest(
                tenant_id=evidence.candidate.tenant_id,
                evidence_id=evidence.evidence_id,
                mention=Mention(
                    text=evidence.candidate.content[position],
                    start=position,
                    end=position + 1,
                ),
                resolver_version="world-model-pre-resolved-v1",
                principal=principal,
                source_reference=SourceReferenceInput(
                    source_instance_id=SourceInstanceId("world-model-catalog"),
                    namespace="benchmark_object_id",
                    value=benchmark_object_id,
                ),
            ),
            f"world-model-bind-{evidence.evidence_id}-{benchmark_object_id}",
        )


def _entry_versions(connect: ConnectionFactory, tenant: TenantId) -> list[dict[str, Any]]:
    with connect() as connection:
        rows = connection.execute(
            """
            SELECT entry.entry_version_id, entry.entry_id, entry.entry_version,
                   entry.object_id, object.canonical_name, entry.operation,
                   entry.dimension, entry.statement, entry.basis_evidence_ids,
                   entry.predecessor_version_id, entry.support_mode,
                   entry.close_reason, effect.semantic_run_id,
                   effect.formation_context, entry.created_at
            FROM semantic_runs.object_local_state_entry_versions AS entry
            JOIN objects.objects AS object
              ON object.tenant_id = entry.tenant_id AND object.object_id = entry.object_id
            JOIN semantic_runs.object_local_state_effects AS effect
              ON effect.tenant_id = entry.tenant_id
             AND effect.effect_id = entry.formation_effect_id
            WHERE entry.tenant_id = %s
            ORDER BY entry.created_at, entry.entry_version_id
            """,
            (str(tenant),),
        ).fetchall()
    return [
        {
            "entry_version_id": str(row[0]),
            "entry_id": str(row[1]),
            "entry_version": int(row[2]),
            "runtime_object_id": str(row[3]),
            "object_name": str(row[4]),
            "operation": str(row[5]),
            "runtime_dimension": row[6],
            "belief": row[7],
            "basis_evidence_ids": [str(item) for item in row[8]],
            "predecessor_version_id": None if row[9] is None else str(row[9]),
            "support_mode": str(row[10]),
            "close_reason": row[11],
            "semantic_run_id": str(row[12]),
            "formation_context": row[13],
            "created_at": row[14].isoformat(),
        }
        for row in rows
    ]


def _operation_effect(
    entry: dict[str, Any],
    versions: list[dict[str, Any]],
    evidence_map: dict[str, str],
    raw_evidence: list[dict[str, Any]],
) -> dict[str, Any]:
    support = _support_closure(entry, versions)
    return {
        "entry_version_id": entry["entry_version_id"],
        "runtime_object_id": entry["runtime_object_id"],
        "object_name": entry["object_name"],
        "operation": entry["operation"],
        "runtime_dimension": entry["runtime_dimension"] or "dimensionless legacy state",
        "statement": entry["belief"],
        "close_reason": entry["close_reason"],
        "basis_evidence_ids": [evidence_map.get(item, item) for item in support],
        "access_scope": _access_scope(support, raw_evidence),
    }


def _active_entries(
    connect: ConnectionFactory,
    tenant: TenantId,
    versions: list[dict[str, Any]],
    evidence_map: dict[str, str],
    raw_evidence: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    with connect() as connection:
        rows = connection.execute(
            """
            WITH latest AS (
                SELECT DISTINCT ON (object_id, access_scope_digest)
                       object_id, access_scope_digest, active_entry_version_ids
                FROM semantic_runs.object_local_state_effects
                WHERE tenant_id = %s AND state_contract_version = 2
                ORDER BY object_id, access_scope_digest, state_version DESC
            )
            SELECT active.entry_version_id
            FROM latest
            CROSS JOIN LATERAL unnest(latest.active_entry_version_ids)
                AS active(entry_version_id)
            ORDER BY active.entry_version_id
            """,
            (str(tenant),),
        ).fetchall()
    by_id = {item["entry_version_id"]: item for item in versions}
    active: list[dict[str, Any]] = []
    for row in rows:
        entry = by_id[str(row[0])]
        support = _support_closure(entry, versions)
        access_scope = _access_scope(support, raw_evidence)
        history = _scope_safe_history(
            list(set(_lineage_basis(entry, versions)) - set(support)),
            access_scope,
            raw_evidence,
            evidence_map,
        )
        active.append(
            {
                "entry_version_id": entry["entry_version_id"],
                "runtime_object_id": entry["runtime_object_id"],
                "object_name": entry["object_name"],
                "runtime_dimension": entry["runtime_dimension"] or "dimensionless legacy state",
                "belief": entry["belief"],
                "basis_evidence_ids": support,
                "history_evidence_ids": history,
                "access_scope": access_scope,
            }
        )
    return active


def _support_closure(entry: dict[str, Any], versions: list[dict[str, Any]]) -> list[str]:
    basis = list(entry["basis_evidence_ids"])
    if entry["operation"] != "revise" or entry["support_mode"] != "extend":
        return basis
    predecessor = _version(entry["predecessor_version_id"], versions)
    return sorted(set(basis) | set(_support_closure(predecessor, versions)))


def _lineage_basis(entry: dict[str, Any], versions: list[dict[str, Any]]) -> list[str]:
    basis = list(entry["basis_evidence_ids"])
    predecessor_id = entry["predecessor_version_id"]
    if predecessor_id is None:
        return basis
    return basis + _lineage_basis(_version(predecessor_id, versions), versions)


def _version(entry_version_id: str, versions: list[dict[str, Any]]) -> dict[str, Any]:
    return next(item for item in versions if item["entry_version_id"] == entry_version_id)


def _access_scope(runtime_ids: list[str], raw_evidence: list[dict[str, Any]]) -> str:
    access = {item["runtime_evidence_id"]: item["access_scope"] for item in raw_evidence}
    return (
        SECURITY_COMPARTMENT
        if any(access.get(item) == SECURITY_COMPARTMENT for item in runtime_ids)
        else "company_all"
    )


def _scope_safe_history(
    runtime_ids: list[str],
    current_scope: str,
    raw_evidence: list[dict[str, Any]],
    evidence_map: dict[str, str],
) -> list[str]:
    access = {item["runtime_evidence_id"]: item["access_scope"] for item in raw_evidence}
    missing = set(runtime_ids) - set(access)
    if missing:
        raise ValueError("State history references Evidence absent from the runtime receipt")
    return sorted(
        (item for item in runtime_ids if access[item] == current_scope),
        key=lambda item: evidence_map.get(item, item),
    )


def _run_learning_call(
    runtime_input: WorldModelRuntimeInput,
    objects: dict[str, Object],
    model: str,
    reasoning_effort: str,
    timeout_seconds: float,
    run_dir: Path,
) -> dict[str, Any]:
    scope_digest = hashlib.sha256(b"world-model-learning-company-all").hexdigest()
    trajectories: list[LearningTrajectory] = []
    for item in runtime_input.learning_trajectories:
        workflow = objects[item.workflow_object_id]
        subject = objects[item.subject_object_id]
        entries = tuple(
            sorted(
                (
                    LearningStateEntryVersion(
                        object_id=workflow.object_id,
                        state_version=1,
                        state_effect_digest=_json_digest(
                            {"trajectory": item.trajectory_id, "kind": "workflow"}
                        ),
                        entry_version_id=f"{item.trajectory_id}-workflow",
                        dimension="workflow handoff outcome",
                        statement=(
                            f"{item.trajectory_id}: {item.workflow_object_id} handled a launch; "
                            f"regulated={item.regulated_launch}, eligible={item.eligible}, "
                            f"delay_days={item.delay_days}."
                        ),
                    ),
                    LearningStateEntryVersion(
                        object_id=subject.object_id,
                        state_version=1,
                        state_effect_digest=_json_digest(
                            {"trajectory": item.trajectory_id, "kind": "subject"}
                        ),
                        entry_version_id=f"{item.trajectory_id}-subject",
                        dimension="launch completion outcome",
                        statement=(
                            f"{item.trajectory_id}: {item.subject_object_id} completed after "
                            f"{item.delay_days} days; exclusion_reason={item.exclusion_reason}."
                        ),
                    ),
                ),
                key=lambda entry: (
                    str(entry.object_id),
                    entry.state_version,
                    entry.entry_version_id,
                ),
            )
        )
        trajectories.append(
            LearningTrajectory(
                trajectory_id=item.trajectory_id,
                episode_id=item.trajectory_id,
                access_scope_digest=scope_digest,
                entries=entries,
            )
        )
    request = LearningModelRequest(
        learning_run_id=RunId("world-model-learning-v1"),
        trajectories=tuple(sorted(trajectories, key=lambda item: item.trajectory_id)),
        eligible_owner_ids_nearest_first=(
            objects["legal_platform_handoff"].object_id,
            objects["enterprise_launch"].object_id,
        ),
    )
    provider = CodexCliProvider(
        CodexCliConfig(
            model=model,
            reasoning_effort=reasoning_effort,
            timeout_seconds=timeout_seconds,
        )
    )
    started = time.perf_counter_ns()
    output = provider.learn(request)
    record = {
        "request": request.model_dump(mode="json"),
        "output": output.model_dump(mode="json"),
        "elapsed_ms": (time.perf_counter_ns() - started) / 1_000_000,
    }
    write_atomic_json(run_dir / "learning-call.json", record)
    return record


def _score_submission(
    benchmark_root: Path, submission_path: Path
) -> tuple[dict[str, Any], int, str]:
    completed = subprocess.run(
        (
            sys.executable,
            str(ROOT / "scripts" / "run_world_model_benchmark.py"),
            "--root",
            str(benchmark_root),
            "--submission",
            str(submission_path),
        ),
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "PYTHONPATH": f"{ROOT / 'src'}:{ROOT}"},
    )
    if not completed.stdout.strip():
        raise RuntimeError(f"world-model scorer produced no JSON: {completed.stderr}")
    return json.loads(completed.stdout), completed.returncode, completed.stderr


def _infrastructure_failures(
    raw: dict[str, Any],
    runtime_input: WorldModelRuntimeInput,
    *,
    physical_calls: int,
    live: bool,
    projection_call: dict[str, Any] | None,
) -> list[str]:
    failures: list[str] = []
    if len(raw["evidence"]) != 100 or len(raw["operations"]) != 100:
        failures.append("all_100_evidence_events_have_operation_receipts")
    if any(item.get("recorded_at") != item.get("arrival_time") for item in raw["evidence"]):
        failures.append("simulated_arrival_time_is_runtime_recorded_at")
    if len(raw["checkpoints"]) != 5:
        failures.append("five_checkpoint_snapshots")
    if len(raw["questions"]) != len(runtime_input.questions):
        failures.append("all_15_questions_executed")
    assimilation_statuses = {
        item["job"]["workflow_id"]: item["job"]["status"]
        for workflow in raw["workflow"]
        for item in workflow["assimilation"]
    }
    reconciliation_statuses = {
        item["scope"]["scope_id"]: item["scope"]["status"]
        for workflow in raw["workflow"]
        for item in workflow["reconciliation"]
    }
    if len(assimilation_statuses) != 93 or set(assimilation_statuses.values()) != {"complete"}:
        failures.append("all_93_initial_routes_completed")
    if len(reconciliation_statuses) != 7 or set(reconciliation_statuses.values()) != {"complete"}:
        failures.append("all_seven_source_revision_routes_completed")
    if any(not item["canonical_state_unchanged"] for item in raw["questions"]):
        failures.append("questions_are_read_only")
    if live:
        if not 1 <= physical_calls <= SEMANTIC_CALL_LIMIT:
            failures.append("bounded_live_semantic_calls")
        if (
            projection_call is None
            or not projection_call.get("succeeded")
            or projection_call.get("physical_calls") != 0
        ):
            failures.append("deterministic_runtime_projection")
        if raw.get("learning") is None:
            failures.append("one_live_learning_contract_call")
    elif physical_calls != 0:
        failures.append("provider_free_control_made_no_calls")
    elif (
        projection_call is None
        or not projection_call.get("succeeded")
        or projection_call.get("physical_calls") != 0
    ):
        failures.append("provider_free_deterministic_projection")
    return failures


def _receipt_target(
    *,
    live: bool,
    preflight: Path,
    run_dir: Path,
    infrastructure_failures: list[str],
    benchmark_passed: bool,
) -> Path:
    if infrastructure_failures or (live and not benchmark_passed):
        return run_dir / "failed-receipt.json"
    return ARTIFACT_ROOT / "live-receipt-v1.json" if live else preflight


def _validate_preflight(
    path: Path,
    runtime: dict[str, Any],
    benchmark_root: Path,
    binding_corrections_root: Path,
) -> None:
    value = json.loads(path.read_text(encoding="utf-8"))
    checks = (
        value.get("provider_free") is True,
        value.get("infrastructure_passed") is True,
        value.get("physical_semantic_calls") == 0,
        value.get("runtime", {}).get("runtime_digest") == runtime["runtime_digest"],
        value.get("benchmark_manifest_sha256") == file_digest(benchmark_root / "manifest.json"),
        value.get("binding_contract", {}).get("manifest_sha256")
        == file_digest(binding_corrections_root / "manifest.json"),
    )
    if not all(checks):
        raise RuntimeError("live run requires a matching passing zero-call preflight")


def _apply_binding_corrections(
    runtime_input: WorldModelRuntimeInput,
    root: Path,
) -> tuple[WorldModelRuntimeInput, dict[str, object]]:
    manifest_path = root / "manifest.json"
    readme_path = root / "README.md"
    corrections_path = root / "corrections.jsonl"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("binding_contract_version") != "world-model-binding-v2":
        raise ValueError("world-model binding contract version drifted")
    if manifest.get("base_benchmark_version") != runtime_input.benchmark_version:
        raise ValueError("world-model binding correction targets a different benchmark")
    files = manifest.get("files", {})
    if files != {
        "README.md": file_digest(readme_path),
        "corrections.jsonl": file_digest(corrections_path),
    }:
        raise ValueError("world-model binding correction files drifted")
    rows = tuple(
        json.loads(line) for line in corrections_path.read_text(encoding="utf-8").splitlines()
    )
    if len(rows) != manifest.get("correction_count"):
        raise ValueError("world-model binding correction count drifted")

    object_ids = {item.object_id for item in runtime_input.objects}
    events = {item.evidence_id: item for item in runtime_input.evidence}
    corrected = dict(events)
    seen_evidence: set[str] = set()
    for row in rows:
        if set(row) != {"evidence_id", "add_bound_object_ids", "reason"}:
            raise ValueError("world-model binding correction has unexpected fields")
        evidence_id = row["evidence_id"]
        additions = row["add_bound_object_ids"]
        reason = row["reason"]
        if (
            not isinstance(evidence_id, str)
            or evidence_id in seen_evidence
            or evidence_id not in events
        ):
            raise ValueError("world-model binding correction has an invalid Evidence ID")
        if (
            not isinstance(additions, list)
            or not additions
            or not all(isinstance(item, str) for item in additions)
            or len(additions) != len(set(additions))
            or not set(additions) <= object_ids
        ):
            raise ValueError("world-model binding correction has invalid Object IDs")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("world-model binding correction requires a reason")
        event = events[evidence_id]
        if set(additions) & set(event.bound_object_ids):
            raise ValueError("world-model binding correction repeats an existing binding")
        corrected[evidence_id] = event.model_copy(
            update={"bound_object_ids": (*event.bound_object_ids, *additions)}
        )
        seen_evidence.add(evidence_id)

    return (
        replace(
            runtime_input,
            evidence=tuple(corrected[item.evidence_id] for item in runtime_input.evidence),
        ),
        {
            "version": manifest["binding_contract_version"],
            "manifest_sha256": file_digest(manifest_path),
            "corrections_sha256": file_digest(corrections_path),
            "correction_count": len(rows),
        },
    )


def _validate_bitemporal_input(runtime_input: WorldModelRuntimeInput) -> None:
    previous_arrival: datetime | None = None
    for event in runtime_input.evidence:
        if event.event_time > event.arrival_time:
            raise ValueError(
                f"world-model normal event {event.evidence_id} occurs after its arrival time"
            )
        if previous_arrival is not None and event.arrival_time < previous_arrival:
            raise ValueError("world-model arrival timeline must be monotonic")
        previous_arrival = event.arrival_time


def _object_kind(kind: str) -> ObjectKind:
    if kind == "person":
        return ObjectKind.PERSON
    if kind in {"company", "customer", "team", "vendor"}:
        return ObjectKind.ORGANIZATION
    if kind == "project":
        return ObjectKind.PROJECT
    if kind in {"product", "workflow", "metric"}:
        return ObjectKind.SYSTEM
    return ObjectKind.OTHER


def _evidence_kind(source_id: str) -> EvidenceKind:
    if source_id in {"slack", "customer_email"}:
        return EvidenceKind.MESSAGE
    if source_id in {"notion", "contract_ledger"}:
        return EvidenceKind.DOCUMENT
    if source_id in {"jira", "vanta", "salesforce", "aster_portal"}:
        return EvidenceKind.TICKET
    return EvidenceKind.EVENT


def _signal_type(source_id: str) -> str:
    signal_types = {
        "slack": "team_chat.events_api.message.event.text",
        "jira": "issue_tracker.issue.fields.description",
        "datadog": "monitoring.event.text",
        "salesforce": "crm.opportunity.description",
        "vanta": "compliance_grc.control_test.description",
        "notion": "wiki.page_with_block_children.children",
        "customer_email": "executive_email.graph.message.body.content",
        "contract_ledger": "contracts.workflow.description",
        "nimbus_status": "status_page.incident.body",
        "aster_portal": "vendor_portal.business_document.description",
    }
    try:
        return signal_types[source_id]
    except KeyError:
        raise ValueError(f"world-model source lacks a governed signal type: {source_id}") from None


def _connect_factory(database_url: str) -> ConnectionFactory:
    def connect() -> Connection[Any]:
        return psycopg.connect(database_url)

    return connect


def _create_database() -> tuple[str, str]:
    database = f"fyralis_world_model_{uuid.uuid4().hex[:12]}"
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    database_url = f"postgresql:///{database}"
    with psycopg.connect(database_url) as connection:
        apply_migrations(connection)
    return database, database_url


def _runtime_manifest() -> dict[str, Any]:
    digest = hashlib.sha256()
    paths = [
        path
        for root in (ROOT / "src" / "fyralis", ROOT / "migrations")
        for path in root.rglob("*")
        if path.is_file() and path.suffix in {".json", ".py", ".sql"}
    ]
    paths.append(Path(__file__).resolve())
    for path in sorted(paths):
        digest.update(str(path.relative_to(ROOT)).encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    commit = subprocess.run(
        ("git", "rev-parse", "HEAD"), cwd=ROOT, capture_output=True, text=True, check=True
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
        "commit": commit,
        "runtime_digest": digest.hexdigest(),
        "git_dirty": dirty,
        "python": sys.version,
        "state_semantic_path": "direct_state_lifecycle_neutral",
    }


def _artifact(path: Path) -> dict[str, Any]:
    return {"path": str(path.resolve()), "sha256": file_digest(path), "bytes": path.stat().st_size}


def _optional_artifact(path: Path) -> dict[str, Any] | None:
    return None if not path.exists() else _artifact(path)


def _json_digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()
    ).hexdigest()


if __name__ == "__main__":
    raise SystemExit(main())
