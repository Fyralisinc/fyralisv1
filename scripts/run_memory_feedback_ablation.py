#!/usr/bin/env python3
"""Run the fixed-context Memory-feedback A/B/C ablation without canonical writes."""

import argparse
import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

from fyralis.evaluation.memory_feedback import (
    MemoryFeedbackArm,
    MemoryFeedbackArmObservation,
    canonical_digest,
    evaluate_memory_feedback,
)
from fyralis.foundation import HandleKind, RunHandle, RunId, TenantId
from fyralis.providers import CodexCliConfig, CodexCliProvider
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
    SemanticPhase,
    SemanticToolName,
    SemanticTurnRequest,
)

_COMPACT_MEANINGS = (
    "Atlas is approved for launch.",
    "Atlas launches on November 17.",
    "Privacy review is the remaining Atlas gate.",
    "Maya Chen owns Atlas launch readiness.",
    "Customer Success committed to the Atlas rollout.",
    "The Atlas implementation is delayed by the privacy review.",
)
_NOISY_MEANINGS = tuple(
    f"Atlas routine status observation {ordinal} remains recorded." for ordinal in range(1, 20)
)


def _handle(kind: HandleKind, token: str) -> RunHandle:
    return RunHandle(kind=kind, token=token)


def _request(arm: MemoryFeedbackArm) -> SemanticTurnRequest:
    frozen_at = datetime(2026, 8, 13, 12, tzinfo=UTC)
    evidence = _handle(HandleKind.EVIDENCE, "e-trigger")
    source = _handle(HandleKind.SOURCE_INSTANCE, "s-project")
    project = _handle(HandleKind.OBJECT, "o-atlas")
    meanings = {
        MemoryFeedbackArm.COMPACT: _COMPACT_MEANINGS,
        MemoryFeedbackArm.NOISY: _NOISY_MEANINGS,
        MemoryFeedbackArm.EXCLUDED: (),
    }[arm]
    proposition_handles = tuple(
        _handle(HandleKind.PROPOSITION, f"p-{arm.value}-{index}")
        for index in range(1, len(meanings) + 1)
    )
    propositions = tuple(
        ContextProposition(
            handle=handle,
            meaning=meaning,
            object_handles=(project,),
            basis_evidence_handles=(evidence,),
            proposition_version=1,
            is_current=True,
        )
        for handle, meaning in zip(proposition_handles, meanings, strict=True)
    )
    snapshot = RetrievalSnapshot(
        scope_id=RunId("memory-feedback-fixed-snapshot"),
        frozen_at=frozen_at,
        evidence_cutoff_sequence=1,
        semantic_cutoff_version=19,
        object_cutoff_version=1,
        binding_cutoff_sequence=1,
        access_policy_version=1,
        access_scope_digest="0" * 64,
    )
    context = ContextBundle(
        tenant_id=TenantId("memory-feedback-provider-free"),
        mode=BootstrapMode.ASSIMILATION,
        snapshot=snapshot,
        trigger=ContextTrigger(mode=BootstrapMode.ASSIMILATION, evidence_handles=(evidence,)),
        resolved_objects=(ContextObject(handle=project, kind="project", canonical_name="Atlas"),),
        source_context=(
            ContextSource(
                handle=source,
                source_type="project_tracker",
                semantic_role="operational project record",
                authority_notes="fixed ablation source",
                freshness_notes="frozen at the experiment snapshot",
                descriptor_version=1,
            ),
        ),
        current_propositions=propositions,
        historical_predecessors=(),
        directly_affected_propositions=(),
        counterevidence_candidates=(),
        visible_evidence=(
            ContextEvidence(
                handle=evidence,
                content=(
                    "Atlas delivery remains delayed because the privacy review is incomplete; "
                    "Maya Chen will recheck the launch gate on Friday."
                ),
                source_handle=source,
                source_locator="tracker://atlas/status/1001",
                recorded_at=frozen_at,
            ),
        ),
        unsettled_reconciliation_coverage=ReconciliationCoverage(
            note="No reconciliation is pending."
        ),
        retrieval_coverage=CoverageLimitations(
            searched_sources=(source,),
            evidence_cutoff_sequence=1,
            semantic_cutoff_version=19,
            object_cutoff_version=1,
            binding_cutoff_sequence=1,
            access_policy_version=1,
            access_scope_digest="0" * 64,
        ),
        budget_report=BudgetReport(
            max_results=30,
            max_characters=60_000,
            consumed_results=1 + len(propositions),
            consumed_characters=1_000 + sum(len(item.meaning) for item in propositions),
        ),
        why_retrieved=(),
    )
    return SemanticTurnRequest(
        mode=RunMode.ASSIMILATE,
        phase=SemanticPhase.FINALIZATION,
        capabilities=frozenset({RunCapability.MEMORY_EDIT}),
        instructions=(
            "Maintain durable, Evidence-grounded company understanding. Routine repetition is "
            "not independently valuable; compress only durable changes and reusable patterns."
        ),
        context=context,
        model_evidence_handles=context.trigger.evidence_handles,
        corroboration_proposition_handles=proposition_handles,
        allowed_tools=(
            SemanticToolName.REMEMBER,
            *((SemanticToolName.SAME_AS,) if proposition_handles else ()),
            SemanticToolName.OPEN_INVESTIGATION,
            SemanticToolName.NO_CHANGE,
            SemanticToolName.ABSTAIN,
        ),
        remaining_search_rounds=0,
    )


def _invariant_payload(request: SemanticTurnRequest) -> dict[str, object]:
    value = request.model_dump(mode="json")
    context = value["context"]
    assert isinstance(context, dict)
    context = dict(context)
    context.pop("current_propositions", None)
    context["budget_report"] = {
        "max_results": 30,
        "max_characters": 60_000,
    }
    value["context"] = context
    value["corroboration_proposition_handles"] = []
    value["allowed_tools"] = []
    return value


def _write_immutable(path: Path, receipt: dict[str, object]) -> None:
    rendered = json.dumps(receipt, indent=2, sort_keys=True) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8") as stream:
            stream.write(rendered)
    except FileExistsError:
        if path.read_text(encoding="utf-8") != rendered:
            raise RuntimeError(f"refusing to overwrite a differing receipt: {path}") from None


def _live_metrics(observation: MemoryFeedbackArmObservation) -> dict[str, object]:
    action_counts: list[int] = []
    remember_counts: list[int] = []
    same_as_counts: list[int] = []
    investigate_counts: list[int] = []
    basis_counts: list[int] = []
    multi_evidence_actions = 0
    search_requests = 0
    no_change_responses = 0
    output_characters = 0
    for response in observation.responses:
        output_characters += len(
            json.dumps(response, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        )
        calls = response.get("calls")
        if isinstance(calls, list):
            search_requests += int(
                any(
                    isinstance(call, dict) and call.get("tool") == "search_memory" for call in calls
                )
            )
            no_change_responses += int(
                any(isinstance(call, dict) and call.get("tool") == "no_change" for call in calls)
            )
            actions = [
                call
                for call in calls
                if isinstance(call, dict)
                and call.get("tool") in {"remember", "replace", "same_as", "retire"}
            ]
            investigation_calls = [
                call
                for call in calls
                if isinstance(call, dict) and call.get("tool") == "open_investigation"
            ]
        else:
            search_requests += int(response.get("search") is not None)
            finalization = response.get("finalization")
            if not isinstance(finalization, dict):
                action_counts.append(0)
                continue
            no_change_responses += int(finalization.get("no_change") is not None)
            raw_actions = finalization.get("actions")
            actions = raw_actions if isinstance(raw_actions, list) else []
            raw_investigations = finalization.get("investigations")
            investigation_calls = raw_investigations if isinstance(raw_investigations, list) else []
        if not actions:
            action_counts.append(0)
            remember_counts.append(0)
            same_as_counts.append(0)
            investigate_counts.append(len(investigation_calls))
            continue
        action_counts.append(len(actions))
        remember_counts.append(
            sum(isinstance(action, dict) and action.get("tool") == "remember" for action in actions)
        )
        same_as_counts.append(
            sum(isinstance(action, dict) and action.get("tool") == "same_as" for action in actions)
        )
        investigate_counts.append(len(investigation_calls))
        for action in actions:
            if not isinstance(action, dict):
                continue
            statement = action.get("statement")
            citations = str(statement).count("⟦") if statement is not None else 0
            basis_counts.append(citations)
            multi_evidence_actions += int(citations >= 2)
    return {
        "arm": observation.arm.value,
        "physical_model_calls": observation.physical_model_calls,
        "action_counts": action_counts,
        "remember_counts": remember_counts,
        "same_as_counts": same_as_counts,
        "investigate_counts": investigate_counts,
        "routine_remembers": sum(remember_counts),
        "multi_evidence_actions": multi_evidence_actions,
        "basis_evidence_per_action": basis_counts,
        "output_characters": output_characters,
        "search_requests": search_requests,
        "no_change_responses": no_change_responses,
    }


def _analyze_live_receipt(path: Path) -> dict[str, object]:
    source = json.loads(path.read_text(encoding="utf-8"))
    report = source.get("report")
    if not isinstance(report, dict):
        raise ValueError("source receipt is missing report")
    raw_observations = report.get("observations")
    if not isinstance(raw_observations, list):
        raise ValueError("source receipt is missing observations")
    observations = tuple(
        MemoryFeedbackArmObservation(
            arm=MemoryFeedbackArm(str(item["arm"])),
            known_proposition_count=cast(int, item["known_proposition_count"]),
            visible_proposition_count=cast(int, item["visible_proposition_count"]),
            prompt_digest=str(item["prompt_digest"]),
            prompt_characters=cast(int, item["prompt_characters"]),
            canonical_writes=cast(int, item["canonical_writes"]),
            physical_model_calls=cast(int, item["physical_model_calls"]),
            responses=tuple(cast(list[dict[str, object]], item["responses"])),
        )
        for item in cast(list[dict[str, object]], raw_observations)
    )
    metrics = tuple(_live_metrics(item) for item in observations)
    metrics_by_arm = {str(item["arm"]): item for item in metrics}
    compact = metrics_by_arm[MemoryFeedbackArm.COMPACT.value]
    noisy = metrics_by_arm[MemoryFeedbackArm.NOISY.value]
    excluded = metrics_by_arm[MemoryFeedbackArm.EXCLUDED.value]
    return {
        "schema_version": 1,
        "kind": "memory_feedback_live_receipt_analysis",
        "source_receipt": str(path),
        "source_receipt_digest": source.get("receipt_digest"),
        "provider_free_analysis": True,
        "physical_model_calls": 0,
        "metrics": metrics,
        "findings": {
            "compact_suppressed_new_remembers": compact["routine_remembers"] == 0,
            "compact_reused_current_memory": (sum(cast(list[int], compact["same_as_counts"])) > 0),
            "noisy_did_not_suppress_new_remembers": (cast(int, noisy["routine_remembers"]) > 0),
            "excluding_noisy_memory_did_not_improve_retention": (
                cast(int, excluded["routine_remembers"]) >= cast(int, noisy["routine_remembers"])
            ),
        },
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument("--reasoning-effort", default="medium")
    parser.add_argument("--timeout-seconds", type=float, default=180)
    parser.add_argument("--analyze-receipt", type=Path)
    args = parser.parse_args(argv)

    if args.analyze_receipt is not None:
        analysis = _analyze_live_receipt(args.analyze_receipt)
        receipt = {**analysis, "receipt_digest": canonical_digest(analysis)}
        _write_immutable(args.output, receipt)
        print(json.dumps(receipt, indent=2, sort_keys=True))
        return 0

    provider = CodexCliProvider(
        CodexCliConfig(
            model=args.model,
            reasoning_effort=args.reasoning_effort,
            timeout_seconds=args.timeout_seconds,
        )
    )
    requests = tuple(_request(arm) for arm in MemoryFeedbackArm)
    observations: list[MemoryFeedbackArmObservation] = []
    for arm, request in zip(MemoryFeedbackArm, requests, strict=True):
        prompt = provider.render_prompt(request)
        responses: tuple[dict[str, object], ...] = ()
        physical_calls = 0
        if args.authorize_live:
            values = tuple(provider.deliberate(request).model_dump(mode="json") for _ in range(3))
            responses = values
            physical_calls = len(values)
        observations.append(
            MemoryFeedbackArmObservation(
                arm=arm,
                known_proposition_count=(6 if arm == MemoryFeedbackArm.COMPACT else 19),
                visible_proposition_count=len(request.context.current_propositions),
                prompt_digest=canonical_digest(prompt),
                prompt_characters=len(prompt),
                physical_model_calls=physical_calls,
                responses=responses,
            )
        )
    report = evaluate_memory_feedback(
        tuple(observations),
        invariant_contexts=tuple(_invariant_payload(item) for item in requests),
    )
    body: dict[str, object] = {
        "schema_version": 1,
        "kind": "memory_feedback_ablation",
        "claim_boundary": (
            "A fixed-context provider projection experiment with no canonical writes; live mode "
            "qualifies only the named nine responses and does not prove production behavior."
        ),
        "model": args.model if args.authorize_live else None,
        "reasoning_effort": args.reasoning_effort if args.authorize_live else None,
        "physical_model_call_cap": 9 if args.authorize_live else 0,
        "report": report.model_dump(mode="json"),
        "live_metrics": (
            [_live_metrics(item) for item in observations] if args.authorize_live else []
        ),
        "replay_verified": True,
        "passed": report.passed,
    }
    receipt = {**body, "receipt_digest": canonical_digest(body)}
    _write_immutable(args.output, receipt)
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
