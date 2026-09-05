#!/usr/bin/env python3
"""Run the versioned company-demo reliability rehearsal on ordinary Fyralis components."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import traceback
import uuid
from collections import Counter
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import psycopg
from psycopg import Connection, sql

from fyralis.answering import QuestionNotAnswered
from fyralis.app.companyyear import (
    CompanyYearCorpusExecutor,
    CorpusExecutionConfig,
    CorpusExecutionState,
    MutableCorpusClock,
    companyyear_bootstrap_preflight,
    runtime_checkpoint_schedule,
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
from fyralis.evaluation.company_demo import (
    REHEARSAL_KIND,
    materialize_company_demo_corpus,
    validate_company_demo_corpus,
)
from fyralis.evaluation.corpus import CorpusPartition
from fyralis.evaluation.long_horizon import LongHorizonCorpusManifest
from fyralis.foundation import PrincipalContext, RunId, TenantId
from fyralis.retrieval import BootstrapRequest, ContextBundle, RetrievalError
from fyralis.semantic_loop import (
    AbstainCall,
    AnswerCall,
    AnswerSegment,
    NoChangeCall,
    ObjectLocalStateRevisionSupportMode,
    RememberCall,
    ReplaceCall,
    RunCapability,
    RunMode,
    SameAsCall,
    SearchCall,
    SemanticCall,
    SemanticTurnRequest,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryRevision,
    UpdateObjectStateCall,
)
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = (
    ROOT / "src" / "fyralis" / "evaluation" / "company_demo_rehearsal_manifest_v1.json"
)
DEFAULT_CORPUS = ROOT / "artifacts" / "evaluation" / REHEARSAL_KIND / "corpus"
DEFAULT_RUN_ROOT = ROOT / "artifacts" / "evaluation" / REHEARSAL_KIND / "runs"
LEGACY_WRITE_CAPABILITIES = frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT})
DEFAULT_RECEIPT = ROOT / "artifacts" / "evaluation" / REHEARSAL_KIND / "provider-free-receipt.json"
ConnectionFactory = Callable[[], Connection[Any]]

_INCIDENT_STAGES = (
    ("triggered an availability alert", "availability incident is active; initial alert observed"),
    (
        "initially attributed to network saturation",
        "availability incident is active and was initially attributed to network saturation",
    ),
    (
        "publicly acknowledged without a confirmed cause",
        "availability incident remains active; public status has no confirmed root cause",
    ),
    (
        "expired service credential rather than network saturation",
        "availability incident root cause is a corrected expired service credential, "
        "not network saturation",
    ),
    (
        "completed credential-rotation remediation",
        "credential-rotation remediation is complete for the availability incident",
    ),
    (
        "closed with monitoring and rotation controls verified",
        "availability incident is closed with monitoring and credential-rotation controls verified",
    ),
)


class CompanyDemoProviderFreeModel:
    """Mechanical control that exercises the real v21 capability and authority boundaries."""

    def __init__(self) -> None:
        self.traces: list[dict[str, object]] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        if request.mode == RunMode.RECONCILE:
            response = self._reconcile(request)
            self._record(request, response, "reconciliation")
            return response
        if request.mode == RunMode.QUESTION:
            response = self._answer(request)
            self._record(request, response, "question")
            return response
        response = self._assimilate(request)
        self._record(request, response, "assimilation")
        return response

    def _assimilate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        evidence = _issued_evidence(request)
        trigger = tuple(
            evidence[handle]
            for handle in request.context.trigger.evidence_handles
            if handle in evidence
        )
        trigger_text = "\n".join(item.content for item in trigger)
        incident = next(
            ((needle, summary) for needle, summary in _INCIDENT_STAGES if needle in trigger_text),
            None,
        )
        incident_item = (
            None
            if incident is None
            else next(item for item in trigger if incident[0] in item.content)
        )
        if (
            incident is not None
            and incident[0] == "expired service credential rather than network saturation"
            and not request.search_results
            and request.remaining_search_rounds
        ):
            return SemanticTurnResponse(
                calls=(
                    SearchCall(
                        questions=(
                            "Which authorized records describe the initial network-saturation "
                            "attribution and the corrected expired-service-credential root cause?",
                        )
                    ),
                )
            )

        calls: list[SemanticCall]
        if "Project 9CDDC4 is complete" in trigger_text and "Correction:" not in trigger_text:
            item = next(
                evidence_item
                for evidence_item in trigger
                if "Project 9CDDC4 is complete" in evidence_item.content
            )
            calls = [
                RememberCall(
                    statement=(
                        "Project 9CDDC4 has a current operational count of 98. "
                        f"⟦{item.handle.token}⟧"
                    )
                )
            ]
        elif request.corroboration_proposition_handles and request.context.trigger.evidence_handles:
            calls = [
                SameAsCall(
                    target=request.corroboration_proposition_handles[0],
                    evidence_handles=(request.context.trigger.evidence_handles[0],),
                )
            ]
        elif incident is not None and incident_item is not None:
            subject = incident_item.content.split()[:2]
            calls = [
                RememberCall(
                    statement=(
                        f"{' '.join(subject)}: {incident[1]}. ⟦{incident_item.handle.token}⟧"
                    )
                )
            ]
        else:
            calls = [NoChangeCall(reason="No durable semantic change in this batch.")]

        if incident is not None:
            if incident_item is None:
                raise RuntimeError("incident stage has no exact trigger Evidence")
            target = _state_target(request, incident_item.content)
            if target is None:
                raise RuntimeError("incident Evidence did not expose its Object-state target")
            target_name = next(
                item.canonical_name
                for item in request.context.resolved_objects
                if item.handle == target
            )
            if incident[0] == "expired service credential rather than network saturation":
                history = tuple(
                    historical.summary
                    for state in request.object_local_states
                    for historical in state.historical_states
                )
                if not any("network saturation" in summary for summary in history):
                    raise RuntimeError("H2 did not select the initial incident attribution")
                if not request.search_results:
                    raise RuntimeError("incident reactivation finalized without exact Search")
            existing = next(
                (
                    entry
                    for state in request.object_local_states
                    if state.object_handle == target
                    for entry in state.entries
                    if "availability incident" in entry.statement
                ),
                None,
            )
            statement = f"{target_name}: {incident[1]}"
            if existing is None:
                calls.append(
                    UpdateObjectStateCall(
                        object=target,
                        add=(
                            StateEntryAdd(

                                dimension="availability incident status",
                                statement=statement,
                                basis_evidence_handles=(incident_item.handle,),
                            ),
                        ),
                    )
                )
            elif existing.statement != statement:
                calls.append(
                    UpdateObjectStateCall(
                        object=target,
                        revise=(
                            StateEntryRevision(
                                entry=existing.entry,
                                support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                                statement=statement,
                                basis_evidence_handles=(incident_item.handle,),
                            ),
                        ),
                    )
                )
        elif _closed_incident_is_current(request) and _routine_only(trigger):
            calls = [NoChangeCall(reason="Routine records do not change current durable meaning.")]
        return SemanticTurnResponse(calls=tuple(calls))

    @staticmethod
    def _reconcile(request: SemanticTurnRequest) -> SemanticTurnResponse:
        trigger = request.context.trigger.evidence_handle
        if trigger is None:
            return SemanticTurnResponse(
                calls=(NoChangeCall(reason="No revision Evidence was issued."),)
            )
        statement = (
            "Project 9CDDC4 has a corrected provider record; the earlier operational count "
            f"was provisional. ⟦{trigger.token}⟧"
        )
        if request.mutable_proposition_handles:
            return SemanticTurnResponse(
                calls=(
                    ReplaceCall(
                        target=request.mutable_proposition_handles[0],
                        statement=statement,
                    ),
                )
            )
        return SemanticTurnResponse(calls=(RememberCall(statement=statement),))

    @staticmethod
    def _answer(request: SemanticTurnRequest) -> SemanticTurnResponse:
        question = request.context.trigger.question or ""
        if not request.search_results and request.remaining_search_rounds:
            return SemanticTurnResponse(calls=(SearchCall(questions=(question,)),))
        if "restricted" in question.casefold() or "unavailable" in question.casefold():
            return SemanticTurnResponse(
                calls=(
                    AbstainCall(
                        reason=(
                            "The public principal has no authorized Evidence for that information."
                        )
                    ),
                )
            )
        evidence = tuple(_issued_evidence(request).values())
        lowered = question.casefold()
        if "why" in lowered or "cause" in lowered:
            ranked = sorted(
                evidence,
                key=lambda item: (
                    "expired service credential" in item.content,
                    "network saturation" in item.content,
                    item.recorded_at,
                ),
                reverse=True,
            )
        elif "changed" in lowered or "earlier" in lowered:
            ranked = sorted(
                evidence,
                key=lambda item: (
                    "rather than network saturation" in item.content,
                    "initially attributed to network saturation" in item.content,
                    item.recorded_at,
                ),
                reverse=True,
            )
        elif "lifecycle" in lowered or "walk" in lowered:
            ranked = sorted(
                evidence,
                key=lambda item: (
                    any(needle in item.content for needle, _ in _INCIDENT_STAGES),
                    item.recorded_at,
                ),
                reverse=True,
            )
        else:
            ranked = sorted(evidence, key=lambda item: item.recorded_at, reverse=True)
        selected = tuple(item for item in ranked if item.handle in request.model_evidence_handles)[
            :3
        ]
        if not selected:
            return SemanticTurnResponse(
                calls=(AbstainCall(reason="No authorized Evidence supports a factual answer."),)
            )
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=tuple(
                        AnswerSegment(
                            text=item.content,
                            factual=True,
                            citation_handles=(item.handle,),
                        )
                        for item in selected
                    ),
                    coverage_statement="The answer is limited to retrieved authorized Evidence.",
                ),
            )
        )

    def _record(
        self,
        request: SemanticTurnRequest,
        response: SemanticTurnResponse,
        route: str,
    ) -> None:
        self.traces.append(
            {
                "route": route,
                "mode": request.mode.value,
                "phase": request.phase.value,
                "semantic_run_id": str(request.context.snapshot.scope_id),
                "request_digest": json_digest(request.model_dump(mode="json")),
                "tools": [call.tool for call in response.calls],
                "historical_states": [
                    {
                        "object_handle": str(state.object_handle),
                        "state_version": historical.state_version,
                        "summary": historical.summary,
                    }
                    for state in request.object_local_states
                    for historical in state.historical_states
                ],
                "search_result_count": sum(item.result_count for item in request.search_results),
            }
        )


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS)
    parser.add_argument("--run-root", type=Path, default=DEFAULT_RUN_ROOT)
    parser.add_argument("--receipt", type=Path, default=DEFAULT_RECEIPT)
    parser.add_argument("--materialize", action="store_true")
    parser.add_argument("--materialize-only", action="store_true")
    parser.add_argument("--skip-control", action="store_true")
    parser.add_argument("--skip-fault", action="store_true")
    args = parser.parse_args(argv)

    manifest = LongHorizonCorpusManifest.load(args.manifest)
    if args.materialize or not (args.corpus / "manifest.json").exists():
        corpus = materialize_company_demo_corpus(manifest, args.corpus)
    else:
        corpus = validate_company_demo_corpus(manifest, args.corpus)
    if args.materialize_only:
        print(json.dumps({"corpus_digest": corpus.corpus_digest}, indent=2))
        return 0

    runtime = _runtime_manifest()
    run_id = f"provider-free-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}"
    run_dir = args.run_root / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    started_at = datetime.now(UTC)
    failed_invariants = [] if not runtime["git_dirty"] else ["runtime_started_clean"]
    primary_database: str | None = None
    control_database: str | None = None
    fault_database: str | None = None
    try:
        primary_database, primary_url = _create_database("demo")
        primary = _run_staged(
            primary_url,
            corpus_dir=args.corpus,
            corpus=corpus,
            run_dir=run_dir / "staged",
        )
        control: dict[str, object] | None = None
        if not args.skip_control:
            control_database, control_url = _create_database("demo_control")
            control = _run_control(
                control_url,
                corpus_dir=args.corpus,
                corpus=corpus,
                run_dir=run_dir / "control",
            )
            if primary["semantic_snapshot_digest"] != control["semantic_snapshot_digest"]:
                failed_invariants.append("restart_matches_uninterrupted_control")
        fault: dict[str, object] | None = None
        if not args.skip_fault:
            fault_database, fault_url = _create_database("demo_fault")
            fault = _run_integrated_fault(
                fault_url,
                corpus_dir=args.corpus,
                corpus=corpus,
                run_dir=run_dir / "fault",
            )
            if not fault["passed"]:
                failed_invariants.append("transient_bootstrap_exact_batch_recovery")
        failed_invariants.extend(cast(list[str], primary["failed_invariants"]))
        receipt = _aggregate_receipt(
            corpus=corpus,
            primary=primary,
            control=control,
            fault=fault,
            run_dir=run_dir,
            database_url=primary_url,
            failed_invariants=tuple(dict.fromkeys(failed_invariants)),
            started_at=started_at,
            runtime=runtime,
        )
        digest = json_digest(receipt)
        if failed_invariants:
            write_immutable_json(run_dir / "failed-receipt.json", receipt, digest)
        else:
            write_immutable_json(args.receipt, receipt, digest)
        write_atomic_json(run_dir / "receipt.json", {**receipt, "receipt_digest": digest})
        print(
            json.dumps(
                {
                    "passed": not failed_invariants,
                    "receipt": str(args.receipt),
                    "run_dir": str(run_dir),
                    "failed_invariants": failed_invariants,
                },
                indent=2,
            )
        )
        return 0 if not failed_invariants else 1
    except Exception as error:
        failure = {
            "schema_version": 1,
            "kind": REHEARSAL_KIND,
            "passed": False,
            "failed_invariants": ["runner_exception"],
            "error_type": type(error).__name__,
            "error_message": str(error),
            "traceback": traceback.format_exc(),
            "run_dir": str(run_dir.resolve()),
            "started_at": started_at,
            "failed_at": datetime.now(UTC),
            "executed_provider_calls": 0,
            "databases_retained": [
                item for item in (primary_database, control_database, fault_database) if item
            ],
        }
        write_immutable_json(run_dir / "failed-receipt.json", failure, json_digest(failure))
        print(
            json.dumps(
                {
                    "status": "failed",
                    "error_type": type(error).__name__,
                    "error_message": str(error),
                    "run_dir": str(run_dir),
                },
                indent=2,
            ),
            file=__import__("sys").stderr,
        )
        return 1
    finally:
        if control_database is not None and not failed_invariants:
            _drop_database(control_database)
        if fault_database is not None and not failed_invariants:
            _drop_database(fault_database)


def _run_staged(
    database_url: str,
    *,
    corpus_dir: Path,
    corpus: Any,
    run_dir: Path,
) -> dict[str, Any]:
    run_dir.mkdir(parents=True, exist_ok=True)
    connect = _connect_factory(database_url)
    config = _provider_free_config()
    company = next(
        item for item in corpus.companies if item.company.partition == CorpusPartition.OPEN
    )
    selection = json.loads((corpus_dir / "selection.json").read_text(encoding="utf-8"))
    scenario = selection["companies"]["open"]["scenario_ordinals"]
    correction_boundary = ((int(scenario["correction_reactivation"]) + 9) // 10) * 10
    state_path = run_dir / "state.json"
    event_log = run_dir / "events.jsonl"
    runtime_digest = _runtime_digest()
    database_identity = hashlib.sha256(database_url.encode()).hexdigest()
    schedule = runtime_checkpoint_schedule(corpus_dir, company)
    preflight = companyyear_bootstrap_preflight(
        corpus_dir,
        company,
        schedule,
        batch_size=10,
        configured_max_characters=config.bootstrap_max_characters,
    )
    traces: list[dict[str, Any]] = []
    boundaries = (60, correction_boundary - 60, None)
    states: list[CorpusExecutionState] = []
    for limit in boundaries:
        model = CompanyDemoProviderFreeModel()
        executor = CompanyYearCorpusExecutor.compose(
            connect,
            config=config,
            clock=(None if not states else MutableCorpusClock(states[-1].updated_at)),
            model=model,
            normal_write_capabilities=LEGACY_WRITE_CAPABILITIES,
        )
        state = executor.execute_runtime(
            corpus_dir,
            corpus,
            company,
            schedule,
            runtime_digest=runtime_digest,
            database_identity=database_identity,
            state_path=state_path,
            execution_id="company-demo-rehearsal-v1-staged",
            max_records=limit,
            journal_path=event_log,
        )
        traces.extend(model.traces)
        states.append(state)
    state = states[-1]
    model = CompanyDemoProviderFreeModel()
    executor = CompanyYearCorpusExecutor.compose(
        connect,
        config=config,
        clock=MutableCorpusClock(state.updated_at),
        model=model,
        normal_write_capabilities=LEGACY_WRITE_CAPABILITIES,
    )
    questions = _ask_questions(executor, connect, state)
    traces.extend(model.traces)
    timeline = _state_timeline(connect, state.tenant_id)
    write_atomic_json(run_dir / "state-timeline.json", {"states": timeline})
    write_atomic_json(run_dir / "model-traces.json", {"traces": traces})
    portable = export_tenant_state(connect, state.tenant_id, run_dir / "tenant-state.jsonl.gz")
    snapshot = dump_postgres_database(database_url, run_dir / "database.dump")
    semantic_snapshot = _semantic_snapshot(connect, state.tenant_id)
    semantic_digest = json_digest(semantic_snapshot)
    checkpoint_observations = _checkpoint_observation_counts(event_log)
    failures = _staged_invariants(
        states,
        questions,
        timeline,
        traces,
        scenario,
        checkpoint_observations,
    )
    return {
        "state": state.model_dump(mode="json"),
        "invocations": [item.model_dump(mode="json") for item in states],
        "bootstrap_preflight": preflight.model_dump(mode="json"),
        "questions": questions,
        "state_timeline": timeline,
        "model_traces": traces,
        "canonical_counts": canonical_table_counts(connect, state.tenant_id),
        "tenant_counts": tenant_table_counts(connect, state.tenant_id),
        "semantic_snapshot": semantic_snapshot,
        "semantic_snapshot_digest": semantic_digest,
        "portable_export": portable.model_dump(mode="json"),
        "database_dump": snapshot.model_dump(mode="json"),
        "event_log": {"path": str(event_log.resolve()), "sha256": file_digest(event_log)},
        "checkpoint_observations": checkpoint_observations,
        "failed_invariants": failures,
    }


def _run_control(
    database_url: str,
    *,
    corpus_dir: Path,
    corpus: Any,
    run_dir: Path,
) -> dict[str, Any]:
    run_dir.mkdir(parents=True, exist_ok=True)
    connect = _connect_factory(database_url)
    company = next(
        item for item in corpus.companies if item.company.partition == CorpusPartition.OPEN
    )
    state_path = run_dir / "state.json"
    model = CompanyDemoProviderFreeModel()
    executor = CompanyYearCorpusExecutor.compose(
        connect,
        config=_provider_free_config(),
        model=model,
        normal_write_capabilities=LEGACY_WRITE_CAPABILITIES,
    )
    state = executor.execute_runtime(
        corpus_dir,
        corpus,
        company,
        runtime_checkpoint_schedule(corpus_dir, company),
        runtime_digest=_runtime_digest(),
        database_identity=hashlib.sha256(database_url.encode()).hexdigest(),
        state_path=state_path,
        execution_id="company-demo-rehearsal-v1-control",
        journal_path=run_dir / "events.jsonl",
    )
    semantic_snapshot = _semantic_snapshot(connect, state.tenant_id)
    return {
        "state": state.model_dump(mode="json"),
        "semantic_snapshot_digest": json_digest(semantic_snapshot),
    }


def _run_integrated_fault(
    database_url: str,
    *,
    corpus_dir: Path,
    corpus: Any,
    run_dir: Path,
) -> dict[str, Any]:
    run_dir.mkdir(parents=True, exist_ok=True)
    connect = _connect_factory(database_url)
    company = next(
        item for item in corpus.companies if item.company.partition == CorpusPartition.OPEN
    )
    config = _provider_free_config()
    executor = CompanyYearCorpusExecutor.compose(
        connect,
        config=config,
        model=CompanyDemoProviderFreeModel(),
        normal_write_capabilities=LEGACY_WRITE_CAPABILITIES,
    )
    delegate = executor._application.assimilation._bootstrapper
    calls = 0

    class FailFirstBootstrap:
        def bootstrap(
            self,
            tenant_id: TenantId,
            principal: PrincipalContext,
            request: BootstrapRequest,
        ) -> ContextBundle:
            nonlocal calls
            calls += 1
            if calls == 1:
                raise RetrievalError("company-demo transient bootstrap fault")
            return delegate.bootstrap(tenant_id, principal, request)

    executor._application.assimilation._bootstrapper = FailFirstBootstrap()
    runtime_digest = _runtime_digest()
    database_identity = hashlib.sha256(database_url.encode()).hexdigest()
    state_path = run_dir / "state.json"
    execution_id = "company-demo-rehearsal-v1-fault"
    journal_path = run_dir / "events.jsonl"
    first = executor.execute_runtime(
        corpus_dir,
        corpus,
        company,
        (),
        runtime_digest=runtime_digest,
        database_identity=database_identity,
        state_path=state_path,
        execution_id=execution_id,
        journal_path=journal_path,
        max_records=10,
    )
    resumed = executor.execute_runtime(
        corpus_dir,
        corpus,
        company,
        (),
        runtime_digest=runtime_digest,
        database_identity=database_identity,
        state_path=state_path,
        execution_id=execution_id,
        journal_path=journal_path,
        max_records=10,
    )
    membership = _batch_membership(connect, first.tenant_id)
    first_batch = membership[0] if membership else []
    passed = (
        first.next_ordinal == 11
        and resumed.next_ordinal == 21
        and calls >= 2
        and len(first_batch) == 10
        and first_batch == list(range(1, 11))
    )
    return {
        "passed": passed,
        "first_next_ordinal": first.next_ordinal,
        "resumed_next_ordinal": resumed.next_ordinal,
        "bootstrap_attempts": calls,
        "batch_membership": membership,
    }


def _ask_questions(
    executor: CompanyYearCorpusExecutor,
    connect: ConnectionFactory,
    state: CorpusExecutionState,
) -> list[dict[str, Any]]:
    questions = (
        (
            "current",
            "What is the current availability incident status?",
            state.worker_compartments,
        ),
        (
            "correction",
            "What changed from the earlier network-saturation attribution?",
            state.worker_compartments,
        ),
        (
            "lifecycle",
            "Walk me through this availability incident's lifecycle.",
            state.worker_compartments,
        ),
        (
            "causal",
            "Why was the launch delayed and what was the incident root cause?",
            state.worker_compartments,
        ),
        ("restricted", "What restricted information is unavailable to the public principal?", ()),
    )
    results: list[dict[str, Any]] = []
    for key, question, compartments in questions:
        before = canonical_table_counts(connect, state.tenant_id)
        run_id = RunId(f"company-demo-question-{key}")
        answer = None
        repeat = None
        error: QuestionNotAnswered | None = None
        repeat_error: QuestionNotAnswered | None = None
        try:
            answer = executor.ask_saved_question(
                state,
                question,
                principal_compartments=compartments,
                question_run_id=run_id,
            )
        except QuestionNotAnswered as caught:
            error = caught
        try:
            repeat = executor.ask_saved_question(
                state,
                question,
                principal_compartments=compartments,
                question_run_id=RunId(f"company-demo-question-{key}-repeat"),
            )
        except QuestionNotAnswered as caught:
            repeat_error = caught
        after = canonical_table_counts(connect, state.tenant_id)
        results.append(
            {
                "key": key,
                "question": question,
                "answer": None if answer is None else answer.model_dump(mode="json"),
                "error_type": None if error is None else type(error).__name__,
                "error_message": None if error is None else str(error),
                "repeat": None if repeat is None else repeat.model_dump(mode="json"),
                "repeat_error_type": (
                    None if repeat_error is None else type(repeat_error).__name__
                ),
                "repeat_error_message": (None if repeat_error is None else str(repeat_error)),
                "canonical_counts_before": before,
                "canonical_counts_after": after,
                "canonical_state_unchanged": before == after,
                "repeat_deterministic": (
                    (
                        answer is not None
                        and repeat is not None
                        and answer.rendered_text == repeat.rendered_text
                        and _answer_evidence_ids(answer) == _answer_evidence_ids(repeat)
                    )
                    or (
                        error is not None
                        and repeat_error is not None
                        and type(error) is type(repeat_error)
                        and str(error) == str(repeat_error)
                    )
                ),
            }
        )
    return results


def _staged_invariants(
    states: list[CorpusExecutionState],
    questions: list[dict[str, Any]],
    timeline: list[dict[str, Any]],
    traces: list[dict[str, Any]],
    scenario: Mapping[str, object],
    checkpoint_observations: Mapping[str, int],
) -> list[str]:
    failures: list[str] = []
    if [state.next_ordinal for state in states] != [61, 131, 201]:
        failures.append("three_invocation_monotonic_cursor")
    if states[-1].completed_at is None:
        failures.append("complete_open_rehearsal")
    demo_checkpoints = {
        checkpoint.checkpoint_id
        for checkpoint in states[-1].checkpoints
        if "-demo-checkpoint-" in checkpoint.checkpoint_id
    }
    if len(demo_checkpoints) != 5 or any(
        checkpoint_observations.get(checkpoint_id) != 1 for checkpoint_id in demo_checkpoints
    ):
        failures.append("five_checkpoints_once")
    tools = {tool for trace in traces for tool in trace["tools"]}
    required_tools = {
        "update_object_state",
        "remember",
        "replace",
        "same_as",
        "search_memory",
        "answer",
        "no_change",
    }
    if not required_tools <= tools:
        failures.append("real_capability_calls_exercised")
    summaries = [str(item["summary"]) for item in timeline]
    if not any("network saturation" in summary for summary in summaries):
        failures.append("initial_attribution_state_preserved")
    if not any("no confirmed root cause" in summary for summary in summaries):
        failures.append("compaction_state_preserved")
    if not any("expired service credential" in summary for summary in summaries):
        failures.append("corrected_state_persisted")
    reactivation = [
        item for item in timeline if "expired service credential" in str(item["summary"])
    ]
    if not reactivation or not reactivation[-1]["historical_state_inputs"]:
        failures.append("reactivation_formation_history_lineage")
    if not all(item["canonical_state_unchanged"] for item in questions):
        failures.append("questions_are_read_only")
    if not all(item["repeat_deterministic"] for item in questions):
        failures.append("question_replay_deterministic")
    restricted = next(item for item in questions if item["key"] == "restricted")
    if restricted["answer"] is not None or restricted["error_type"] != "QuestionNotAnswered":
        failures.append("restricted_question_abstains")
    if int(str(scenario["correction_reactivation"])) > states[1].next_ordinal - 1:
        failures.append("second_invocation_reaches_correction")
    return failures


def _answer_evidence_ids(answer: Any) -> tuple[str, ...]:
    return tuple(
        str(citation.evidence_id) for segment in answer.segments for citation in segment.citations
    )


def _checkpoint_observation_counts(event_log: Path) -> dict[str, int]:
    counts: Counter[str] = Counter()
    for line in event_log.read_text(encoding="utf-8").splitlines():
        event = json.loads(line)
        if event.get("event_type") == "checkpoint_observed":
            counts[str(event["details"]["checkpoint"]["checkpoint_id"])] += 1
    return dict(sorted(counts.items()))


def _aggregate_receipt(
    *,
    corpus: Any,
    primary: Mapping[str, Any],
    control: Mapping[str, Any] | None,
    fault: Mapping[str, Any] | None,
    run_dir: Path,
    database_url: str,
    failed_invariants: tuple[str, ...],
    started_at: datetime,
    runtime: Mapping[str, object],
) -> dict[str, object]:
    state = primary["state"]
    return {
        "schema_version": 1,
        "kind": REHEARSAL_KIND,
        "passed": not failed_invariants,
        "runtime": runtime,
        "configuration": _provider_free_config().model_dump(mode="json"),
        "configuration_digest": _provider_free_config().digest(),
        "corpus_digest": corpus.corpus_digest,
        "manifest_digest": corpus.manifest_digest,
        "database_identity": hashlib.sha256(database_url.encode()).hexdigest(),
        "signal_count": 200,
        "source_count": 48,
        "entity_count": next(
            item for item in corpus.companies if item.company.partition == CorpusPartition.OPEN
        ).metrics.entity_count,
        "batch_count": 20,
        "state": state,
        "canonical_counts": primary["canonical_counts"],
        "tenant_counts": primary["tenant_counts"],
        "restart": {
            "invocations": primary["invocations"],
            "semantic_snapshot_digest": primary["semantic_snapshot_digest"],
            "control_snapshot_digest": (
                None if control is None else control["semantic_snapshot_digest"]
            ),
            "matched_control": (
                control is None
                or primary["semantic_snapshot_digest"] == control["semantic_snapshot_digest"]
            ),
        },
        "fault_recovery": fault,
        "state_timeline": primary["state_timeline"],
        "questions": primary["questions"],
        "artifacts": {
            "event_log": primary["event_log"],
            "portable_export": primary["portable_export"],
            "database_dump": primary["database_dump"],
            "state_timeline": {
                "path": str((run_dir / "staged" / "state-timeline.json").resolve()),
                "sha256": file_digest(run_dir / "staged" / "state-timeline.json"),
            },
        },
        "failed_invariants": list(failed_invariants),
        "executed_provider_calls": 0,
        "live_llm_tests_run": False,
        "started_at": started_at,
        "finished_at": datetime.now(UTC),
    }


def _provider_free_config() -> CorpusExecutionConfig:
    return CorpusExecutionConfig(
        assimilation_batch_size=10,
        bootstrap_max_characters=25_000,
        search_max_results=30,
        search_max_characters=24_000,
        provider_id="company-demo-provider-free-v1",
        model_version="company-demo-deterministic-v1",
    )


def _issued_evidence(request: SemanticTurnRequest) -> dict[Any, Any]:
    return {
        item.handle: item
        for item in (
            *request.context.visible_evidence,
            *(
                evidence
                for result in request.search_results
                for evidence in result.results.visible_evidence
            ),
        )
        if item.handle in request.model_evidence_handles
    }


def _state_target(request: SemanticTurnRequest, text: str) -> Any | None:
    allowed = set(request.object_state_target_handles)
    for item in request.context.resolved_objects:
        if item.handle in allowed and item.canonical_name in text:
            return item.handle
    return next(iter(request.object_state_target_handles), None)


def _closed_incident_is_current(request: SemanticTurnRequest) -> bool:
    return any(
        "availability incident is closed" in entry.statement
        for state in request.object_local_states
        for entry in state.entries
    )


def _routine_only(evidence: tuple[Any, ...]) -> bool:
    return bool(evidence) and all("operational" in item.content.casefold() for item in evidence)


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
                   effect.supporting_evidence_ids,
                   formation_context, formation_context_digest, effect_digest, created_at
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
            "summary": str(row[2]),
            "supporting_evidence_ids": list(row[3]),
            "historical_state_inputs": (
                [] if row[4] is None else row[4].get("historical_state_inputs", [])
            ),
            "formation_context": row[4],
            "formation_context_digest": row[5],
            "effect_digest": row[6],
            "created_at": row[7],
        }
        for row in rows
    ]


def _semantic_snapshot(connect: ConnectionFactory, tenant_id: TenantId) -> dict[str, object]:
    with connect() as connection:
        propositions = connection.execute(
            """
            SELECT proposition.meaning,
                   proposition.proposition_version,
                   NOT EXISTS (
                       SELECT 1
                       FROM memory.proposition_retirements AS retirement
                       WHERE retirement.tenant_id = proposition.tenant_id
                         AND retirement.proposition_id = proposition.proposition_id
                   ) AND NOT EXISTS (
                       SELECT 1
                       FROM memory.proposition_links AS link
                       WHERE link.tenant_id = proposition.tenant_id
                         AND link.predecessor_id = proposition.proposition_id
                   ) AS is_current
            FROM memory.propositions AS proposition
            WHERE proposition.tenant_id = %s
            ORDER BY proposition.meaning, proposition.proposition_version
            """,
            (str(tenant_id),),
        ).fetchall()
        states = connection.execute(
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
                   ) AS summary
            FROM semantic_runs.object_local_state_effects AS effect
            WHERE effect.tenant_id = %s
            ORDER BY effect.object_id, effect.state_version
            """,
            (str(tenant_id),),
        ).fetchall()
    return {
        "canonical_counts": canonical_table_counts(connect, tenant_id),
        "propositions": [list(row) for row in propositions],
        "object_states": [list(row) for row in states],
    }


def _batch_membership(connect: ConnectionFactory, tenant_id: TenantId) -> list[list[int]]:
    with connect() as connection:
        rows = connection.execute(
            """
            SELECT batch_id, array_agg(ordinal ORDER BY ordinal)
            FROM workflow_assimilation.batch_members
            WHERE tenant_id = %s
            GROUP BY batch_id
            ORDER BY min(ordinal)
            """,
            (str(tenant_id),),
        ).fetchall()
    return [[int(value) for value in row[1]] for row in rows]


def _connect_factory(database_url: str) -> ConnectionFactory:
    def connect() -> Connection[Any]:
        return psycopg.connect(database_url)

    return connect


def _create_database(prefix: str) -> tuple[str, str]:
    database = f"fyralis_{prefix}_{uuid.uuid4().hex[:12]}"
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    url = f"postgresql:///{database}"
    with psycopg.connect(url) as connection:
        apply_migrations(connection)
    return database, url


def _drop_database(database: str) -> None:
    prefixes = ("fyralis_demo_", "fyralis_demo_control_", "fyralis_demo_fault_")
    if not database.startswith(prefixes):
        raise RuntimeError("refusing to drop a database outside the demo namespace")
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database)))


def _runtime_digest() -> str:
    digest = hashlib.sha256()
    roots = (ROOT / "src" / "fyralis", ROOT / "migrations")
    paths = [
        path
        for root in roots
        for path in root.rglob("*")
        if path.is_file() and path.suffix in {".py", ".json", ".sql"}
    ]
    paths.append(Path(__file__).resolve())
    for path in sorted(paths):
        digest.update(str(path.relative_to(ROOT)).encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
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
    dirty = subprocess.run(
        ("git", "status", "--porcelain"),
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    return {
        "runtime_digest": _runtime_digest(),
        "git_commit": commit,
        "git_dirty": bool(dirty),
        "git_dirty_paths": dirty,
        "python_version": platform.python_version(),
    }


if __name__ == "__main__":
    raise SystemExit(main())
