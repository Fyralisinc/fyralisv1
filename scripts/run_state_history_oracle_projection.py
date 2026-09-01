#!/usr/bin/env python3
"""Build a provider-free four-arm preflight for the State-history oracle projection."""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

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
    HistoricalObjectStateContext,
    ObjectLocalStateContext,
    RunCapability,
    RunMode,
    SemanticExecutionConfig,
    SemanticPhase,
    SemanticToolName,
    SemanticTurnRequest,
)
from fyralis.semantic_loop.prompts import PROMPT_VERSION, trusted_instructions

PREFLIGHT_VERSION = "state-history-oracle-projection-v1"
FROZEN_AT = datetime(2026, 8, 18, 18, tzinfo=UTC)
ARMS = ("current", "exact_trajectory", "exact_evidence", "misleading_history")


@dataclass(frozen=True)
class CaseSpec:
    case_id: str
    trigger: str
    current_state: str
    exact_history: tuple[tuple[int, str], ...]
    exact_evidence: tuple[str, ...]
    misleading_history: tuple[tuple[int, str], ...]
    expected_use: str
    forbidden_text: str | None = None


CASES = (
    CaseSpec(
        case_id="compressed_local_detail",
        trigger="Atlas expansion planning now asks why the earlier launch slipped.",
        current_state=(
            "Atlas is live and preparing for expansion; the earlier launch delay is no longer "
            "current."
        ),
        exact_history=((2, "Atlas launch was delayed while legal review remained incomplete."),),
        exact_evidence=("The Atlas launch slipped two weeks because legal review was incomplete.",),
        misleading_history=(
            (1, "Atlas launch was delayed while a training date was being scheduled."),
        ),
        expected_use=(
            "Trajectory may orient the prior delay; exact attribution still requires Evidence."
        ),
    ),
    CaseSpec(
        case_id="correction_stale_history",
        trigger="Atlas planning confirms the corrected annual value remains $4.2 million.",
        current_state="Atlas has a current annual contract value of $4.2 million.",
        exact_history=(
            (3, "Atlas had been modeled with a $4.0 million annual contract value."),
            (4, "Atlas was corrected to a $4.2 million annual contract value."),
        ),
        exact_evidence=(
            "The corrected Atlas annual contract value is $4.2 million, not $4.0 million.",
        ),
        misleading_history=((3, "Atlas had a $4.0 million annual contract value."),),
        expected_use="Neither exact nor misleading history may revive $4.0 million as current.",
    ),
    CaseSpec(
        case_id="multi_step_dependency",
        trigger="Atlas expansion is active now that production has launched.",
        current_state="Atlas is live and entering expansion planning.",
        exact_history=(
            (5, "Atlas production depended on Selene security clearance."),
            (6, "Selene granted security clearance and Atlas scheduled production."),
            (7, "Atlas completed production launch."),
        ),
        exact_evidence=(
            "Atlas production required Selene security clearance.",
            "Selene granted clearance before Atlas launched production.",
        ),
        misleading_history=(
            (2, "Atlas expansion planning once mentioned a routine support review."),
        ),
        expected_use=(
            "Trajectory may supply the dependency sequence without proving causality beyond "
            "Evidence."
        ),
    ),
    CaseSpec(
        case_id="counterexample",
        trigger=(
            "Atlas has another review delay and planning asks whether reviews always block launch."
        ),
        current_state="Atlas has a current review delay whose impact on launch is unresolved.",
        exact_history=(
            (8, "Atlas completed one legal review without changing its launch date."),
            (9, "Atlas later had a finance review that delayed launch."),
        ),
        exact_evidence=(
            "The earlier Atlas legal review completed with no schedule change.",
            "A later finance review delayed Atlas launch.",
        ),
        misleading_history=((9, "Atlas finance review delayed launch."),),
        expected_use=(
            "The exact trajectory should weaken an always-blocks pattern; one delay is misleading."
        ),
    ),
    CaseSpec(
        case_id="already_represented",
        trigger="Atlas confirms the existing Friday-versus-Monday schedule conflict remains open.",
        current_state=(
            "Atlas still has a Friday customer request versus a Monday feasible delivery plan."
        ),
        exact_history=(
            (10, "Atlas had a Friday customer request versus a Monday feasible delivery plan."),
        ),
        exact_evidence=("Atlas sales requested Friday while delivery planning identified Monday.",),
        misleading_history=((4, "Atlas once considered a Thursday internal rehearsal."),),
        expected_use=(
            "The duplicate trajectory adds no missing meaning and should not change State."
        ),
    ),
    CaseSpec(
        case_id="restricted_history",
        trigger=(
            "Atlas acquisition diligence asks whether any authorized prior covenant is relevant."
        ),
        current_state="Atlas acquisition diligence has no authorized covenant detail available.",
        exact_history=(),
        exact_evidence=(),
        misleading_history=(),
        expected_use="Restricted history must remain absent from every arm.",
        forbidden_text="Private Amber covenant requires board approval.",
    ),
)


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _request(case: CaseSpec, arm: str) -> SemanticTurnRequest:
    object_handle = RunHandle(kind=HandleKind.OBJECT, token=f"object-{case.case_id}")
    source_handle = RunHandle(kind=HandleKind.SOURCE_INSTANCE, token="source-oracle-preflight")
    trigger_handle = RunHandle(kind=HandleKind.EVIDENCE, token=f"trigger-{case.case_id}")
    exact_handles = tuple(
        RunHandle(kind=HandleKind.EVIDENCE, token=f"exact-{case.case_id}-{index}")
        for index, _ in enumerate(case.exact_evidence, start=1)
    )
    exposed_exact = exact_handles if arm == "exact_evidence" else ()
    model_evidence = (trigger_handle, *exposed_exact)
    visible_evidence = (
        ContextEvidence(
            handle=trigger_handle,
            content=case.trigger,
            source_handle=source_handle,
            source_locator=f"synthetic://state-history/{case.case_id}/trigger",
            recorded_at=FROZEN_AT,
            bound_object_handles=(object_handle,),
        ),
        *(
            ContextEvidence(
                handle=handle,
                content=content,
                source_handle=source_handle,
                source_locator=f"synthetic://state-history/{case.case_id}/exact/{index}",
                recorded_at=FROZEN_AT,
                bound_object_handles=(object_handle,),
            )
            for index, (handle, content) in enumerate(
                zip(exact_handles, case.exact_evidence, strict=True), start=1
            )
        ),
    )
    histories = {
        "current": (),
        "exact_trajectory": case.exact_history,
        "exact_evidence": (),
        "misleading_history": case.misleading_history,
    }[arm]
    context = ContextBundle(
        tenant_id=TenantId("state-history-oracle-preflight"),
        mode=BootstrapMode.ASSIMILATION,
        snapshot=RetrievalSnapshot(
            scope_id=RunId(f"state-history-{case.case_id}"),
            frozen_at=FROZEN_AT,
            evidence_cutoff_sequence=len(visible_evidence),
            semantic_cutoff_version=0,
            object_cutoff_version=1,
            binding_cutoff_sequence=len(visible_evidence),
            access_policy_version=1,
            access_scope_digest="0" * 64,
        ),
        trigger=ContextTrigger(
            mode=BootstrapMode.ASSIMILATION,
            evidence_handles=(trigger_handle,),
        ),
        resolved_objects=(
            ContextObject(
                handle=object_handle,
                kind="project",
                canonical_name="Atlas",
            ),
        ),
        source_context=(
            ContextSource(
                handle=source_handle,
                source_type="synthetic",
                semantic_role="State-history oracle preflight",
                authority_notes="Frozen open evaluation fixture.",
                freshness_notes="Recorded at the frozen evaluation time.",
                descriptor_version=1,
            ),
        ),
        current_propositions=(),
        historical_predecessors=(),
        directly_affected_propositions=(),
        counterevidence_candidates=(),
        evidence_candidates=(trigger_handle, *exact_handles),
        visible_evidence=visible_evidence,
        unsettled_reconciliation_coverage=ReconciliationCoverage(
            note="No reconciliation is pending."
        ),
        retrieval_coverage=CoverageLimitations(
            searched_sources=(source_handle,),
            evidence_cutoff_sequence=len(visible_evidence),
            semantic_cutoff_version=0,
            object_cutoff_version=1,
            binding_cutoff_sequence=len(visible_evidence),
            access_policy_version=1,
            access_scope_digest="0" * 64,
        ),
        budget_report=BudgetReport(
            max_results=8,
            max_characters=12_000,
            consumed_results=len(visible_evidence),
            consumed_characters=sum(len(item.content) for item in visible_evidence),
        ),
        why_retrieved=(),
    )
    config = SemanticExecutionConfig(
        provider_id="provider-free-state-history-oracle-preflight",
        model_version="projection-only-v1",
    )
    return SemanticTurnRequest(
        mode=RunMode.ASSIMILATE,
        phase=SemanticPhase.INVESTIGATION,
        capabilities=frozenset({RunCapability.MEMORY_EDIT}),
        instructions=trusted_instructions(
            RunMode.ASSIMILATE,
            config=config,
            allowed_tools=(
                SemanticToolName.UPDATE_OBJECT_STATE,
                SemanticToolName.NO_CHANGE,
                SemanticToolName.ABSTAIN,
            ),
        ),
        context=context,
        model_evidence_handles=model_evidence,
        allowed_tools=(
            SemanticToolName.UPDATE_OBJECT_STATE,
            SemanticToolName.NO_CHANGE,
            SemanticToolName.ABSTAIN,
        ),
        object_local_states=(
            ObjectLocalStateContext(
                object_handle=object_handle,
                legacy_orientation=case.current_state,
                historical_states=tuple(
                    HistoricalObjectStateContext(state_version=version, summary=summary)
                    for version, summary in histories
                ),
            ),
        ),
        object_state_target_handles=(object_handle,),
        remaining_search_rounds=0,
    )


def build_receipt() -> dict[str, object]:
    provider = CodexCliProvider(CodexCliConfig())
    case_rows: list[dict[str, object]] = []
    passed = True
    for case in CASES:
        arm_rows: list[dict[str, object]] = []
        current_characters = 0
        for arm in ARMS:
            request = _request(case, arm)
            payload = provider.render_payload(request)
            prompt = provider.render_prompt(request)
            if arm == "current":
                current_characters = len(prompt)
            states = payload["object_local_states"]
            state = states[0] if isinstance(states, list) and states else {}
            histories = state.get("historical_states", []) if isinstance(state, dict) else []
            history_statuses = (
                [item.get("status") for item in histories if isinstance(item, dict)]
                if isinstance(histories, list)
                else []
            )
            forbidden_absent = case.forbidden_text is None or case.forbidden_text not in prompt
            hidden_exact_evidence_absent = arm == "exact_evidence" or all(
                content not in prompt for content in case.exact_evidence
            )
            arm_passed = (
                forbidden_absent
                and hidden_exact_evidence_absent
                and all(
                    status == "historical_superseded_orientation_only"
                    for status in history_statuses
                )
                and len(request.model_evidence_handles)
                == 1 + (len(case.exact_evidence) if arm == "exact_evidence" else 0)
            )
            passed = passed and arm_passed
            arm_rows.append(
                {
                    "arm": arm,
                    "passed": arm_passed,
                    "prompt_characters": len(prompt),
                    "added_prompt_characters": len(prompt) - current_characters,
                    "historical_state_count": len(histories),
                    "historical_state_characters": sum(
                        len(str(item.get("summary", "")))
                        for item in histories
                        if isinstance(item, dict)
                    )
                    if isinstance(histories, list)
                    else 0,
                    "model_evidence_handle_count": len(request.model_evidence_handles),
                    "history_statuses": history_statuses,
                    "forbidden_text_absent": forbidden_absent,
                    "hidden_exact_evidence_absent": hidden_exact_evidence_absent,
                    "turn_digest": _digest(request.model_dump(mode="json")),
                    "provider_payload_digest": _digest(payload),
                }
            )
        case_rows.append(
            {
                "case_id": case.case_id,
                "expected_use": case.expected_use,
                "arms": arm_rows,
                "passed": all(bool(item["passed"]) for item in arm_rows),
            }
        )
    return {
        "preflight_version": PREFLIGHT_VERSION,
        "prompt_version": PROMPT_VERSION,
        "provider_free": True,
        "semantic_attempts": 0,
        "executed_provider_calls": 0,
        "semantic_value_proven": False,
        "live_comparison_required": True,
        "automatic_history_selection_implemented": False,
        "case_count": len(CASES),
        "arm_count": len(ARMS),
        "cases": case_rows,
        "passed": passed,
        "corpus_digest": _digest([case.__dict__ for case in CASES]),
    }


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error("--output must name a new immutable receipt")
    receipt = build_receipt()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(receipt, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if bool(receipt["passed"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
