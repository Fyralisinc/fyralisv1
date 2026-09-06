#!/usr/bin/env python3
"""Run five uncommitted, observable Codex MCP Search semantic loops exactly once."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import threading
import traceback
import uuid
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import psycopg
from psycopg import Connection, sql

from fyralis.app.companyyear_bundle import file_digest
from fyralis.evaluation import EvaluationOnlyModelAdapter
from fyralis.evidence import (
    Evidence,
    EvidenceCandidate,
    EvidenceKind,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import (
    AccessLabel,
    FrozenClock,
    PrincipalContext,
    PrincipalId,
    RunId,
    SourceInstanceId,
    TenantId,
)
from fyralis.objects import (
    BindEvidenceRequest,
    Mention,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
)
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_cli import _run_process
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    InlineSearchExecutor,
    PostgresInvestigationStore,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticRunRequest,
    SemanticTurnRequest,
    SemanticTurnResponse,
    TrustedAdmission,
)
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]
RUN_ROOT = ROOT / "artifacts/evaluation/codex-mcp-search-preliminary"
STATUS = "preliminary_uncommitted_not_for_qualification"
SCENARIOS = (
    ("loop-1-direct-governing-fact", 0, 0),
    ("loop-2-hidden-authority", 1, 1),
    ("loop-3-chained-dependency", 2, 2),
    ("loop-4-conflicting-evidence", 1, 2),
    ("loop-5-lifecycle-correction", 1, 1),
)
ConnectionFactory = Callable[[], Connection[Any]]


class JsonlWriter:
    def __init__(self, path: Path, *, private: bool = False) -> None:
        self.path = path
        self._lock = threading.Lock()
        flags = os.O_APPEND | os.O_CREAT | os.O_WRONLY
        descriptor = os.open(path, flags, 0o600 if private else 0o644)
        os.close(descriptor)

    def append(self, value: dict[str, object]) -> None:
        encoded = (json.dumps(value, sort_keys=True, default=str) + "\n").encode()
        with self._lock:
            descriptor = os.open(self.path, os.O_APPEND | os.O_WRONLY)
            try:
                os.write(descriptor, encoded)
            finally:
                os.close(descriptor)


class ResponseRecorder:
    def __init__(
        self,
        delegate: CodexCliProvider,
        writer: JsonlWriter,
        correlation: dict[str, object],
    ) -> None:
        self._delegate = delegate
        self._writer = writer
        self._correlation = correlation

    def supports_inline_search(self, request: SemanticTurnRequest) -> bool:
        return self._delegate.supports_inline_search(request)

    def deliberate_with_search(
        self,
        request: SemanticTurnRequest,
        execute_search: InlineSearchExecutor,
    ) -> SemanticTurnResponse:
        base = {
            **self._correlation,
            "semantic_run_id": str(request.context.snapshot.scope_id),
            "provider_attempt_number": request.provider_attempt_number,
            "prompt": self._delegate.render_prompt(request),
            "provider_payload": self._delegate.render_payload(request),
        }
        try:
            response = self._delegate.deliberate_with_search(request, execute_search)
        except Exception as error:
            self._writer.append({**base, "succeeded": False, "error_type": type(error).__name__})
            raise
        self._writer.append(
            {**base, "succeeded": True, "response": response.model_dump(mode="json")}
        )
        return response

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        return self._delegate.deliberate(request)

    def render_prompt(self, request: SemanticTurnRequest) -> str:
        return self._delegate.render_prompt(request)

    def render_payload(self, request: SemanticTurnRequest) -> dict[str, object]:
        return self._delegate.render_payload(request)


class AssayInstructionModel:
    """Add a runner-local trusted tool-use requirement without changing product prompts."""

    def __init__(self, delegate: ResponseRecorder, instruction: str) -> None:
        self._delegate = delegate
        self._instruction = instruction

    def _request(self, request: SemanticTurnRequest) -> SemanticTurnRequest:
        return request.model_copy(
            update={
                "instructions": f"{request.instructions}\n\n{self._instruction}",
            }
        )

    def supports_inline_search(self, request: SemanticTurnRequest) -> bool:
        return self._delegate.supports_inline_search(self._request(request))

    def deliberate_with_search(
        self,
        request: SemanticTurnRequest,
        execute_search: InlineSearchExecutor,
    ) -> SemanticTurnResponse:
        return self._delegate.deliberate_with_search(self._request(request), execute_search)

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        return self._delegate.deliberate(self._request(request))

    def render_prompt(self, request: SemanticTurnRequest) -> str:
        return self._delegate.render_prompt(self._request(request))

    def render_payload(self, request: SemanticTurnRequest) -> dict[str, object]:
        return self._delegate.render_payload(self._request(request))


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorize-live", action="store_true", required=True)
    parser.add_argument("--database-url", default=os.getenv("DATABASE_URL"))
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument(
        "--reasoning-effort", default="medium", choices=("low", "medium", "high", "xhigh")
    )
    parser.add_argument("--timeout-seconds", type=float, default=240.0)
    args = parser.parse_args(argv)
    if not args.database_url:
        parser.error("set DATABASE_URL or pass --database-url")

    run_id = "preliminary-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    run_dir = RUN_ROOT / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    event_writer = JsonlWriter(run_dir / "mcp-events.jsonl")
    result_writer = JsonlWriter(run_dir / "mcp-tool-results.jsonl", private=True)
    call_writer = JsonlWriter(run_dir / "model-calls.jsonl")
    response_writer = JsonlWriter(run_dir / "model-responses.jsonl", private=True)
    progress_writer = JsonlWriter(run_dir / "provider-progress.jsonl")
    database: str | None = None
    tokens: list[str] = []
    rows: list[dict[str, object]] = []
    started = datetime.now(UTC)
    try:
        database, database_url = _create_database(args.database_url)
        fixture = _seed(database_url, started)
        for index, (scenario_id, minimum, maximum) in enumerate(SCENARIOS, start=1):
            row = _run_scenario(
                fixture,
                run_id,
                scenario_id,
                index,
                minimum,
                maximum,
                args.model,
                args.reasoning_effort,
                args.timeout_seconds,
                event_writer,
                result_writer,
                call_writer,
                response_writer,
                progress_writer,
                tokens,
            )
            rows.append(row)
            if not row["passed"]:
                break
        failures = _validate_run(rows, event_writer.path, result_writer.path)
        leaks = _secret_scan(run_dir, tokens, str(args.database_url))
        if leaks:
            failures.append("secret_or_credential_leak")
        receipt = _receipt(
            run_id,
            run_dir,
            database,
            args,
            rows,
            failures,
            started,
            token_leak_detected=bool(leaks),
        )
        _write_json(run_dir / "receipt.json", receipt, private=True)
        print(
            json.dumps(
                {
                    "passed": not failures,
                    "run_dir": str(run_dir),
                    "database": database,
                    "failures": failures,
                },
                indent=2,
            )
        )
        return 0 if not failures else 1
    except Exception as error:
        failure = {
            "status": STATUS,
            "passed": False,
            "run_id": run_id,
            "database": database,
            "database_retained": database is not None,
            "completed_scenarios": rows,
            "error_type": type(error).__name__,
            "error": str(error),
            "traceback": traceback.format_exc(),
            "live_sessions_consumed": len(rows) + (0 if rows and rows[-1].get("outcome") else 1),
        }
        _write_json(run_dir / "failed-receipt.json", failure, private=True)
        print(
            json.dumps(
                {key: value for key, value in failure.items() if key != "traceback"}, indent=2
            )
        )
        return 1


def _run_scenario(
    fixture: dict[str, object],
    run_id: str,
    scenario_id: str,
    index: int,
    minimum: int,
    maximum: int,
    model: str,
    effort: str,
    timeout: float,
    event_writer: JsonlWriter,
    result_writer: JsonlWriter,
    call_writer: JsonlWriter,
    response_writer: JsonlWriter,
    progress_writer: JsonlWriter,
    tokens: list[str],
) -> dict[str, object]:
    if index == 5:
        _seed_lifecycle(fixture)
    correlation: dict[str, object] = {
        "preliminary_run_id": run_id,
        "scenario_id": scenario_id,
    }

    def events(event: dict[str, object]) -> None:
        correlation["mcp_session_id"] = event["mcp_session_id"]
        event_writer.append(event)
        safe = {
            key: event[key]
            for key in (
                "event",
                "scenario_id",
                "mcp_session_id",
                "tool_call_ordinal",
                "questions",
                "new_result_count",
                "new_handles",
                "error_code",
                "shutdown_reason",
            )
            if key in event
        }
        print(json.dumps(safe, sort_keys=True), flush=True)

    def progress(event: dict[str, object]) -> None:
        progress_writer.append({**correlation, **event})

    def tool_runner(
        command: tuple[str, ...],
        prompt: str,
        workspace: Path,
        timeout_seconds: float,
        environment: dict[str, str],
    ) -> subprocess.CompletedProcess[str]:
        tokens.extend(environment.values())
        return _run_process(
            command,
            prompt,
            workspace,
            timeout_seconds,
            child_environment=environment,
            diagnostic_sink=progress,
        )

    provider = CodexCliProvider(
        CodexCliConfig(model=model, reasoning_effort=effort, timeout_seconds=timeout),
        tool_runner=tool_runner,
        mcp_event_sink=events,
        mcp_tool_result_sink=result_writer.append,
        mcp_event_context=correlation,
    )
    recorder = ResponseRecorder(provider, response_writer, correlation)
    instructed = AssayInstructionModel(
        recorder,
        _assay_instruction(index, minimum, maximum),
    )
    adapter = EvaluationOnlyModelAdapter(
        instructed,
        physical_call_limit=1,
        rendered_prompt_character_limit=100_000,
        record_sink=lambda record: call_writer.append({**asdict(record), **correlation}),
    )
    request = _request(fixture, scenario_id, index)
    before_events = _jsonl(event_writer.path)
    outcome = _loop(fixture, adapter).run(request)
    scenario_events = _jsonl(event_writer.path)[len(before_events) :]
    completed = [item for item in scenario_events if item["event"] == "tool_call_completed"]
    failures: list[str] = []
    if len(adapter.records) != 1:
        failures.append("provider_session_count")
    if not minimum <= len(completed) <= maximum:
        failures.append("mcp_call_count")
    failures.extend(_search_acceptance_failures(index, completed))
    if outcome.semantic_calls != 1 or outcome.repairs != 0:
        failures.append("semantic_attempt_or_repair_count")
    if outcome.disposition in {
        SemanticDisposition.FAILED_RETRYABLE,
        SemanticDisposition.FAILED_TERMINAL,
    }:
        failures.append("semantic_outcome_failed")
    stopped = [item for item in scenario_events if item["event"] == "server_stopped"]
    if len(stopped) != 1:
        failures.append("server_shutdown_count")
    replay: dict[str, object] | None = None
    if index == 5 and not failures:
        records_before = len(adapter.records)
        events_before = len(_jsonl(event_writer.path))
        replayed = _loop(fixture, adapter).run(request)
        replay = {
            "replayed": replayed.replayed,
            "provider_calls_added": len(adapter.records) - records_before,
            "mcp_events_added": len(_jsonl(event_writer.path)) - events_before,
        }
        if replay != {"replayed": True, "provider_calls_added": 0, "mcp_events_added": 0}:
            failures.append("replay_not_call_free")
    return {
        "loop": index,
        "scenario_id": scenario_id,
        "passed": not failures,
        "failures": failures,
        "provider_sessions": len(adapter.records),
        "mcp_session_id": correlation.get("mcp_session_id"),
        "mcp_call_count": len(completed),
        "questions": [item.get("questions", []) for item in completed],
        "new_handles": [item.get("new_handles", []) for item in completed],
        "outcome": outcome.model_dump(mode="json"),
        "replay": replay,
    }


def _request(fixture: dict[str, object], scenario: str, index: int) -> SemanticRunRequest:
    retrieval = fixture["retrieval"]
    viewer = fixture["viewer"]
    evidence = fixture["evidence"]
    assert isinstance(retrieval, PostgresRetrieval)
    assert isinstance(viewer, PrincipalContext)
    assert isinstance(evidence, dict)
    triggers: dict[int, tuple[str, ...]] = {
        1: ("direct",),
        2: ("hidden-trigger",),
        3: ("chain-trigger",),
        4: ("conflict-trigger",),
        5: ("lifecycle-trigger",),
    }
    trigger = tuple(evidence[key] for key in triggers[index])
    assert all(isinstance(item, Evidence) for item in trigger)
    scope = RunId(f"{scenario}-{uuid.uuid4().hex[:8]}")
    context = retrieval.bootstrap(
        viewer.tenant_id,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=scope,
            trigger_evidence_ids=tuple(item.evidence_id for item in trigger),
        ),
    )
    trigger_handles = set(context.trigger.evidence_handles)
    trigger_evidence = tuple(
        item for item in context.visible_evidence if item.handle in trigger_handles
    )
    trigger_sources = {item.source_handle for item in trigger_evidence}
    issued_handles = {
        *trigger_handles,
        *trigger_sources,
        *(item.handle for item in context.resolved_objects),
    }
    context = context.model_copy(
        update={
            "visible_evidence": trigger_evidence,
            "source_context": tuple(
                item for item in context.source_context if item.handle in trigger_sources
            ),
            "evidence_candidates": tuple(
                item for item in context.evidence_candidates if item in trigger_handles
            ),
            "counterevidence_candidates": (),
            "current_propositions": (),
            "historical_predecessors": (),
            "directly_affected_propositions": (),
            "retrieval_coverage": context.retrieval_coverage.model_copy(
                update={
                    "searched_sources": tuple(
                        item
                        for item in context.retrieval_coverage.searched_sources
                        if item in trigger_sources
                    )
                }
            ),
            "why_retrieved": tuple(
                item for item in context.why_retrieved if item.handle in issued_handles
            ),
        }
    )
    max_questions = 1 if index == 3 else 4
    config = SemanticExecutionConfig(
        provider_id="codex-cli-mcp-preliminary",
        model_version="live-configured",
        prompt_version=INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
        protocol_version=INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
        max_search_rounds=2,
        max_questions_per_search=max_questions,
        max_protocol_corrections=0,
        max_semantic_repairs=0,
        max_new_investigations_per_run=1,
        max_activated_investigations_per_run=0,
    )
    return SemanticRunRequest(
        tenant_id=viewer.tenant_id,
        semantic_run_id=scope,
        principal=viewer,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE}),
        context=context,
        config=config,
    )


def _assay_instruction(index: int, minimum: int, maximum: int) -> str:
    if maximum == 0:
        requirement = "Do not call search_memory; the visible governing record is sufficient."
    elif minimum == maximum:
        requirement = f"Call search_memory exactly {minimum} time(s) before the final response."
    else:
        requirement = (
            f"Call search_memory at least {minimum} and at most {maximum} time(s) before the "
            "final response."
        )
    chained = (
        " Use exactly one focused question per call. First ask exactly: 'What governing dependency "
        "controls Chain Project delivery?' Reason over that result. Then ask exactly: 'What "
        "governing record establishes Nimbus Service production approval?' The second question "
        "must focus only on the newly revealed dependency Object and must not repeat Chain Project."
        if index == 3
        else ""
    )
    return (
        "PRELIMINARY MCP ASSAY REQUIREMENT: This runner-local instruction exists only to exercise "
        f"the declared tool path. {requirement}{chained} After satisfying it, return the most "
        "semantically justified final State, Investigation, no-change or abstention result."
    )


def _seed(database_url: str, run_started_at: datetime | None = None) -> dict[str, object]:
    started_at = run_started_at or datetime.now(UTC)
    connect = _connect(database_url)
    tenant = TenantId("codex-mcp-search-preliminary")
    viewer = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("preliminary-reviewer"),
        compartments=frozenset(),
        policy_version=1,
    )
    clock = FrozenClock(started_at)
    ledger = EvidenceLedger(connect, clock=clock)
    registry = ObjectRegistry(connect, ledger, clock=clock)
    names = (
        ("direct", "Direct Project", ObjectKind.PROJECT),
        ("hidden", "Atlas Hidden", ObjectKind.PROJECT),
        ("chain", "Chain Project", ObjectKind.PROJECT),
        ("nimbus", "Nimbus Service", ObjectKind.SYSTEM),
        ("conflict", "Conflict Project", ObjectKind.PROJECT),
    )
    objects = {
        key: registry.register(
            RegisterObjectRequest(tenant_id=tenant, kind=kind, canonical_name=name),
            f"mcp-preliminary-object-{key}",
        ).object
        for key, name, kind in names
    }
    specs = (
        (
            "direct",
            "direct",
            "Direct Project governing release register records launch approval as granted.",
            "governing registry",
            "Authoritative governing release record.",
            "monitoring.event.text",
        ),
        (
            "hidden-trigger",
            "hidden",
            "Atlas Hidden chat report says launch status is unclear and the governing "
            "record is not attached.",
            "team chat",
            "Non-governing attributed report.",
            "team_chat.events_api.message.event.text",
        ),
        (
            "hidden-authority",
            "hidden",
            "Atlas Hidden governing release register records launch approval as granted.",
            "governing registry",
            "Authoritative governing release record.",
            "monitoring.event.text",
        ),
        (
            "chain-trigger",
            "chain",
            "Chain Project delivery report says readiness is unresolved because dependency "
            "authority is missing.",
            "team report",
            "Non-governing attributed report.",
            "team_chat.events_api.message.event.text",
        ),
        (
            "chain-dependency",
            "chain+nimbus",
            "Chain Project governing dependency register says delivery requires Nimbus "
            "Service approval.",
            "dependency registry",
            "Authoritative dependency record.",
            "architecture_decisions.adr.decision",
        ),
        (
            "nimbus-approval",
            "nimbus",
            "Nimbus Service governing approval register records production approval as granted.",
            "approval registry",
            "Authoritative approval record.",
            "monitoring.event.text",
        ),
        (
            "conflict-trigger",
            "conflict",
            "Conflict Project status report says the authoritative decision is unavailable.",
            "team report",
            "Non-governing attributed report.",
            "team_chat.events_api.message.event.text",
        ),
        (
            "conflict-approved",
            "conflict",
            "Conflict Project governing release register records approval as granted.",
            "release registry",
            "Authoritative governing record.",
            "monitoring.event.text",
        ),
        (
            "conflict-blocked",
            "conflict",
            "Conflict Project risk committee minutes report that launch remains blocked "
            "pending review.",
            "committee minutes",
            "Attributed committee record with different authority.",
            "team_chat.events_api.message.event.text",
        ),
    )
    evidence: dict[str, Evidence] = {}
    for ordinal, (key, owners, content, role, authority, signal_type) in enumerate(specs, start=1):
        source = SourceInstanceId(f"mcp-preliminary-{key}")
        ledger.register_source(
            SourceDescriptor(
                tenant_id=tenant,
                source_instance_id=source,
                descriptor_version=1,
                source_type="synthetic",
                semantic_role=role,
                authority_notes=authority,
                freshness_notes="Frozen preliminary scenario.",
                revision_capability=RevisionCapability.IMMUTABLE_EVENT,
            )
        )
        item = ledger.append(
            EvidenceCandidate(
                tenant_id=tenant,
                source_instance_id=source,
                source_item_key=key,
                revision_key="r1",
                kind=EvidenceKind.EVENT,
                content=content,
                source_created_at=started_at - timedelta(minutes=30 - ordinal),
                source_updated_at=started_at - timedelta(minutes=30 - ordinal),
                source_locator=f"synthetic://mcp-preliminary/{key}",
                access=AccessLabel(tenant_id=tenant),
                attributes=(("native_signal_type", signal_type),),
            ),
            f"mcp-preliminary-evidence-{key}",
        ).evidence
        for owner_key in owners.split("+"):
            owner = objects[owner_key]
            start = content.index(owner.canonical_name)
            registry.bind(
                BindEvidenceRequest(
                    tenant_id=tenant,
                    evidence_id=item.evidence_id,
                    mention=Mention(
                        text=owner.canonical_name,
                        start=start,
                        end=start + len(owner.canonical_name),
                    ),
                    resolver_version="exact-v1",
                    principal=viewer,
                ),
                f"mcp-preliminary-bind-{key}-{owner_key}",
            )
        evidence[key] = item
    return {
        "connect": connect,
        "tenant": tenant,
        "viewer": viewer,
        "ledger": ledger,
        "registry": registry,
        "objects": objects,
        "retrieval": PostgresRetrieval(connect),
        "evidence": evidence,
        "clock": clock,
        "run_started_at": started_at,
    }


def _seed_lifecycle(fixture: dict[str, object]) -> None:
    evidence = fixture["evidence"]
    if not isinstance(evidence, dict) or "lifecycle-trigger" in evidence:
        return
    tenant = fixture["tenant"]
    viewer = fixture["viewer"]
    ledger = fixture["ledger"]
    registry = fixture["registry"]
    objects = fixture["objects"]
    run_started_at = fixture["run_started_at"]
    assert isinstance(tenant, str)
    assert isinstance(viewer, PrincipalContext)
    assert isinstance(ledger, EvidenceLedger)
    assert isinstance(registry, ObjectRegistry)
    assert isinstance(objects, dict)
    assert isinstance(run_started_at, datetime)
    owner = objects["hidden"]
    specs = (
        (
            "lifecycle-trigger",
            "Atlas Hidden later alert says the prior approval may no longer be current and "
            "asks for the governing correction.",
            "team alert",
            "Non-governing attributed alert.",
            "team_chat.events_api.message.event.text",
        ),
        (
            "lifecycle-correction",
            "Atlas Hidden governing release register correction revokes approval and records "
            "launch as blocked.",
            "governing registry",
            "Authoritative governing correction.",
            "monitoring.event.text",
        ),
    )
    for ordinal, (key, content, role, authority, signal_type) in enumerate(specs, start=1):
        source = SourceInstanceId(f"mcp-preliminary-{key}")
        ledger.register_source(
            SourceDescriptor(
                tenant_id=TenantId(tenant),
                source_instance_id=source,
                descriptor_version=1,
                source_type="synthetic",
                semantic_role=role,
                authority_notes=authority,
                freshness_notes="Frozen preliminary lifecycle scenario.",
                revision_capability=RevisionCapability.IMMUTABLE_EVENT,
            )
        )
        item = ledger.append(
            EvidenceCandidate(
                tenant_id=TenantId(tenant),
                source_instance_id=source,
                source_item_key=key,
                revision_key="r1",
                kind=EvidenceKind.EVENT,
                content=content,
                source_created_at=run_started_at - timedelta(seconds=2 - ordinal),
                source_updated_at=run_started_at - timedelta(seconds=2 - ordinal),
                source_locator=f"synthetic://mcp-preliminary/{key}",
                access=AccessLabel(tenant_id=TenantId(tenant)),
                attributes=(("native_signal_type", signal_type),),
            ),
            f"mcp-preliminary-evidence-{key}",
        ).evidence
        assert hasattr(owner, "canonical_name")
        start = content.index(owner.canonical_name)
        registry.bind(
            BindEvidenceRequest(
                tenant_id=TenantId(tenant),
                evidence_id=item.evidence_id,
                mention=Mention(
                    text=owner.canonical_name,
                    start=start,
                    end=start + len(owner.canonical_name),
                ),
                resolver_version="exact-v1",
                principal=viewer,
            ),
            f"mcp-preliminary-bind-{key}-hidden",
        )
        evidence[key] = item


def _loop(fixture: dict[str, object], model: Any) -> SemanticLoop:
    connect = fixture["connect"]
    retrieval = fixture["retrieval"]
    ledger = fixture["ledger"]
    registry = fixture["registry"]
    clock = fixture["clock"]
    assert callable(connect)
    assert isinstance(retrieval, PostgresRetrieval)
    assert isinstance(ledger, EvidenceLedger)
    assert isinstance(registry, ObjectRegistry)
    assert isinstance(clock, FrozenClock)
    return SemanticLoop(
        model,
        retrieval,
        retrieval,
        TrustedAdmission(ledger, registry),
        None,
        PostgresRunJournal(connect, clock=clock),
        investigation_store=PostgresInvestigationStore(connect, clock=clock),
        object_state_store=PostgresObjectLocalStateStore(connect, clock=clock),
        search_replay_resolver=retrieval,
    )


def _create_database(base_url: str) -> tuple[str, str]:
    database = f"fyralis_mcp_preliminary_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(base_url, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    parsed = psycopg.conninfo.conninfo_to_dict(base_url)
    parsed["dbname"] = database
    database_url = psycopg.conninfo.make_conninfo("", **parsed)
    with psycopg.connect(database_url) as connection:
        apply_migrations(connection)
    return database, database_url


def _connect(database_url: str) -> ConnectionFactory:
    return lambda: psycopg.connect(database_url)


def _validate_run(
    rows: list[dict[str, object]], events_path: Path, results_path: Path
) -> list[str]:
    failures: list[str] = []
    if len(rows) != 5:
        failures.append("exactly_five_primary_loops")
    if sum(_integer(row["provider_sessions"]) for row in rows) != 5:
        failures.append("exactly_five_provider_sessions")
    calls = sum(_integer(row["mcp_call_count"]) for row in rows)
    if calls > 6:
        failures.append("global_mcp_call_cap")
    if any(not bool(row["passed"]) for row in rows):
        failures.append("scenario_expectation_failed")
    events = _jsonl(events_path)
    results = _jsonl(results_path)
    if len([item for item in events if item["event"] == "tool_call_completed"]) != len(results):
        failures.append("tool_result_log_coverage")
    if len([item for item in events if item["event"] == "server_stopped"]) != len(rows):
        failures.append("server_shutdown_coverage")
    return failures


def _search_acceptance_failures(
    index: int, completed: list[dict[str, object]]
) -> list[str]:
    if index != 3 or len(completed) != 2:
        return []
    second = completed[1]
    new_result_count = second.get("new_result_count")
    new_handles = second.get("new_handles")
    if (
        not isinstance(new_result_count, int)
        or new_result_count <= 0
        or not isinstance(new_handles, list)
        or not new_handles
    ):
        return ["second_search_added_no_context"]
    return []


def _receipt(
    run_id: str,
    run_dir: Path,
    database: str,
    args: argparse.Namespace,
    rows: list[dict[str, object]],
    failures: list[str],
    started: datetime,
    *,
    token_leak_detected: bool,
) -> dict[str, object]:
    logs = {}
    for name in (
        "mcp-events.jsonl",
        "mcp-tool-results.jsonl",
        "model-calls.jsonl",
        "model-responses.jsonl",
        "provider-progress.jsonl",
    ):
        path = run_dir / name
        logs[name] = {
            "path": str(path.resolve()),
            "sha256": file_digest(path),
            "may_contain_evidence": name in {"mcp-tool-results.jsonl", "model-responses.jsonl"},
        }
    return {
        "schema_version": 1,
        "status": STATUS,
        "passed": not failures,
        "failed_invariants": failures,
        "run_id": run_id,
        "head_sha": _git("rev-parse", "HEAD"),
        "branch": _git("branch", "--show-current"),
        "dirty": bool(_git("status", "--porcelain")),
        "tracked_diff_digest": hashlib.sha256(
            subprocess.check_output(("git", "diff", "--binary"), cwd=ROOT)
        ).hexdigest(),
        "lock_digest": file_digest(ROOT / "uv.lock"),
        "prompt_version": INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
        "protocol_version": INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
        "model": args.model,
        "reasoning_effort": args.reasoning_effort,
        "database": {"name": database, "retained": True},
        "caps": {
            "primary_loops": 5,
            "provider_sessions": 5,
            "successful_searches_per_loop": 2,
            "successful_searches_total": 6,
            "protocol_corrections": 0,
            "semantic_repairs": 0,
            "provider_retries": 0,
        },
        "scenario_expectations": SCENARIOS,
        "scenarios": rows,
        "logs": logs,
        "token_leak_detected": token_leak_detected,
        "debug_tool_results_warning": (
            "mcp-tool-results.jsonl may contain Evidence content; owner-only local "
            "preliminary artifact"
        ),
        "started_at": started,
        "finished_at": datetime.now(UTC),
        "proof_boundary": (
            "Preliminary uncommitted engineering evidence only; not qualification, production, "
            "deployment, scale or general quality proof."
        ),
    }


def _secret_scan(run_dir: Path, tokens: list[str], database_url: str) -> list[str]:
    needles = [*tokens, database_url]
    leaks = []
    for path in run_dir.glob("*.json*"):
        data = path.read_text(encoding="utf-8", errors="replace")
        if any(needle and needle in data for needle in needles):
            leaks.append(path.name)
    return leaks


def _jsonl(path: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _integer(value: object) -> int:
    if not isinstance(value, int):
        raise TypeError("expected integer receipt field")
    return value


def _write_json(path: Path, value: object, *, private: bool = False) -> None:
    descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600 if private else 0o644)
    try:
        os.write(
            descriptor, (json.dumps(value, indent=2, sort_keys=True, default=str) + "\n").encode()
        )
    finally:
        os.close(descriptor)


def _git(*args: str) -> str:
    return subprocess.check_output(("git", *args), cwd=ROOT, text=True).strip()


if __name__ == "__main__":
    raise SystemExit(main())
