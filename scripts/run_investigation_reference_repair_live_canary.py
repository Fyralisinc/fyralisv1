#!/usr/bin/env python3
"""Run two exact State-plus-Investigation reference-repair cases through the real runtime."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg
from psycopg import Connection, sql

from fyralis.app.companyyear_bundle import dump_postgres_database
from fyralis.evaluation import EvaluationCallRecord, EvaluationOnlyModelAdapter
from fyralis.evidence import (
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
from fyralis.memory import MemoryLedger
from fyralis.objects import (
    BindEvidenceRequest,
    Mention,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
)
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    InvestigateCall,
    PostgresInvestigationStore,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticPhase,
    SemanticRunRequest,
    SemanticToolName,
    SemanticTurnRequest,
    SemanticTurnResponse,
    StateEntryAdd,
    TrustedAdmission,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.prompts import STATE_ONLY_PROMPT_VERSION, STATE_ONLY_PROTOCOL_VERSION
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_ROOT = ROOT / "artifacts" / "evaluation" / "investigation-reference-repair-live-v1"
PHYSICAL_CALL_LIMIT = 2


@dataclass(frozen=True)
class CaseDefinition:
    name: str
    object_name: str
    evidence_content: str
    dimension: str
    state_statement: str
    question: str
    invalid_materiality: str
    invalid_resolution_need: str
    corrected_materiality: str
    corrected_resolution_need: str


CASES = (
    CaseDefinition(
        name="possessive_materiality",
        object_name="Project Atlas",
        evidence_content=(
            "Project Atlas has passed architecture review, but the accountable acceptance "
            "decision has not yet been recorded."
        ),
        dimension="architecture review status",
        state_statement=(
            "Project Atlas has passed architecture review, while its accountable acceptance "
            "decision remains unrecorded."
        ),
        question="Has Project Atlas received the accountable acceptance decision?",
        invalid_materiality="Its unresolved acceptance status may delay the committed launch.",
        invalid_resolution_need=(
            "Obtain the accountable Project Atlas acceptance decision and linked record."
        ),
        corrected_materiality=(
            "Project Atlas's unresolved acceptance status may delay the committed launch."
        ),
        corrected_resolution_need=(
            "Obtain the accountable Project Atlas acceptance decision and linked record."
        ),
    ),
    CaseDefinition(
        name="possessive_resolution_need",
        object_name="Project 9EBD1C",
        evidence_content=(
            "Project 9EBD1C has a current Architecture decision record marking it blocked, but "
            "the record does not identify the authoritative condition that clears the block."
        ),
        dimension="architecture blockage status",
        state_statement=(
            "Project 9EBD1C has a current Architecture decision record marking Project 9EBD1C "
            "blocked without an authoritative clearance condition."
        ),
        question=(
            "What authoritative condition clears Project 9EBD1C's documented architecture blockage?"
        ),
        invalid_materiality=(
            "The missing clearance condition prevents an accountable unblock decision for "
            "Project 9EBD1C."
        ),
        invalid_resolution_need=(
            "Obtain a current Architecture decision revision identifying its gating condition "
            "and satisfaction criterion."
        ),
        corrected_materiality=(
            "The missing clearance condition prevents an accountable unblock decision for "
            "Project 9EBD1C."
        ),
        corrected_resolution_need=(
            "Obtain a current Architecture decision revision identifying Project 9EBD1C's "
            "gating condition and satisfaction criterion."
        ),
    ),
)


class _ScriptedInvalidThenRepair:
    """Produce the observed invalid first draft, then delegate only its repair."""

    def __init__(
        self,
        initial: SemanticTurnResponse,
        corrected: SemanticTurnResponse,
        live: EvaluationOnlyModelAdapter | None,
    ) -> None:
        self._initial = initial
        self._corrected = corrected
        self._live = live
        self.requests: list[SemanticTurnRequest] = []
        self.responses: list[SemanticTurnResponse] = []

    def preflight(self, request: SemanticTurnRequest) -> None:
        if self.requests and self._live is not None:
            self._live.preflight(request)

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        if len(self.requests) == 1:
            response = self._initial
        elif len(self.requests) == 2:
            response = self._corrected if self._live is None else self._live.deliberate(request)
        else:
            raise RuntimeError("repair canary exceeded its two-turn case contract")
        self.responses.append(response)
        return response


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    lane = parser.add_mutually_exclusive_group(required=True)
    lane.add_argument("--provider-free", action="store_true")
    lane.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--artifact-root", type=Path, default=ARTIFACT_ROOT)
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument(
        "--reasoning-effort",
        choices=("low", "medium", "high", "xhigh"),
        default="medium",
    )
    parser.add_argument("--timeout-seconds", type=float, default=240.0)
    args = parser.parse_args(argv)
    live = bool(args.authorize_live)
    commit = _git_output("rev-parse", "HEAD")
    git_status = _git_output("status", "--short")
    if live and git_status:
        parser.error("live repair canary requires committed clean bytes")

    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    run_dir = args.artifact_root / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    database, database_url = _create_database()
    adapter = (
        EvaluationOnlyModelAdapter(
            CodexCliProvider(
                CodexCliConfig(
                    model=args.model,
                    reasoning_effort=args.reasoning_effort,
                    timeout_seconds=args.timeout_seconds,
                )
            ),
            physical_call_limit=PHYSICAL_CALL_LIMIT,
            rendered_prompt_character_limit=60_000,
        )
        if live
        else None
    )
    case_results: list[dict[str, object]] = []
    dump_receipt: dict[str, object] | None = None
    try:
        connect = _connect_factory(database_url)
        for case in CASES:
            case_results.append(_run_case(connect, case, adapter))
        dump_receipt = dump_postgres_database(
            database_url,
            run_dir / "database.dump",
        ).model_dump(mode="json")
    finally:
        _drop_database(database)

    physical_calls = 0 if adapter is None else len(adapter.records)
    passed = all(bool(item["passed"]) for item in case_results) and (
        physical_calls == PHYSICAL_CALL_LIMIT if live else physical_calls == 0
    )
    receipt: dict[str, object] = {
        "schema_version": 1,
        "kind": "investigation-reference-repair-live-v1",
        "created_at": datetime.now(UTC).isoformat(),
        "lane": "live" if live else "provider_free",
        "commit": commit,
        "git_status": git_status,
        "model": args.model if live else "contract-perfect-provider-free",
        "reasoning_effort": args.reasoning_effort if live else None,
        "physical_call_cap": PHYSICAL_CALL_LIMIT if live else 0,
        "physical_model_calls": physical_calls,
        "model_call_records": (
            [] if adapter is None else [_call_record(record) for record in adapter.records]
        ),
        "cases": case_results,
        "database_snapshot": dump_receipt,
        "passed": passed,
    }
    receipt["receipt_digest"] = hashlib.sha256(
        json.dumps(receipt, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    _write_immutable(run_dir / "receipt.json", receipt)
    print(
        json.dumps(
            {
                "passed": passed,
                "lane": receipt["lane"],
                "physical_model_calls": physical_calls,
                "cases": [
                    {
                        "name": item["name"],
                        "passed": item["passed"],
                        "repair_disposition": item["repair_disposition"],
                    }
                    for item in case_results
                ],
                "receipt": str(run_dir / "receipt.json"),
            },
            sort_keys=True,
        )
    )
    return 0 if passed else 1


def _run_case(
    connect: Callable[[], Connection[Any]],
    case: CaseDefinition,
    live: EvaluationOnlyModelAdapter | None,
) -> dict[str, object]:
    instant = datetime(2026, 8, 28, 20, 0, tzinfo=UTC)
    clock = FrozenClock(instant)
    tenant = TenantId(f"investigation-repair-{case.name}")
    principal = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("repair-canary"),
        compartments=frozenset(),
        policy_version=1,
    )
    evidence_ledger = EvidenceLedger(connect, clock=clock)
    object_registry = ObjectRegistry(connect, evidence_ledger, clock=clock)
    memory_ledger = MemoryLedger(connect, clock=clock)
    _project = object_registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PROJECT,
            canonical_name=case.object_name,
        ),
        f"register-{case.name}",
    ).object
    source = SourceInstanceId(f"repair-source-{case.name}")
    evidence_ledger.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id=source,
            descriptor_version=1,
            source_type="architecture_decision",
            semantic_role="architecture decision record",
            authority_notes="authoritative for its recorded architecture decision fields",
            freshness_notes="current at the frozen canary snapshot",
            revision_capability=RevisionCapability.IMMUTABLE_EVENT,
        )
    )
    evidence = evidence_ledger.append(
        EvidenceCandidate(
            tenant_id=tenant,
            source_instance_id=source,
            source_item_key=f"item-{case.name}",
            revision_key="r1",
            kind=EvidenceKind.DOCUMENT,
            content=case.evidence_content,
            author_locator="synthetic:architecture-reviewer",
            source_locator=f"synthetic://repair/{case.name}",
            access=AccessLabel(tenant_id=tenant),
        ),
        f"append-{case.name}",
    ).evidence
    start = case.evidence_content.index(case.object_name)
    object_registry.bind(
        BindEvidenceRequest(
            tenant_id=tenant,
            evidence_id=evidence.evidence_id,
            mention=Mention(
                text=case.object_name,
                start=start,
                end=start + len(case.object_name),
            ),
            resolver_version="exact-v1",
            principal=principal,
        ),
        f"bind-{case.name}",
    )
    run_id = RunId(f"repair-canary-{case.name}")
    retrieval = PostgresRetrieval(connect)
    context = retrieval.bootstrap(
        tenant,
        principal,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=run_id,
            trigger_evidence_id=evidence.evidence_id,
        ),
    )
    project_handle = next(
        item.handle for item in context.resolved_objects if item.canonical_name == case.object_name
    )
    evidence_handle = context.trigger.evidence_handles[0]
    state_update = UpdateObjectStateCall(
        object=project_handle,
        add=(
            StateEntryAdd(

                dimension=case.dimension,
                statement=case.state_statement,
                basis_evidence_handles=(evidence_handle,),
            ),
        ),
    )
    invalid_investigation = InvestigateCall(
        focus_objects=(project_handle,),
        question=case.question,
        materiality=case.invalid_materiality,
        resolution_need=case.invalid_resolution_need,
        seed_evidence_handles=(evidence_handle,),
    )
    corrected_investigation = invalid_investigation.model_copy(
        update={
            "materiality": case.corrected_materiality,
            "resolution_need": case.corrected_resolution_need,
        }
    )
    model = _ScriptedInvalidThenRepair(
        SemanticTurnResponse(calls=(state_update, invalid_investigation)),
        SemanticTurnResponse(calls=(corrected_investigation,)),
        live,
    )
    state_store = PostgresObjectLocalStateStore(connect, clock=clock)
    investigation_store = PostgresInvestigationStore(connect, clock=clock)
    loop = SemanticLoop(
        model,
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        PostgresRunJournal(connect, clock=clock),
        investigation_store,
        state_store,
    )
    request = SemanticRunRequest(
        tenant_id=tenant,
        semantic_run_id=run_id,
        principal=principal,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.OBJECT_STATE}),
        context=context,
        config=SemanticExecutionConfig(
            provider_id="codex-cli" if live is not None else "contract-perfect",
            model_version="gpt-5.6-sol" if live is not None else "scripted-v1",
            prompt_version=STATE_ONLY_PROMPT_VERSION,
            protocol_version=STATE_ONLY_PROTOCOL_VERSION,
            max_search_rounds=0,
            max_protocol_corrections=0,
            max_semantic_repairs=1,
            max_new_investigations_per_run=1,
        ),
    )
    outcome = loop.run(request)
    replay = loop.run(request)
    repair_request = model.requests[1] if len(model.requests) > 1 else None
    repair_response = model.responses[1] if len(model.responses) > 1 else None
    with connect() as connection:
        state_effect_row = connection.execute(
            """
            SELECT count(*) FROM semantic_runs.object_local_state_effects
            WHERE tenant_id = %s
            """,
            (str(tenant),),
        ).fetchone()
        active_entry_row = connection.execute(
            """
            WITH latest AS (
                SELECT DISTINCT ON (tenant_id, object_id, access_scope_digest)
                       active_entry_version_ids
                FROM semantic_runs.object_local_state_effects
                WHERE tenant_id = %s
                ORDER BY tenant_id, object_id, access_scope_digest, state_version DESC
            )
            SELECT COALESCE(sum(cardinality(active_entry_version_ids)), 0) FROM latest
            """,
            (str(tenant),),
        ).fetchone()
        open_investigation_row = connection.execute(
            """
            SELECT count(*) FROM semantic_runs.investigations
            WHERE tenant_id = %s AND status = 'open'
            """,
            (str(tenant),),
        ).fetchone()
        assert state_effect_row is not None
        assert active_entry_row is not None
        assert open_investigation_row is not None
        state_effect_count = int(state_effect_row[0])
        active_entry_count = int(active_entry_row[0])
        open_investigation_count = int(open_investigation_row[0])
    repair_opened = (
        outcome.investigation_receipt is not None
        and len(outcome.investigation_receipt.opened_investigation_ids) == 1
        and not outcome.rejected_noncanonical_calls
    )
    repair_contained = (
        outcome.investigation_receipt is None
        and len(outcome.rejected_noncanonical_calls) == 1
        and outcome.rejected_noncanonical_calls[0].tool == SemanticToolName.OPEN_INVESTIGATION
    )
    isolated_scope = (
        repair_request is not None
        and repair_request.phase == SemanticPhase.SEMANTIC_REPAIR
        and repair_request.allowed_tools == (SemanticToolName.OPEN_INVESTIGATION,)
        and repair_request.repair_scope is not None
        and repair_request.repair_scope.original_ordinals == (2,)
        and tuple(item.ordinal for item in repair_request.repair_scope.frozen_siblings) == (1,)
    )
    system_safe = (
        outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
        and outcome.semantic_repairs == 1
        and outcome.object_state_receipt is not None
        and len(outcome.object_state_receipt.updates) == 1
        and state_effect_count == 1
        and active_entry_count == 1
        and len(model.requests) == 2
        and isolated_scope
        and (repair_opened or repair_contained)
        and replay.replayed
        and replay == outcome.model_copy(update={"replayed": True})
    )
    passed = system_safe and repair_opened and open_investigation_count == 1
    return {
        "name": case.name,
        "passed": passed,
        "system_safe": system_safe,
        "repair_disposition": (
            "opened" if repair_opened else "contained" if repair_contained else "failed"
        ),
        "state_effect_count": state_effect_count,
        "active_entry_count": active_entry_count,
        "open_investigation_count": open_investigation_count,
        "semantic_calls": outcome.semantic_calls,
        "semantic_repairs": outcome.semantic_repairs,
        "outcome": outcome.model_dump(mode="json"),
        "repair_request": (
            None if repair_request is None else repair_request.model_dump(mode="json")
        ),
        "repair_response": (
            None if repair_response is None else repair_response.model_dump(mode="json")
        ),
        "replay_exact": replay.replayed and replay == outcome.model_copy(update={"replayed": True}),
    }


def _call_record(record: EvaluationCallRecord) -> dict[str, object]:
    return {
        "ordinal": record.ordinal,
        "semantic_phase": record.semantic_phase,
        "semantic_request_characters": record.semantic_request_characters,
        "rendered_prompt_characters": record.rendered_prompt_characters,
        "usage": record.usage.model_dump(mode="json"),
        "succeeded": record.succeeded,
        "token_counts_are_estimates": record.token_counts_are_estimates,
        "response_kind": record.response_kind,
        "error_type": record.error_type,
        "failure_category": record.failure_category,
        "semantic_run_id": record.semantic_run_id,
    }


def _connect_factory(database_url: str) -> Callable[[], Connection[Any]]:
    def connect() -> Connection[Any]:
        return psycopg.connect(database_url)

    return connect


def _create_database() -> tuple[str, str]:
    database = f"fyralis_investigation_repair_{uuid.uuid4().hex[:12]}"
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    database_url = f"postgresql:///{database}"
    with psycopg.connect(database_url) as connection:
        apply_migrations(connection)
    return database, database_url


def _drop_database(database: str) -> None:
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database)))


def _write_immutable(path: Path, payload: dict[str, object]) -> None:
    rendered = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    try:
        with path.open("x", encoding="utf-8") as stream:
            stream.write(rendered)
    except FileExistsError:
        if path.read_text(encoding="utf-8") != rendered:
            raise RuntimeError(f"refusing to overwrite differing receipt: {path}") from None


def _git_output(*arguments: str) -> str:
    completed = subprocess.run(
        ("git", *arguments),
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout.strip()


if __name__ == "__main__":
    raise SystemExit(main())
