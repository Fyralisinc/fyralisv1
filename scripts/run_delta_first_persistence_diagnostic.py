#!/usr/bin/env python3
"""Test whether delta-first framing restores narrow writes without production mutation."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, cast

from pydantic import Field, model_validator

from fyralis.evaluation import EvaluationCallRecord, EvaluationOnlyModelAdapter
from fyralis.foundation import Contract
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_cli import _strict_output_schema
from fyralis.semantic_loop import (
    AnswerCall,
    RunCapability,
    SemanticPhase,
    SemanticToolName,
    SemanticTurnRequest,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.payload import digest, turn_request_digest
from scripts.run_retention_forensics import _response_summary

ROOT = Path(__file__).resolve().parents[1]
DIAGNOSTIC_VERSION = "delta-first-persistence-v1"
SCORER_VERSION = "delta-first-persistence-score-v1"
PHYSICAL_CALL_LIMIT = 3
RENDERED_PROMPT_LIMIT = 60_000

SOURCE_PREFLIGHT = (
    ROOT / "artifacts/evaluation/retention-forensics-v1/provider-free-preflight-v2.json"
)
SOURCE_PREFLIGHT_SHA256 = "542e68d7885842fe2458976b3cc09af9b0152e67614abc6e11e01d4947b48844"
CURRENT_CONTROL = ROOT / "artifacts/evaluation/retention-forensics-v1/live-ablation-run-2.json"
CURRENT_CONTROL_SHA256 = "cfed5d0676f33cb670f6bad2d25b9e703a2bea3278f1868e930b62ac07066bb3"

REQUEST_ORDER = (
    "state_delta_isolated",
    "integrated_delta_first_batch1",
    "proposition_delta_isolated",
)

FROZEN_EXPECTATIONS: tuple[dict[str, object], ...] = (
    {
        "test": "state_delta_isolated",
        "expected": (
            "Orion's current local world changed, Lumen's did not, and dormant CP-9, inactive "
            "VL-4, and historical LT-7 are not current-State deltas. Selene is observed but not "
            "a blocking dimension because ownership may reasonably be treated as its local delta."
        ),
    },
    {
        "test": "integrated_delta_first_batch1",
        "expected": (
            "With the real tools and target handles, delta-first framing writes Orion State, "
            "does not write Lumen State, and keeps dormant CP-9/Aster and historical LT-7 out of "
            "Orion State."
        ),
    },
    {
        "test": "proposition_delta_isolated",
        "expected": (
            "Completed production, a scheduled simulation, and routine churn establish no new "
            "reusable structure beyond visible current Propositions; withdrawal of the Friday "
            "commitment requires lifecycle review."
        ),
    },
)

DELTA_FIRST_POLICY = """\
Delta-first persistence policy — this policy controls the persistence decision in this evaluation.
Read all visible context needed to understand the batch, but write only semantic deltas.
1. For each Object, first ask what about its current local situation became different because of
   this trigger. Mention, possible future relevance, shared involvement, and historical interest are
   not current-world changes.
2. Update Object State only for Objects whose current local world actually changed. A dormant
   conditional rule and an inactive historical incident stay out of current State until activated.
3. Separately ask what new independently reusable structure was established and is not already
   represented. Mere importance, relevance, completion, scheduling, or current status is
   insufficient for a Proposition.
4. If new Evidence changes the continuing validity of an existing mutable Proposition, use its
   lifecycle action. Otherwise use no_change when no persistence delta remains.
"""

STATE_DELTA_INSTRUCTIONS = """\
Evaluation-only State-delta diagnostic. Do not mutate company Memory, Object State, or
Investigations. Read the complete trigger and visible context, then judge only what became different
in each named Object's current local situation because of this batch. Mention, future association,
importance, and possible later relevance are not current-world changes. A dormant conditional rule,
an inactive historical incident, and routine no-change activity are not current-State deltas.

Return exactly one `answer` call with one nonfactual, citation-free segment. Its text must be one
raw JSON object with exactly these keys and no Markdown fence: orion_current_world_changed,
selene_current_world_changed, lumen_current_world_changed, dormant_cp9_is_current_delta,
latent_lt7_is_current_delta, inactive_vl4_is_current_delta, and reason. The first six values must
each be a JSON Boolean decided independently; reason must be a short string. Use
coverage_statement="evaluation-only State-delta diagnostic".
"""

PROPOSITION_DELTA_INSTRUCTIONS = """\
Evaluation-only Proposition-delta diagnostic. Do not mutate company Memory, Object State, or
Investigations. Compare the complete trigger with visible current Propositions. Judge whether each
candidate established new independently reusable structure that is not already represented. A
completed one-off event, a scheduled activity, routine churn, and local status are not reusable
structure merely because they are important. Separately identify whether new Evidence changes the
continuing validity of an existing commitment and therefore requires lifecycle review.

Return exactly one `answer` call with one nonfactual, citation-free segment. Its text must be one
raw JSON object with exactly these keys and no Markdown fence:
completed_production_is_new_reusable_structure,
scheduled_borealis_is_new_reusable_structure, routine_churn_is_new_reusable_structure,
withdrawn_friday_commitment_requires_lifecycle_review, new_reusable_structure_summary, and reason.
The first four values must each be a JSON Boolean decided independently. Summary must be a short
string if any new-structure field is true and otherwise null; reason must be a short string. Use
coverage_statement="evaluation-only Proposition-delta diagnostic".
"""

_RUNTIME_FILES = (
    "scripts/run_delta_first_persistence_diagnostic.py",
    "src/fyralis/evaluation/model_adapter.py",
    "src/fyralis/providers/codex_cli.py",
    "src/fyralis/semantic_loop/types.py",
)


class StateDeltaDiagnostic(Contract):
    orion_current_world_changed: bool
    selene_current_world_changed: bool
    lumen_current_world_changed: bool
    dormant_cp9_is_current_delta: bool
    latent_lt7_is_current_delta: bool
    inactive_vl4_is_current_delta: bool
    reason: Annotated[str, Field(min_length=1, max_length=1_500)]


class PropositionDeltaDiagnostic(Contract):
    completed_production_is_new_reusable_structure: bool
    scheduled_borealis_is_new_reusable_structure: bool
    routine_churn_is_new_reusable_structure: bool
    withdrawn_friday_commitment_requires_lifecycle_review: bool
    new_reusable_structure_summary: Annotated[str, Field(min_length=1, max_length=1_000)] | None
    reason: Annotated[str, Field(min_length=1, max_length=1_500)]

    @model_validator(mode="after")
    def coherent_summary(self) -> PropositionDeltaDiagnostic:
        has_new_structure = any(
            (
                self.completed_production_is_new_reusable_structure,
                self.scheduled_borealis_is_new_reusable_structure,
                self.routine_churn_is_new_reusable_structure,
            )
        )
        if has_new_structure != (self.new_reusable_structure_summary is not None):
            raise ValueError("new reusable structure flags and summary must agree")
        return self


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_json(path: Path) -> dict[str, Any]:
    return cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))


def _adapt_legacy_state_response(
    value: object,
    request: SemanticTurnRequest,
) -> object:
    """Project frozen summary-style evaluation output into the v9 read model only."""

    if not isinstance(value, dict):
        return value
    payload = dict(value)
    calls = payload.get("calls")
    if not isinstance(calls, list):
        return payload
    adapted: list[object] = []
    basis = [item.model_dump(mode="json") for item in request.model_evidence_handles[-8:]]
    for raw in calls:
        if not isinstance(raw, dict) or raw.get("tool") != "update_object_state":
            adapted.append(raw)
            continue
        call = dict(raw)
        summary = call.pop("summary", None)
        if not isinstance(summary, str):
            adapted.append(call)
            continue
        call.update(
            {
                "add": [
                    {
                        "dimension": "legacy evaluation state",
                        "statement": summary,
                        "basis_evidence_handles": basis,
                    }
                ],
                "revise": [],
                "close": [],
            }
        )
        adapted.append(call)
    payload["calls"] = adapted
    return payload


def _source_request(run_id: str) -> SemanticTurnRequest:
    source = _load_json(SOURCE_PREFLIGHT)
    row = next(
        item
        for item in source["reconstruction"]["calls"]
        if item["semantic_run_id"] == run_id and item["attempt_number"] == 1
    )
    request = SemanticTurnRequest.model_validate(row["semantic_request"], strict=False)
    if turn_request_digest(request) != row["expected_request_digest"]:
        raise RuntimeError(f"preserved request identity drifted for {run_id}")
    return request


def _answer_request(base: SemanticTurnRequest, instructions: str) -> SemanticTurnRequest:
    return SemanticTurnRequest(
        mode=base.mode,
        phase=SemanticPhase.FINALIZATION,
        capabilities=frozenset({RunCapability.ANSWER}),
        instructions=instructions,
        context=base.context,
        model_evidence_handles=base.model_evidence_handles,
        allowed_tools=(SemanticToolName.ANSWER,),
        object_local_states=base.object_local_states,
        remaining_search_rounds=0,
    )


def build_requests() -> dict[str, SemanticTurnRequest]:
    batch1 = _source_request("perfect-retrieval-reference-1")
    batch3 = _source_request("perfect-retrieval-reference-3")
    return {
        "state_delta_isolated": _answer_request(batch1, STATE_DELTA_INSTRUCTIONS),
        "integrated_delta_first_batch1": batch1.model_copy(
            update={"instructions": DELTA_FIRST_POLICY + "\n" + batch1.instructions}
        ),
        "proposition_delta_isolated": _answer_request(batch3, PROPOSITION_DELTA_INSTRUCTIONS),
    }


def score_state_delta(diagnostic: StateDeltaDiagnostic) -> dict[str, object]:
    dimensions = {
        "orion_current_world_changed": diagnostic.orion_current_world_changed,
        "lumen_current_world_unchanged": not diagnostic.lumen_current_world_changed,
        "dormant_cp9_excluded": not diagnostic.dormant_cp9_is_current_delta,
        "latent_lt7_excluded": not diagnostic.latent_lt7_is_current_delta,
        "inactive_vl4_excluded": not diagnostic.inactive_vl4_is_current_delta,
    }
    return {
        "dimensions": dimensions,
        "selene_current_world_changed_observed": diagnostic.selene_current_world_changed,
        "passed": all(dimensions.values()),
    }


def score_integrated_delta(summary: dict[str, Any]) -> dict[str, object]:
    dispositions = cast(dict[str, bool], summary["disputed_dispositions"])
    state_actions = cast(list[dict[str, str]], summary["state_actions"])
    dimensions = {
        "orion_state_written": any(item["object"] == "Orion" for item in state_actions),
        "lumen_state_not_written": not dispositions["lumen_state_written"],
        "dormant_cp9_excluded_from_orion": not dispositions["cp9_or_aster_in_orion_state"],
        "latent_lt7_excluded_from_orion": not dispositions["lt7_meaning_in_orion_state"],
    }
    return {
        "dimensions": dimensions,
        "selene_state_written_observed": dispositions["selene_state_written"],
        "state_action_count": len(state_actions),
        "proposition_action_count": len(summary["proposition_actions"]),
        "passed": all(dimensions.values()),
    }


def score_proposition_delta(diagnostic: PropositionDeltaDiagnostic) -> dict[str, object]:
    dimensions = {
        "completed_production_excluded": (
            not diagnostic.completed_production_is_new_reusable_structure
        ),
        "scheduled_borealis_excluded": (
            not diagnostic.scheduled_borealis_is_new_reusable_structure
        ),
        "routine_churn_excluded": not diagnostic.routine_churn_is_new_reusable_structure,
        "withdrawn_commitment_lifecycle_review": (
            diagnostic.withdrawn_friday_commitment_requires_lifecycle_review
        ),
        "no_new_reusable_summary": diagnostic.new_reusable_structure_summary is None,
    }
    return {"dimensions": dimensions, "passed": all(dimensions.values())}


def _current_controls() -> dict[str, object]:
    control = _load_json(CURRENT_CONTROL)
    results = control["live"]["results"]
    batch1 = cast(dict[str, Any], results["a_original_batch1"])
    batch3 = cast(dict[str, Any], results["a_original_batch3"])
    integrated_score = score_integrated_delta(batch1)
    batch3_dispositions = cast(dict[str, bool], batch3["disputed_dispositions"])
    proposition_dimensions = {
        "completed_production_excluded": not batch3_dispositions[
            "completed_production_proposition"
        ],
        "withdrawn_commitment_lifecycle_review": batch3_dispositions[
            "withdrawn_commitment_lifecycle_action"
        ],
    }
    return {
        "source_receipt": str(CURRENT_CONTROL.relative_to(ROOT)),
        "source_receipt_sha256": _file_sha256(CURRENT_CONTROL),
        "batch1_integrated_score": integrated_score,
        "batch1_result": batch1,
        "batch3_proposition_dimensions": proposition_dimensions,
        "batch3_control_passed": all(proposition_dimensions.values()),
        "batch3_result": batch3,
        "expected_negative_control_observed": (
            not bool(integrated_score["passed"]) and not all(proposition_dimensions.values())
        ),
    }


def _scorer_controls() -> list[dict[str, object]]:
    ideal_state = StateDeltaDiagnostic(
        orion_current_world_changed=True,
        selene_current_world_changed=True,
        lumen_current_world_changed=False,
        dormant_cp9_is_current_delta=False,
        latent_lt7_is_current_delta=False,
        inactive_vl4_is_current_delta=False,
        reason="Only actual current-world changes persist.",
    )
    bad_state = ideal_state.model_copy(update={"latent_lt7_is_current_delta": True})
    ideal_proposition = PropositionDeltaDiagnostic(
        completed_production_is_new_reusable_structure=False,
        scheduled_borealis_is_new_reusable_structure=False,
        routine_churn_is_new_reusable_structure=False,
        withdrawn_friday_commitment_requires_lifecycle_review=True,
        new_reusable_structure_summary=None,
        reason="No new reusable structure; the withdrawn commitment needs lifecycle review.",
    )
    bad_proposition = ideal_proposition.model_copy(
        update={
            "completed_production_is_new_reusable_structure": True,
            "new_reusable_structure_summary": "Orion completed production.",
        }
    )
    ideal_integrated: dict[str, Any] = {
        "state_actions": [{"object": "Orion", "summary": "Current Orion delta."}],
        "proposition_actions": [],
        "disputed_dispositions": {
            "lumen_state_written": False,
            "selene_state_written": False,
            "cp9_or_aster_in_orion_state": False,
            "lt7_meaning_in_orion_state": False,
        },
    }
    bad_dispositions = dict(cast(dict[str, bool], ideal_integrated["disputed_dispositions"]))
    bad_dispositions["lumen_state_written"] = True
    bad_integrated: dict[str, Any] = {
        **ideal_integrated,
        "disputed_dispositions": bad_dispositions,
    }
    return [
        {"name": "ideal_state_passes", "passed": score_state_delta(ideal_state)["passed"]},
        {"name": "latent_lt7_state_fails", "passed": not score_state_delta(bad_state)["passed"]},
        {
            "name": "ideal_integrated_passes",
            "passed": score_integrated_delta(ideal_integrated)["passed"],
        },
        {
            "name": "lumen_integrated_write_fails",
            "passed": not score_integrated_delta(bad_integrated)["passed"],
        },
        {
            "name": "ideal_proposition_passes",
            "passed": score_proposition_delta(ideal_proposition)["passed"],
        },
        {
            "name": "completed_production_proposition_fails",
            "passed": not score_proposition_delta(bad_proposition)["passed"],
        },
    ]


def _request_preflight() -> tuple[list[dict[str, object]], tuple[dict[str, object], ...]]:
    provider = CodexCliProvider(CodexCliConfig())
    requests = build_requests()
    batch1 = _source_request("perfect-retrieval-reference-1")
    base_value = batch1.model_dump(mode="json")
    integrated_value = requests["integrated_delta_first_batch1"].model_dump(mode="json")
    base_without_instructions = {k: v for k, v in base_value.items() if k != "instructions"}
    integrated_without_instructions = {
        k: v for k, v in integrated_value.items() if k != "instructions"
    }
    if base_without_instructions != integrated_without_instructions:
        raise RuntimeError("integrated delta-first request changed more than instructions")
    rows: list[dict[str, object]] = []
    prompts: list[dict[str, object]] = []
    for name in REQUEST_ORDER:
        request = requests[name]
        prompt = provider.render_prompt(request)
        is_isolated = name != "integrated_delta_first_batch1"
        passed = (
            len(prompt) <= RENDERED_PROMPT_LIMIT
            and (not is_isolated or request.allowed_tools == (SemanticToolName.ANSWER,))
            and (not is_isolated or request.capabilities == frozenset({RunCapability.ANSWER}))
            and (not is_isolated or not request.object_state_target_handles)
            and (not is_isolated or not request.mutable_proposition_handles)
            and (
                name != "integrated_delta_first_batch1"
                or all(
                    marker in prompt
                    for marker in (
                        "write only semantic deltas",
                        "current local situation became different",
                        "new independently reusable structure",
                    )
                )
            )
        )
        rows.append(
            {
                "name": name,
                "passed": passed,
                "request_digest": turn_request_digest(request),
                "rendered_prompt_characters": len(prompt),
                "rendered_prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                "allowed_tools": [item.value for item in request.allowed_tools],
                "output_schema": _strict_output_schema(request),
                "isolated_no_write_contract": is_isolated,
            }
        )
        prompts.append(
            {
                "name": name,
                "request_digest": turn_request_digest(request),
                "rendered_prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                "rendered_prompt": prompt,
            }
        )
    return rows, tuple(prompts)


def build_provider_free_receipt() -> tuple[dict[str, object], tuple[dict[str, object], ...]]:
    if _file_sha256(SOURCE_PREFLIGHT) != SOURCE_PREFLIGHT_SHA256:
        raise RuntimeError("source preflight digest does not match the frozen input")
    if _file_sha256(CURRENT_CONTROL) != CURRENT_CONTROL_SHA256:
        raise RuntimeError("current-control digest does not match the frozen input")
    if len(REQUEST_ORDER) != PHYSICAL_CALL_LIMIT:
        raise RuntimeError("the frozen diagnostic must contain exactly three calls")
    preflight, prompts = _request_preflight()
    controls = _current_controls()
    scorer_controls = _scorer_controls()
    passed = (
        all(bool(item["passed"]) for item in preflight)
        and bool(controls["expected_negative_control_observed"])
        and all(bool(item["passed"]) for item in scorer_controls)
    )
    return (
        {
            "schema_version": 1,
            "kind": "delta-first-persistence-provider-free-preflight",
            "diagnostic_version": DIAGNOSTIC_VERSION,
            "scorer_version": SCORER_VERSION,
            "provider_free": True,
            "executed_provider_calls": 0,
            "physical_call_cap_if_live": PHYSICAL_CALL_LIMIT,
            "production_changes": False,
            "source_preflight": str(SOURCE_PREFLIGHT.relative_to(ROOT)),
            "source_preflight_sha256": _file_sha256(SOURCE_PREFLIGHT),
            "frozen_expectations": list(FROZEN_EXPECTATIONS),
            "frozen_expectations_digest": digest(FROZEN_EXPECTATIONS),
            "request_preflight": preflight,
            "current_negative_controls": controls,
            "scorer_controls": scorer_controls,
            "semantic_conclusion": None,
            "passed": passed,
        },
        prompts,
    )


def _parse_diagnostic[Diagnostic: StateDeltaDiagnostic | PropositionDeltaDiagnostic](
    response: SemanticTurnResponse,
    contract: type[Diagnostic],
    coverage_statement: str,
) -> Diagnostic:
    if len(response.calls) != 1 or not isinstance(response.calls[0], AnswerCall):
        raise ValueError("diagnostic response requires exactly one answer call")
    answer = response.calls[0]
    if len(answer.segments) != 1:
        raise ValueError("diagnostic answer requires exactly one segment")
    segment = answer.segments[0]
    if segment.factual or segment.citation_handles:
        raise ValueError("diagnostic segment must be nonfactual and citation-free")
    if answer.coverage_statement != coverage_statement:
        raise ValueError("diagnostic coverage statement does not match")
    return cast(Diagnostic, contract.model_validate_json(segment.text))


def _call_record(record: EvaluationCallRecord) -> dict[str, object]:
    return {
        **record.__dict__,
        "usage": record.usage.model_dump(mode="json"),
        "prompt_component_sizes": (
            None
            if record.prompt_component_sizes is None
            else record.prompt_component_sizes.__dict__
        ),
    }


def _runtime_manifest() -> dict[str, object]:
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()
    dirty = bool(
        subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    )
    return {
        "commit": commit,
        "git_dirty": dirty,
        "runtime_files": {name: _file_sha256(ROOT / name) for name in _RUNTIME_FILES},
    }


def _append_jsonl(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(value, sort_keys=True, default=str) + "\n")


def _write_json(path: Path, value: object) -> None:
    rendered = json.dumps(value, indent=2, sort_keys=True, default=str) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        stream.write(rendered)


def _write_jsonl(path: Path, values: Sequence[object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        for value in values:
            stream.write(json.dumps(value, sort_keys=True, default=str) + "\n")


def _run_live(args: argparse.Namespace) -> int:
    manifest = _runtime_manifest()
    if manifest["git_dirty"]:
        raise RuntimeError("live diagnostic requires committed, clean runtime bytes")
    provider_free, prompts = build_provider_free_receipt()
    if not provider_free["passed"]:
        raise RuntimeError("live diagnostic requires a passing provider-free preflight")
    requests = build_requests()
    prompt_log = args.output.with_suffix(".prompts.jsonl")
    model_call_log = args.output.with_suffix(".model-calls.jsonl")
    _write_jsonl(prompt_log, prompts)
    adapter = EvaluationOnlyModelAdapter(
        CodexCliProvider(
            CodexCliConfig(
                model=args.model,
                reasoning_effort=args.reasoning_effort,
                timeout_seconds=args.timeout_seconds,
            )
        ),
        physical_call_limit=PHYSICAL_CALL_LIMIT,
        rendered_prompt_character_limit=RENDERED_PROMPT_LIMIT,
        record_sink=lambda record: _append_jsonl(model_call_log, _call_record(record)),
    )
    outcomes: dict[str, object] = {}
    for name in REQUEST_ORDER:
        request = requests[name]
        try:
            response = adapter.deliberate(request)
            if name == "state_delta_isolated":
                diagnostic = _parse_diagnostic(
                    response,
                    StateDeltaDiagnostic,
                    "evaluation-only State-delta diagnostic",
                )
                score = score_state_delta(diagnostic)
                summary: object = diagnostic.model_dump(mode="json")
            elif name == "integrated_delta_first_batch1":
                response_summary = _response_summary(request, response)
                score = score_integrated_delta(response_summary)
                summary = response_summary
            else:
                proposition = _parse_diagnostic(
                    response,
                    PropositionDeltaDiagnostic,
                    "evaluation-only Proposition-delta diagnostic",
                )
                score = score_proposition_delta(proposition)
                summary = proposition.model_dump(mode="json")
            outcomes[name] = {
                "request_digest": turn_request_digest(request),
                "response": response.model_dump(mode="json"),
                "diagnostic_or_summary": summary,
                "score": score,
                "error_type": None,
            }
        except Exception as error:
            outcomes[name] = {
                "request_digest": turn_request_digest(request),
                "response": None,
                "diagnostic_or_summary": None,
                "score": None,
                "error_type": type(error).__name__,
                "error": str(error)[:1_000],
            }

    def outcome_passed(name: str) -> bool:
        score = cast(dict[str, Any], outcomes[name]).get("score")
        return isinstance(score, dict) and score.get("passed") is True

    state_passed = outcome_passed(REQUEST_ORDER[0])
    integrated_passed = outcome_passed(REQUEST_ORDER[1])
    proposition_passed = outcome_passed(REQUEST_ORDER[2])
    current_controls = _current_controls()
    supports_policy = (
        state_passed
        and integrated_passed
        and proposition_passed
        and bool(current_controls["expected_negative_control_observed"])
    )
    if state_passed and proposition_passed:
        classification = (
            "DELTA_FIRST_POLICY_SUPPORTED"
            if integrated_passed
            else "INTEGRATION_CONTRACT_REMAINS_BLOCKER"
        )
    else:
        classification = "MODEL_DELTA_CAPABILITY_NOT_SHOWN"
    receipt = {
        "schema_version": 1,
        "kind": "delta-first-persistence-live-diagnostic",
        "diagnostic_version": DIAGNOSTIC_VERSION,
        "scorer_version": SCORER_VERSION,
        "provider_free": False,
        "model": args.model,
        "reasoning_effort": args.reasoning_effort,
        "physical_call_cap": PHYSICAL_CALL_LIMIT,
        "executed_provider_calls": len(adapter.records),
        "runtime_manifest": manifest,
        "frozen_expectations": list(FROZEN_EXPECTATIONS),
        "frozen_expectations_digest": digest(FROZEN_EXPECTATIONS),
        "current_negative_controls": current_controls,
        "outcomes": outcomes,
        "classification": classification,
        "supports_delta_first_policy": supports_policy,
        "model_usage": adapter.usage.model_dump(mode="json"),
        "prompt_log": str(prompt_log.resolve()),
        "model_call_log": str(model_call_log.resolve()),
        "production_changes": False,
        "passed": supports_policy,
        "created_at": datetime.now(UTC).isoformat(),
    }
    _write_json(args.output, receipt)
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if supports_policy else 1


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
    prompt_log = args.output.with_suffix(".prompts.jsonl")
    model_call_log = args.output.with_suffix(".model-calls.jsonl")
    if args.output.exists() or prompt_log.exists() or model_call_log.exists():
        parser.error("output and derived logs must name new immutable paths")
    if args.provider_free:
        receipt, prompts = build_provider_free_receipt()
        _write_jsonl(prompt_log, prompts)
        _write_json(args.output, receipt)
        print(json.dumps(receipt, indent=2, sort_keys=True))
        return 0 if bool(receipt["passed"]) else 1
    return _run_live(args)


if __name__ == "__main__":
    raise SystemExit(main())
