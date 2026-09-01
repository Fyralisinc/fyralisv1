"""Run one capped live-model Search-to-cited-Answer canary over disposable PostgreSQL.

The canary sends only open synthetic Evidence to the opt-in Codex CLI provider. It proves one
current-byte interaction shape, not provider selection, model qualification, deployment, or
production operation.
"""

import argparse
import hashlib
import json
import subprocess
import uuid
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg import sql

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
from fyralis.objects import ObjectRegistry
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval, RetrievalBudget
from fyralis.semantic_loop import (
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
FROZEN_AT = datetime(2026, 8, 10, 22, 0, tzinfo=UTC)
PHYSICAL_CALL_LIMIT = 2
QUESTION = "What color is Atlas's rollout lane?"
TARGET_CONTENT = "Deployment Registry entry DR-742: Atlas uses the cobalt lane."
CLUE_CONTENT = (
    "The selected color for the Atlas rollout lane is documented in Deployment Registry entry "
    "DR-742."
)
RUNTIME_FILES = (
    "src/fyralis/providers/codex_cli.py",
    "src/fyralis/retrieval/algebra.py",
    "src/fyralis/retrieval/execution.py",
    "src/fyralis/retrieval/fusion.py",
    "src/fyralis/retrieval/postgres.py",
    "src/fyralis/retrieval/query.py",
    "src/fyralis/semantic_loop/prompts.py",
    "src/fyralis/semantic_loop/runtime.py",
    "src/fyralis/semantic_loop/tools.py",
    "src/fyralis/semantic_loop/types.py",
    "scripts/run_live_retrieval_canary.py",
)


class RecordingProvider:
    def __init__(self, delegate: CodexCliProvider) -> None:
        self._delegate = delegate
        self.requests: list[SemanticTurnRequest] = []
        self.attempts: list[dict[str, object]] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        if len(self.requests) >= PHYSICAL_CALL_LIMIT:
            raise RuntimeError("live Retrieval canary exceeded its physical call limit")
        self.requests.append(request)
        attempt: dict[str, object] = {
            "ordinal": len(self.requests),
            "phase": request.phase.value,
            "remaining_search_rounds": request.remaining_search_rounds,
            "prior_search_count": len(request.search_results),
            "prior_result_counts": [item.result_count for item in request.search_results],
        }
        try:
            response = self._delegate.deliberate(request)
        except Exception as error:
            attempt.update({"error_type": type(error).__name__, "error": str(error)})
            self.attempts.append(attempt)
            raise
        search_calls = tuple(call for call in response.calls if call.tool == "search_memory")
        if search_calls:
            attempt.update(
                {
                    "response": "search",
                    "questions": list(search_calls[0].questions),
                }
            )
        else:
            attempt["response"] = (
                "answer" if any(call.tool == "answer" for call in response.calls) else "other_calls"
            )
        self.attempts.append(attempt)
        return response


def _append(
    ledger: EvidenceLedger,
    tenant: TenantId,
    source: SourceInstanceId,
    *,
    item: str,
    content: str,
) -> str:
    evidence = ledger.append(
        EvidenceCandidate(
            tenant_id=tenant,
            source_instance_id=source,
            source_item_key=item,
            revision_key="r1",
            kind=EvidenceKind.TICKET,
            content=content,
            source_locator=f"synthetic://live-retrieval/{source}/{item}",
            access=AccessLabel(tenant_id=tenant),
        ),
        f"live-retrieval-{source}-{item}",
    ).evidence
    return str(evidence.evidence_id)


def _register_source(
    ledger: EvidenceLedger,
    tenant: TenantId,
    source: SourceInstanceId,
    role: str,
) -> None:
    ledger.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id=source,
            descriptor_version=1,
            source_type="open_synthetic_record",
            semantic_role=role,
            authority_notes="Authoritative only within this open synthetic canary.",
            freshness_notes="Frozen at the canary timestamp.",
            revision_capability=RevisionCapability.IMMUTABLE_EVENT,
        )
    )


def _run_canary(
    provider: RecordingProvider,
    config: SemanticExecutionConfig,
) -> dict[str, object]:
    database = f"fyralis_live_retrieval_{uuid.uuid4().hex[:12]}"
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    database_url = f"postgresql:///{database}"
    try:
        with psycopg.connect(database_url) as connection:
            apply_migrations(connection)

        def connect() -> psycopg.Connection[tuple[object, ...]]:
            return psycopg.connect(database_url)

        tenant = TenantId("open-synthetic-live-retrieval")
        principal = PrincipalContext(
            tenant_id=tenant,
            principal_id=PrincipalId("live-retrieval-canary"),
            policy_version=1,
        )
        clock = FrozenClock(FROZEN_AT)
        evidence = EvidenceLedger(connect, clock=clock)
        target_source = SourceInstanceId("deployment-registry")
        clue_source = SourceInstanceId("release-notes")
        _register_source(evidence, tenant, target_source, "Atlas deployment-lane registry")
        _register_source(evidence, tenant, clue_source, "Atlas release-note pointers")
        target_id = _append(
            evidence,
            tenant,
            target_source,
            item="dr-742",
            content=TARGET_CONTENT,
        )
        _append(
            evidence,
            tenant,
            clue_source,
            item="atlas-lane-pointer",
            content=CLUE_CONTENT,
        )
        retrieval = PostgresRetrieval(connect)
        context = retrieval.bootstrap(
            tenant,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.ANSWER,
                scope_id=RunId("live-retrieval-search-answer"),
                question=QUESTION,
                budget=RetrievalBudget(max_results=1),
            ),
        )
        initial_contents = tuple(item.content for item in context.visible_evidence)
        if initial_contents != (CLUE_CONTENT,) or TARGET_CONTENT in initial_contents:
            raise AssertionError("initial context did not preserve the intended Retrieval gap")

        objects = ObjectRegistry(connect, evidence, clock=clock)
        memory = MemoryLedger(connect, clock=clock)
        outcome = SemanticLoop(
            provider,
            retrieval,
            retrieval,
            TrustedAdmission(evidence, objects),
            memory,
            PostgresRunJournal(connect, clock=clock),
        ).run(
            SemanticRunRequest(
                tenant_id=tenant,
                semantic_run_id=context.snapshot.scope_id,
                principal=principal,
                mode=RunMode.QUESTION,
                capabilities=frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
                context=context,
                config=config,
            )
        )
        if outcome.disposition != SemanticDisposition.ANSWERED or outcome.answer is None:
            raise AssertionError(
                f"live model did not complete a cited Answer: {outcome.model_dump(mode='json')}"
            )
        if (outcome.semantic_calls, outcome.searches, outcome.repairs) != (2, 1, 0):
            raise AssertionError("live model did not use exactly one Search followed by one Answer")
        answer_text = " ".join(segment.text for segment in outcome.answer.segments)
        if "cobalt" not in answer_text.casefold():
            raise AssertionError("live Answer did not recover the hidden cobalt value")
        target_handle = next(
            item.handle
            for item in provider.requests[1].search_results[0].results.visible_evidence
            if item.content == TARGET_CONTENT
        )
        citations = {
            handle for segment in outcome.answer.segments for handle in segment.citation_handles
        }
        if target_handle not in citations:
            raise AssertionError("live Answer did not cite the newly retrieved target Evidence")
        if target_handle in {item.handle for item in context.visible_evidence}:
            raise AssertionError("target Evidence was already present before live Search")
        if memory.current(tenant, principal):
            raise AssertionError("question-mode canary mutated Memory")
        return {
            "question": QUESTION,
            "target_evidence_id": target_id,
            "initial_context_contents": list(initial_contents),
            "outcome": outcome.model_dump(mode="json", exclude_none=True),
            "new_target_cited": True,
            "memory_unchanged": True,
        }
    finally:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as cleanup:
            cleanup.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database))
            )


def _runtime_digest() -> str:
    digest = hashlib.sha256()
    for relative in RUNTIME_FILES:
        digest.update(relative.encode())
        digest.update(b"\0")
        digest.update((ROOT / relative).read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _git_head() -> str:
    return subprocess.run(
        ("git", "rev-parse", "HEAD"),
        cwd=ROOT,
        capture_output=True,
        check=True,
        text=True,
    ).stdout.strip()


def _parse_args(argv: Iterable[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument(
        "--reasoning-effort",
        choices=("low", "medium", "high", "xhigh"),
        default="medium",
    )
    parser.add_argument("--timeout-seconds", type=float, default=120.0)
    args = parser.parse_args(argv)
    if not args.authorize_live:
        parser.error("live Retrieval canary requires --authorize-live")
    if args.output.exists():
        parser.error(f"refusing to overwrite existing receipt: {args.output}")
    return args


def main(argv: Iterable[str] | None = None) -> int:
    args = _parse_args(argv)
    started_at = datetime.now(UTC)
    model_config = CodexCliConfig(
        model=args.model,
        reasoning_effort=args.reasoning_effort,
        timeout_seconds=args.timeout_seconds,
    )
    provider = RecordingProvider(CodexCliProvider(model_config))
    execution_config = SemanticExecutionConfig(
        provider_id="codex-cli-live-retrieval-canary",
        model_version=model_config.model,
        max_search_rounds=1,
        max_protocol_corrections=1,
        max_semantic_repairs=1,
    )
    receipt: dict[str, object] = {
        "kind": "open_synthetic_live_retrieval_semantic_loop_canary",
        "claim_boundary": (
            "One capped current-byte Search-to-cited-Answer interaction over disposable canonical "
            "PostgreSQL. This is not provider selection, model qualification, deployment, or "
            "production evidence."
        ),
        "started_at": started_at.isoformat(),
        "git_head": _git_head(),
        "runtime_tree_digest": _runtime_digest(),
        "model": model_config.model,
        "reasoning_effort": model_config.reasoning_effort,
        "physical_call_limit": PHYSICAL_CALL_LIMIT,
        "execution_config": execution_config.model_dump(mode="json"),
    }
    passed = False
    try:
        receipt["result"] = _run_canary(provider, execution_config)
        passed = True
    except Exception as error:
        receipt.update({"error_type": type(error).__name__, "error": str(error)})
    receipt.update(
        {
            "finished_at": datetime.now(UTC).isoformat(),
            "physical_calls": len(provider.requests),
            "provider_attempts": provider.attempts,
            "passed": passed,
        }
    )
    output = args.output if args.output.is_absolute() else ROOT / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
