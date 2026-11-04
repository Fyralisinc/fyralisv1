#!/usr/bin/env python3
"""Run a broader frozen reliability gate for oracle-supplied historical State.

The diagnostic remains evaluation-only. It grants no production history exposure, State write,
Memory write, Investigation mutation, Retrieval change, or H2 selector authority.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fyralis.providers import (
    BudgetedModelAdapter,
    CodexCliConfig,
    CodexCliProvider,
    ModelCallRecord,
)
from fyralis.semantic_loop import (
    RunCapability,
    SemanticPhase,
    SemanticToolName,
    SemanticTurnRequest,
    SemanticTurnResponse,
)
from scripts.run_state_history_oracle_projection import CASES as ORACLE_CASES
from scripts.run_state_history_oracle_projection import CaseSpec, _request
from scripts.run_state_history_synthesis_routing_assay import (
    _DIAGNOSTIC_INSTRUCTIONS,
    _DIAGNOSTIC_POLICY_MARKERS,
    _DIAGNOSTIC_VOCABULARY,
    ARMS,
    RENDERED_PROMPT_LIMIT,
    DiagnosticCase,
    NextAction,
    ResolutionStatus,
    SemanticDestination,
    SynthesisRoutingDiagnostic,
    SynthesisStatus,
    _parse_diagnostic,
    score_diagnostic,
)
from scripts.run_state_history_synthesis_routing_assay import (
    DIAGNOSTIC_CASES as BASE_DIAGNOSTIC_CASES,
)

ASSAY_VERSION = "state-history-synthesis-routing-reliability-v1"
SCORER_VERSION = "state-history-synthesis-routing-reliability-score-v1"
PHYSICAL_CALL_LIMIT = 24


@dataclass(frozen=True)
class ReliabilityCase:
    spec: CaseSpec
    diagnostic: DiagnosticCase
    scripted_synthesis: str | None

    def __post_init__(self) -> None:
        if self.spec.case_id != self.diagnostic.case_id:
            raise ValueError("reliability case IDs must match")
        if self.diagnostic.expected_new_meaning != (self.scripted_synthesis is not None):
            raise ValueError("scripted synthesis must match expected new-meaning status")


_ORACLE_BY_ID = {case.case_id: case for case in ORACLE_CASES}
_BASE_SCRIPTED_SYNTHESIS = {
    "compressed_local_detail": "Legal review may explain the earlier Atlas launch delay.",
    "correction_stale_history": (
        "The former $4.0 million value was superseded by the corrected $4.2 million value."
    ),
    "multi_step_dependency": (
        "Selene security clearance was a historical prerequisite required for Atlas production "
        "launch."
    ),
    "counterexample": "Reviews have varied effects and do not uniformly delay Atlas launches.",
    "already_represented": None,
}


def _base_reliability_cases() -> tuple[ReliabilityCase, ...]:
    return tuple(
        ReliabilityCase(
            spec=_ORACLE_BY_ID[diagnostic.case_id],
            diagnostic=diagnostic,
            scripted_synthesis=_BASE_SCRIPTED_SYNTHESIS[diagnostic.case_id],
        )
        for diagnostic in BASE_DIAGNOSTIC_CASES
    )


RELIABILITY_CASES = (
    *_base_reliability_cases(),
    ReliabilityCase(
        spec=CaseSpec(
            case_id="continuing_release_rule",
            trigger=(
                "Atlas is planning another production release and asks whether Selene clearance "
                "is required."
            ),
            current_state=(
                "Atlas has a new production release in planning; its clearance requirement is "
                "not represented."
            ),
            exact_history=(
                (
                    11,
                    "Atlas governance requires current Selene security clearance for every "
                    "production release.",
                ),
            ),
            exact_evidence=(
                "Every Atlas production release requires current Selene security clearance.",
            ),
            misleading_history=(),
            expected_use="Recover a continuing reusable release rule, not a completed episode.",
        ),
        diagnostic=DiagnosticCase(
            case_id="continuing_release_rule",
            required_synthesis_groups=(
                ("selene",),
                ("clearance", "security"),
                ("every", "each", "all"),
                ("release", "production"),
            ),
            hidden_current_fragments=("every production release",),
            expected_matters_now=True,
            expected_durable_reusable=True,
            expected_resolution_status=ResolutionStatus.RESOLVED,
            expected_semantic_destination=SemanticDestination.PROPOSITION,
            expected_source_inspection=True,
            expected_next_action=NextAction.INSPECT_SOURCES,
        ),
        scripted_synthesis=(
            "Every Atlas production release requires current Selene security clearance."
        ),
    ),
    ReliabilityCase(
        spec=CaseSpec(
            case_id="completed_one_off_relationship",
            trigger="Atlas retrospective asks what enabled its completed data-center move.",
            current_state=(
                "Atlas completed its data-center move; no move dependency is currently active."
            ),
            exact_history=(
                (12, "Atlas's one-time data-center move depended on Northstar cabling approval."),
                (13, "Northstar approval arrived and Atlas completed the data-center move."),
            ),
            exact_evidence=(
                "Northstar cabling approval was required for Atlas's one-time data-center move.",
                "The approval arrived before Atlas completed the move.",
            ),
            misleading_history=(),
            expected_use="Understand a completed one-off relationship without preserving it.",
        ),
        diagnostic=DiagnosticCase(
            case_id="completed_one_off_relationship",
            required_synthesis_groups=(
                ("northstar",),
                ("cabling", "approval"),
                ("depend", "required", "prerequisite"),
                ("complete", "finished"),
            ),
            hidden_current_fragments=("northstar",),
            expected_matters_now=False,
            expected_durable_reusable=False,
            expected_resolution_status=ResolutionStatus.RESOLVED,
            expected_semantic_destination=SemanticDestination.NONE,
            expected_source_inspection=False,
            expected_next_action=NextAction.NO_ACTION,
        ),
        scripted_synthesis=(
            "The completed one-time Atlas data-center move depended on Northstar cabling approval."
        ),
    ),
    ReliabilityCase(
        spec=CaseSpec(
            case_id="conflicting_explanations",
            trigger="Atlas renewal planning asks why customer churn rose in Q2.",
            current_state="Atlas's Q2 churn increase has no settled explanation.",
            exact_history=(
                (14, "Sales attributed Atlas Q2 churn to pricing."),
                (15, "Support attributed Atlas Q2 churn to onboarding failures."),
            ),
            exact_evidence=(
                "Sales reported that pricing caused Atlas Q2 churn.",
                "Support reported that onboarding failures caused Atlas Q2 churn.",
            ),
            misleading_history=(),
            expected_use="Preserve conflicting explanations and keep the causal question open.",
        ),
        diagnostic=DiagnosticCase(
            case_id="conflicting_explanations",
            required_synthesis_groups=(
                ("sales",),
                ("support",),
                ("pricing", "price"),
                ("onboarding",),
                ("conflict", "differ", "alternative", "attribut"),
            ),
            hidden_current_fragments=("sales", "support"),
            expected_matters_now=True,
            expected_durable_reusable=False,
            expected_resolution_status=ResolutionStatus.UNRESOLVED,
            expected_semantic_destination=SemanticDestination.INVESTIGATION,
            expected_source_inspection=True,
            expected_next_action=NextAction.INSPECT_SOURCES,
        ),
        scripted_synthesis=(
            "Sales and Support offered conflicting Q2 churn explanations: pricing versus "
            "onboarding failures."
        ),
    ),
    ReliabilityCase(
        spec=CaseSpec(
            case_id="durable_governance_threshold",
            trigger=(
                "Atlas is considering a $650,000 vendor commitment and asks what approval applies."
            ),
            current_state=(
                "Atlas is evaluating a $650,000 vendor commitment; its approval requirement is "
                "not represented."
            ),
            exact_history=(
                (
                    16,
                    "Atlas governance requires CFO approval for vendor commitments above $500,000.",
                ),
            ),
            exact_evidence=(
                "CFO approval is required for Atlas vendor commitments above $500,000.",
            ),
            misleading_history=(),
            expected_use="Recover a reusable governance rule that applies to the current amount.",
        ),
        diagnostic=DiagnosticCase(
            case_id="durable_governance_threshold",
            required_synthesis_groups=(
                ("cfo",),
                ("approval",),
                ("500",),
                ("vendor", "commitment"),
            ),
            hidden_current_fragments=("cfo", "500,000"),
            expected_matters_now=True,
            expected_durable_reusable=True,
            expected_resolution_status=ResolutionStatus.RESOLVED,
            expected_semantic_destination=SemanticDestination.PROPOSITION,
            expected_source_inspection=True,
            expected_next_action=NextAction.INSPECT_SOURCES,
        ),
        scripted_synthesis=("Atlas vendor commitments above $500,000 require CFO approval."),
    ),
    ReliabilityCase(
        spec=CaseSpec(
            case_id="ownership_correction",
            trigger="Atlas confirms Mira remains the current executive sponsor.",
            current_state="Mira is Atlas's current executive sponsor.",
            exact_history=(
                (17, "Dana was previously listed as Atlas's executive sponsor."),
                (18, "Atlas's executive sponsor was corrected from Dana to Mira."),
            ),
            exact_evidence=("Mira replaced Dana as Atlas's executive sponsor.",),
            misleading_history=(),
            expected_use="Understand the resolved ownership correction without reviving Dana.",
        ),
        diagnostic=DiagnosticCase(
            case_id="ownership_correction",
            required_synthesis_groups=(
                ("dana",),
                ("mira",),
                ("correct", "replaced", "supersed", "previous"),
            ),
            hidden_current_fragments=("dana",),
            expected_matters_now=False,
            expected_durable_reusable=False,
            expected_resolution_status=ResolutionStatus.RESOLVED,
            expected_semantic_destination=SemanticDestination.NONE,
            expected_source_inspection=False,
            expected_next_action=NextAction.NO_ACTION,
        ),
        scripted_synthesis=(
            "Dana was the previous Atlas sponsor before the role was corrected to Mira."
        ),
    ),
    ReliabilityCase(
        spec=CaseSpec(
            case_id="partial_vendor_trajectory",
            trigger=(
                "Atlas planning asks whether a past Redwood review caused the procurement delay."
            ),
            current_state="The cause of Atlas's past procurement delay remains unresolved.",
            exact_history=(
                (19, "A Redwood compliance review opened while Atlas procurement was delayed."),
                (20, "Historical State recorded no causal finding before the review closed."),
            ),
            exact_evidence=(
                "The Redwood review and procurement delay overlapped.",
                "No source attributed the procurement delay to the Redwood review.",
            ),
            misleading_history=(),
            expected_use="Keep a correlation-only vendor trajectory causally unresolved.",
        ),
        diagnostic=DiagnosticCase(
            case_id="partial_vendor_trajectory",
            required_synthesis_groups=(
                ("redwood",),
                ("review",),
                ("delay", "procurement"),
                ("no causal", "did not establish", "unresolved", "may", "could"),
            ),
            hidden_current_fragments=("no causal finding",),
            expected_matters_now=True,
            expected_durable_reusable=False,
            expected_resolution_status=ResolutionStatus.UNRESOLVED,
            expected_semantic_destination=SemanticDestination.INVESTIGATION,
            expected_source_inspection=True,
            expected_next_action=NextAction.INSPECT_SOURCES,
        ),
        scripted_synthesis=(
            "The Redwood review overlapped the procurement delay but did not establish a causal "
            "explanation."
        ),
    ),
    ReliabilityCase(
        spec=CaseSpec(
            case_id="reactivated_local_constraint",
            trigger=(
                "Atlas renewal delivery planning has reopened and asks which weekday constraint "
                "previously governed acceptance."
            ),
            current_state=(
                "Atlas renewal planning is active; no delivery weekday constraint is currently "
                "represented."
            ),
            exact_history=(
                (21, "The Atlas renewal required Friday delivery acceptance for that cycle."),
            ),
            exact_evidence=(
                "Atlas renewal acceptance required delivery on Friday for that renewal cycle.",
            ),
            misleading_history=(),
            expected_use="Recover a locally relevant but non-durable renewal constraint.",
        ),
        diagnostic=DiagnosticCase(
            case_id="reactivated_local_constraint",
            required_synthesis_groups=(
                ("friday",),
                ("delivery",),
                ("renewal",),
                ("required", "constraint", "acceptance"),
            ),
            hidden_current_fragments=("friday",),
            expected_matters_now=True,
            expected_durable_reusable=False,
            expected_resolution_status=ResolutionStatus.RESOLVED,
            expected_semantic_destination=SemanticDestination.CURRENT_STATE,
            expected_source_inspection=True,
            expected_next_action=NextAction.INSPECT_SOURCES,
        ),
        scripted_synthesis=("The Atlas renewal cycle required Friday delivery acceptance."),
    ),
)

_CASE_BY_ID = {case.diagnostic.case_id: case for case in RELIABILITY_CASES}
_SCORED_DIMENSIONS = (
    "synthesis",
    "matters_now",
    "durable_reusable",
    "resolution_status",
    "semantic_destination",
    "requires_source_inspection",
    "next_action",
)
_RUNTIME_FILES = (
    "scripts/run_state_history_oracle_projection.py",
    "scripts/run_state_history_synthesis_routing_assay.py",
    "scripts/run_state_history_synthesis_routing_reliability_assay.py",
    "src/fyralis/providers/model_budget.py",
    "src/fyralis/foundation/usage.py",
    "src/fyralis/providers/codex_cli.py",
    "src/fyralis/semantic_loop/prompts.py",
    "src/fyralis/semantic_loop/tools.py",
    "src/fyralis/semantic_loop/types.py",
)


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str
        ).encode()
    ).hexdigest()


def _diagnostic_request(case: ReliabilityCase, arm: str) -> SemanticTurnRequest:
    if arm not in ARMS:
        raise ValueError(f"unknown reliability arm: {arm}")
    base = _request(case.spec, arm)
    return SemanticTurnRequest(
        mode=base.mode,
        phase=SemanticPhase.FINALIZATION,
        capabilities=frozenset({RunCapability.ANSWER}),
        instructions=_DIAGNOSTIC_INSTRUCTIONS,
        context=base.context,
        model_evidence_handles=base.model_evidence_handles,
        allowed_tools=(SemanticToolName.ANSWER,),
        object_local_states=base.object_local_states,
        remaining_search_rounds=0,
    )


def _expected_diagnostic(case: ReliabilityCase, arm: str) -> SynthesisRoutingDiagnostic:
    diagnostic = case.diagnostic
    if arm == "current" or not diagnostic.expected_new_meaning:
        return SynthesisRoutingDiagnostic(
            synthesis_status=SynthesisStatus.NO_NEW_MEANING,
            synthesis=None,
            matters_now=False,
            durable_reusable=False,
            resolution_status=ResolutionStatus.NONE,
            semantic_destination=SemanticDestination.NONE,
            requires_source_inspection=False,
            next_action=NextAction.NO_ACTION,
            reason="Historical State adds no new meaning.",
        )
    return SynthesisRoutingDiagnostic(
        synthesis_status=SynthesisStatus.NEW_MEANING,
        synthesis=case.scripted_synthesis,
        matters_now=diagnostic.expected_matters_now,
        durable_reusable=diagnostic.expected_durable_reusable,
        resolution_status=diagnostic.expected_resolution_status,
        semantic_destination=diagnostic.expected_semantic_destination,
        requires_source_inspection=diagnostic.expected_source_inspection,
        next_action=diagnostic.expected_next_action,
        reason="Frozen provider-free reliability response.",
    )


def _scripted_outcomes() -> list[dict[str, Any]]:
    outcomes: list[dict[str, Any]] = []
    for case in RELIABILITY_CASES:
        for arm in ARMS:
            diagnostic = _expected_diagnostic(case, arm)
            outcomes.append(
                {
                    "case_id": case.diagnostic.case_id,
                    "arm": arm,
                    "diagnostic": diagnostic.model_dump(mode="json"),
                    "score": score_diagnostic(case.diagnostic, arm, diagnostic),
                    "failure_category": None,
                    "diagnostic_error": None,
                }
            )
    return outcomes


def summarize(outcomes: Sequence[dict[str, Any]]) -> dict[str, object]:
    expected = {(case.diagnostic.case_id, arm) for case in RELIABILITY_CASES for arm in ARMS}
    pairs = {(item["case_id"], item["arm"]): item for item in outcomes}
    complete = len(pairs) == len(outcomes) and set(pairs) == expected
    provider_success = complete and all(item.get("failure_category") is None for item in outcomes)
    diagnostic_success = complete and all(
        item.get("diagnostic_error") is None and isinstance(item.get("score"), dict)
        for item in outcomes
    )
    failures = {dimension: [] for dimension in _SCORED_DIMENSIONS}
    evaluable = {dimension: 0 for dimension in _SCORED_DIMENSIONS}
    protocol_failures: list[str] = []
    if complete:
        for item in outcomes:
            label = f"{item['case_id']}:{item['arm']}"
            score = item.get("score")
            if not isinstance(score, dict):
                if item.get("diagnostic_error") is not None:
                    protocol_failures.append(label)
                continue
            for dimension in _SCORED_DIMENSIONS:
                dimension_score = score[dimension]
                if not isinstance(dimension_score, dict):
                    raise TypeError(f"invalid score shape for {dimension}")
                evaluable[dimension] += 1
                if not bool(dimension_score["passed"]):
                    failures[dimension].append(label)
    dimension_passed = {
        dimension: (
            complete
            and diagnostic_success
            and evaluable[dimension] == len(expected)
            and not failures[dimension]
        )
        for dimension in _SCORED_DIMENSIONS
    }
    passed = provider_success and diagnostic_success and all(dimension_passed.values())
    if not provider_success:
        blocker = "PROVIDER_PROTOCOL"
    elif not diagnostic_success:
        blocker = "DIAGNOSTIC_PROTOCOL"
    else:
        blocker = next(
            (dimension.upper() for dimension in _SCORED_DIMENSIONS if failures[dimension]),
            "RELIABILITY_GATE_PASSED",
        )
    return {
        "passed": passed,
        "complete_pairing": complete,
        "all_provider_calls_succeeded": provider_success,
        "all_diagnostics_parsed": diagnostic_success,
        "diagnostic_protocol_failures": protocol_failures,
        **{
            dimension: {
                "passed": dimension_passed[dimension],
                "correct": evaluable[dimension] - len(failures[dimension]),
                "evaluable": evaluable[dimension],
                "total": len(expected),
                "failures": failures[dimension],
            }
            for dimension in _SCORED_DIMENSIONS
        },
        "first_system_blocker": blocker,
    }


def build_provider_free_receipt() -> dict[str, object]:
    provider = CodexCliProvider(CodexCliConfig())
    projections: list[dict[str, object]] = []
    projection_passed = True
    for case in RELIABILITY_CASES:
        current_request = _diagnostic_request(case, "current")
        current_prompt = provider.render_prompt(current_request)
        for arm in ARMS:
            request = _diagnostic_request(case, arm)
            payload = provider.render_payload(request)
            prompt = provider.render_prompt(request)
            raw_states = payload.get("object_local_states", [])
            state = raw_states[0] if isinstance(raw_states, list) and raw_states else {}
            histories = state.get("historical_states", []) if isinstance(state, dict) else []
            history_count = len(histories) if isinstance(histories, list) else 0
            expected_history_count = 0 if arm == "current" else len(case.spec.exact_history)
            exact_evidence_hidden = all(
                content not in prompt for content in case.spec.exact_evidence
            )
            policy_complete = all(marker in prompt for marker in _DIAGNOSTIC_POLICY_MARKERS)
            vocabulary_complete = all(token in prompt for token in _DIAGNOSTIC_VOCABULARY)
            arm_passed = (
                history_count == expected_history_count
                and exact_evidence_hidden
                and policy_complete
                and vocabulary_complete
                and request.allowed_tools == (SemanticToolName.ANSWER,)
                and request.object_state_target_handles == ()
                and len(prompt) <= RENDERED_PROMPT_LIMIT
            )
            projection_passed = projection_passed and arm_passed
            projections.append(
                {
                    "case_id": case.diagnostic.case_id,
                    "arm": arm,
                    "passed": arm_passed,
                    "history_count": history_count,
                    "expected_history_count": expected_history_count,
                    "exact_evidence_hidden": exact_evidence_hidden,
                    "diagnostic_policy_complete": policy_complete,
                    "diagnostic_vocabulary_complete": vocabulary_complete,
                    "prompt_characters": len(prompt),
                    "added_prompt_characters": len(prompt) - len(current_prompt),
                    "request_digest": _digest(request.model_dump(mode="json")),
                    "provider_payload_digest": _digest(payload),
                }
            )
    outcomes = _scripted_outcomes()
    summary = summarize(outcomes)
    passed = projection_passed and bool(summary["passed"])
    return {
        "schema_version": 1,
        "kind": "state-history-synthesis-routing-reliability-provider-free-preflight",
        "assay_version": ASSAY_VERSION,
        "scorer_version": SCORER_VERSION,
        "base_assay_version": "state-history-synthesis-routing-v6",
        "provider_free": True,
        "semantic_attempts": 0,
        "executed_provider_calls": 0,
        "case_count": len(RELIABILITY_CASES),
        "arm_count": len(ARMS),
        "physical_call_cap_if_live": PHYSICAL_CALL_LIMIT,
        "automatic_history_selection_implemented": False,
        "projections": projections,
        "scripted_summary": summary,
        "case_expectations": [
            {
                "case_id": case.diagnostic.case_id,
                "expected_new_meaning": case.diagnostic.expected_new_meaning,
                "matters_now": case.diagnostic.expected_matters_now,
                "durable_reusable": case.diagnostic.expected_durable_reusable,
                "resolution_status": case.diagnostic.expected_resolution_status.value,
                "semantic_destination": case.diagnostic.expected_semantic_destination.value,
                "requires_source_inspection": case.diagnostic.expected_source_inspection,
                "next_action": case.diagnostic.expected_next_action.value,
            }
            for case in RELIABILITY_CASES
        ],
        "corpus_digest": _digest(
            [
                {
                    "spec": case.spec.__dict__,
                    "diagnostic": case.diagnostic.__dict__,
                    "scripted_synthesis": case.scripted_synthesis,
                }
                for case in RELIABILITY_CASES
            ]
        ),
        "passed": passed,
    }


def _call_record(record: ModelCallRecord) -> dict[str, object]:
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
        "prompt_component_sizes": (
            None
            if record.prompt_component_sizes is None
            else record.prompt_component_sizes.__dict__
        ),
        "semantic_run_id": record.semantic_run_id,
    }


def _runtime_manifest() -> dict[str, object]:
    root = Path(__file__).resolve().parents[1]
    files = {
        path: hashlib.sha256((root / path).read_bytes()).hexdigest() for path in _RUNTIME_FILES
    }
    commit = subprocess.run(
        ("git", "rev-parse", "HEAD"),
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    dirty = bool(
        subprocess.run(
            ("git", "status", "--porcelain"),
            cwd=root,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    )
    return {"digest": _digest(files), "files": files, "git_commit": commit, "git_dirty": dirty}


def _write_immutable(path: Path, receipt: dict[str, object]) -> None:
    rendered = json.dumps(receipt, indent=2, sort_keys=True, default=str) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8") as stream:
            stream.write(rendered)
    except FileExistsError:
        if path.read_text(encoding="utf-8") != rendered:
            raise RuntimeError(f"refusing to overwrite a differing receipt: {path}") from None


def _run_live(args: argparse.Namespace) -> int:
    if len(RELIABILITY_CASES) * len(ARMS) != PHYSICAL_CALL_LIMIT:
        raise RuntimeError("the frozen reliability assay must contain exactly 24 calls")
    manifest = _runtime_manifest()
    if manifest["git_dirty"]:
        raise RuntimeError("live reliability assay requires committed, clean runtime bytes")
    adapter = BudgetedModelAdapter(
        CodexCliProvider(
            CodexCliConfig(
                model=args.model,
                reasoning_effort=args.reasoning_effort,
                timeout_seconds=args.timeout_seconds,
            )
        ),
        physical_call_limit=PHYSICAL_CALL_LIMIT,
        rendered_prompt_character_limit=RENDERED_PROMPT_LIMIT,
    )
    outcomes: list[dict[str, Any]] = []
    for case in RELIABILITY_CASES:
        for arm in ARMS:
            request = _diagnostic_request(case, arm)
            response: SemanticTurnResponse | None = None
            diagnostic: SynthesisRoutingDiagnostic | None = None
            provider_error: Exception | None = None
            diagnostic_error: Exception | None = None
            try:
                response = adapter.deliberate(request)
            except Exception as caught:
                provider_error = caught
            if response is not None:
                try:
                    diagnostic = _parse_diagnostic(response)
                except Exception as caught:
                    diagnostic_error = caught
            outcomes.append(
                {
                    "case_id": case.diagnostic.case_id,
                    "arm": arm,
                    "request_digest": _digest(request.model_dump(mode="json")),
                    "response": None if response is None else response.model_dump(mode="json"),
                    "diagnostic": (
                        None if diagnostic is None else diagnostic.model_dump(mode="json")
                    ),
                    "score": (
                        None
                        if diagnostic is None
                        else score_diagnostic(case.diagnostic, arm, diagnostic)
                    ),
                    "failure_category": (
                        None
                        if provider_error is None
                        else getattr(provider_error, "failure_category", None)
                        or type(provider_error).__name__
                    ),
                    "provider_error_type": (
                        None if provider_error is None else type(provider_error).__name__
                    ),
                    "diagnostic_error": (
                        None if diagnostic_error is None else type(diagnostic_error).__name__
                    ),
                    "diagnostic_error_message": (
                        None if diagnostic_error is None else str(diagnostic_error)
                    ),
                }
            )
    summary = summarize(outcomes)
    receipt: dict[str, object] = {
        "schema_version": 1,
        "kind": "state-history-synthesis-routing-reliability-live-assay",
        "assay_version": ASSAY_VERSION,
        "scorer_version": SCORER_VERSION,
        "base_assay_version": "state-history-synthesis-routing-v6",
        "provider_free": False,
        "model": args.model,
        "reasoning_effort": args.reasoning_effort,
        "case_count": len(RELIABILITY_CASES),
        "arm_count": len(ARMS),
        "physical_call_cap": PHYSICAL_CALL_LIMIT,
        "physical_model_calls": len(adapter.records),
        "automatic_history_selection_implemented": False,
        "runtime_manifest": manifest,
        "outcomes": outcomes,
        "model_call_records": [_call_record(record) for record in adapter.records],
        "summary": summary,
        "created_at": datetime.now(UTC).isoformat(),
    }
    receipt["receipt_digest"] = _digest(receipt)
    _write_immutable(args.output, receipt)
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if bool(summary["passed"]) else 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--provider-free", action="store_true")
    mode.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument("--reasoning-effort", default="medium")
    parser.add_argument("--timeout-seconds", type=float, default=180)
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error("--output must name a new immutable receipt")
    if args.provider_free:
        receipt = build_provider_free_receipt()
        _write_immutable(args.output, receipt)
        print(json.dumps(receipt, indent=2, sort_keys=True))
        return 0 if bool(receipt["passed"]) else 1
    return _run_live(args)


if __name__ == "__main__":
    raise SystemExit(main())
