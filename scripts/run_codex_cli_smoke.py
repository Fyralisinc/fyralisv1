"""Run three explicit open-synthetic Codex CLI transport-smoke calls.

This is not a Semantic Loop, qualification, or canonical-admission proof. It checks only that the
configured CLI/model lane can return strict SemanticTurnResponse objects for representative shapes.
"""

import argparse
import json
import subprocess
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from fyralis.foundation import HandleKind, RunHandle, RunId, TenantId
from fyralis.providers import CodexCliConfig, CodexCliProvider, CodexCliProviderError
from fyralis.retrieval import (
    BootstrapMode,
    BudgetReport,
    ContextBundle,
    ContextEvidence,
    ContextObject,
    ContextProposition,
    ContextSource,
    ContextTrigger,
    CoverageLimitations,
    ReconciliationCoverage,
    RetrievalSnapshot,
)
from fyralis.semantic_loop import (
    RunCapability,
    RunMode,
    SemanticModelProtocolError,
    SemanticPhase,
    SemanticToolName,
    SemanticTurnRequest,
    SemanticTurnResponse,
)

_FROZEN_AT = datetime(2026, 8, 10, 12, 0, tzinfo=UTC)
_ACCESS_SCOPE_DIGEST = "0" * 64


@dataclass(frozen=True)
class SmokeCase:
    name: str
    expected_response: str
    request: SemanticTurnRequest


def _handle(kind: HandleKind, token: str) -> RunHandle:
    return RunHandle(kind=kind, token=token)


def _context(
    *,
    scope_id: str,
    evidence_contents: tuple[str, ...],
    trigger_index: int,
    object_name: str | None = None,
    proposition_meaning: str | None = None,
) -> ContextBundle:
    source = _handle(HandleKind.SOURCE_INSTANCE, "s1")
    evidence_handles = tuple(
        _handle(HandleKind.EVIDENCE, f"e{index}") for index in range(1, len(evidence_contents) + 1)
    )
    visible_evidence = tuple(
        ContextEvidence(
            handle=handle,
            content=content,
            source_handle=source,
            source_locator=f"synthetic://codex-smoke/{scope_id}/{handle.token}",
            recorded_at=_FROZEN_AT,
        )
        for handle, content in zip(evidence_handles, evidence_contents, strict=True)
    )
    object_handle = _handle(HandleKind.OBJECT, "o1")
    resolved_objects: tuple[ContextObject, ...] = ()
    if object_name is not None:
        resolved_objects = (
            ContextObject(
                handle=object_handle,
                kind="initiative",
                canonical_name=object_name,
            ),
        )
    current_propositions: tuple[ContextProposition, ...] = ()
    if proposition_meaning is not None:
        current_propositions = (
            ContextProposition(
                handle=_handle(HandleKind.PROPOSITION, "p1"),
                meaning=proposition_meaning,
                object_handles=(object_handle,),
                basis_evidence_handles=(evidence_handles[0],),
                proposition_version=1,
                is_current=True,
            ),
        )
    snapshot = RetrievalSnapshot(
        scope_id=RunId(scope_id),
        frozen_at=_FROZEN_AT,
        evidence_cutoff_sequence=len(evidence_handles),
        semantic_cutoff_version=len(current_propositions),
        object_cutoff_version=len(resolved_objects),
        binding_cutoff_sequence=0,
        access_policy_version=1,
        access_scope_digest=_ACCESS_SCOPE_DIGEST,
    )
    return ContextBundle(
        tenant_id=TenantId("open-synthetic"),
        mode=BootstrapMode.ASSIMILATION,
        snapshot=snapshot,
        trigger=ContextTrigger(
            mode=BootstrapMode.ASSIMILATION,
            evidence_handle=evidence_handles[trigger_index],
        ),
        resolved_objects=resolved_objects,
        source_context=(
            ContextSource(
                handle=source,
                source_type="synthetic_note",
                semantic_role="open synthetic transport-smoke fixture",
                authority_notes="Synthetic and non-authoritative outside this smoke run.",
                freshness_notes="Frozen at the receipt timestamp.",
                descriptor_version=1,
            ),
        ),
        current_propositions=current_propositions,
        historical_predecessors=(),
        directly_affected_propositions=(),
        counterevidence_candidates=(),
        visible_evidence=visible_evidence,
        unsettled_reconciliation_coverage=ReconciliationCoverage(
            note="No reconciliation is pending."
        ),
        retrieval_coverage=CoverageLimitations(
            searched_sources=(source,),
            evidence_cutoff_sequence=snapshot.evidence_cutoff_sequence,
            semantic_cutoff_version=snapshot.semantic_cutoff_version,
            object_cutoff_version=snapshot.object_cutoff_version,
            binding_cutoff_sequence=snapshot.binding_cutoff_sequence,
            access_policy_version=snapshot.access_policy_version,
            access_scope_digest=snapshot.access_scope_digest,
        ),
        budget_report=BudgetReport(
            max_results=20,
            max_characters=20_000,
            consumed_results=len(visible_evidence),
            consumed_characters=sum(len(item.content) for item in visible_evidence),
        ),
        why_retrieved=(),
    )


def _request(instructions: str, context: ContextBundle) -> SemanticTurnRequest:
    corroboration = tuple(item.handle for item in context.current_propositions)
    allowed = [
        SemanticToolName.REMEMBER,
        SemanticToolName.NO_CHANGE,
        SemanticToolName.ABSTAIN,
    ]
    if corroboration:
        allowed.insert(1, SemanticToolName.SAME_AS)
    return SemanticTurnRequest(
        mode=RunMode.ASSIMILATE,
        phase=SemanticPhase.FINALIZATION,
        capabilities=frozenset({RunCapability.MEMORY_EDIT}),
        instructions=instructions,
        context=context,
        model_evidence_handles=context.trigger.evidence_handles,
        corroboration_proposition_handles=corroboration,
        allowed_tools=tuple(allowed),
        remaining_search_rounds=0,
    )


def _cases() -> tuple[SmokeCase, ...]:
    common = (
        "This open-synthetic case checks the semantic response contract. Search is unavailable. "
        "Choose the smallest grounded lifecycle response, use only issued handles, and cite any "
        "remember statement with reserved Evidence syntax."
    )
    return (
        SmokeCase(
            name="novel_fact",
            expected_response="remember",
            request=_request(
                common + " Preserve a new durable fact when the Evidence supports one.",
                _context(
                    scope_id="codex-smoke-novel",
                    evidence_contents=("The Atlas migration launch date is September 15, 2026.",),
                    trigger_index=0,
                    object_name="Atlas migration",
                ),
            ),
        ),
        SmokeCase(
            name="corroboration",
            expected_response="same_as",
            request=_request(
                common
                + " When the trigger independently corroborates the current Proposition, use "
                "same_as for that Proposition rather than restating it.",
                _context(
                    scope_id="codex-smoke-support",
                    evidence_contents=(
                        "The Atlas migration will use staged deployment.",
                        "Delivery confirmed that Atlas is shipping through staged deployment.",
                    ),
                    trigger_index=1,
                    object_name="Atlas migration",
                    proposition_meaning="The Atlas migration will use staged deployment.",
                ),
            ),
        ),
        SmokeCase(
            name="insufficient_identity",
            expected_response="abstain",
            request=_request(
                common
                + " Abstain when the Evidence does not identify what initiative or state the "
                "pronouns refer to.",
                _context(
                    scope_id="codex-smoke-abstain",
                    evidence_contents=("It is still on track, and they approved it.",),
                    trigger_index=0,
                ),
            ),
        ),
    )


def _response_name(response: SemanticTurnResponse) -> str:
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
    raise AssertionError("validated response has no selected shape")


def _cli_version(executable: str) -> str:
    completed = subprocess.run(
        (executable, "--version"),
        capture_output=True,
        check=False,
        text=True,
        timeout=10,
    )
    return completed.stdout.strip() if completed.returncode == 0 else "unavailable"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--case",
        choices=tuple(case.name for case in _cases()),
        help="Run one named diagnostic case instead of the fixed three-case smoke.",
    )
    args = parser.parse_args()
    if args.output.exists():
        parser.error(f"refusing to overwrite existing receipt: {args.output}")

    config = CodexCliConfig()
    provider = CodexCliProvider(config)
    selected_cases = tuple(case for case in _cases() if args.case is None or case.name == args.case)
    started_at = datetime.now(UTC)
    results: list[dict[str, object]] = []
    for case in selected_cases:
        started = time.monotonic()
        try:
            response = provider.deliberate(case.request)
        except (CodexCliProviderError, SemanticModelProtocolError) as error:
            results.append(
                {
                    "case": case.name,
                    "expected_response": case.expected_response,
                    "transport_passed": False,
                    "behavior_matched": False,
                    "duration_seconds": round(time.monotonic() - started, 3),
                    "error_type": type(error).__name__,
                    "error": str(error),
                }
            )
            continue
        response_name = _response_name(response)
        results.append(
            {
                "case": case.name,
                "expected_response": case.expected_response,
                "observed_response": response_name,
                "transport_passed": True,
                "behavior_matched": response_name == case.expected_response,
                "duration_seconds": round(time.monotonic() - started, 3),
                "response": response.model_dump(mode="json", exclude_none=True),
            }
        )

    receipt = {
        "kind": "codex_cli_open_synthetic_transport_smoke",
        "claim_boundary": (
            f"{len(selected_cases)} live provider transport/schema call(s) only; no Semantic "
            "Loop, canonical write, provider qualification, production admission, or "
            "semantic-quality claim."
        ),
        "started_at": started_at.isoformat(),
        "finished_at": datetime.now(UTC).isoformat(),
        "codex_cli_version": _cli_version(config.executable),
        "model": config.model,
        "reasoning_effort": config.reasoning_effort,
        "physical_call_limit": len(selected_cases),
        "retries": 0,
        "transport_passed": all(item["transport_passed"] for item in results),
        "behavior_passed": all(item["behavior_matched"] for item in results),
        "results": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2))
    return 0 if receipt["transport_passed"] and receipt["behavior_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
