#!/usr/bin/env python3
"""Run the compact raw-input -> State -> Learning -> downstream-consumption gate."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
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
from fyralis.app.companyyear_bundle import (
    dump_postgres_database,
    export_tenant_state,
    file_digest,
    write_atomic_json,
    write_immutable_json,
)
from fyralis.app.companyyear_bundle import json_digest as _json_digest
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
    Object,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
)
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.retrieval import (
    BootstrapMode,
    BootstrapRequest,
    PostgresRetrieval,
    SearchRequest,
    anchors_from_contexts,
)
from fyralis.semantic_loop import (
    LearningModelOutput,
    LearningModelRequest,
    LearningRunRequest,
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticRunRequest,
    SemanticTurnRequest,
    SemanticTurnResponse,
    StateEntryAdd,
    UpdateObjectStateCall,
    render_learning_prompt,
)
from fyralis.semantic_loop.prompts import STATE_ONLY_PROMPT_VERSION, STATE_ONLY_PROTOCOL_VERSION
from scripts.migrate import apply_migrations
from scripts.run_state_first_longitudinal_assay import _with_required_state_reviews

ROOT = Path(__file__).resolve().parents[1]
KIND = "learning-end-to-end-live-v2"
ARTIFACT_ROOT = ROOT / "artifacts" / "evaluation" / KIND
RUN_ROOT = ARTIFACT_ROOT / "runs"
PREFLIGHT = ARTIFACT_ROOT / "provider-free-preflight-v71.json"
LIVE_RECEIPT = ARTIFACT_ROOT / "live-receipt-v5.json"
PHYSICAL_CALL_LIMIT = 5
RENDERED_PROMPT_LIMIT = 100_000
FROZEN_AT = datetime(2026, 8, 23, 18, 0, tzinfo=UTC)
WORKFLOW_NAME = "Security Review Process"
PROJECT_CASES = (
    (
        "Atlas",
        "manual",
        "Launch Atlas currently has a four-day pre-release wait in Security Review Process.",
    ),
    (
        "Beacon",
        "manual",
        "Launch Beacon currently has a three-day pre-release wait in Security Review Process.",
    ),
    (
        "Comet",
        "automated",
        "Launch Comet is currently cleared for immediate release in Security Review Process.",
    ),
)
DOWNSTREAM_CONTENT = "Launch Delta currently waits for manual approval in Security Review Process."
ConnectionFactory = Callable[[], Connection[Any]]


class _ReferenceModel:
    """Deterministic contract-perfect model for the exact five-turn gate."""

    def __init__(self) -> None:
        self.semantic_requests: list[SemanticTurnRequest] = []
        self.learning_requests: list[LearningModelRequest] = []

    @_with_required_state_reviews
    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.semantic_requests.append(request)
        trigger = {
            item.handle: item.content
            for item in request.context.visible_evidence
            if item.handle in request.context.trigger.evidence_handles
        }
        objects = {item.canonical_name: item.handle for item in request.context.resolved_objects}
        combined = "\n".join(trigger.values())
        if "Launch Delta" in combined:
            learned = [
                entry
                for state in request.object_local_states
                for entry in state.entries
                if entry.formation_mode == "synthesized"
            ]
            if len(learned) != 1:
                raise AssertionError("downstream turn did not receive one synthesized entry")
            return SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=objects["Launch Delta"],
                        add=(
                            StateEntryAdd(

                                dimension="manual approval wait",
                                statement=(
                                    "Launch Delta is currently waiting for manual approval in "
                                    "Security Review Process."
                                ),
                                basis_evidence_handles=request.context.trigger.evidence_handles,
                            ),
                        ),
                    ),
                )
            )

        project_name = next(name for name, _mode, _outcome in PROJECT_CASES if name in combined)
        mechanism_handle = next(
            handle for handle, content in trigger.items() if "review path for" in content
        )
        outcome_handle = next(
            handle for handle, content in trigger.items() if "review path for" not in content
        )
        mode = next(mode for name, mode, _outcome in PROJECT_CASES if name == project_name)
        mechanism = f"Launch {project_name} currently uses the " + (
            "pre-approved automated security-review path."
            if mode == "automated"
            else "manual security-review path."
        )
        mechanism = mechanism.removesuffix(".") + f" in {WORKFLOW_NAME}."
        outcome = trigger[outcome_handle]
        return SemanticTurnResponse(
            calls=(
                UpdateObjectStateCall(
                    object=objects[f"Launch {project_name}"],
                    add=(
                        StateEntryAdd(

                            dimension="review outcome",
                            statement=outcome,
                            basis_evidence_handles=(outcome_handle,),
                        ),
                        StateEntryAdd(

                            dimension="review mechanism",
                            statement=mechanism,
                            basis_evidence_handles=(mechanism_handle,),
                        ),
                    ),
                ),
            )
        )

    def learn(self, request: LearningModelRequest) -> LearningModelOutput:
        self.learning_requests.append(request)
        manual = tuple(
            item
            for item in request.trajectories
            if any("manual security-review path" in entry.statement for entry in item.entries)
        )
        automated = tuple(
            item
            for item in request.trajectories
            if any("automated security-review path" in entry.statement for entry in item.entries)
        )
        if len(manual) != 2 or len(automated) != 1:
            raise AssertionError("provider-free Learning did not receive the frozen contrast")
        return LearningModelOutput(
            decision="transition",
            operation="add",
            dimension="manual review wait pattern",
            statement=(
                "In the supplied launches, manual security-review paths were associated with "
                "three-to-four-day pre-release waits, while the reviewed automated-path launch "
                "had no queue wait; this does not establish causation."
            ),
            owner_object_id=request.eligible_owner_ids_nearest_first[0],
            basis_trajectory_ids=tuple(item.trajectory_id for item in manual),
            basis_entry_version_ids=tuple(
                entry.entry_version_id for item in manual for entry in item.entries
            ),
            counterexample_trajectory_ids=(automated[0].trajectory_id,),
            reason="Two independent manual-path episodes support a qualified contrast.",
        )


class _LiveModel:
    """One global five-call cap and immutable request/response log across both model protocols."""

    def __init__(self, provider: CodexCliProvider, path: Path) -> None:
        self._provider = provider
        self._path = path
        self.semantic_requests: list[SemanticTurnRequest] = []
        self.learning_requests: list[LearningModelRequest] = []
        self.physical_calls = 0

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.semantic_requests.append(request)
        return cast(
            SemanticTurnResponse,
            self._call(
                "semantic",
                self._provider.render_prompt(request),
                request.model_dump(mode="json"),
                lambda: self._provider.deliberate(request),
            ),
        )

    def learn(self, request: LearningModelRequest) -> LearningModelOutput:
        self.learning_requests.append(request)
        return cast(
            LearningModelOutput,
            self._call(
                "learning",
                render_learning_prompt(request),
                request.model_dump(mode="json"),
                lambda: self._provider.learn(request),
            ),
        )

    def _call(
        self,
        protocol: str,
        prompt: str,
        request: object,
        invoke: Callable[[], object],
    ) -> object:
        if self.physical_calls >= PHYSICAL_CALL_LIMIT:
            raise RuntimeError("compact Learning E2E exceeded its five-call cap")
        if len(prompt) > RENDERED_PROMPT_LIMIT:
            raise RuntimeError("compact Learning E2E prompt exceeded its character limit")
        self.physical_calls += 1
        record: dict[str, object] = {
            "ordinal": self.physical_calls,
            "protocol": protocol,
            "request_digest": _json_digest(request),
            "prompt": prompt,
        }
        try:
            response = invoke()
        except Exception as error:
            record.update(succeeded=False, error_type=type(error).__name__, error=str(error))
            _append_jsonl(self._path, record)
            raise
        record.update(
            succeeded=True,
            response=cast(Any, response).model_dump(mode="json"),
        )
        _append_jsonl(self._path, record)
        return response


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--provider-free", action="store_true")
    mode.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--preflight", type=Path, default=PREFLIGHT)
    parser.add_argument("--run-root", type=Path, default=RUN_ROOT)
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument(
        "--reasoning-effort",
        choices=("low", "medium", "high", "xhigh"),
        default="medium",
    )
    parser.add_argument("--timeout-seconds", type=float, default=180.0)
    args = parser.parse_args(argv)

    live = bool(args.authorize_live)
    runtime = _runtime_manifest()
    if live:
        if runtime["git_dirty"]:
            raise RuntimeError("live Learning E2E requires committed, clean runtime bytes")
        _validate_preflight(args.preflight, str(runtime["runtime_digest"]))
    run_id = (
        ("live" if live else "provider-free") + "-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    )
    run_dir = args.run_root / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    receipt_path = args.receipt or (LIVE_RECEIPT if live else args.preflight)
    call_log = run_dir / "model-calls.jsonl"
    started_at = datetime.now(UTC)
    database: str | None = None
    model: _ReferenceModel | _LiveModel | None = None
    try:
        database, database_url = _create_database()
        if live:
            model = _LiveModel(
                CodexCliProvider(
                    CodexCliConfig(
                        model=args.model,
                        reasoning_effort=args.reasoning_effort,
                        timeout_seconds=args.timeout_seconds,
                    )
                ),
                call_log,
            )
        else:
            model = _ReferenceModel()
        result = _execute(database_url, model)
        physical_calls = 0 if isinstance(model, _ReferenceModel) else model.physical_calls
        failed = list(cast(list[str], result["failed_invariants"]))
        if live and physical_calls != PHYSICAL_CALL_LIMIT:
            failed.append("exactly_five_physical_model_calls")
        failed = list(dict.fromkeys(failed))
        connect = _connect_factory(database_url)
        write_atomic_json(run_dir / "input.json", _input_manifest())
        write_atomic_json(
            run_dir / "database-metrics.json", cast(dict[str, object], result["metrics"])
        )
        portable = export_tenant_state(connect, TenantId(KIND), run_dir / "tenant-state.jsonl.gz")
        database_dump = dump_postgres_database(database_url, run_dir / "database.dump")
        receipt = {
            "schema_version": 1,
            "kind": KIND,
            "provider_free": not live,
            "passed": not failed,
            "failed_invariants": failed,
            "runtime": runtime,
            "model": args.model if live else None,
            "reasoning_effort": args.reasoning_effort if live else None,
            "physical_call_cap": PHYSICAL_CALL_LIMIT if live else 0,
            "physical_model_calls": physical_calls,
            "model_shaped_calls": len(model.semantic_requests) + len(model.learning_requests),
            "expectations_digest": _expectations_digest(),
            "input_digest": _json_digest(_input_manifest()),
            "online_outcomes": result["online_outcomes"],
            "learning_outcome": result["learning_outcome"],
            "learning_replay": result["learning_replay"],
            "downstream_outcome": result["downstream_outcome"],
            "downstream_replay": result["downstream_replay"],
            "retrieval_probe": result["retrieval_probe"],
            "request_digests": result["request_digests"],
            "metrics": result["metrics"],
            "database": {"name": database, "retained": True},
            "artifacts": {
                "input": _artifact(run_dir / "input.json"),
                "model_calls": _optional_artifact(call_log),
                "database_metrics": _artifact(run_dir / "database-metrics.json"),
                "portable_export": portable.model_dump(mode="json"),
                "database_dump": database_dump.model_dump(mode="json"),
            },
            "proof_boundary": {
                "proved": [
                    "normalized raw observations form paired observed Object State through the "
                    "ordinary Semantic Loop",
                    "periodic Learning writes one admitted synthesized governing State entry",
                    "a later ordinary turn receives that entry read only and records its exact "
                    "formation lineage",
                    "actual PostgreSQL Retrieval returns the downstream basis Evidence read only",
                    "completed semantic and Learning replays make no additional model call or "
                    "canonical write",
                ],
                "not_proved": [
                    "background scheduling or automatic analogous-Object selection",
                    "large-corpus live quality",
                    "production deployment or operation",
                    "legacy Proposition migration",
                ],
            },
            "started_at": started_at,
            "finished_at": datetime.now(UTC),
        }
        digest = _json_digest(receipt)
        write_atomic_json(run_dir / "receipt.json", {**receipt, "receipt_digest": digest})
        target = receipt_path if not failed else run_dir / "failed-receipt.json"
        write_immutable_json(target, receipt, digest)
        print(
            json.dumps(
                {
                    "passed": not failed,
                    "failed_invariants": failed,
                    "physical_model_calls": physical_calls,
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
            "provider_free": not live,
            "passed": False,
            "failed_invariants": ["runner_exception"],
            "runtime": runtime,
            "physical_call_cap": PHYSICAL_CALL_LIMIT if live else 0,
            "physical_model_calls": (
                0 if not isinstance(model, _LiveModel) else model.physical_calls
            ),
            "error_type": type(error).__name__,
            "error_message": str(error),
            "traceback": traceback.format_exc(),
            "database": {"name": database, "retained": database is not None},
            "started_at": started_at,
            "failed_at": datetime.now(UTC),
        }
        write_atomic_json(run_dir / "failed-receipt.json", failure)
        print(json.dumps(failure, indent=2, default=str))
        return 1


def _execute(database_url: str, model: _ReferenceModel | _LiveModel) -> dict[str, object]:
    connect = _connect_factory(database_url)
    tenant = TenantId(KIND)
    viewer = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("learning-e2e-reviewer"),
        compartments=frozenset(),
        policy_version=1,
    )
    clock = FrozenClock(FROZEN_AT)
    config = SemanticExecutionConfig(
        provider_id="learning-e2e-live-v2"
        if isinstance(model, _LiveModel)
        else "learning-e2e-reference-v2",
        model_version="gpt-5.6-sol"
        if isinstance(model, _LiveModel)
        else "learning-e2e-reference-v2",
        prompt_version=STATE_ONLY_PROMPT_VERSION,
        protocol_version=STATE_ONLY_PROTOCOL_VERSION,
        max_search_rounds=0,
        max_protocol_corrections=0,
        max_semantic_repairs=0,
        max_new_investigations_per_run=0,
        max_activated_investigations_per_run=0,
    )
    app = compose_runtime(
        connect,
        model,
        clock=clock,
        semantic_config=config,
        normal_write_capabilities=frozenset({RunCapability.OBJECT_STATE}),
        learning_model=model,
    )
    assert app.learning_loop is not None
    objects = _register_objects(app.objects, tenant)
    evidence = _register_evidence(app.evidence, app.objects, tenant, viewer, objects)
    online_requests: list[SemanticRunRequest] = []
    online_outcomes = []
    failures: list[str] = []
    for project_name, _mode, _outcome in PROJECT_CASES:
        request = _semantic_request(
            app.retrieval,
            viewer,
            f"learning-e2e-online-{project_name.casefold()}",
            evidence[project_name],
            config,
        )
        outcome = app.semantic_loop.run(request)
        online_requests.append(request)
        online_outcomes.append(outcome.model_dump(mode="json"))
        if outcome.disposition != SemanticDisposition.COMPLETED_WITH_WRITES:
            failures.append(f"online_{project_name.casefold()}_did_not_write")
        if outcome.semantic_calls != 1 or outcome.repairs != 0 or outcome.searches != 0:
            failures.append(f"online_{project_name.casefold()}_was_not_one_clean_call")

    before_learning = _metrics(connect, tenant)
    if before_learning["observed_entry_versions"] != 6:
        failures.append("six_paired_observed_entries_before_learning")
    learning_request = LearningRunRequest(
        tenant_id=tenant,
        learning_run_id=RunId("learning-e2e-periodic"),
        learning_scope="company",
        principal=viewer,
    )
    learning_outcome = app.learning_loop.run(learning_request)
    learning_replay = app.learning_loop.run(learning_request)
    if learning_outcome.disposition != "written" or learning_outcome.provider_calls != 1:
        failures.append("one_learning_call_wrote_one_synthesized_entry")
    if not learning_replay.replayed:
        failures.append("learning_replay_was_not_terminal")

    learned = _synthesized_entries(connect, tenant)
    learned_entry_id = None if len(learned) != 1 else str(learned[0]["entry_version_id"])
    if learned_entry_id is None:
        failures.append("exactly_one_synthesized_entry")

    downstream_outcome_json: dict[str, object] | None = None
    downstream_replay_json: dict[str, object] | None = None
    if learned_entry_id is None:
        failures.append("downstream_skipped_without_synthesized_entry")
    else:
        downstream_request = _semantic_request(
            app.retrieval,
            viewer,
            "learning-e2e-downstream-delta",
            evidence["Delta"],
            config,
        )
        downstream_outcome = app.semantic_loop.run(downstream_request)
        downstream_replay = app.semantic_loop.run(downstream_request)
        downstream_outcome_json = downstream_outcome.model_dump(mode="json")
        downstream_replay_json = downstream_replay.model_dump(mode="json")
        if downstream_outcome.disposition != SemanticDisposition.COMPLETED_WITH_WRITES:
            failures.append("downstream_turn_did_not_write")
        if not downstream_replay.replayed:
            failures.append("downstream_replay_was_not_terminal")
        visible_synthesized = [
            entry
            for request in model.semantic_requests[-1:]
            for state in request.object_local_states
            for entry in state.entries
            if entry.formation_mode == "synthesized"
        ]
        if (
            len(visible_synthesized) != 1
            or visible_synthesized[0].entry_version_id != learned_entry_id
            or visible_synthesized[0].learning_receipt_digest is None
        ):
            failures.append("downstream_received_exact_read_only_synthesized_state")

    retrieval_before = _metrics(connect, tenant)
    retrieval_question = (
        "Which Evidence says Launch Delta currently waits for manual approval in "
        "Security Review Process?"
    )
    retrieval_context = app.retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("learning-e2e-retrieval"),
            question=retrieval_question,
        ),
    )
    retrieval_result = app.retrieval.search(
        tenant,
        viewer,
        SearchRequest(
            questions=(retrieval_question,),
            snapshot=retrieval_context.snapshot,
            anchors=anchors_from_contexts(retrieval_context),
        ),
    )
    retrieval_after = _metrics(connect, tenant)
    retrieval_exposure = app.retrieval.expose(tenant, viewer, retrieval_result.results)
    retrieved_evidence_ids = tuple(str(item.evidence_id) for item in retrieval_exposure.evidence)
    retrieval_probe = {
        "question": retrieval_question,
        "expected_evidence_id": str(evidence["Delta"][0].evidence_id),
        "retrieved_evidence_ids": retrieved_evidence_ids,
        "expected_evidence_retrieved": str(evidence["Delta"][0].evidence_id)
        in retrieved_evidence_ids,
        "read_only": retrieval_before == retrieval_after,
        "information_need_count": len(retrieval_result.information_needs),
        "result_count": retrieval_result.result_count,
    }
    if not retrieval_probe["expected_evidence_retrieved"]:
        failures.append("postgres_retrieval_missed_downstream_basis")
    if not retrieval_probe["read_only"]:
        failures.append("postgres_retrieval_was_not_read_only")

    metrics = retrieval_after
    downstream_lineages = cast(list[list[str]], metrics["downstream_effect_governing_entry_ids"])
    if (
        learned_entry_id is None
        or not downstream_lineages
        or any(tuple(lineage) != (learned_entry_id,) for lineage in downstream_lineages)
    ):
        failures.append("downstream_formation_recorded_exact_learning_lineage")
    if (
        metrics["observed_entry_versions"] not in (7, 8)
        or metrics["synthesized_entry_versions"] != 1
    ):
        failures.append("bounded_downstream_observed_and_one_synthesized_entry")
    if metrics["learning_checkpoint"] != metrics["learning_through_sequence"]:
        failures.append("learning_checkpoint_matches_frozen_batch")
    if any(metrics[key] != 0 for key in ("propositions", "memory_commits", "investigations")):
        failures.append("state_only_path_wrote_no_legacy_memory")
    expected_model_shaped = 5
    if len(model.semantic_requests) + len(model.learning_requests) != expected_model_shaped:
        failures.append("exactly_five_model_shaped_requests")

    request_digests = [
        *(_json_digest(item.model_dump(mode="json")) for item in model.semantic_requests[:3]),
        *(_json_digest(item.model_dump(mode="json")) for item in model.learning_requests),
        *(_json_digest(item.model_dump(mode="json")) for item in model.semantic_requests[3:]),
    ]
    return {
        "failed_invariants": failures,
        "online_outcomes": online_outcomes,
        "learning_outcome": learning_outcome.model_dump(mode="json"),
        "learning_replay": learning_replay.model_dump(mode="json"),
        "downstream_outcome": downstream_outcome_json,
        "downstream_replay": downstream_replay_json,
        "retrieval_probe": retrieval_probe,
        "request_digests": request_digests,
        "metrics": metrics,
    }


def _semantic_request(
    retrieval: PostgresRetrieval,
    viewer: PrincipalContext,
    run_id: str,
    evidence: tuple[Evidence, ...],
    config: SemanticExecutionConfig,
) -> SemanticRunRequest:
    context = retrieval.bootstrap(
        viewer.tenant_id,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId(run_id),
            trigger_evidence_ids=tuple(item.evidence_id for item in evidence),
        ),
    )
    return SemanticRunRequest(
        tenant_id=viewer.tenant_id,
        semantic_run_id=RunId(run_id),
        principal=viewer,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.OBJECT_STATE}),
        context=context.model_copy(
            update={
                "current_propositions": (),
                "historical_predecessors": (),
                "directly_affected_propositions": (),
            }
        ),
        config=config,
    )


def _register_objects(registry: ObjectRegistry, tenant: TenantId) -> dict[str, Object]:
    definitions = (
        ("workflow", WORKFLOW_NAME, ObjectKind.SYSTEM),
        *(
            (name, f"Launch {name}", ObjectKind.PROJECT)
            for name in (*[c[0] for c in PROJECT_CASES], "Delta")
        ),
    )
    return {
        key: registry.register(
            RegisterObjectRequest(tenant_id=tenant, kind=kind, canonical_name=name),
            f"learning-e2e-object-{key.casefold()}",
        ).object
        for key, name, kind in definitions
    }


def _register_evidence(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    tenant: TenantId,
    viewer: PrincipalContext,
    objects: dict[str, Object],
) -> dict[str, tuple[Evidence, ...]]:
    sources = (
        ("learning-e2e-workflow", "Workflow configuration"),
        ("learning-e2e-project", "Project tracker"),
    )
    for source_id, source_type in sources:
        ledger.register_source(
            SourceDescriptor(
                tenant_id=tenant,
                source_instance_id=SourceInstanceId(source_id),
                descriptor_version=1,
                source_type=source_type,
                semantic_role="Current synthetic operational observations.",
                authority_notes="Authoritative only for this frozen compact E2E gate.",
                freshness_notes="Frozen at the canary timestamp.",
                revision_capability=RevisionCapability.IMMUTABLE_EVENT,
            )
        )
    result: dict[str, tuple[Evidence, ...]] = {}
    for project_name, mode, outcome_content in PROJECT_CASES:
        mechanism_content = (
            f"{WORKFLOW_NAME} currently uses the "
            + (
                "pre-approved automated security-review path"
                if mode == "automated"
                else "manual security-review path"
            )
            + f" for Launch {project_name}."
        )
        mechanism = _commit_evidence(
            ledger,
            tenant,
            "learning-e2e-workflow",
            f"{project_name.casefold()}-mechanism",
            mechanism_content,
        )
        outcome = _commit_evidence(
            ledger,
            tenant,
            "learning-e2e-project",
            f"{project_name.casefold()}-outcome",
            outcome_content,
        )
        pair = (objects[project_name], objects["workflow"])
        _bind(registry, mechanism, pair, viewer)
        _bind(registry, outcome, pair, viewer)
        result[project_name] = (mechanism, outcome)
    downstream = _commit_evidence(
        ledger,
        tenant,
        "learning-e2e-project",
        "delta-downstream",
        DOWNSTREAM_CONTENT,
    )
    _bind(registry, downstream, (objects["Delta"], objects["workflow"]), viewer)
    result["Delta"] = (downstream,)
    return result


def _commit_evidence(
    ledger: EvidenceLedger,
    tenant: TenantId,
    source: str,
    item: str,
    content: str,
) -> Evidence:
    signal_type = {
        "learning-e2e-workflow": "architecture_decisions.adr.decision",
        "learning-e2e-project": "monitoring.event.text",
    }[source]
    return ledger.append(
        EvidenceCandidate(
            tenant_id=tenant,
            source_instance_id=SourceInstanceId(source),
            source_item_key=item,
            revision_key="r1",
            kind=EvidenceKind.EVENT,
            content=content,
            source_locator=f"synthetic://{source}/{item}/r1",
            access=AccessLabel(tenant_id=tenant),
            attributes=(("native_signal_type", signal_type),),
        ),
        f"learning-e2e-evidence-{item}",
    ).evidence


def _bind(
    registry: ObjectRegistry,
    evidence: Evidence,
    objects: tuple[Object, ...],
    viewer: PrincipalContext,
) -> None:
    for index, object_record in enumerate(objects):
        start = evidence.candidate.content.index(object_record.canonical_name)
        registry.bind(
            BindEvidenceRequest(
                tenant_id=evidence.candidate.tenant_id,
                evidence_id=evidence.evidence_id,
                mention=Mention(
                    text=object_record.canonical_name,
                    start=start,
                    end=start + len(object_record.canonical_name),
                ),
                resolver_version="exact-v1",
                principal=viewer,
            ),
            f"learning-e2e-bind-{evidence.evidence_id}-{index}",
        )


def _synthesized_entries(connect: ConnectionFactory, tenant: TenantId) -> list[dict[str, Any]]:
    with connect() as connection:
        rows = connection.execute(
            """
            SELECT entry_version_id, statement, learning_receipt_digest
            FROM semantic_runs.object_local_state_entry_versions
            WHERE tenant_id = %s AND formation_mode = 'synthesized'
            ORDER BY learning_sequence
            """,
            (str(tenant),),
        ).fetchall()
    return [
        {
            "entry_version_id": row[0],
            "statement": row[1],
            "learning_receipt_digest": row[2],
        }
        for row in rows
    ]


def _metrics(connect: ConnectionFactory, tenant: TenantId) -> dict[str, object]:
    with connect() as connection:
        counts = connection.execute(
            """
            SELECT
              count(*) FILTER (WHERE formation_mode = 'observed'),
              count(*) FILTER (WHERE formation_mode = 'synthesized')
            FROM semantic_runs.object_local_state_entry_versions
            WHERE tenant_id = %s
            """,
            (str(tenant),),
        ).fetchone()
        canonical = connection.execute(
            """
            SELECT
              (SELECT count(*) FROM memory.propositions WHERE tenant_id = %s),
              (SELECT count(*) FROM memory.memory_commits WHERE tenant_id = %s),
              (SELECT count(*) FROM semantic_runs.investigations WHERE tenant_id = %s),
              (SELECT count(*) FROM evidence.items WHERE tenant_id = %s),
              (SELECT count(*) FROM objects.objects WHERE tenant_id = %s)
            """,
            (str(tenant),) * 5,
        ).fetchone()
        learning = connection.execute(
            """
            SELECT batch.through_learning_sequence, checkpoint.last_processed_learning_sequence,
                   batch.status, batch.provider_calls
            FROM semantic_runs.learning_batches AS batch
            JOIN semantic_runs.learning_checkpoints AS checkpoint
              ON checkpoint.tenant_id = batch.tenant_id
             AND checkpoint.learning_scope = batch.learning_scope
             AND checkpoint.access_scope_digest = batch.access_scope_digest
            WHERE batch.tenant_id = %s AND batch.learning_run_id = 'learning-e2e-periodic'
            """,
            (str(tenant),),
        ).fetchone()
        downstream = connection.execute(
            """
            SELECT formation_context -> 'governing_synthesized_entry_version_ids'
            FROM semantic_runs.object_local_state_effects
            WHERE tenant_id = %s AND semantic_run_id = 'learning-e2e-downstream-delta'
            ORDER BY effect_ordinal
            """,
            (str(tenant),),
        ).fetchall()
    assert counts is not None and canonical is not None
    return {
        "observed_entry_versions": int(counts[0]),
        "synthesized_entry_versions": int(counts[1]),
        "propositions": int(canonical[0]),
        "memory_commits": int(canonical[1]),
        "investigations": int(canonical[2]),
        "evidence": int(canonical[3]),
        "objects": int(canonical[4]),
        "learning_through_sequence": None if learning is None else int(learning[0]),
        "learning_checkpoint": None if learning is None else int(learning[1]),
        "learning_batch_status": None if learning is None else learning[2],
        "learning_provider_calls": None if learning is None else int(learning[3]),
        "downstream_governing_entry_ids": sorted(
            {entry_id for row in downstream for entry_id in (row[0] or [])}
        ),
        "downstream_effect_governing_entry_ids": [row[0] or [] for row in downstream],
    }


def _input_manifest() -> dict[str, object]:
    return {
        "workflow": WORKFLOW_NAME,
        "project_cases": PROJECT_CASES,
        "downstream": DOWNSTREAM_CONTENT,
        "physical_call_limit": PHYSICAL_CALL_LIMIT,
        "frozen_at": FROZEN_AT,
    }


def _expectations_digest() -> str:
    return _json_digest(
        {
            "input_digest": _json_digest(_input_manifest()),
            "model_shaped_calls": 5,
            "online_observed_entries": 6,
            "final_observed_entries": [7, 8],
            "final_synthesized_entries": 1,
            "zero_legacy_memory": True,
            "exact_downstream_learning_lineage": True,
            "postgres_retrieval_probe": True,
        }
    )


def _validate_preflight(path: Path, runtime_digest: str) -> None:
    value = json.loads(path.read_text(encoding="utf-8"))
    checks = (
        value.get("provider_free") is True,
        value.get("passed") is True,
        value.get("physical_model_calls") == 0,
        value.get("model_shaped_calls") == 5,
        value.get("expectations_digest") == _expectations_digest(),
        value.get("runtime", {}).get("runtime_digest") == runtime_digest,
    )
    if not all(checks):
        raise RuntimeError("live Learning E2E requires a matching passing provider-free preflight")


def _create_database() -> tuple[str, str]:
    database = f"fyralis_learning_e2e_{uuid.uuid4().hex[:12]}"
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    database_url = f"postgresql:///{database}"
    with psycopg.connect(database_url) as connection:
        apply_migrations(connection)
    return database, database_url


def _connect_factory(database_url: str) -> ConnectionFactory:
    def connect() -> Connection[Any]:
        return psycopg.connect(database_url)

    return connect


def _runtime_digest() -> str:
    digest = hashlib.sha256()
    files = [
        path
        for root in (ROOT / "src" / "fyralis", ROOT / "migrations")
        for path in root.rglob("*")
        if path.is_file() and path.suffix in {".json", ".py", ".sql"}
    ]
    files.append(Path(__file__).resolve())
    for path in sorted(files):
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


def _append_jsonl(path: Path, value: object) -> None:
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(value, sort_keys=True, default=str) + "\n")


def _artifact(path: Path) -> dict[str, object]:
    return {"path": str(path.resolve()), "sha256": file_digest(path), "bytes": path.stat().st_size}


def _optional_artifact(path: Path) -> dict[str, object] | None:
    return None if not path.exists() else _artifact(path)


if __name__ == "__main__":
    raise SystemExit(main())
