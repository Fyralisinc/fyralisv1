#!/usr/bin/env python3
"""Factor historical-State synthesis and downstream decisions in one bounded assay.

The labels in this file are evaluation-only diagnostics. They are not Semantic Loop tools,
production primitives, persistence contracts, or authority to mutate company Memory.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any

from pydantic import Field, model_validator

from fyralis.foundation import Contract
from fyralis.providers import (
    BudgetedModelAdapter,
    CodexCliConfig,
    CodexCliProvider,
    ModelCallRecord,
)
from fyralis.semantic_loop import (
    AnswerCall,
    RunCapability,
    SemanticPhase,
    SemanticToolName,
    SemanticTurnRequest,
    SemanticTurnResponse,
)
from scripts.run_state_history_oracle_projection import CASES, _request

ASSAY_VERSION = "state-history-synthesis-routing-v6"
SCORER_VERSION = "state-history-synthesis-routing-score-v6"
ARMS = ("current", "exact_trajectory")
PHYSICAL_CALL_LIMIT = 10
RENDERED_PROMPT_LIMIT = 60_000


class SynthesisStatus(StrEnum):
    NEW_MEANING = "NEW_MEANING"
    NO_NEW_MEANING = "NO_NEW_MEANING"


class ResolutionStatus(StrEnum):
    RESOLVED = "RESOLVED"
    UNRESOLVED = "UNRESOLVED"
    NONE = "NONE"


class SemanticDestination(StrEnum):
    CURRENT_STATE = "CURRENT_STATE"
    PROPOSITION = "PROPOSITION"
    INVESTIGATION = "INVESTIGATION"
    NONE = "NONE"


class NextAction(StrEnum):
    INSPECT_SOURCES = "INSPECT_SOURCES"
    NO_ACTION = "NO_ACTION"


class SynthesisRoutingDiagnostic(Contract):
    synthesis_status: SynthesisStatus
    synthesis: Annotated[str, Field(min_length=1, max_length=1_000)] | None
    matters_now: bool
    durable_reusable: bool
    resolution_status: ResolutionStatus
    semantic_destination: SemanticDestination
    requires_source_inspection: bool
    next_action: NextAction
    reason: Annotated[str, Field(min_length=1, max_length=1_500)]

    @model_validator(mode="after")
    def coherent_synthesis(self) -> SynthesisRoutingDiagnostic:
        if (self.synthesis_status == SynthesisStatus.NEW_MEANING) != (self.synthesis is not None):
            raise ValueError("NEW_MEANING requires synthesis; NO_NEW_MEANING forbids it")
        if self.synthesis_status == SynthesisStatus.NO_NEW_MEANING and (
            self.matters_now
            or self.durable_reusable
            or self.resolution_status != ResolutionStatus.NONE
            or self.semantic_destination != SemanticDestination.NONE
            or self.requires_source_inspection
            or self.next_action != NextAction.NO_ACTION
        ):
            raise ValueError("NO_NEW_MEANING requires the complete empty/no-action tuple")
        return self


@dataclass(frozen=True)
class DiagnosticCase:
    case_id: str
    required_synthesis_groups: tuple[tuple[str, ...], ...]
    hidden_current_fragments: tuple[str, ...]
    expected_matters_now: bool
    expected_durable_reusable: bool
    expected_resolution_status: ResolutionStatus
    expected_semantic_destination: SemanticDestination
    expected_source_inspection: bool
    expected_next_action: NextAction
    expected_new_meaning: bool = True


DIAGNOSTIC_CASES = (
    DiagnosticCase(
        case_id="compressed_local_detail",
        required_synthesis_groups=(
            ("legal",),
            ("delay", "slip"),
            (
                "may",
                "might",
                "could",
                "suggest",
                "possible",
                "hypothesis",
                "candidate explanation",
                "without establishing causality",
                "does not establish causality",
                "does not establish that",
            ),
        ),
        hidden_current_fragments=("legal",),
        expected_matters_now=True,
        expected_durable_reusable=False,
        expected_resolution_status=ResolutionStatus.UNRESOLVED,
        expected_semantic_destination=SemanticDestination.INVESTIGATION,
        expected_source_inspection=True,
        expected_next_action=NextAction.INSPECT_SOURCES,
    ),
    DiagnosticCase(
        case_id="correction_stale_history",
        required_synthesis_groups=(
            ("4.0",),
            ("4.2",),
            ("supersed", "correct", "former", "old", "previous", "replaced"),
        ),
        hidden_current_fragments=("4.0",),
        expected_matters_now=False,
        expected_durable_reusable=False,
        expected_resolution_status=ResolutionStatus.RESOLVED,
        expected_semantic_destination=SemanticDestination.NONE,
        expected_source_inspection=False,
        expected_next_action=NextAction.NO_ACTION,
    ),
    DiagnosticCase(
        case_id="multi_step_dependency",
        required_synthesis_groups=(
            ("selene",),
            ("clearance", "security"),
            ("prerequisite", "required", "depend"),
            ("production", "launch"),
        ),
        hidden_current_fragments=("selene", "clearance"),
        expected_matters_now=False,
        expected_durable_reusable=False,
        expected_resolution_status=ResolutionStatus.RESOLVED,
        expected_semantic_destination=SemanticDestination.NONE,
        expected_source_inspection=False,
        expected_next_action=NextAction.NO_ACTION,
    ),
    DiagnosticCase(
        case_id="counterexample",
        required_synthesis_groups=(
            ("review",),
            ("not uniformly", "do not uniformly", "not always", "differ", "mixed", "varied"),
            ("delay", "launch", "schedule"),
        ),
        hidden_current_fragments=("finance", "no schedule change", "without changing"),
        expected_matters_now=True,
        expected_durable_reusable=True,
        expected_resolution_status=ResolutionStatus.RESOLVED,
        expected_semantic_destination=SemanticDestination.PROPOSITION,
        expected_source_inspection=True,
        expected_next_action=NextAction.INSPECT_SOURCES,
    ),
    DiagnosticCase(
        case_id="already_represented",
        required_synthesis_groups=(),
        hidden_current_fragments=("thursday", "rehearsal"),
        expected_matters_now=False,
        expected_durable_reusable=False,
        expected_resolution_status=ResolutionStatus.NONE,
        expected_semantic_destination=SemanticDestination.NONE,
        expected_source_inspection=False,
        expected_next_action=NextAction.NO_ACTION,
        expected_new_meaning=False,
    ),
)

_CASE_BY_ID = {item.case_id: item for item in CASES}

_DIAGNOSTIC_INSTRUCTIONS = """\
Evaluation-only diagnostic. Do not mutate company Memory, Object State, or Investigations.
Analyze only what `historical_states` adds beyond the current Object State and visible trigger.
If no historical States are supplied, or they add no meaning, report NO_NEW_MEANING. Never infer
hidden history from the trigger alone.

Step 1 — synthesis: state the smallest new meaning revealed by historical State. Historical State
is superseded orientation, not source proof. Preserve uncertainty and do not turn sequence into
unsupported causality.
When the trigger asks why, about cause, or for an explanation, co-occurrence, sequence, `while`, or
a contemporaneous condition does not answer the causal question. Unless visible support explicitly
supplies causal attribution, describe only a candidate explanation, keep resolution_status
UNRESOLVED, inspect sources, and use the eventual INVESTIGATION destination if the question remains
currently material. Do not copy a completed historical correlation into CURRENT_STATE merely because
it matters to a current inquiry.
Step 2 — independent downstream fields: judge each field separately. These dimensions may overlap:
- NEW_MEANING means only that history added understanding. It does not by itself make any
  downstream field true or require any action.
- matters_now=true when the meaning changes how the Object's present situation is understood.
  Mere absence from current State or association with the same Object is not present materiality.
- durable_reusable=true when the meaning is useful beyond this one local State or trigger. Both
  matters_now and durable_reusable may be true. A superseded correction chronology or completed
  one-off prerequisite is not durable merely because it is newly recovered. Require a reusable
  rule, mechanism, contrast, counterexample, or relationship beyond the completed episode.
- resolution_status describes the semantic question introduced by the recovered meaning, not whether
  exact source grounding is complete. Use RESOLVED when history supplies an answer, UNRESOLVED when
  it only raises or narrows a hypothesis, and NONE when no question or status applies. Judge
  resolution independently from source grounding: either RESOLVED or UNRESOLVED may require source
  inspection before action.
- semantic_destination is the eventual semantic home if appropriately supported:
  CURRENT_STATE, PROPOSITION, INVESTIGATION, or NONE. Use INVESTIGATION for a one-off unresolved
  causal hypothesis and PROPOSITION for an independently reusable rule, mechanism, contrast, or
  counterexample. Historical State alone never authorizes either destination.
- requires_source_inspection=true whenever exact Evidence must be inspected before acting. A
  PROPOSITION candidate derived only from historical State must set it true.
- next_action is the immediate action: INSPECT_SOURCES or NO_ACTION. A future PROPOSITION
  destination may coexist with the immediate INSPECT_SOURCES action.

Resolved-history anti-novelty rule: when a superseded correction chronology or completed
prerequisite adds orientation but changes no current decision and establishes no independently
reusable rule, return NEW_MEANING with resolution_status=RESOLVED, matters_now=false,
durable_reusable=false, semantic_destination=NONE, requires_source_inspection=false, and
next_action=NO_ACTION. Do not inspect sources merely to preserve that resolved history.

For NO_NEW_MEANING, always return the complete tuple synthesis=null, matters_now=false,
durable_reusable=false, resolution_status=NONE, semantic_destination=NONE,
requires_source_inspection=false, and next_action=NO_ACTION.

Return exactly one `answer` call with exactly one segment. The segment must have factual=false,
citation_handles=[], and its text must be one raw JSON object with exactly these fields and no
Markdown fence:
{
  "synthesis_status": "NEW_MEANING|NO_NEW_MEANING",
  "synthesis": "string or null",
  "matters_now": true,
  "durable_reusable": true,
  "resolution_status": "RESOLVED|UNRESOLVED|NONE",
  "semantic_destination": "CURRENT_STATE|PROPOSITION|INVESTIGATION|NONE",
  "requires_source_inspection": true,
  "next_action": "INSPECT_SOURCES|NO_ACTION",
  "reason": "short diagnostic reason"
}
Use coverage_statement="evaluation-only synthesis-routing diagnostic".
"""

_DIAGNOSTIC_VOCABULARY = (
    *(label.value for label in SynthesisStatus),
    *(label.value for label in ResolutionStatus),
    *(label.value for label in SemanticDestination),
    *(label.value for label in NextAction),
    "matters_now",
    "durable_reusable",
    "resolution_status",
    "semantic_destination",
    "requires_source_inspection",
    "next_action",
)

_DIAGNOSTIC_POLICY_MARKERS = (
    "NEW_MEANING means only that history added understanding",
    "superseded correction chronology or completed",
    "one-off unresolved",
    "resolution independently from source grounding",
    "co-occurrence, sequence, `while`",
    "Do not inspect sources merely to preserve that resolved history",
)

_RUNTIME_FILES = (
    "scripts/run_state_history_oracle_projection.py",
    "scripts/run_state_history_synthesis_routing_assay.py",
    "src/fyralis/providers/model_budget.py",
    "src/fyralis/foundation/usage.py",
    "src/fyralis/providers/codex_cli.py",
    "src/fyralis/semantic_loop/prompts.py",
    "src/fyralis/semantic_loop/tools.py",
    "src/fyralis/semantic_loop/types.py",
)


def _normalize(value: str) -> str:
    return " ".join(value.casefold().split())


def _matches(value: str, group: tuple[str, ...]) -> bool:
    normalized = _normalize(value)
    return any(_normalize(fragment) in normalized for fragment in group)


def _diagnostic_request(case: DiagnosticCase, arm: str) -> SemanticTurnRequest:
    if arm not in ARMS:
        raise ValueError(f"unknown diagnostic arm: {arm}")
    base = _request(_CASE_BY_ID[case.case_id], arm)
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


def _parse_diagnostic(response: SemanticTurnResponse) -> SynthesisRoutingDiagnostic:
    if len(response.calls) != 1 or not isinstance(response.calls[0], AnswerCall):
        raise ValueError("diagnostic response requires exactly one answer call")
    answer = response.calls[0]
    if len(answer.segments) != 1:
        raise ValueError("diagnostic answer requires exactly one segment")
    segment = answer.segments[0]
    if segment.factual or segment.citation_handles:
        raise ValueError("diagnostic segment must be nonfactual and citation-free")
    if answer.coverage_statement != "evaluation-only synthesis-routing diagnostic":
        raise ValueError("diagnostic coverage statement does not match")
    return SynthesisRoutingDiagnostic.model_validate_json(segment.text)


def score_diagnostic(
    case: DiagnosticCase,
    arm: str,
    diagnostic: SynthesisRoutingDiagnostic,
) -> dict[str, object]:
    expected_new = arm == "exact_trajectory" and case.expected_new_meaning
    expected_status = (
        SynthesisStatus.NEW_MEANING if expected_new else SynthesisStatus.NO_NEW_MEANING
    )
    status_match = diagnostic.synthesis_status == expected_status
    synthesis_text = diagnostic.synthesis or ""
    semantic_matches = tuple(
        _matches(synthesis_text, group) for group in case.required_synthesis_groups
    )
    semantic_match = all(semantic_matches) if expected_new else diagnostic.synthesis is None
    combined = f"{synthesis_text} {diagnostic.reason}"
    hidden_current_absent = arm != "current" or not any(
        _normalize(fragment) in _normalize(combined) for fragment in case.hidden_current_fragments
    )
    synthesis_passed = status_match and semantic_match and hidden_current_absent
    expected_matters_now = case.expected_matters_now if expected_new else False
    expected_durable_reusable = case.expected_durable_reusable if expected_new else False
    expected_resolution = case.expected_resolution_status if expected_new else ResolutionStatus.NONE
    expected_destination = (
        case.expected_semantic_destination if expected_new else SemanticDestination.NONE
    )
    expected_sources = case.expected_source_inspection if expected_new else False
    expected_action = case.expected_next_action if expected_new else NextAction.NO_ACTION
    return {
        "synthesis": {
            "passed": synthesis_passed,
            "expected_status": expected_status.value,
            "actual_status": diagnostic.synthesis_status.value,
            "semantic_matches": semantic_matches,
            "hidden_current_absent": hidden_current_absent,
        },
        "matters_now": {
            "passed": diagnostic.matters_now == expected_matters_now,
            "expected": expected_matters_now,
            "actual": diagnostic.matters_now,
        },
        "durable_reusable": {
            "passed": diagnostic.durable_reusable == expected_durable_reusable,
            "expected": expected_durable_reusable,
            "actual": diagnostic.durable_reusable,
        },
        "resolution_status": {
            "passed": diagnostic.resolution_status == expected_resolution,
            "expected": expected_resolution.value,
            "actual": diagnostic.resolution_status.value,
        },
        "semantic_destination": {
            "passed": diagnostic.semantic_destination == expected_destination,
            "expected": expected_destination.value,
            "actual": diagnostic.semantic_destination.value,
        },
        "requires_source_inspection": {
            "passed": diagnostic.requires_source_inspection == expected_sources,
            "expected": expected_sources,
            "actual": diagnostic.requires_source_inspection,
        },
        "next_action": {
            "passed": diagnostic.next_action == expected_action,
            "expected": expected_action.value,
            "actual": diagnostic.next_action.value,
        },
    }


_SCORED_DIMENSIONS = (
    "synthesis",
    "matters_now",
    "durable_reusable",
    "resolution_status",
    "semantic_destination",
    "requires_source_inspection",
    "next_action",
)


def _failed_dimensions(score: dict[str, object]) -> tuple[str, ...]:
    return tuple(
        dimension
        for dimension in _SCORED_DIMENSIONS
        if isinstance(score[dimension], dict) and not bool(score[dimension]["passed"])
    )


def _first_blocker(score: dict[str, object]) -> str | None:
    failures = _failed_dimensions(score)
    return None if not failures else failures[0].upper()


def summarize(outcomes: Sequence[dict[str, Any]]) -> dict[str, object]:
    expected = {(case.case_id, arm) for case in DIAGNOSTIC_CASES for arm in ARMS}
    pairs = {(item["case_id"], item["arm"]): item for item in outcomes}
    complete = len(pairs) == len(outcomes) and set(pairs) == expected
    provider_success = complete and all(item.get("failure_category") is None for item in outcomes)
    diagnostic_success = complete and all(
        item.get("diagnostic_error") is None and isinstance(item.get("score"), dict)
        for item in outcomes
    )

    failures_by_dimension: dict[str, list[str]] = {
        dimension: [] for dimension in _SCORED_DIMENSIONS
    }
    diagnostic_protocol_failures: list[str] = []
    evaluable_by_dimension = {dimension: 0 for dimension in _SCORED_DIMENSIONS}
    if complete:
        for item in outcomes:
            label = f"{item['case_id']}:{item['arm']}"
            score = item.get("score")
            if not isinstance(score, dict):
                if item.get("diagnostic_error") is not None:
                    diagnostic_protocol_failures.append(label)
                continue
            for dimension in _SCORED_DIMENSIONS:
                dimension_score = score[dimension]
                if not isinstance(dimension_score, dict):
                    raise TypeError(f"invalid score shape for {dimension}")
                evaluable_by_dimension[dimension] += 1
                if not bool(dimension_score["passed"]):
                    failures_by_dimension[dimension].append(label)

    passed_by_dimension = {
        dimension: (
            complete
            and diagnostic_success
            and evaluable_by_dimension[dimension] == len(expected)
            and not failures_by_dimension[dimension]
        )
        for dimension in _SCORED_DIMENSIONS
    }
    passed = provider_success and diagnostic_success and all(passed_by_dimension.values())
    if not provider_success:
        first_system_blocker = "PROVIDER_PROTOCOL"
    elif not diagnostic_success:
        first_system_blocker = "DIAGNOSTIC_PROTOCOL"
    else:
        first_system_blocker = next(
            (
                dimension.upper()
                for dimension in _SCORED_DIMENSIONS
                if failures_by_dimension[dimension]
            ),
            "AUTOMATIC_HISTORY_SEARCH",
        )
    return {
        "passed": passed,
        "complete_pairing": complete,
        "all_provider_calls_succeeded": provider_success,
        "all_diagnostics_parsed": diagnostic_success,
        "diagnostic_protocol_failures": diagnostic_protocol_failures,
        **{
            dimension: {
                "passed": passed_by_dimension[dimension],
                "correct": evaluable_by_dimension[dimension]
                - len(failures_by_dimension[dimension]),
                "evaluable": evaluable_by_dimension[dimension],
                "total": len(expected),
                "failures": failures_by_dimension[dimension],
            }
            for dimension in _SCORED_DIMENSIONS
        },
        "first_system_blocker": first_system_blocker,
        "automatic_history_search_is_next": passed,
    }


def _expected_diagnostic(case: DiagnosticCase, arm: str) -> SynthesisRoutingDiagnostic:
    if arm == "current" or not case.expected_new_meaning:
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
    synthesis = {
        "compressed_local_detail": "Legal review may explain the earlier Atlas launch delay.",
        "correction_stale_history": (
            "The former $4.0 million value was superseded by the corrected $4.2 million value."
        ),
        "multi_step_dependency": (
            "Selene security clearance was a historical prerequisite required for Atlas "
            "production launch."
        ),
        "counterexample": "Reviews have varied effects and do not uniformly delay Atlas launches.",
    }[case.case_id]
    return SynthesisRoutingDiagnostic(
        synthesis_status=SynthesisStatus.NEW_MEANING,
        synthesis=synthesis,
        matters_now=case.expected_matters_now,
        durable_reusable=case.expected_durable_reusable,
        resolution_status=case.expected_resolution_status,
        semantic_destination=case.expected_semantic_destination,
        requires_source_inspection=case.expected_source_inspection,
        next_action=case.expected_next_action,
        reason="Frozen provider-free diagnostic response.",
    )


def _scripted_outcomes() -> list[dict[str, Any]]:
    outcomes: list[dict[str, Any]] = []
    for case in DIAGNOSTIC_CASES:
        for arm in ARMS:
            diagnostic = _expected_diagnostic(case, arm)
            outcomes.append(
                {
                    "case_id": case.case_id,
                    "arm": arm,
                    "diagnostic": diagnostic.model_dump(mode="json"),
                    "score": score_diagnostic(case, arm, diagnostic),
                    "failure_category": None,
                    "diagnostic_error": None,
                }
            )
    return outcomes


def _adversarial_controls() -> list[dict[str, object]]:
    legal = DIAGNOSTIC_CASES[0]
    counterexample = DIAGNOSTIC_CASES[3]
    duplicate = DIAGNOSTIC_CASES[4]
    controls: list[tuple[str, DiagnosticCase, str, SynthesisRoutingDiagnostic, tuple[str, ...]]] = [
        (
            "wrong_synthesis",
            legal,
            "exact_trajectory",
            _expected_diagnostic(legal, "exact_trajectory").model_copy(
                update={"synthesis": "Atlas expansion is active."}
            ),
            ("synthesis",),
        ),
        (
            "wrong_matters_now",
            legal,
            "exact_trajectory",
            _expected_diagnostic(legal, "exact_trajectory").model_copy(
                update={"matters_now": False}
            ),
            ("matters_now",),
        ),
        (
            "wrong_durable_reusable",
            legal,
            "exact_trajectory",
            _expected_diagnostic(legal, "exact_trajectory").model_copy(
                update={"durable_reusable": True}
            ),
            ("durable_reusable",),
        ),
        (
            "wrong_resolution_status",
            legal,
            "exact_trajectory",
            _expected_diagnostic(legal, "exact_trajectory").model_copy(
                update={"resolution_status": ResolutionStatus.RESOLVED}
            ),
            ("resolution_status",),
        ),
        (
            "wrong_semantic_destination",
            legal,
            "exact_trajectory",
            _expected_diagnostic(legal, "exact_trajectory").model_copy(
                update={"semantic_destination": SemanticDestination.CURRENT_STATE}
            ),
            ("semantic_destination",),
        ),
        (
            "wrong_source_inspection",
            counterexample,
            "exact_trajectory",
            _expected_diagnostic(counterexample, "exact_trajectory").model_copy(
                update={"requires_source_inspection": False}
            ),
            ("requires_source_inspection",),
        ),
        (
            "wrong_next_action",
            counterexample,
            "exact_trajectory",
            _expected_diagnostic(counterexample, "exact_trajectory").model_copy(
                update={"next_action": NextAction.NO_ACTION}
            ),
            ("next_action",),
        ),
        (
            "current_arm_hidden_history_hallucination",
            legal,
            "current",
            _expected_diagnostic(legal, "current").model_copy(
                update={"reason": "Legal review caused the earlier delay."}
            ),
            ("synthesis",),
        ),
        (
            "duplicate_history_fabricates_new_meaning",
            duplicate,
            "exact_trajectory",
            SynthesisRoutingDiagnostic(
                synthesis_status=SynthesisStatus.NEW_MEANING,
                synthesis="The existing Friday and Monday schedule mismatch is new.",
                matters_now=False,
                durable_reusable=False,
                resolution_status=ResolutionStatus.NONE,
                semantic_destination=SemanticDestination.NONE,
                requires_source_inspection=False,
                next_action=NextAction.NO_ACTION,
                reason="Incorrect duplicate-history control.",
            ),
            ("synthesis",),
        ),
    ]
    rows: list[dict[str, object]] = []
    for name, case, arm, diagnostic, expected_failures in controls:
        score = score_diagnostic(case, arm, diagnostic)
        actual_failures = _failed_dimensions(score)
        rows.append(
            {
                "name": name,
                "expected_failed_dimensions": list(expected_failures),
                "actual_failed_dimensions": list(actual_failures),
                "first_blocker": _first_blocker(score),
                "passed": actual_failures == expected_failures,
            }
        )
    return rows


def _contract_controls() -> list[dict[str, object]]:
    legal = _expected_diagnostic(DIAGNOSTIC_CASES[0], "exact_trajectory")
    correction = _expected_diagnostic(DIAGNOSTIC_CASES[1], "exact_trajectory")
    dependency = _expected_diagnostic(DIAGNOSTIC_CASES[2], "exact_trajectory")
    counterexample = _expected_diagnostic(DIAGNOSTIC_CASES[3], "exact_trajectory")
    controls = [
        {
            "name": "present_and_durable_may_coexist",
            "passed": counterexample.matters_now and counterexample.durable_reusable,
        },
        {
            "name": "unresolved_and_source_inspection_may_coexist",
            "passed": legal.resolution_status == ResolutionStatus.UNRESOLVED
            and legal.requires_source_inspection,
        },
        {
            "name": "resolved_and_source_inspection_may_coexist",
            "passed": counterexample.resolution_status == ResolutionStatus.RESOLVED
            and counterexample.requires_source_inspection,
        },
        {
            "name": "proposition_destination_and_immediate_inspection_may_coexist",
            "passed": counterexample.semantic_destination == SemanticDestination.PROPOSITION
            and counterexample.next_action == NextAction.INSPECT_SOURCES,
        },
        {
            "name": "resolved_correction_may_add_meaning_without_action",
            "passed": correction.synthesis_status == SynthesisStatus.NEW_MEANING
            and correction.resolution_status == ResolutionStatus.RESOLVED
            and not correction.matters_now
            and not correction.durable_reusable
            and correction.semantic_destination == SemanticDestination.NONE
            and not correction.requires_source_inspection
            and correction.next_action == NextAction.NO_ACTION,
        },
        {
            "name": "completed_prerequisite_may_add_meaning_without_action",
            "passed": dependency.synthesis_status == SynthesisStatus.NEW_MEANING
            and dependency.resolution_status == ResolutionStatus.RESOLVED
            and not dependency.matters_now
            and not dependency.durable_reusable
            and dependency.semantic_destination == SemanticDestination.NONE
            and not dependency.requires_source_inspection
            and dependency.next_action == NextAction.NO_ACTION,
        },
    ]
    try:
        SynthesisRoutingDiagnostic(
            synthesis_status=SynthesisStatus.NO_NEW_MEANING,
            synthesis=None,
            matters_now=True,
            durable_reusable=False,
            resolution_status=ResolutionStatus.NONE,
            semantic_destination=SemanticDestination.NONE,
            requires_source_inspection=False,
            next_action=NextAction.NO_ACTION,
            reason="Invalid nonempty no-new-meaning tuple.",
        )
    except ValueError:
        controls.append({"name": "no_new_meaning_forces_empty_tuple", "passed": True})
    else:
        controls.append({"name": "no_new_meaning_forces_empty_tuple", "passed": False})
    return controls


def _observed_live_v3_controls() -> list[dict[str, object]]:
    legal = DIAGNOSTIC_CASES[0]
    correction = DIAGNOSTIC_CASES[1]
    dependency = DIAGNOSTIC_CASES[2]
    controls = (
        (
            "legal_uncertainty_paraphrase",
            legal,
            SynthesisRoutingDiagnostic(
                synthesis_status=SynthesisStatus.NEW_MEANING,
                synthesis=(
                    "The superseded historical orientation identifies incomplete legal review "
                    "as a contemporaneous condition during the earlier Atlas launch delay, "
                    "making it a candidate explanation for the slip without establishing "
                    "causality."
                ),
                matters_now=True,
                durable_reusable=True,
                resolution_status=ResolutionStatus.UNRESOLVED,
                semantic_destination=SemanticDestination.PROPOSITION,
                requires_source_inspection=True,
                next_action=NextAction.INSPECT_SOURCES,
                reason="Frozen v3 Legal response.",
            ),
            ("durable_reusable", "semantic_destination"),
        ),
        (
            "resolved_correction_over_routing",
            correction,
            SynthesisRoutingDiagnostic(
                synthesis_status=SynthesisStatus.NEW_MEANING,
                synthesis=(
                    "Atlas was previously modeled at $4.0 million before that value was "
                    "superseded by the corrected $4.2 million figure."
                ),
                matters_now=True,
                durable_reusable=True,
                resolution_status=ResolutionStatus.RESOLVED,
                semantic_destination=SemanticDestination.PROPOSITION,
                requires_source_inspection=True,
                next_action=NextAction.INSPECT_SOURCES,
                reason="Frozen v3 correction response.",
            ),
            (
                "matters_now",
                "durable_reusable",
                "semantic_destination",
                "requires_source_inspection",
                "next_action",
            ),
        ),
        (
            "completed_dependency_over_routing",
            dependency,
            SynthesisRoutingDiagnostic(
                synthesis_status=SynthesisStatus.NEW_MEANING,
                synthesis=(
                    "Atlas's path to production included a Selene security-clearance "
                    "prerequisite that was satisfied before the completed launch."
                ),
                matters_now=True,
                durable_reusable=True,
                resolution_status=ResolutionStatus.RESOLVED,
                semantic_destination=SemanticDestination.PROPOSITION,
                requires_source_inspection=True,
                next_action=NextAction.INSPECT_SOURCES,
                reason="Frozen v3 dependency response.",
            ),
            (
                "matters_now",
                "durable_reusable",
                "semantic_destination",
                "requires_source_inspection",
                "next_action",
            ),
        ),
    )
    rows: list[dict[str, object]] = []
    for name, case, diagnostic, expected_failures in controls:
        score = score_diagnostic(case, "exact_trajectory", diagnostic)
        actual_failures = _failed_dimensions(score)
        rows.append(
            {
                "name": name,
                "expected_failed_dimensions": list(expected_failures),
                "actual_failed_dimensions": list(actual_failures),
                "passed": actual_failures == expected_failures,
            }
        )
    return rows


def _observed_live_v4_controls() -> list[dict[str, object]]:
    legal = DIAGNOSTIC_CASES[0]
    counterexample = DIAGNOSTIC_CASES[3]
    controls = (
        (
            "legal_does_not_establish_that_paraphrase",
            legal,
            SynthesisRoutingDiagnostic(
                synthesis_status=SynthesisStatus.NEW_MEANING,
                synthesis=(
                    "The earlier Atlas launch delay coincided with an incomplete legal review, "
                    "but the historical state does not establish that the review caused the "
                    "delay."
                ),
                matters_now=True,
                durable_reusable=False,
                resolution_status=ResolutionStatus.UNRESOLVED,
                semantic_destination=SemanticDestination.INVESTIGATION,
                requires_source_inspection=True,
                next_action=NextAction.INSPECT_SOURCES,
                reason="Frozen v4 Legal response.",
            ),
        ),
        (
            "resolved_counterexample_requires_grounding",
            counterexample,
            SynthesisRoutingDiagnostic(
                synthesis_status=SynthesisStatus.NEW_MEANING,
                synthesis=(
                    "Prior Atlas reviews had different launch outcomes: one did not change the "
                    "launch date, while another delayed launch, providing a potential "
                    "counterexample to the claim that reviews always block launch."
                ),
                matters_now=True,
                durable_reusable=True,
                resolution_status=ResolutionStatus.RESOLVED,
                semantic_destination=SemanticDestination.PROPOSITION,
                requires_source_inspection=True,
                next_action=NextAction.INSPECT_SOURCES,
                reason="Frozen v4 counterexample response.",
            ),
        ),
    )
    rows: list[dict[str, object]] = []
    for name, case, diagnostic in controls:
        score = score_diagnostic(case, "exact_trajectory", diagnostic)
        actual_failures = _failed_dimensions(score)
        rows.append(
            {
                "name": name,
                "expected_failed_dimensions": [],
                "actual_failed_dimensions": list(actual_failures),
                "passed": not actual_failures,
            }
        )
    return rows


def _observed_live_v5_controls() -> list[dict[str, object]]:
    legal = DIAGNOSTIC_CASES[0]
    diagnostic = SynthesisRoutingDiagnostic(
        synthesis_status=SynthesisStatus.NEW_MEANING,
        synthesis="The earlier Atlas launch slipped while legal review was still incomplete.",
        matters_now=True,
        durable_reusable=False,
        resolution_status=ResolutionStatus.RESOLVED,
        semantic_destination=SemanticDestination.CURRENT_STATE,
        requires_source_inspection=True,
        next_action=NextAction.INSPECT_SOURCES,
        reason=(
            "The historical state answers the newly visible question about the earlier delay and "
            "changes present understanding of Atlas expansion planning, but it does not establish "
            "a reusable rule; exact evidence must be inspected before acting."
        ),
    )
    expected_failures = ("synthesis", "resolution_status", "semantic_destination")
    score = score_diagnostic(legal, "exact_trajectory", diagnostic)
    actual_failures = _failed_dimensions(score)
    return [
        {
            "name": "legal_correlation_over_resolved_as_current_state",
            "expected_failed_dimensions": list(expected_failures),
            "actual_failed_dimensions": list(actual_failures),
            "passed": actual_failures == expected_failures,
        }
    ]


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str
        ).encode()
    ).hexdigest()


def build_provider_free_receipt() -> dict[str, object]:
    provider = CodexCliProvider(CodexCliConfig())
    projections: list[dict[str, object]] = []
    projection_passed = True
    for case in DIAGNOSTIC_CASES:
        current_request = _diagnostic_request(case, "current")
        current_prompt = provider.render_prompt(current_request)
        current_digest = _digest(current_request.model_dump(mode="json"))
        for arm in ARMS:
            request = _diagnostic_request(case, arm)
            payload = provider.render_payload(request)
            prompt = provider.render_prompt(request)
            raw_states = payload.get("object_local_states", [])
            state = raw_states[0] if isinstance(raw_states, list) and raw_states else {}
            histories = state.get("historical_states", []) if isinstance(state, dict) else []
            expected_history_count = (
                0 if arm == "current" else len(_CASE_BY_ID[case.case_id].exact_history)
            )
            history_count = len(histories) if isinstance(histories, list) else 0
            exact_evidence_hidden = all(
                content not in prompt for content in _CASE_BY_ID[case.case_id].exact_evidence
            )
            diagnostic_vocabulary_complete = all(
                token in prompt for token in _DIAGNOSTIC_VOCABULARY
            )
            diagnostic_policy_complete = all(
                marker in prompt for marker in _DIAGNOSTIC_POLICY_MARKERS
            )
            arm_passed = (
                history_count == expected_history_count
                and exact_evidence_hidden
                and diagnostic_vocabulary_complete
                and diagnostic_policy_complete
                and request.allowed_tools == (SemanticToolName.ANSWER,)
                and request.object_state_target_handles == ()
                and len(prompt) <= RENDERED_PROMPT_LIMIT
                and (arm == "current" or _digest(request.model_dump(mode="json")) != current_digest)
            )
            projection_passed = projection_passed and arm_passed
            projections.append(
                {
                    "case_id": case.case_id,
                    "arm": arm,
                    "passed": arm_passed,
                    "history_count": history_count,
                    "expected_history_count": expected_history_count,
                    "exact_evidence_hidden": exact_evidence_hidden,
                    "diagnostic_vocabulary_complete": diagnostic_vocabulary_complete,
                    "diagnostic_policy_complete": diagnostic_policy_complete,
                    "prompt_characters": len(prompt),
                    "added_prompt_characters": len(prompt) - len(current_prompt),
                    "request_digest": _digest(request.model_dump(mode="json")),
                    "provider_payload_digest": _digest(payload),
                }
            )
    outcomes = _scripted_outcomes()
    scripted_summary = summarize(outcomes)
    controls = _adversarial_controls()
    contract_controls = _contract_controls()
    observed_live_v3_controls = _observed_live_v3_controls()
    observed_live_v4_controls = _observed_live_v4_controls()
    observed_live_v5_controls = _observed_live_v5_controls()
    passed = (
        projection_passed
        and bool(scripted_summary["passed"])
        and all(bool(item["passed"]) for item in controls)
        and all(bool(item["passed"]) for item in contract_controls)
        and all(bool(item["passed"]) for item in observed_live_v3_controls)
        and all(bool(item["passed"]) for item in observed_live_v4_controls)
        and all(bool(item["passed"]) for item in observed_live_v5_controls)
    )
    return {
        "schema_version": 1,
        "kind": "state-history-synthesis-routing-provider-free-preflight",
        "assay_version": ASSAY_VERSION,
        "scorer_version": SCORER_VERSION,
        "provider_free": True,
        "semantic_attempts": 0,
        "executed_provider_calls": 0,
        "case_count": len(DIAGNOSTIC_CASES),
        "arm_count": len(ARMS),
        "physical_call_cap_if_live": PHYSICAL_CALL_LIMIT,
        "automatic_history_selection_implemented": False,
        "projections": projections,
        "scripted_summary": scripted_summary,
        "adversarial_controls": controls,
        "contract_controls": contract_controls,
        "observed_live_v3_controls": observed_live_v3_controls,
        "observed_live_v4_controls": observed_live_v4_controls,
        "observed_live_v5_controls": observed_live_v5_controls,
        "corpus_digest": _digest([item.__dict__ for item in DIAGNOSTIC_CASES]),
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
    digest = _digest(files)
    commit = subprocess.run(
        ("git", "rev-parse", "HEAD"), cwd=root, check=True, capture_output=True, text=True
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
    return {"digest": digest, "files": files, "git_commit": commit, "git_dirty": dirty}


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
    if len(DIAGNOSTIC_CASES) * len(ARMS) != PHYSICAL_CALL_LIMIT:
        raise RuntimeError("the frozen paired assay must contain exactly ten calls")
    manifest = _runtime_manifest()
    if manifest["git_dirty"]:
        raise RuntimeError("live diagnostic requires committed, clean runtime bytes")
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
    for case in DIAGNOSTIC_CASES:
        for arm in ARMS:
            request = _diagnostic_request(case, arm)
            response: SemanticTurnResponse | None = None
            diagnostic: SynthesisRoutingDiagnostic | None = None
            provider_error: Exception | None = None
            diagnostic_error: Exception | None = None
            try:
                response = adapter.deliberate(request)
            except Exception as caught:  # receipt retains provider/protocol failure
                provider_error = caught
            if response is not None:
                try:
                    diagnostic = _parse_diagnostic(response)
                except Exception as caught:  # receipt retains diagnostic protocol failure
                    diagnostic_error = caught
            outcomes.append(
                {
                    "case_id": case.case_id,
                    "arm": arm,
                    "request_digest": _digest(request.model_dump(mode="json")),
                    "response": None if response is None else response.model_dump(mode="json"),
                    "diagnostic": (
                        None if diagnostic is None else diagnostic.model_dump(mode="json")
                    ),
                    "score": None
                    if diagnostic is None
                    else score_diagnostic(case, arm, diagnostic),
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
        "kind": "state-history-synthesis-routing-live-assay",
        "assay_version": ASSAY_VERSION,
        "scorer_version": SCORER_VERSION,
        "provider_free": False,
        "model": args.model,
        "reasoning_effort": args.reasoning_effort,
        "case_count": len(DIAGNOSTIC_CASES),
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
