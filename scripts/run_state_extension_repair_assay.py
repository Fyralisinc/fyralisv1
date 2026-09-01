#!/usr/bin/env python3
"""Repeat the exact B58C12 predecessor-support repair boundary."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fyralis.foundation import HandleKind, RunHandle, RunId, TenantId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.retrieval import (
    BootstrapMode,
    BudgetReport,
    ContextBundle,
    ContextEvidence,
    ContextObject,
    ContextSource,
    ContextTrigger,
    CoverageLimitations,
    ReconciliationCoverage,
    RetrievalSnapshot,
)
from fyralis.semantic_loop import (
    ObjectLocalStateContext,
    ObjectLocalStateEntryContext,
    ObjectLocalStateEntryHandle,
    ObjectLocalStateLifecycle,
    ObjectLocalStateRevisionSupportMode,
    RunCapability,
    RunMode,
    SemanticIssue,
    SemanticPhase,
    SemanticRepairScope,
    SemanticToolName,
    SemanticTurnRequest,
    SemanticTurnResponse,
    StateEntryRevision,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.prompts import (
    STATE_ONLY_PROMPT_VERSION,
    STATE_ONLY_PROTOCOL_VERSION,
    trusted_instructions,
)
from fyralis.semantic_loop.types import FrozenSemanticCall

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_ROOT = ROOT / "artifacts" / "evaluation" / "state-extension-repair-v1"
CASE_ID = "B58C12-batch-21-30"


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    lane = parser.add_mutually_exclusive_group(required=True)
    lane.add_argument("--provider-free", action="store_true")
    lane.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--repetitions", type=int, default=10)
    parser.add_argument("--call-limit", type=int, default=0)
    parser.add_argument("--artifact-root", type=Path, default=ARTIFACT_ROOT)
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument(
        "--reasoning-effort",
        choices=("low", "medium", "high", "xhigh"),
        default="high",
    )
    parser.add_argument("--timeout-seconds", type=float, default=240.0)
    args = parser.parse_args(argv)
    if args.repetitions <= 0:
        parser.error("--repetitions must be positive")
    live = bool(args.authorize_live)
    if live and args.call_limit < args.repetitions:
        parser.error("--call-limit must cover every planned live call")
    if live and _git_output("status", "--short"):
        parser.error("live repair qualification requires committed clean bytes")

    request, expected = _case_request()
    provider = CodexCliProvider(
        CodexCliConfig(
            model=args.model,
            reasoning_effort=args.reasoning_effort,
            timeout_seconds=args.timeout_seconds,
        )
    )
    prompt = provider.render_prompt(request)
    attempts: list[dict[str, Any]] = []
    for repetition in range(1, args.repetitions + 1):
        started_at = datetime.now(UTC)
        try:
            response = provider.deliberate(request) if live else expected
        except Exception as error:
            attempts.append(
                {
                    "repetition": repetition,
                    "started_at": started_at.isoformat(),
                    "succeeded": False,
                    "passed": False,
                    "error_type": type(error).__name__,
                    "error_message": str(error),
                    "failure_category": getattr(error, "failure_category", None),
                }
            )
            continue
        passed = response == expected
        attempts.append(
            {
                "repetition": repetition,
                "started_at": started_at.isoformat(),
                "succeeded": True,
                "passed": passed,
                "response": response.model_dump(mode="json"),
                "errors": [] if passed else ["repair_changed_more_than_support_mode"],
            }
        )

    passed = len(attempts) == args.repetitions and all(item["passed"] for item in attempts)
    payload = {
        "kind": "state-extension-repair-v1",
        "case_id": CASE_ID,
        "created_at": datetime.now(UTC).isoformat(),
        "lane": "live" if live else "provider_free",
        "commit": _git_output("rev-parse", "HEAD"),
        "git_status": _git_output("status", "--short"),
        "prompt_version": STATE_ONLY_PROMPT_VERSION,
        "protocol_version": STATE_ONLY_PROTOCOL_VERSION,
        "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
        "rendered_prompt_characters": len(prompt),
        "repetitions": args.repetitions,
        "call_limit": args.call_limit if live else 0,
        "model": args.model if live else "contract-perfect-provider-free",
        "reasoning_effort": args.reasoning_effort if live else None,
        "request": request.model_dump(mode="json"),
        "expected_response": expected.model_dump(mode="json"),
        "attempts": attempts,
        "passed": passed,
    }
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    destination = args.artifact_root / "runs" / run_id
    destination.mkdir(parents=True, exist_ok=False)
    receipt = destination / "receipt.json"
    receipt.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "passed": passed,
                "lane": payload["lane"],
                "attempts": len(attempts),
                "successful": sum(bool(item["passed"]) for item in attempts),
                "receipt": str(receipt),
            },
            sort_keys=True,
        )
    )
    return 0 if passed else 1


def _case_request() -> tuple[SemanticTurnRequest, SemanticTurnResponse]:
    frozen_at = datetime(2022, 1, 2, 2, 3, tzinfo=UTC)
    project = _handle(HandleKind.OBJECT, "project-b58c12")
    maya = _handle(HandleKind.OBJECT, "maya-diaz")
    jordan = _handle(HandleKind.OBJECT, "jordan-torres")
    prior = _handle(HandleKind.EVIDENCE, "maya-email")
    current = _handle(HandleKind.EVIDENCE, "newsroom-update")
    email_source = _handle(HandleKind.SOURCE_INSTANCE, "executive-email")
    newsroom_source = _handle(HandleKind.SOURCE_INSTANCE, "press-room")
    entry = ObjectLocalStateEntryHandle(token="olste_b58c12_execution_status")
    original = UpdateObjectStateCall(
        object=project,
        revise=(
            StateEntryRevision(
                entry=entry,
                support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                statement=(
                    "A corporate-newsroom operating update by Jordan Torres describes Project "
                    "B58C12 as blocked, with the tentative owner and unresolved follow-up from "
                    "Maya Diaz's email not resolved by that public update."
                ),
                basis_evidence_handles=(current,),
            ),
        ),
    )
    repaired = original.model_copy(
        update={
            "revise": (
                original.revise[0].model_copy(
                    update={"support_mode": ObjectLocalStateRevisionSupportMode.EXTEND}
                ),
            )
        }
    )
    code = f"call_6:object_state_revision_requires_extend[{maya.token}]"
    allowed_tools = (SemanticToolName.UPDATE_OBJECT_STATE,)
    snapshot = RetrievalSnapshot(
        scope_id=RunId("state-extension-repair-b58c12"),
        frozen_at=frozen_at,
        evidence_cutoff_sequence=30,
        semantic_cutoff_version=0,
        object_cutoff_version=3,
        binding_cutoff_sequence=6,
        access_policy_version=1,
        access_scope_digest="0" * 64,
    )
    context = ContextBundle(
        tenant_id=TenantId("state-extension-repair-v1"),
        mode=BootstrapMode.ASSIMILATION,
        snapshot=snapshot,
        trigger=ContextTrigger(mode=BootstrapMode.ASSIMILATION, evidence_handles=(current,)),
        resolved_objects=(
            ContextObject(handle=project, kind="project", canonical_name="Project B58C12"),
            ContextObject(handle=maya, kind="person", canonical_name="Maya Diaz"),
            ContextObject(handle=jordan, kind="person", canonical_name="Jordan Torres"),
        ),
        source_context=(
            ContextSource(
                handle=email_source,
                source_type="executive_email",
                semantic_role="internal communication",
                authority_notes="authoritative only for the sender's attributed report",
                freshness_notes="preserve unresolved and tentative qualifiers",
                descriptor_version=1,
            ),
            ContextSource(
                handle=newsroom_source,
                source_type="press_room",
                semantic_role="public communication",
                authority_notes="narrower than internal plans and may omit privileged context",
                freshness_notes="current public report",
                descriptor_version=1,
            ),
        ),
        current_propositions=(),
        historical_predecessors=(),
        directly_affected_propositions=(),
        counterevidence_candidates=(),
        visible_evidence=(
            ContextEvidence(
                handle=prior,
                content=(
                    "[Microsoft 365 Outlook/executive_email] Maya Diaz reports Project B58C12 "
                    "as queued; the thread records a tentative owner and an unresolved follow-up."
                ),
                source_handle=email_source,
                source_locator="outlook://routine-executive_email-000006",
                recorded_at=datetime(2022, 1, 1, 9, 44, tzinfo=UTC),
                bound_object_handles=(project, maya),
            ),
            ContextEvidence(
                handle=current,
                content=(
                    "[Corporate newsroom/press_room] Jordan Torres reports Project B58C12 as "
                    "blocked. The public statement is narrower than internal plans and omits "
                    "privileged context."
                ),
                source_handle=newsroom_source,
                source_locator="newsroom://routine-press_room-000020",
                recorded_at=datetime(2022, 1, 1, 20, 18, tzinfo=UTC),
                bound_object_handles=(project, jordan),
            ),
        ),
        unsettled_reconciliation_coverage=ReconciliationCoverage(
            note="No Proposition reconciliation is pending."
        ),
        retrieval_coverage=CoverageLimitations(
            searched_sources=(),
            evidence_cutoff_sequence=30,
            semantic_cutoff_version=0,
            object_cutoff_version=3,
            binding_cutoff_sequence=6,
            access_policy_version=1,
            access_scope_digest="0" * 64,
        ),
        budget_report=BudgetReport(
            max_results=20,
            max_characters=20_000,
            consumed_results=2,
            consumed_characters=320,
        ),
        why_retrieved=(),
    )
    scope = SemanticRepairScope(
        original_ordinals=(6,),
        invalid_calls=(original,),
        issues=(SemanticIssue(code=code),),
        frozen_siblings=tuple(
            FrozenSemanticCall(
                ordinal=ordinal,
                tool=SemanticToolName.UPDATE_OBJECT_STATE,
                call_digest=hashlib.sha256(f"frozen-sibling-{ordinal}".encode()).hexdigest(),
            )
            for ordinal in (1, 2, 3, 4, 5, 7, 8, 9, 10)
        ),
        allowed_replacement_tools=allowed_tools,
    )
    request = SemanticTurnRequest(
        mode=RunMode.ASSIMILATE,
        phase=SemanticPhase.SEMANTIC_REPAIR,
        capabilities=frozenset({RunCapability.MEMORY_EDIT}),
        instructions=trusted_instructions(
            RunMode.ASSIMILATE,
            code,
            allowed_tools=allowed_tools,
            state_only=True,
        ),
        context=context,
        model_evidence_handles=(current,),
        allowed_tools=allowed_tools,
        repair_scope=scope,
        object_local_states=(
            ObjectLocalStateContext(
                object_handle=project,
                entries=(
                    ObjectLocalStateEntryContext(
                        entry=entry,
                        dimension="execution_status",
                        lifecycle=ObjectLocalStateLifecycle.CONTINUOUS,
                        statement=(
                            "Maya Diaz's email describes Project B58C12 as queued, with a "
                            "tentative owner and an unresolved follow-up."
                        ),
                        supporting_evidence_handles=(prior,),
                    ),
                ),
            ),
        ),
        object_state_target_handles=(project,),
        remaining_search_rounds=0,
    )
    return request, SemanticTurnResponse(calls=(repaired,))


def _handle(kind: HandleKind, token: str) -> RunHandle:
    return RunHandle(kind=kind, token=f"h_{token.replace('-', '_')}")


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
