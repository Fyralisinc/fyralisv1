"""Run a bounded disposable PostgreSQL core-loop assay with a selected provider.

The scripted lane proves the harness before any external call. The Codex CLI lane is opt-in and
uses open synthetic Evidence only. Neither lane selects a provider in application composition or
claims formal model qualification, deployment, or production operation.
"""

import argparse
import hashlib
import json
import subprocess
import time
import uuid
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

import psycopg
from psycopg import sql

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
    SourceInstanceId,
    TenantId,
)
from fyralis.memory import MemoryLedger, Proposition
from fyralis.objects import (
    BindEvidenceRequest,
    Mention,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
)
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import (
    PostgresRunJournal,
    RememberCall,
    ReplaceCall,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticTurnRequest,
    SemanticTurnResponse,
    TrustedAdmission,
)
from fyralis.semantic_loop.payload import turn_request_digest
from fyralis.workflows import (
    AssimilationStatus,
    AssimilationWorker,
    PostgresAssimilationJobs,
    PostgresReconciliationStore,
    ReconciliationImpactSelector,
    ReconciliationStatus,
    ReconciliationTargetStatus,
    ReconciliationWorker,
)
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]
PHYSICAL_CALL_LIMIT = 6
FROZEN_AT = datetime(2026, 8, 10, 21, 0, tzinfo=UTC)
INITIAL_CONTENT = (
    "The authoritative Atlas launch approval record states that Atlas launch is approved for "
    "August 9, 2026."
)
REVISED_CONTENT = (
    "The superseding authoritative Atlas launch approval record states that Atlas launch is "
    "approved for August 16, 2026. This revision replaces the August 9, 2026 approval date."
)


class SemanticProvider(Protocol):
    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse: ...


class CanaryFailure(RuntimeError):
    """A bounded assay invariant did not hold."""


class PreflightProvider:
    """Contract-perfect behavior for proving this exact assay without an external call."""

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        trigger = request.context.trigger.evidence_handle
        if trigger is None:
            raise CanaryFailure("preflight context lacks trigger Evidence")
        if request.mode == RunMode.ASSIMILATE:
            return _finalize(
                RememberCall(
                    statement=f"Atlas launch is approved for August 9, 2026. ⟦{trigger.token}⟧"
                )
            )
        targets = request.context.directly_affected_propositions
        if len(targets) != 1:
            raise CanaryFailure("preflight reconciliation lacks one direct target")
        return _finalize(
            ReplaceCall(
                target=targets[0].handle,
                statement=f"Atlas launch is approved for August 16, 2026. ⟦{trigger.token}⟧",
            )
        )


def _finalize(*actions: object) -> SemanticTurnResponse:
    return SemanticTurnResponse.model_validate({"calls": actions})


class RecordingProvider:
    """Enforce the physical-call cap and retain strict request/response receipts."""

    def __init__(self, delegate: SemanticProvider, call_limit: int) -> None:
        self._delegate = delegate
        self._call_limit = call_limit
        self.attempts: list[dict[str, object]] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        if len(self.attempts) >= self._call_limit:
            raise CanaryFailure("physical provider-call limit exhausted")
        attempt: dict[str, object] = {
            "ordinal": len(self.attempts) + 1,
            "mode": request.mode.value,
            "request_digest": turn_request_digest(request),
            "phase": request.phase.value,
            "remaining_search_rounds": request.remaining_search_rounds,
            "mutable_proposition_handles": len(request.mutable_proposition_handles),
            "issued_evidence_handles": [
                str(item.handle) for item in request.context.visible_evidence
            ],
            "issued_direct_target_handles": [
                str(item.handle) for item in request.context.directly_affected_propositions
            ],
        }
        self.attempts.append(attempt)
        started = time.monotonic()
        try:
            response = self._delegate.deliberate(request)
        except Exception as error:
            attempt.update(
                {
                    "duration_seconds": round(time.monotonic() - started, 3),
                    "transport_passed": False,
                    "error_type": type(error).__name__,
                    "error": str(error),
                }
            )
            raise
        attempt.update(
            {
                "duration_seconds": round(time.monotonic() - started, 3),
                "transport_passed": True,
                "response_kind": _response_kind(response),
                "response": response.model_dump(mode="json", exclude_none=True),
            }
        )
        return response


def _response_kind(response: SemanticTurnResponse) -> str:
    tools = tuple(call.tool for call in response.calls)
    if tools == ("search_memory",):
        return "search"
    memory_tools = tuple(
        tool for tool in tools if tool in {"remember", "replace", "same_as", "retire"}
    )
    if memory_tools:
        return "+".join(memory_tools)
    for name in ("no_change", "abstain", "answer"):
        if name in tools:
            return name
    raise CanaryFailure("validated provider response has no selected shape")


def _append_bound(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    tenant: TenantId,
    source: SourceInstanceId,
    principal: PrincipalContext,
    *,
    revision: str,
    order: int,
    content: str,
    predecessor: str | None = None,
) -> Evidence:
    evidence = ledger.append(
        EvidenceCandidate(
            tenant_id=tenant,
            source_instance_id=source,
            source_item_key="atlas-launch-approval",
            revision_key=revision,
            predecessor_revision_key=predecessor,
            revision_order=order,
            kind=EvidenceKind.TICKET,
            content=content,
            source_locator=f"synthetic://live-core-loop/atlas-launch-approval/{revision}",
            access=AccessLabel(tenant_id=tenant),
        ),
        f"live-core-loop-append-{revision}",
    ).evidence
    start = content.index("Atlas")
    registry.bind(
        BindEvidenceRequest(
            tenant_id=tenant,
            evidence_id=evidence.evidence_id,
            mention=Mention(text="Atlas", start=start, end=start + len("Atlas")),
            resolver_version="exact-v1",
            principal=principal,
        ),
        f"live-core-loop-bind-{revision}",
    )
    return evidence


def _proposition_receipt(proposition: Proposition) -> dict[str, object]:
    return proposition.model_dump(mode="json")


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise CanaryFailure(message)


def _runtime_digest() -> str:
    hasher = hashlib.sha256()
    roots = (ROOT / "src", ROOT / "migrations")
    files: list[Path] = [ROOT / "pyproject.toml", ROOT / "uv.lock", Path(__file__).resolve()]
    for root in roots:
        files.extend(path for path in root.rglob("*") if path.is_file())
    for path in sorted(files, key=lambda item: item.relative_to(ROOT).as_posix()):
        relative = path.relative_to(ROOT).as_posix()
        if "__pycache__" in path.parts or path.suffix == ".pyc":
            continue
        hasher.update(relative.encode("utf-8"))
        hasher.update(b"\0")
        hasher.update(path.read_bytes())
        hasher.update(b"\0")
    return hasher.hexdigest()


def _git_head() -> str:
    completed = subprocess.run(
        ("git", "rev-parse", "HEAD"),
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
        timeout=10,
    )
    return completed.stdout.strip() if completed.returncode == 0 else "unavailable"


def _cli_version(executable: str) -> str:
    completed = subprocess.run(
        (executable, "--version"),
        capture_output=True,
        check=False,
        text=True,
        timeout=10,
    )
    return completed.stdout.strip() if completed.returncode == 0 else "unavailable"


def _write_receipt(path: Path, receipt: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")


def _run_assay(
    provider: RecordingProvider,
    execution_config: SemanticExecutionConfig,
) -> dict[str, object]:
    database = f"fyralis_live_core_{uuid.uuid4().hex[:12]}"
    try:
        admin = psycopg.connect("postgresql:///postgres", autocommit=True)
    except psycopg.OperationalError as error:
        raise CanaryFailure(
            "core-loop assay requires a reachable local PostgreSQL server"
        ) from error
    with admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    database_url = f"postgresql:///{database}"
    try:
        with psycopg.connect(database_url) as connection:
            apply_migrations(connection)

        def connect() -> psycopg.Connection[tuple[object, ...]]:
            return psycopg.connect(database_url)

        tenant = TenantId("open-synthetic-live-core-loop")
        principal = PrincipalContext(
            tenant_id=tenant,
            principal_id=PrincipalId("live-core-loop-worker"),
            policy_version=1,
        )
        clock = FrozenClock(FROZEN_AT)
        evidence_ledger = EvidenceLedger(connect, clock=clock)
        source = SourceInstanceId("open-synthetic-atlas-approval")
        evidence_ledger.register_source(
            SourceDescriptor(
                tenant_id=tenant,
                source_instance_id=source,
                descriptor_version=1,
                source_type="synthetic_authoritative_record",
                semantic_role="current Atlas launch approval date",
                authority_notes=(
                    "Authoritative for the approved Atlas launch date. A later total-order "
                    "revision supersedes the earlier date claim."
                ),
                freshness_notes="Frozen open-synthetic core-loop assay.",
                revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            )
        )
        objects = ObjectRegistry(connect, evidence_ledger, clock=clock)
        atlas = objects.register(
            RegisterObjectRequest(
                tenant_id=tenant,
                kind=ObjectKind.PROJECT,
                canonical_name="Atlas",
            ),
            "live-core-loop-register-atlas",
        ).object
        retrieval = PostgresRetrieval(connect)
        memory = MemoryLedger(connect, clock=clock)
        journal = PostgresRunJournal(connect, clock=clock)
        loop = SemanticLoop(
            provider,
            retrieval,
            retrieval,
            TrustedAdmission(evidence_ledger, objects),
            memory,
            journal,
        )

        initial = _append_bound(
            evidence_ledger,
            objects,
            tenant,
            source,
            principal,
            revision="r1",
            order=1,
            content=INITIAL_CONTENT,
        )
        _require(
            evidence_ledger.get(tenant, initial.evidence_id, principal) == initial,
            "initial Evidence was not durable before semantic formation",
        )
        assimilation = AssimilationWorker(
            evidence_ledger,
            retrieval,
            loop,
            PostgresAssimilationJobs(connect, clock=clock),
            config=execution_config,
            clock=clock,
            max_attempts=1,
        )
        assimilation_results = assimilation.run_once(
            tenant,
            principal,
            "live-core-loop-assimilation",
            limit=1,
        )
        _require(len(assimilation_results) == 1, "initial Evidence did not produce one job")
        assimilation_result = assimilation_results[0]
        _require(
            assimilation_result.job.status == AssimilationStatus.COMPLETE,
            "initial assimilation did not complete",
        )
        initial_outcome = assimilation_result.job.terminal_outcome
        _require(initial_outcome is not None, "initial assimilation lacks a terminal outcome")
        _require(
            initial_outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES,
            "initial assimilation did not produce a governed Memory write",
        )
        formed = memory.current(tenant, principal)
        _require(len(formed) == 1, "initial assimilation did not form exactly one Proposition")
        original = formed[0]
        _require(
            original.basis_evidence_ids == frozenset({initial.evidence_id}),
            "initial Proposition is not grounded only in the initial Evidence",
        )
        _require(
            original.object_ids == frozenset({atlas.object_id}),
            "initial Proposition is not grounded to Atlas",
        )
        _require(
            "August 9, 2026" in original.meaning and "August 16, 2026" not in original.meaning,
            "initial Proposition does not preserve the approved August 9 date",
        )

        revised = _append_bound(
            evidence_ledger,
            objects,
            tenant,
            source,
            principal,
            revision="r2",
            predecessor="r1",
            order=2,
            content=REVISED_CONTENT,
        )
        _require(
            evidence_ledger.get(tenant, revised.evidence_id, principal) == revised,
            "revised Evidence was not durable before semantic reconciliation",
        )
        reconciliation_store = PostgresReconciliationStore(
            connect,
            evidence_ledger,
            memory,
            objects,
            clock=clock,
        )
        reconciliation = ReconciliationWorker(
            evidence_ledger,
            objects,
            evidence_ledger,
            objects,
            ReconciliationImpactSelector(memory),
            retrieval,
            loop,
            reconciliation_store,
            config=execution_config,
            clock=clock,
            max_attempts=1,
        )
        scope = reconciliation.route_evidence_once(
            tenant,
            principal,
            "live-core-loop-reconciliation-router",
        )
        _require(scope is not None, "revised Evidence did not schedule reconciliation")
        _require(scope.status == ReconciliationStatus.PENDING, "reconciliation was not pending")
        _require(len(scope.targets) == 1, "reconciliation did not identify exactly one target")
        _require(
            scope.targets[0].proposition_id == original.proposition_id,
            "reconciliation did not target the formed Proposition",
        )
        reconciliation_results = reconciliation.work_once(
            tenant,
            principal,
            "live-core-loop-reconciliation-worker",
            limit=1,
        )
        _require(len(reconciliation_results) == 1, "reconciliation did not process one target")
        reconciliation_result = reconciliation_results[0]
        _require(
            reconciliation_result.scope.status == ReconciliationStatus.COMPLETE,
            "reconciliation scope did not complete",
        )
        target = reconciliation_result.target
        _require(target is not None, "reconciliation result lacks its exact target")
        _require(
            target.status == ReconciliationTargetStatus.SETTLED,
            "reconciliation target did not settle",
        )
        _require(target.last_outcome is not None, "reconciliation target lacks an outcome")
        _require(
            target.last_outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES,
            "reconciliation did not produce a governed Memory write",
        )

        current = memory.current(tenant, principal)
        _require(len(current) == 1, "correction did not leave exactly one current Proposition")
        corrected = current[0]
        _require(
            corrected.proposition_id != original.proposition_id,
            "correction did not create an immutable successor",
        )
        _require(
            corrected.basis_evidence_ids == frozenset({revised.evidence_id}),
            "corrected Proposition is not grounded only in revised Evidence",
        )
        _require(
            corrected.object_ids == frozenset({atlas.object_id}),
            "corrected Proposition is not grounded to Atlas",
        )
        _require(
            "August 16, 2026" in corrected.meaning,
            "corrected Proposition does not preserve the approved August 16 date",
        )
        history = memory.history(tenant, original.proposition_id, principal).propositions
        _require(len(history) == 2, "correction did not retain a two-Proposition history")
        _require(sum(item.is_current for item in history) == 1, "history has invalid currentness")
        prior = next(item for item in history if item.proposition_id == original.proposition_id)
        _require(
            prior.superseded_by == corrected.proposition_id and not prior.is_current,
            "initial Proposition was not permanently superseded by the correction",
        )
        _require(
            reconciliation_store.coverage_for_scope(
                tenant,
                reconciliation_result.scope.scope_id,
                principal,
            ).complete,
            "reconciliation coverage remained incomplete after settlement",
        )
        return {
            "signals": [
                {
                    "revision": "r1",
                    "content": INITIAL_CONTENT,
                    "evidence_id": str(initial.evidence_id),
                },
                {
                    "revision": "r2",
                    "content": REVISED_CONTENT,
                    "evidence_id": str(revised.evidence_id),
                },
            ],
            "formation": {
                "workflow_status": assimilation_result.job.status.value,
                "semantic_outcome": initial_outcome.model_dump(mode="json", exclude_none=True),
                "proposition": _proposition_receipt(original),
            },
            "correction": {
                "scope_status": reconciliation_result.scope.status.value,
                "target_status": target.status.value,
                "semantic_outcome": target.last_outcome.model_dump(mode="json", exclude_none=True),
                "current_proposition": _proposition_receipt(corrected),
                "history": [_proposition_receipt(item) for item in history],
            },
            "assertions": {
                "evidence_durable_before_each_semantic_run": True,
                "formation_admitted_through_trusted_path": True,
                "correction_target_was_exact": True,
                "revised_evidence_became_successor_basis": True,
                "one_current_proposition": True,
                "immutable_history_preserved": True,
                "reconciliation_coverage_complete": True,
            },
        }
    finally:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as cleanup:
            cleanup.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database))
            )


def _model_config(args: argparse.Namespace) -> CodexCliConfig:
    return CodexCliConfig(
        model=args.model,
        reasoning_effort=args.reasoning_effort,
        timeout_seconds=args.timeout_seconds,
    )


def _parse_args(argv: Iterable[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--provider",
        choices=("scripted", "codex-cli"),
        default="scripted",
        help="Use scripted for provider-free preflight; codex-cli requires explicit authorization.",
    )
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument("--reasoning-effort", default="medium")
    parser.add_argument("--timeout-seconds", type=float, default=120.0)
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error(f"refusing to overwrite existing receipt: {args.output}")
    if args.provider == "codex-cli" and not args.authorize_live:
        parser.error("--provider codex-cli requires --authorize-live")
    if args.provider == "scripted" and args.authorize_live:
        parser.error("--authorize-live is valid only with --provider codex-cli")
    return args


def main(argv: Iterable[str] | None = None) -> int:
    args = _parse_args(argv)
    started_at = datetime.now(UTC)
    runtime_digest = _runtime_digest()
    cli_config = _model_config(args)
    delegate: SemanticProvider = (
        CodexCliProvider(cli_config) if args.provider == "codex-cli" else PreflightProvider()
    )
    provider = RecordingProvider(delegate, PHYSICAL_CALL_LIMIT)
    execution_config = SemanticExecutionConfig(
        provider_id=args.provider,
        model_version=(cli_config.model if args.provider == "codex-cli" else "scripted-v1"),
        max_search_rounds=0,
        max_protocol_corrections=1,
        max_semantic_repairs=1,
    )
    receipt: dict[str, object] = {
        "kind": "disposable_open_synthetic_core_loop_assay",
        "claim_boundary": (
            "One formation and one correction through real workflow orchestration, Trusted "
            "Admission and disposable canonical PostgreSQL ledgers. This is an early diagnostic, "
            "not I11 model qualification, application provider selection, deployment, production "
            "admission, or a semantic-quality benchmark."
        ),
        "provider": args.provider,
        "started_at": started_at.isoformat(),
        "git_head": _git_head(),
        "runtime_tree_digest": runtime_digest,
        "codex_cli_version": _cli_version(cli_config.executable),
        "model": cli_config.model if args.provider == "codex-cli" else "scripted-v1",
        "reasoning_effort": (
            cli_config.reasoning_effort if args.provider == "codex-cli" else "not_applicable"
        ),
        "physical_call_limit": PHYSICAL_CALL_LIMIT,
        "transport_retries": 0,
        "execution_config": execution_config.model_dump(mode="json"),
    }
    passed = False
    try:
        receipt["result"] = _run_assay(provider, execution_config)
        passed = True
    except Exception as error:
        receipt["error_type"] = type(error).__name__
        receipt["error"] = str(error)
    receipt.update(
        {
            "finished_at": datetime.now(UTC).isoformat(),
            "duration_seconds": round((datetime.now(UTC) - started_at).total_seconds(), 3),
            "physical_calls": len(provider.attempts),
            "provider_attempts": provider.attempts,
            "passed": passed,
        }
    )
    _write_receipt(args.output, receipt)
    print(json.dumps(receipt, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
