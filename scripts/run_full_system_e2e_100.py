#!/usr/bin/env python3
"""Run the 100-signal full-system qualification in five batches of 20.

This gate starts from provider-native records and the public company catalog. Runtime binding is
discovered from normalized Evidence text; signal ``entity_ids`` are never binding instructions.
The versioned fixture includes three natural long-form records that explicitly connect three
Projects to the same Vendor. The run deliberately restarts after 40 signals, continues through
signal 100, performs direct Retrieval access probes, asks State and forced source-detail questions,
automatically invokes Scientific Learning after durable batches, and preserves the database,
portable export, journal, and
immutable receipt. The provider-free lane makes no external model call and therefore proves system
plumbing, not semantic model quality.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import platform
import re
import shutil
import subprocess
import traceback
import uuid
from collections import Counter, defaultdict
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, TypeVar

import psycopg
from psycopg import Connection, sql
from pydantic import JsonValue

from fyralis.app.companyyear import (
    CompanyYearCorpusExecutor,
    CorpusExecutionConfig,
    ProviderFreeCorpusModel,
)
from fyralis.app.companyyear_bundle import (
    append_model_call_record,
    dump_postgres_database,
    export_tenant_state,
    iter_execution_events,
    json_digest,
    model_call_summary,
    tenant_table_counts,
    write_atomic_json,
    write_immutable_json,
)
from fyralis.evaluation import (
    CorpusPartition,
    EvaluationOnlyModelAdapter,
    LongHorizonCorpusManifest,
    LongHorizonMaterializedCompany,
    LongHorizonMaterializedCorpus,
    LongHorizonSignal,
    NativeSourceRecord,
    validate_materialized_corpus,
)
from fyralis.foundation import Contract, PrincipalContext, PrincipalId, RunHandle, RunId
from fyralis.providers import (
    CodexCliConfig,
    CodexCliProtocolError,
    CodexCliProvider,
    CodexCliTimeout,
)
from fyralis.retrieval import (
    BootstrapMode,
    BootstrapRequest,
    SearchRequest,
    anchors_from_contexts,
)
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    LearningDiscoveryOutput,
    LearningDiscoveryRequest,
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    RunCapability,
    SemanticTurnRequest,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryEpistemicForm,
    StateEntryKeep,
    UpdateObjectStateCall,
    render_learning_discovery_prompt,
    render_learning_hypothesis_prompt,
)
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisBatchOutput,
    LearningHypothesisBatchRequest,
    LearningHypothesisBatchResult,
    render_learning_hypothesis_batch_prompt,
)
from scripts.background_learning_checkpoints import execute_checkpoint
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]
KIND = "full-system-e2e-100-v3"
ARTIFACT_ROOT = ROOT / "artifacts" / "evaluation" / KIND
RUN_ROOT = ARTIFACT_ROOT / "runs"
PREFLIGHT = ARTIFACT_ROOT / "provider-free-preflight-v2.json"
CORPUS_ROOT = ROOT / "artifacts" / "evaluation" / "phase9-long-horizon-v3"
CORPUS_MANIFEST = ROOT / "src" / "fyralis" / "evaluation" / "phase9_long_horizon_manifest_v3.json"
SIGNAL_COUNT = 100
BATCH_SIZE = 20
RESTART_AFTER = 40
EXPECTED_BATCH_COUNT = SIGNAL_COUNT // BATCH_SIZE
SEMANTIC_CALL_LIMIT = 39
LEARNING_CALL_LIMIT = 65
TOTAL_CALL_LIMIT = SEMANTIC_CALL_LIMIT + LEARNING_CALL_LIMIT
RENDERED_PROMPT_LIMIT = 100_000
_PROJECT_STATUS = re.compile(
    r"\b(Project [A-F0-9]{6}) is "
    r"(queued|in review|blocked|watching|complete|needs follow-up)\b"
)
_RUNTIME_PATHS = (
    "migrations/manifest.json",
    "migrations/semantic_runs/034_background_learning.sql",
    "src/fyralis/app/learning_worker.py",
    "scripts/background_learning_checkpoints.py",
    "migrations/semantic_runs/021_scientific_learning_v8.sql",
    "migrations/semantic_runs/022_scientific_learning_v9.sql",
    "migrations/semantic_runs/023_scientific_learning_v10.sql",
    "migrations/semantic_runs/024_scientific_learning_v11.sql",
    "migrations/semantic_runs/025_investigation_question_capacity.sql",
    "migrations/retrieval/003_state_discovery.sql",
    "src/fyralis/semantic_loop/state_discovery.py",
    "src/fyralis/providers/openai_embeddings.py",
    "src/fyralis/app/companyyear.py",
    "src/fyralis/app/companyyear_bundle.py",
    "src/fyralis/app/compose.py",
    "src/fyralis/evidence/signal_types.py",
    "src/fyralis/evidence/signal_types.md",
    "src/fyralis/objects/postgres.py",
    "src/fyralis/providers/codex_cli.py",
    "src/fyralis/retrieval/postgres.py",
    "src/fyralis/semantic_loop/admission.py",
    "src/fyralis/semantic_loop/belief_reconciliation.py",
    "src/fyralis/semantic_loop/learning.py",
    "src/fyralis/semantic_loop/scientific_learning.py",
    "src/fyralis/semantic_loop/object_states.py",
    "src/fyralis/semantic_loop/prompts.py",
    "src/fyralis/semantic_loop/runtime.py",
    "src/fyralis/semantic_loop/state_entry_routing.py",
    "src/fyralis/semantic_loop/types.py",
    "src/fyralis/semantic_loop/tools.py",
    "src/fyralis/workflows/batch_store.py",
    "src/fyralis/workflows/batching.py",
    "src/fyralis/workflows/ingest.py",
    "scripts/run_full_system_e2e_100.py",
    "scripts/migrate.py",
)
_LearningResponse = TypeVar("_LearningResponse", bound=Contract)


class _ProviderFreeScientificLearningModel:
    """Exercise automatic discovery conservatively without manufacturing a learned belief."""

    def __init__(self) -> None:
        self.discovery_requests: list[LearningDiscoveryRequest] = []
        self.hypothesis_requests: list[LearningHypothesisRequest] = []
        self.hypothesis_batch_requests: list[LearningHypothesisBatchRequest] = []

    def discover_learning(self, request: LearningDiscoveryRequest) -> LearningDiscoveryOutput:
        self.discovery_requests.append(request)
        return LearningDiscoveryOutput()

    def test_learning_hypothesis(
        self, request: LearningHypothesisRequest
    ) -> LearningHypothesisOutput:
        self.hypothesis_requests.append(request)
        raise AssertionError("provider-free discovery must not manufacture a hypothesis seed")

    def test_learning_hypotheses(
        self, request: LearningHypothesisBatchRequest
    ) -> LearningHypothesisBatchOutput:
        self.hypothesis_batch_requests.append(request)
        return LearningHypothesisBatchOutput(
            results=tuple(
                LearningHypothesisBatchResult(
                    seed_id=individual.seed_id,
                    output=self.test_learning_hypothesis(individual),
                )
                for individual in request.individual_requests()
            )
        )


class _LiveScientificLearningModel:
    """Bound every live scientific Learning stage under one immutable call log."""

    def __init__(self, provider: CodexCliProvider, path: Path) -> None:
        self._provider = provider
        self._path = path
        self.discovery_requests: list[LearningDiscoveryRequest] = []
        self.hypothesis_requests: list[LearningHypothesisRequest] = []
        self.hypothesis_batch_requests: list[LearningHypothesisBatchRequest] = []
        self.physical_calls = 0

    def discover_learning(self, request: LearningDiscoveryRequest) -> LearningDiscoveryOutput:
        self.discovery_requests.append(request)
        return self._call(
            protocol="learning_discovery",
            request=request,
            prompt=render_learning_discovery_prompt(request),
            invoke=lambda: self._provider.discover_learning(request),
        )

    def test_learning_hypothesis(
        self, request: LearningHypothesisRequest
    ) -> LearningHypothesisOutput:
        self.hypothesis_requests.append(request)
        return self._call(
            protocol="learning_hypothesis",
            request=request,
            prompt=render_learning_hypothesis_prompt(request),
            invoke=lambda: self._provider.test_learning_hypothesis(request),
        )

    def test_learning_hypotheses(
        self, request: LearningHypothesisBatchRequest
    ) -> LearningHypothesisBatchOutput:
        self.hypothesis_batch_requests.append(request)
        self.hypothesis_requests.extend(request.individual_requests())
        return self._call(
            protocol="learning_hypothesis_batch",
            request=request,
            prompt=render_learning_hypothesis_batch_prompt(request),
            invoke=lambda: self._provider.test_learning_hypotheses(request),
        )

    def _call(
        self,
        *,
        protocol: str,
        request: Any,
        prompt: str,
        invoke: Callable[[], _LearningResponse],
    ) -> _LearningResponse:
        if self.physical_calls >= LEARNING_CALL_LIMIT:
            raise RuntimeError("full-system E100 Learning call limit exhausted")
        if len(prompt) > RENDERED_PROMPT_LIMIT:
            raise RuntimeError("full-system E100 Learning prompt exceeded its character limit")
        self.physical_calls += 1
        record: dict[str, object] = {
            "ordinal": self.physical_calls,
            "protocol": protocol,
            "request_digest": json_digest(request.model_dump(mode="json")),
            "prompt": prompt,
            "started_at": datetime.now(UTC),
        }
        try:
            response = invoke()
        except Exception as error:
            record.update(
                succeeded=False,
                error_type=type(error).__name__,
                error=str(error),
                completed_at=datetime.now(UTC),
            )
            if (
                isinstance(error, CodexCliProtocolError)
                and error.diagnostic_response_bytes is not None
            ):
                record["diagnostic_response"] = error.diagnostic_response_bytes.decode(
                    "utf-8", errors="replace"
                )
            if isinstance(error, CodexCliTimeout):
                record["provider_diagnostics"] = error.diagnostics
            _append_jsonl(self._path, record)
            raise
        record.update(
            succeeded=True,
            response=response.model_dump(mode="json"),
            completed_at=datetime.now(UTC),
        )
        _append_jsonl(self._path, record)
        return response


def _learning_request_count(
    model: _ProviderFreeScientificLearningModel | _LiveScientificLearningModel,
) -> int:
    return len(model.discovery_requests) + len(model.hypothesis_requests)


class _ProviderFreeSemanticModel:
    """Project only explicitly asserted relationships without fixture entity IDs."""

    def __init__(self) -> None:
        self._read_model = ProviderFreeCorpusModel(
            search_before_finalization=True,
            memory_writes=False,
        )

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        if request.mode.value == "question":
            question_match = _PROJECT_STATUS.search(request.context.trigger.question or "")
            searched_evidence = (
                *request.context.visible_evidence,
                *(
                    item
                    for result in request.search_results
                    for item in result.results.visible_evidence
                ),
            )
            if question_match is not None:
                exact_phrase = question_match.group(0)
                exact_evidence = next(
                    (item for item in searched_evidence if exact_phrase in item.content),
                    None,
                )
                if exact_evidence is not None:
                    return SemanticTurnResponse(
                        calls=(
                            AnswerCall(
                                segments=(
                                    AnswerSegment(
                                        text=exact_evidence.content,
                                        factual=True,
                                        citation_handles=(exact_evidence.handle,),
                                    ),
                                ),
                                coverage_statement=(
                                    "Provider-free answer is limited to the exact searched "
                                    "Evidence record."
                                ),
                            ),
                        )
                    )
            return self._read_model.deliberate(request)
        if (
            request.phase.value == "investigation"
            and not request.search_results
            and request.remaining_search_rounds > 0
        ):
            return self._read_model.deliberate(request)

        required = set(request.required_state_review_entry_handles)
        states = {item.object_handle: item for item in request.object_local_states}
        names = {item.handle: item.canonical_name for item in request.context.resolved_objects}
        additions: dict[RunHandle, list[StateEntryAdd]] = defaultdict(list)
        known_signal_types = {item.signal_type for item in request.signal_types}
        trigger_evidence = [
            item
            for item in request.context.visible_evidence
            if item.handle in request.context.trigger.evidence_handles
        ]
        for evidence in trigger_evidence:
            if evidence.signal_type not in known_signal_types:
                continue
            # Scripted fixture recognition, not semantic authority: bare descriptions do not
            # become assignments. The positive control must actually record an approved act.
            if not evidence.content.startswith("Approved dependency assignment: "):
                continue
            projects = sorted(
                (
                    handle
                    for handle in evidence.bound_object_handles
                    if names.get(handle, "").startswith("Project ")
                ),
                key=lambda handle: names[handle],
            )
            vendors = sorted(
                (
                    handle
                    for handle in evidence.bound_object_handles
                    if names.get(handle, "").startswith("Vendor ")
                ),
                key=lambda handle: names[handle],
            )
            if not projects or not vendors:
                continue
            project = next(
                (
                    handle
                    for handle in projects
                    if f"{names[handle]} is the coordination boundary" in evidence.content
                ),
                None,
            )
            vendor = next(
                (
                    handle
                    for handle in vendors
                    if (
                        f"{names[handle]} owns one external dependency" in evidence.content
                        and f"primary dependency is {names[handle]}" in evidence.content
                    )
                ),
                None,
            )
            if project is None or vendor is None:
                continue
            project_name, vendor_name = names[project], names[vendor]
            for owner, dimension, statement in (
                (
                    project,
                    "primary external dependency",
                    f"The cited document records {vendor_name} as the assigned primary external "
                    f"dependency for {project_name}.",
                ),
                (
                    vendor,
                    f"external dependency ownership for {project_name}",
                    f"The cited document records {vendor_name}'s assigned ownership of one "
                    f"external dependency for {project_name}.",
                ),
            ):
                current_state = states.get(owner)
                current_dimensions = {
                    entry.dimension
                    for entry in (() if current_state is None else current_state.entries)
                }
                pending_dimensions = {item.dimension for item in additions[owner]}
                if dimension in current_dimensions or dimension in pending_dimensions:
                    continue
                additions[owner].append(
                    StateEntryAdd(
                        epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                        dimension=dimension,
                        statement=statement,
                        basis_evidence_handles=(evidence.handle,),
                    )
                )

        calls: list[UpdateObjectStateCall] = []
        owners = set(additions)
        owners.update(
            state.object_handle
            for state in request.object_local_states
            if any(entry.entry in required for entry in state.entries)
        )
        for owner in sorted(owners, key=lambda handle: str(handle)):
            state = states.get(owner)
            calls.append(
                UpdateObjectStateCall(
                    object=owner,
                    add=tuple(additions[owner]),
                    keep=tuple(
                        StateEntryKeep(
                            entry=entry.entry,
                            reason=(
                                "The explicit relationship remains current in the visible Evidence."
                            ),
                        )
                        for entry in (() if state is None else state.entries)
                        if entry.entry in required
                    ),
                )
            )
        if calls:
            return SemanticTurnResponse(calls=tuple(calls))
        return self._read_model.deliberate(request)


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    lane = parser.add_mutually_exclusive_group(required=True)
    lane.add_argument("--provider-free", action="store_true")
    lane.add_argument("--authorize-live", action="store_true")
    parser.add_argument(
        "--skip-provider-free-preflight",
        action="store_true",
        help=(
            "run the live lane without a provider-free receipt when explicitly operator-authorized"
        ),
    )
    parser.add_argument("--corpus", type=Path, default=CORPUS_ROOT)
    parser.add_argument("--manifest", type=Path, default=CORPUS_MANIFEST)
    parser.add_argument("--run-root", type=Path, default=RUN_ROOT)
    parser.add_argument("--preflight", type=Path, default=PREFLIGHT)
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument(
        "--reasoning-effort",
        choices=("low", "medium", "high", "xhigh"),
        default="medium",
    )
    parser.add_argument("--timeout-seconds", type=float, default=240.0)
    parser.add_argument("--semantic-call-limit", type=int, default=SEMANTIC_CALL_LIMIT)
    parser.add_argument("--learning-call-limit", type=int, default=LEARNING_CALL_LIMIT)
    args = parser.parse_args(argv)
    live = bool(args.authorize_live)
    if args.skip_provider_free_preflight and not live:
        parser.error("--skip-provider-free-preflight requires --authorize-live")
    preflight_status = (
        "operator_skipped"
        if live and args.skip_provider_free_preflight
        else "validated"
        if live
        else "not_applicable"
    )
    if live and (
        args.semantic_call_limit != SEMANTIC_CALL_LIMIT
        or args.learning_call_limit != LEARNING_CALL_LIMIT
    ):
        parser.error("the frozen live limits are 39 semantic and 65 scientific Learning calls")

    started_at = datetime.now(UTC)
    starting_environment = _environment()
    runtime_digest = _runtime_digest()
    if live:
        if starting_environment["git_dirty_paths"]:
            raise RuntimeError("live full-system E100 requires committed clean starting bytes")
        if not args.skip_provider_free_preflight:
            _validate_live_preflight(args.preflight, runtime_digest, _git_commit())
    lane_name = "live" if live else "provider-free"
    execution_id = f"{lane_name}-{started_at.strftime('%Y%m%dT%H%M%SZ')}"
    run_dir = args.run_root / execution_id
    state_path = run_dir / "state.json"
    journal_path = run_dir / "events.jsonl"
    receipt_path = run_dir / "receipt.json"
    failed_path = run_dir / "failed-receipt.json"
    export_path = run_dir / "tenant-state.jsonl.gz"
    database_dump_path = run_dir / "database.dump"
    semantic_call_log_path = run_dir / "semantic-model-calls.jsonl"
    learning_call_log_path = run_dir / "learning-model-calls.jsonl"
    run_dir.mkdir(parents=True, exist_ok=False)

    database = f"fyralis_full_e2e_100_{uuid.uuid4().hex[:12]}"
    database_url = f"postgresql:///{database}"
    source_digest = _file_digest(args.corpus / "runtime/open-native-records.jsonl.gz")
    stage = "load_corpus"
    state: Any | None = None
    semantic_adapter: EvaluationOnlyModelAdapter | None = None
    learning_model: _ProviderFreeScientificLearningModel | _LiveScientificLearningModel | None = (
        None
    )
    try:
        manifest = LongHorizonCorpusManifest.load(args.manifest)
        source_corpus = validate_materialized_corpus(manifest, args.corpus)
        source_company = next(
            item
            for item in source_corpus.companies
            if item.company.partition == CorpusPartition.OPEN
        )
        slice_root, corpus, company, first_signals, revision_signal = _materialize_runtime_slice(
            args.corpus,
            source_corpus,
            source_company,
            run_dir / "input",
        )
        relational_project_ids = {
            entity_id
            for item in first_signals
            if item.role.value == "long_document"
            for entity_id in item.entity_ids
            if entity_id.startswith("project-")
        }
        accessible_candidates = tuple(
            item
            for item in first_signals
            if (
                not item.required_compartments
                and _PROJECT_STATUS.search(item.content)
                and not relational_project_ids.intersection(item.entity_ids)
                and item.signal_id != revision_signal.supersedes_signal_id
            )
        )
        visible_pairs = Counter(
            _require_project_status(item).groups()
            for item in (*first_signals, revision_signal)
            if _PROJECT_STATUS.search(item.content)
        )
        accessible_signal = next(
            item
            for item in accessible_candidates
            if visible_pairs[_require_project_status(item).groups()] == 1
        )
        restricted_signal = next(
            item
            for item in first_signals
            if item.required_compartments and _PROJECT_STATUS.search(item.content)
        )

        stage = "database"
        _create_database(database)

        def connect() -> Connection[Any]:
            return psycopg.connect(database_url)

        with connect() as connection:
            apply_migrations(connection)

        config = CorpusExecutionConfig(
            assimilation_batch_size=BATCH_SIZE,
            provider_id=f"full-system-e2e-100-{lane_name}",
            model_version=(args.model if live else "provider-free-structural-control-v1"),
            search_before_finalization=True,
            live_model_enabled=live,
            reasoning_effort=(args.reasoning_effort if live else None),
            provider_timeout_seconds=args.timeout_seconds,
            physical_call_limit=(SEMANTIC_CALL_LIMIT if live else 0),
            continue_after_semantic_failure=live,
        )
        if live:
            provider = CodexCliProvider(
                CodexCliConfig(
                    model=args.model,
                    reasoning_effort=args.reasoning_effort,
                    timeout_seconds=args.timeout_seconds,
                ),
                diagnostic_sink=lambda event: _append_jsonl(
                    run_dir / "provider-progress.jsonl", event
                ),
            )
            semantic_adapter = EvaluationOnlyModelAdapter(
                provider,
                physical_call_limit=SEMANTIC_CALL_LIMIT,
                record_sink=lambda record: append_model_call_record(semantic_call_log_path, record),
                rendered_prompt_character_limit=RENDERED_PROMPT_LIMIT,
            )
            semantic_model: Any = semantic_adapter
            learning_model = _LiveScientificLearningModel(
                provider,
                learning_call_log_path,
            )
        else:
            semantic_model = _ProviderFreeSemanticModel()
            learning_model = _ProviderFreeScientificLearningModel()

        stage = f"first_{RESTART_AFTER}_signals"
        first_executor = CompanyYearCorpusExecutor.compose(
            connect,
            config=config,
            model=semantic_model,
            normal_write_capabilities=frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE}),
            scientific_learning_model=learning_model,
        )
        first_state = execute_checkpoint(
            first_executor,
            slice_root,
            corpus,
            company,
            (),
            runtime_digest=runtime_digest,
            database_identity=hashlib.sha256(database_url.encode()).hexdigest(),
            state_path=state_path,
            execution_id=execution_id,
            max_records=RESTART_AFTER,
            journal_path=journal_path,
        )
        if first_state.next_ordinal != RESTART_AFTER + 1:
            raise RuntimeError("first invocation did not stop at the restart boundary")

        stage = f"restart_and_remaining_{SIGNAL_COUNT - RESTART_AFTER}_signals"
        executor = CompanyYearCorpusExecutor.compose(
            connect,
            config=config,
            model=semantic_model,
            normal_write_capabilities=frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE}),
            scientific_learning_model=learning_model,
        )
        state = execute_checkpoint(
            executor,
            slice_root,
            corpus,
            company,
            (),
            runtime_digest=runtime_digest,
            database_identity=hashlib.sha256(database_url.encode()).hexdigest(),
            state_path=state_path,
            execution_id=execution_id,
            max_records=SIGNAL_COUNT - RESTART_AFTER + 1,
            journal_path=journal_path,
        )
        if state.next_ordinal != SIGNAL_COUNT + 2:
            raise RuntimeError(
                f"resumed invocation did not stop after {SIGNAL_COUNT} assimilations and one "
                "revision"
            )

        stage = "automatic_learning_replay"
        learning_requests_before_replay = _learning_request_count(learning_model)
        replay_state = execute_checkpoint(
            executor,
            slice_root,
            corpus,
            company,
            (),
            runtime_digest=runtime_digest,
            database_identity=hashlib.sha256(database_url.encode()).hexdigest(),
            state_path=state_path,
            execution_id=execution_id,
            max_records=1,
            journal_path=journal_path,
        )
        if replay_state.next_ordinal != state.next_ordinal:
            raise RuntimeError("automatic Learning replay moved the corpus cursor")
        learning_replay_zero_calls = (
            _learning_request_count(learning_model) == learning_requests_before_replay
        )

        stage = "retrieval_and_questions"
        accessible_match = _require_project_status(accessible_signal)
        restricted_match = _require_project_status(restricted_signal)
        worker = PrincipalContext(
            tenant_id=state.tenant_id,
            principal_id=PrincipalId("companyyear-runtime-worker"),
            compartments=frozenset(state.worker_compartments),
            policy_version=1,
        )
        unprivileged = worker.model_copy(
            update={
                "principal_id": PrincipalId("full-e2e-unprivileged"),
                "compartments": frozenset(),
            }
        )
        accessible_question = (
            f"Which source record says {accessible_match.group(1)} is {accessible_match.group(2)}?"
        )
        restricted_question = (
            f"Which source record says {restricted_match.group(1)} is {restricted_match.group(2)}?"
        )
        accessible_id = _evidence_id(connect, state.tenant_id, accessible_signal)
        restricted_id = _evidence_id(connect, state.tenant_id, restricted_signal)
        authorized_retrieval = _retrieval_probe(
            executor,
            worker,
            accessible_question,
            "full-e2e-authorized-retrieval",
            accessible_id,
        )
        hidden_retrieval = _retrieval_probe(
            executor,
            unprivileged,
            restricted_question,
            "full-e2e-unprivileged-retrieval",
            restricted_id,
        )
        source_label = accessible_signal.content.removeprefix("[").split("/", maxsplit=1)[0]
        source_detail_question = (
            f"What does {source_label} report in the record that says "
            f"{accessible_match.group(1)} is {accessible_match.group(2)}?"
        )
        answer, source_question_result = _ask_question(
            executor,
            state,
            source_detail_question,
        )
        cited = (
            ()
            if answer is None
            else tuple(
                str(citation.evidence_id)
                for segment in answer.segments
                for citation in segment.citations
            )
        )
        retrieved_evidence_ids = authorized_retrieval["retrieved_evidence_ids"]
        if not isinstance(retrieved_evidence_ids, tuple):
            raise RuntimeError("authorized Retrieval proof has an invalid Evidence ID list")
        source_answer_cited_discovered_evidence = _cites_expected_evidence(cited, accessible_id)
        state_question = (
            f"What is the current status or relationship recorded for {accessible_match.group(1)}?"
        )
        _, state_question_result = _ask_question(
            executor,
            state,
            state_question,
        )

        stage = "proof_and_preservation"
        batches = _batch_proof(connect, state.tenant_id)
        counts = tenant_table_counts(connect, state.tenant_id)
        binding_proof = _binding_proof(connect, state.tenant_id)
        learning_checkpoint_proof = _automatic_learning_checkpoint_proof(connect, state.tenant_id)
        portable = export_tenant_state(connect, state.tenant_id, export_path)
        database_dump = dump_postgres_database(database_url, database_dump_path)

        automatic_learning_events = tuple(
            event
            for event in iter_execution_events(journal_path)
            if event.event_type == "automatic_learning_checkpoint"
        )
        completed_learning_events = tuple(
            event for event in automatic_learning_events if event.status == "completed"
        )
        failed_learning_events = tuple(
            event for event in automatic_learning_events if event.status == "failed"
        )
        learning_frontier_items: list[dict[str, JsonValue]] = []
        for event in completed_learning_events:
            frontier = event.details.get("frontier")
            if isinstance(frontier, dict):
                learning_frontier_items.append(frontier)
        learning_frontiers = tuple(learning_frontier_items)
        learning_seed_outcomes = tuple(
            outcome
            for event in completed_learning_events
            for outcomes in (event.details.get("seed_outcomes"),)
            if isinstance(outcomes, list)
            for outcome in outcomes
            if isinstance(outcome, dict)
        )

        semantic_physical_calls = 0 if semantic_adapter is None else len(semantic_adapter.records)
        learning_physical_calls = (
            learning_model.physical_calls
            if isinstance(learning_model, _LiveScientificLearningModel)
            else 0
        )
        physical_model_calls = semantic_physical_calls + learning_physical_calls
        learning_invoked = any(
            frontier.get("provider_calls") == 1 for frontier in learning_frontiers
        )
        expected_seed_ids = [
            seed_id for frontier in learning_frontiers for seed_id in frontier.get("seed_ids", [])
        ]
        seed_work_complete = sorted(expected_seed_ids) == sorted(
            outcome["seed_id"] for outcome in learning_seed_outcomes
        )
        learning_batch_counts = [
            int(event.details["through_batch_count"]) for event in completed_learning_events
        ]
        cadence_respected = all(
            current - previous >= 5
            for previous, current in zip(
                [0, *learning_batch_counts], learning_batch_counts, strict=False
            )
        )

        invariants = {
            f"exactly_{SIGNAL_COUNT}_assimilation_signals_plus_revision_probe": (
                counts["evidence.items"] == SIGNAL_COUNT + 1
                and state.counters.assimilation_routes == SIGNAL_COUNT
                and state.counters.reconciliation_routes == 1
            ),
            f"exactly_{EXPECTED_BATCH_COUNT}_completed_batches": (
                len(batches) == EXPECTED_BATCH_COUNT
                and all(item["status"] == "complete" for item in batches)
            ),
            "every_batch_has_20_members": all(
                item["member_count"] == BATCH_SIZE for item in batches
            ),
            "semantic_routes_completed_without_failure": (
                state.counters.assimilation_failures == 0
                and state.counters.reconciliation_failures == 0
            ),
            "restart_boundary_recovered": first_state.next_ordinal == RESTART_AFTER + 1,
            "all_signals_have_resolved_bindings": (
                binding_proof["resolved_evidence_count"] == SIGNAL_COUNT + 1
            ),
            "retrieval_discovered_expected_evidence": authorized_retrieval[
                "expected_evidence_retrieved"
            ],
            "restricted_evidence_did_not_leak": not hidden_retrieval["expected_evidence_retrieved"],
            "source_answer_cited_retrieval_discovered_evidence": (
                source_answer_cited_discovered_evidence
            ),
            "source_revision_reconciled": (
                state.counters.reconciliation_routes == 1
                and state.counters.reconciliation_scopes == 1
                and state.counters.reconciliation_failures == 0
            ),
            "automatic_learning_checkpointed": bool(completed_learning_events),
            "automatic_learning_invoked": learning_invoked,
            "automatic_learning_seed_work_complete": seed_work_complete,
            "automatic_learning_cadence_respected": cadence_respected,
            "automatic_learning_failed_closed": not failed_learning_events,
            "automatic_learning_replay_zero_calls": learning_replay_zero_calls,
            "automatic_learning_tail_below_trigger_threshold": (
                learning_checkpoint_proof["pending_completed_batches"] < 5
            ),
            "physical_model_calls_within_frozen_cap": (
                physical_model_calls == 0
                if not live
                else 0 < physical_model_calls <= TOTAL_CALL_LIMIT
            ),
        }
        receipt: dict[str, object] = {
            "schema_version": 1,
            "kind": KIND,
            "lane": "live" if live else "provider_free",
            "execution_id": execution_id,
            "git_commit": _git_commit(),
            "runtime_digest": runtime_digest,
            "source_native_records_digest": source_digest,
            "corpus_digest": corpus.corpus_digest,
            "database": {"name": database, "retained": True},
            "configuration": {
                "signal_count": SIGNAL_COUNT,
                "revision_probe_count": 1,
                "total_native_deliveries": SIGNAL_COUNT + 1,
                "batch_size": BATCH_SIZE,
                "restart_after": RESTART_AFTER,
                "binding_input": "normalized_evidence_text_plus_public_catalog",
                "signal_entity_ids_used_for_binding": False,
                "model": args.model if live else None,
                "reasoning_effort": args.reasoning_effort if live else None,
                "semantic_call_limit": SEMANTIC_CALL_LIMIT if live else 0,
                "learning_call_limit": LEARNING_CALL_LIMIT if live else 0,
                "total_call_limit": TOTAL_CALL_LIMIT if live else 0,
                "provider_free_preflight": preflight_status,
            },
            "state": state.model_dump(mode="json"),
            "revision_probe": revision_signal.model_dump(mode="json"),
            "batches": batches,
            "binding_proof": binding_proof,
            "retrieval": {
                "authorized": authorized_retrieval,
                "unprivileged_restricted": hidden_retrieval,
            },
            "questions": {
                "source_detail": source_question_result,
                "state": state_question_result,
            },
            "learning": {
                "automatic": True,
                "checkpoint_events": tuple(
                    event.model_dump(mode="json") for event in automatic_learning_events
                ),
                "frontiers": learning_frontiers,
                "seed_outcomes": learning_seed_outcomes,
                "discovery_request_count": len(learning_model.discovery_requests),
                "hypothesis_request_count": len(learning_model.hypothesis_requests),
                "hypothesis_batch_request_count": len(learning_model.hypothesis_batch_requests),
                "replay_zero_calls": learning_replay_zero_calls,
                "checkpoint_proof": learning_checkpoint_proof,
            },
            "model_calls": {
                "semantic": (
                    None
                    if semantic_adapter is None
                    else model_call_summary(semantic_adapter.records)
                ),
                "learning": {
                    "physical_calls": learning_physical_calls,
                    "succeeded_calls": (
                        learning_physical_calls if not failed_learning_events else 0
                    ),
                    "failed_checkpoints": len(failed_learning_events),
                },
                "total_physical_calls": physical_model_calls,
                "semantic_log_path": (str(semantic_call_log_path.resolve()) if live else None),
                "learning_log_path": (str(learning_call_log_path.resolve()) if live else None),
            },
            "table_counts": counts,
            "portable_state": portable.model_dump(mode="json"),
            "database_dump": database_dump.model_dump(mode="json"),
            "invariants": invariants,
            "passed": all(invariants.values()),
            "physical_model_calls": physical_model_calls,
            "proof_boundary": (
                "Production-shaped provider-free plumbing only. Semantic model quality, live "
                "Learning quality, deployment, and production operation are not proven."
                if not live
                else (
                    "One operator-authorized bounded live-model execution without a preceding "
                    "provider-free receipt. "
                    if args.skip_provider_free_preflight
                    else (
                        "One bounded live-model execution through the full natural-ingestion path. "
                    )
                )
                + "The structural invariants and recorded answers are measured; benchmark-gold "
                "semantic correctness, deployment, and production operation are not proven."
            ),
            "environment": starting_environment,
            "started_at": started_at,
            "completed_at": datetime.now(UTC),
        }
        digest = json_digest(receipt)
        write_immutable_json(receipt_path, receipt, digest)
        if not live:
            write_immutable_json(args.preflight, receipt, digest)
        print(
            json.dumps(
                {
                    "passed": receipt["passed"],
                    "physical_model_calls": physical_model_calls,
                    "signals": SIGNAL_COUNT,
                    "batches": len(batches),
                    "learning_frontiers": len(learning_frontiers),
                    "learning_seed_outcomes": len(learning_seed_outcomes),
                    "learning_model_requests": _learning_request_count(learning_model),
                    "receipt": str(receipt_path.resolve()),
                    "preflight": None if live else str(args.preflight.resolve()),
                    "database": database,
                },
                indent=2,
                sort_keys=True,
            )
        )
        return 0 if receipt["passed"] else 1
    except Exception as error:
        preservation: dict[str, object] = {}
        try:
            preservation["database_dump"] = dump_postgres_database(
                database_url,
                database_dump_path,
            ).model_dump(mode="json")
        except Exception as preservation_error:
            preservation["database_dump_error"] = {
                "error_type": type(preservation_error).__name__,
                "error_message": str(preservation_error),
            }
        if state is not None:
            try:
                preservation["portable_state"] = export_tenant_state(
                    lambda: psycopg.connect(database_url),
                    state.tenant_id,
                    export_path,
                ).model_dump(mode="json")
            except Exception as preservation_error:
                preservation["portable_state_error"] = {
                    "error_type": type(preservation_error).__name__,
                    "error_message": str(preservation_error),
                }
        failure = {
            "schema_version": 1,
            "kind": KIND,
            "lane": "live" if live else "provider_free",
            "execution_id": execution_id,
            "stage": stage,
            "runtime_digest": runtime_digest,
            "provider_free_preflight": preflight_status,
            "source_native_records_digest": source_digest,
            "database": {"name": database, "retained": True},
            "physical_model_calls": (
                (0 if semantic_adapter is None else len(semantic_adapter.records))
                + (
                    learning_model.physical_calls
                    if isinstance(learning_model, _LiveScientificLearningModel)
                    else 0
                )
            ),
            "error_type": type(error).__name__,
            "error_message": str(error),
            "provider_diagnostics": (
                error.diagnostics if isinstance(error, CodexCliTimeout) else None
            ),
            "provider_progress_log": (
                str((run_dir / "provider-progress.jsonl").resolve()) if live else None
            ),
            "preservation": preservation,
            "semantic_model_call_log": (
                str(semantic_call_log_path.resolve()) if semantic_call_log_path.exists() else None
            ),
            "learning_model_call_log": (
                str(learning_call_log_path.resolve()) if learning_call_log_path.exists() else None
            ),
            "traceback": traceback.format_exc(),
            "failed_at": datetime.now(UTC),
        }
        write_atomic_json(failed_path, failure)
        print(json.dumps(failure, indent=2, default=str), flush=True)
        return 1


def _ask_question(
    executor: CompanyYearCorpusExecutor,
    state: Any,
    question: str,
) -> tuple[Any | None, dict[str, object]]:
    try:
        answer = executor.ask_saved_question(state, question)
    except Exception as error:
        return None, {
            "question": question,
            "answer": None,
            "searches": 0,
            "cited_evidence_ids": (),
            "error_type": type(error).__name__,
            "error_message": str(error),
        }
    cited = tuple(
        str(citation.evidence_id) for segment in answer.segments for citation in segment.citations
    )
    return answer, {
        "question": question,
        "answer": answer.rendered_text,
        "searches": answer.searches,
        "cited_evidence_ids": cited,
        "error_type": None,
        "error_message": None,
    }


def _cites_expected_evidence(
    cited_evidence_ids: tuple[str, ...], expected_evidence_id: str
) -> bool:
    return expected_evidence_id in cited_evidence_ids


def _validate_live_preflight(path: Path, runtime_digest: str, git_commit: str) -> dict[str, object]:
    receipt = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(receipt, dict):
        raise RuntimeError("full-system E100 preflight must be a JSON object")
    receipt_digest = receipt.pop("receipt_digest", None)
    environment = receipt.get("environment")
    checks = (
        isinstance(receipt_digest, str) and json_digest(receipt) == receipt_digest,
        receipt.get("lane") == "provider_free",
        receipt.get("passed") is True,
        receipt.get("physical_model_calls") == 0,
        receipt.get("runtime_digest") == runtime_digest,
        receipt.get("git_commit") == git_commit,
        isinstance(environment, dict) and environment.get("git_dirty_paths") == [],
    )
    if not all(checks):
        raise RuntimeError(
            "live full-system E100 requires a matching clean passing provider-free preflight"
        )
    return receipt


def _append_jsonl(path: Path, value: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(value, sort_keys=True, default=str) + "\n")
        stream.flush()


def _materialize_runtime_slice(
    source_root: Path,
    source_corpus: LongHorizonMaterializedCorpus,
    source_company: LongHorizonMaterializedCompany,
    output_root: Path,
) -> tuple[
    Path,
    LongHorizonMaterializedCorpus,
    LongHorizonMaterializedCompany,
    tuple[LongHorizonSignal, ...],
    LongHorizonSignal,
]:
    """Freeze 97 routine and three explicitly relational assimilations plus one revision."""

    routines: list[tuple[NativeSourceRecord, LongHorizonSignal]] = []
    revision_candidates: list[tuple[NativeSourceRecord, LongHorizonSignal]] = []
    relational_documents: dict[str, list[tuple[NativeSourceRecord, LongHorizonSignal]]] = (
        defaultdict(list)
    )
    native_path = source_root / source_company.native_records.path
    signal_path = source_root / source_company.signals.path
    with (
        gzip.open(native_path, "rt", encoding="utf-8") as native_stream,
        gzip.open(signal_path, "rt", encoding="utf-8") as signal_stream,
    ):
        for native_line, signal_line in zip(native_stream, signal_stream, strict=True):
            native = NativeSourceRecord.model_validate_json(native_line)
            signal = LongHorizonSignal.model_validate_json(signal_line)
            if native.delivery_id != signal.signal_id:
                raise RuntimeError("native and normalized source streams diverged")
            if signal.role.value == "revision":
                revision_candidates.append((native, signal))
            elif signal.role.value == "long_document" and not signal.required_compartments:
                projects = tuple(
                    entity_id for entity_id in signal.entity_ids if entity_id.startswith("project-")
                )
                vendors = tuple(
                    entity_id for entity_id in signal.entity_ids if entity_id.startswith("vendor-")
                )
                if (
                    len(projects) == 1
                    and len(vendors) == 1
                    and " is the coordination boundary" in signal.content
                    and " owns one external dependency" in signal.content
                    and "The primary dependency is Vendor " in signal.content
                ):
                    relational_documents[vendors[0]].append((native, signal))
            elif (
                signal.role.value == "routine"
                and signal.duplicate_of is None
                and signal.predecessor_revision_key is None
            ):
                routines.append((native, signal))
    routine_count = SIGNAL_COUNT - 3
    selected_relational = next(
        (
            tuple(documents[:3])
            for _, documents in sorted(relational_documents.items())
            if len(
                {
                    entity_id
                    for _, signal in documents[:3]
                    for entity_id in signal.entity_ids
                    if entity_id.startswith("project-")
                }
            )
            == 3
        ),
        None,
    )
    if selected_relational is None:
        raise RuntimeError(
            "source corpus lacks three explicit Project trajectories connected to one Vendor"
        )
    selected_relational = tuple(sorted(selected_relational, key=lambda pair: pair[1].arrived_at))
    boundaries = tuple(signal.arrived_at for _, signal in selected_relational)
    routine_windows = (
        tuple(pair for pair in routines if pair[1].arrived_at < boundaries[0]),
        tuple(pair for pair in routines if boundaries[0] < pair[1].arrived_at < boundaries[1]),
        tuple(pair for pair in routines if boundaries[1] < pair[1].arrived_at < boundaries[2]),
    )
    window_counts = (BATCH_SIZE - 1, BATCH_SIZE - 1, routine_count - 38)
    if any(
        len(window) < count for window, count in zip(routine_windows, window_counts, strict=True)
    ):
        raise RuntimeError("source corpus cannot distribute relational documents across batches")
    selected_windows = [
        [window[index * (len(window) - 1) // (count - 1)] for index in range(count)]
        for window, count in zip(routine_windows, window_counts, strict=True)
    ]
    routines = [pair for window in selected_windows for pair in window]
    eligible_routines = tuple(pair for window in routine_windows for pair in window)
    routine_by_id = {signal.signal_id: pair for pair in eligible_routines for signal in (pair[1],)}
    if not any(
        revision.supersedes_signal_id in {signal.signal_id for _, signal in routines}
        for _, revision in revision_candidates
    ):
        predecessor = next(
            routine_by_id[revision.supersedes_signal_id]
            for _, revision in revision_candidates
            if revision.supersedes_signal_id in routine_by_id
        )
        predecessor_arrival = predecessor[1].arrived_at
        replacement_window = next(
            index
            for index, (lower, upper) in enumerate(
                (
                    (None, boundaries[0]),
                    (boundaries[0], boundaries[1]),
                    (boundaries[1], boundaries[2]),
                )
            )
            if (lower is None or lower < predecessor_arrival) and predecessor_arrival < upper
        )
        selected_windows[replacement_window][-1] = predecessor
        routines = [pair for window in selected_windows for pair in window]
    initial_pairs = sorted(
        (*routines, *selected_relational),
        key=lambda pair: (
            pair[1].arrived_at,
            pair[1].occurred_at,
            pair[1].signal_id,
        ),
    )
    selected_ids = {item.signal_id for _, item in initial_pairs}
    revision_native, revision = next(
        pair for pair in revision_candidates if pair[1].supersedes_signal_id in selected_ids
    )

    normalized_routines = tuple(
        signal.model_copy(update={"ordinal": ordinal})
        for ordinal, (_, signal) in enumerate(initial_pairs, start=1)
    )
    final_arrival = max(item.arrived_at for item in normalized_routines)
    revision_arrival = max(revision.arrived_at, final_arrival + timedelta(minutes=1))
    normalized_revision = revision.model_copy(
        update={"ordinal": SIGNAL_COUNT + 1, "arrived_at": revision_arrival}
    )
    normalized_revision_native = revision_native.model_copy(update={"arrived_at": revision_arrival})
    native_records = (*(item for item, _ in initial_pairs), normalized_revision_native)
    signals = (*normalized_routines, normalized_revision)

    for source_file in (source_company.sources, source_company.entities):
        destination = output_root / source_file.path
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source_root / source_file.path, destination)
    native_output = output_root / source_company.native_records.path
    signal_output = output_root / source_company.signals.path
    _write_gzip_models(native_output, native_records)
    _write_gzip_models(signal_output, signals)

    native_contract = _materialized_file(
        source_company.native_records,
        native_output,
        len(native_records),
    )
    signal_contract = _materialized_file(
        source_company.signals,
        signal_output,
        len(signals),
    )
    sliced_metrics = source_company.metrics.model_copy(
        update={
            "signal_count": len(signals),
            "native_record_count": len(native_records),
            "duplicate_count": 0,
            "revision_count": 1,
            "role_counts": {"routine": SIGNAL_COUNT, "revision": 1},
            "signal_digest": signal_contract.uncompressed_sha256,
            "native_record_digest": native_contract.uncompressed_sha256,
        }
    )
    sliced_company = source_company.model_copy(
        update={
            "metrics": sliced_metrics,
            "native_records": native_contract,
            "signals": signal_contract,
        }
    )
    slice_digest = json_digest(
        {
            "source_corpus_digest": source_corpus.corpus_digest,
            "signal_digest": signal_contract.uncompressed_sha256,
            "native_record_digest": native_contract.uncompressed_sha256,
        }
    )
    sliced_corpus = source_corpus.model_copy(
        update={
            "companies": (sliced_company,),
            "total_signals": len(signals),
            "total_native_records": len(native_records),
            "corpus_digest": slice_digest,
        }
    )
    return output_root, sliced_corpus, sliced_company, normalized_routines, normalized_revision


def _write_gzip_models(path: Path, values: tuple[Any, ...]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as stream:
        for value in values:
            stream.write(value.model_dump_json() + "\n")


def _materialized_file(template: Any, path: Path, record_count: int) -> Any:
    compressed = path.read_bytes()
    with gzip.open(path, "rb") as stream:
        uncompressed = stream.read()
    return template.model_copy(
        update={
            "record_count": record_count,
            "sha256": hashlib.sha256(compressed).hexdigest(),
            "uncompressed_sha256": hashlib.sha256(uncompressed).hexdigest(),
            "compressed_bytes": len(compressed),
        }
    )


def _require_project_status(signal: LongHorizonSignal) -> re.Match[str]:
    match = _PROJECT_STATUS.search(signal.content)
    if match is None:
        raise RuntimeError(f"signal {signal.ordinal} has no project status")
    return match


def _evidence_id(
    connect: Any,
    tenant_id: object,
    signal: LongHorizonSignal,
) -> str:
    with connect() as connection:
        row = connection.execute(
            """
            SELECT evidence_id FROM evidence.items
            WHERE tenant_id = %s AND source_instance_id = %s AND source_item_key = %s
              AND revision_key = %s
            """,
            (
                str(tenant_id),
                str(signal.source_instance_id),
                signal.source_item_key,
                signal.revision_key,
            ),
        ).fetchone()
    if row is None:
        raise RuntimeError(f"canonical Evidence for signal {signal.ordinal} is missing")
    return str(row[0])


def _retrieval_probe(
    executor: CompanyYearCorpusExecutor,
    principal: PrincipalContext,
    question: str,
    run_id: str,
    expected_evidence_id: str,
) -> dict[str, object]:
    context = executor.application.retrieval.bootstrap(
        principal.tenant_id,
        principal,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId(run_id),
            question=question,
        ),
    )
    result = executor.application.retrieval.search(
        principal.tenant_id,
        principal,
        SearchRequest(
            questions=(question,),
            snapshot=context.snapshot,
            anchors=anchors_from_contexts(context),
        ),
    )
    exposure = executor.application.retrieval.expose(
        principal.tenant_id,
        principal,
        result.results,
    )
    evidence_ids = tuple(str(item.evidence_id) for item in exposure.evidence)
    return {
        "question": question,
        "information_need_count": len(result.information_needs),
        "result_count": result.result_count,
        "retrieved_evidence_ids": evidence_ids,
        "expected_evidence_id": expected_evidence_id,
        "expected_evidence_retrieved": expected_evidence_id in evidence_ids,
    }


def _batch_proof(connect: Any, tenant_id: object) -> list[dict[str, object]]:
    with connect() as connection:
        rows = connection.execute(
            """
            SELECT batch.batch_id, batch.status, count(member.evidence_id) AS member_count,
                   min(member.ordinal), max(member.ordinal)
            FROM workflow_assimilation.batches AS batch
            JOIN workflow_assimilation.batch_members AS member
              ON member.tenant_id = batch.tenant_id AND member.batch_id = batch.batch_id
            WHERE batch.tenant_id = %s
            GROUP BY batch.batch_id, batch.status, batch.created_at
            ORDER BY batch.created_at, batch.batch_id
            """,
            (str(tenant_id),),
        ).fetchall()
    return [
        {
            "batch_id": str(row[0]),
            "status": str(row[1]),
            "member_count": int(row[2]),
            "first_member_ordinal": int(row[3]),
            "last_member_ordinal": int(row[4]),
        }
        for row in rows
    ]


def _automatic_learning_checkpoint_proof(connect: Any, tenant_id: object) -> dict[str, int]:
    with connect() as connection:
        checkpoint = connection.execute(
            """
            SELECT COALESCE(max(last_processed_learning_sequence), 0)
            FROM semantic_runs.learning_checkpoints
            WHERE tenant_id = %s AND learning_scope = 'background-learning-v1'
            """,
            (str(tenant_id),),
        ).fetchone()
        observed = connection.execute(
            """
            SELECT COALESCE(max(learning_sequence), 0)
            FROM semantic_runs.object_local_state_entry_versions
            WHERE tenant_id = %s AND formation_mode = 'observed' AND dimension IS NOT NULL
            """,
            (str(tenant_id),),
        ).fetchone()
        batches = connection.execute(
            """SELECT (SELECT count(*) FROM workflow_assimilation.batches
                       WHERE tenant_id=%s AND status='complete') -
                      COALESCE((SELECT max(through_batch_count)
                                FROM semantic_runs.background_learning_jobs
                                WHERE tenant_id=%s),0)""",
            (str(tenant_id), str(tenant_id)),
        ).fetchone()
    assert checkpoint is not None and observed is not None and batches is not None
    return {
        "pending_completed_batches": int(batches[0]),
        "checkpoint_sequence": int(checkpoint[0]),
        "latest_observed_sequence": int(observed[0]),
        "pending_observed_versions": max(0, int(observed[0]) - int(checkpoint[0])),
    }


def _binding_proof(connect: Any, tenant_id: object) -> dict[str, int]:
    with connect() as connection:
        row = connection.execute(
            """
            SELECT count(*), count(DISTINCT decision.evidence_id),
                   count(DISTINCT decision.evidence_id)
                     FILTER (WHERE decision.resolution_kind = 'resolved')
            FROM objects.evidence_binding_decisions AS decision
            WHERE decision.tenant_id = %s
            """,
            (str(tenant_id),),
        ).fetchone()
    if row is None:
        raise RuntimeError("binding proof query returned no row")
    return {
        "binding_count": int(row[0]),
        "bound_evidence_count": int(row[1]),
        "resolved_evidence_count": int(row[2]),
    }


def _create_database(database: str) -> None:
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))


def _runtime_digest() -> str:
    value = hashlib.sha256()
    for relative in _RUNTIME_PATHS:
        value.update(relative.encode())
        value.update(b"\0")
        value.update((ROOT / relative).read_bytes())
        value.update(b"\0")
    return value.hexdigest()


def _file_digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            value.update(block)
    return value.hexdigest()


def _git_commit() -> str:
    return subprocess.run(
        ("git", "rev-parse", "HEAD"),
        cwd=ROOT,
        capture_output=True,
        check=True,
        text=True,
    ).stdout.strip()


def _environment() -> dict[str, object]:
    status = subprocess.run(
        ("git", "status", "--porcelain"),
        cwd=ROOT,
        capture_output=True,
        check=True,
        text=True,
    ).stdout.splitlines()
    return {
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "git_dirty_paths": status,
    }


if __name__ == "__main__":
    raise SystemExit(main())
