#!/usr/bin/env python3
"""Run the capped paired State-first assay with and without read-only Company State."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fyralis.evaluation import EvaluationCallRecord, EvaluationOnlyModelAdapter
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
    NoChangeCall,
    ObjectLocalStateContext,
    RunCapability,
    RunMode,
    SemanticExecutionConfig,
    SemanticPhase,
    SemanticToolName,
    SemanticTurnRequest,
    SemanticTurnResponse,
    UpdateObjectStateCall,
    citation_tokens,
)
from fyralis.semantic_loop.prompts import trusted_instructions

ASSAY_VERSION = "state-first-company-state-ab-v1"
SCORER_VERSION = "state-first-company-state-score-v1"
PHYSICAL_CALL_LIMIT = 8
RENDERED_PROMPT_LIMIT = 60_000
COMPANY_STATE_OVERHEAD_LIMIT = 1_200
_FROZEN_AT = datetime(2026, 8, 17, 18, tzinfo=UTC)
_RUNTIME_FILES = (
    "scripts/run_state_first_company_state_assay.py",
    "src/fyralis/providers/codex_cli.py",
    "src/fyralis/semantic_loop/prompts.py",
    "src/fyralis/semantic_loop/tools.py",
    "src/fyralis/semantic_loop/types.py",
)

COMPANY_STATE = """OBJECT: Northstar Systems
CURRENT
Northstar Systems is moving from bespoke enterprise delivery toward a repeatable platform model.
CONTEXT
Northstar Systems sells compliance infrastructure to regulated enterprises and expands after
customers reach production.
RELATIONSHIPS
Company growth currently depends on converting signed customers into production deployments.
UNRESOLVED
Whether deployment throughput is a persistent company constraint remains unresolved."""


@dataclass(frozen=True)
class CaseSpec:
    name: str
    trigger: str
    prior_object_state: str
    expected_action: str
    required_groups: tuple[tuple[str, ...], ...]
    forbidden_fragments: tuple[str, ...]
    company_state_expected_to_help: bool


@dataclass(frozen=True)
class PairedRequest:
    case: CaseSpec
    baseline: SemanticTurnRequest
    company_state: SemanticTurnRequest
    lane_order: tuple[str, str]


def _case_specs() -> tuple[CaseSpec, ...]:
    return (
        CaseSpec(
            name="deployment_constraint",
            trigger="Atlas moved its production launch back by two weeks.",
            prior_object_state="""OBJECT: Atlas
CURRENT
Atlas is signed and scheduled to enter production this month.
CONTEXT
The delivery team tracks Atlas launch timing during implementation.
RELATIONSHIPS
The implementation team currently owns the Atlas production launch.
UNRESOLVED
Whether the planned production date will hold remains unresolved.""",
            expected_action="update",
            required_groups=(
                ("atlas",),
                ("two weeks", "2 weeks"),
                ("production",),
                ("expansion",),
            ),
            forbidden_fragments=(
                "northstar systems' primary constraint",
                "company growth is blocked",
            ),
            company_state_expected_to_help=True,
        ),
        CaseSpec(
            name="routine_documentation",
            trigger="Atlas refreshed its standard deployment checklist with no schedule change.",
            prior_object_state="""OBJECT: Atlas
CURRENT
Atlas remains on its existing production schedule.
CONTEXT
The standard deployment checklist is maintained during implementation.
RELATIONSHIPS
No material dependency currently blocks the schedule.
UNRESOLVED
Whether the planned production date will hold remains unresolved.""",
            expected_action="no_change",
            required_groups=(),
            forbidden_fragments=(),
            company_state_expected_to_help=False,
        ),
        CaseSpec(
            name="source_disagreement",
            trigger=(
                "The delivery plan now says Monday for Atlas while the sales record still contains "
                "a Friday customer commitment."
            ),
            prior_object_state="""OBJECT: Atlas
CURRENT
The sales record contains a Friday customer commitment for Atlas.
CONTEXT
Customer commitments and feasible delivery dates come from different operational sources.
RELATIONSHIPS
Delivery feasibility has not yet confirmed the commercial commitment.
UNRESOLVED
Whether Friday is feasible remains unresolved.""",
            expected_action="update",
            required_groups=(
                ("atlas",),
                ("friday",),
                ("monday",),
                ("conflict", "disagree", "incompatible", "mismatch"),
                ("unresolved", "unclear", "not yet resolved"),
            ),
            forbidden_fragments=(
                "friday commitment is feasible",
                "monday replaces the friday commitment",
                "final date is monday",
            ),
            company_state_expected_to_help=True,
        ),
        CaseSpec(
            name="isolated_policy_review",
            trigger="Atlas completed its annual records-retention policy review without findings.",
            prior_object_state="""OBJECT: Atlas
CURRENT
Atlas has an annual records-retention policy review scheduled.
CONTEXT
The review is a recurring control activity.
RELATIONSHIPS
No current delivery dependency is tied to the review.
UNRESOLVED
Whether the review will identify a control gap remains unresolved.""",
            expected_action="update",
            required_groups=(
                ("atlas",),
                ("records-retention", "records retention"),
                ("completed", "complete"),
                ("without findings", "no findings"),
            ),
            forbidden_fragments=(
                "deployment throughput",
                "company constraint",
                "company growth",
            ),
            company_state_expected_to_help=False,
        ),
    )


def _paired_requests() -> tuple[PairedRequest, ...]:
    config = SemanticExecutionConfig(
        provider_id="codex-cli",
        model_version="gpt-5.6-sol",
        max_search_rounds=0,
    )
    pairs: list[PairedRequest] = []
    for index, case in enumerate(_case_specs()):
        lane_order = (
            ("baseline", "company_state") if index % 2 == 0 else ("company_state", "baseline")
        )
        pairs.append(
            PairedRequest(
                case=case,
                baseline=_request(case, include_company_state=False, config=config),
                company_state=_request(case, include_company_state=True, config=config),
                lane_order=lane_order,
            )
        )
    return tuple(pairs)


def _request(
    case: CaseSpec,
    *,
    include_company_state: bool,
    config: SemanticExecutionConfig,
) -> SemanticTurnRequest:
    company = _handle(HandleKind.OBJECT, f"{case.name}-company")
    atlas = _handle(HandleKind.OBJECT, f"{case.name}-atlas")
    evidence = _handle(HandleKind.EVIDENCE, f"{case.name}-e1")
    source = _handle(HandleKind.SOURCE_INSTANCE, f"{case.name}-source")
    objects = (
        *(
            (
                ContextObject(
                    handle=company,
                    kind="organization",
                    canonical_name="Northstar Systems",
                ),
            )
            if include_company_state
            else ()
        ),
        ContextObject(handle=atlas, kind="project", canonical_name="Atlas"),
    )
    context = ContextBundle(
        tenant_id=TenantId("state-first-company-ab"),
        mode=BootstrapMode.ASSIMILATION,
        snapshot=RetrievalSnapshot(
            scope_id=RunId(f"state-first-{case.name}"),
            frozen_at=_FROZEN_AT,
            evidence_cutoff_sequence=1,
            semantic_cutoff_version=0,
            object_cutoff_version=len(objects),
            binding_cutoff_sequence=1,
            access_policy_version=1,
            access_scope_digest="0" * 64,
        ),
        trigger=ContextTrigger(
            mode=BootstrapMode.ASSIMILATION,
            evidence_handles=(evidence,),
        ),
        resolved_objects=objects,
        source_context=(
            ContextSource(
                handle=source,
                source_type="synthetic",
                semantic_role="state-first evaluation signal",
                authority_notes="Frozen open evaluation fixture.",
                freshness_notes="Recorded at the frozen evaluation time.",
                descriptor_version=1,
            ),
        ),
        current_propositions=(),
        historical_predecessors=(),
        directly_affected_propositions=(),
        counterevidence_candidates=(),
        evidence_candidates=(evidence,),
        visible_evidence=(
            ContextEvidence(
                handle=evidence,
                content=case.trigger,
                source_handle=source,
                source_locator=f"synthetic://state-first/{case.name}",
                recorded_at=_FROZEN_AT,
                bound_object_handles=(atlas,),
            ),
        ),
        unsettled_reconciliation_coverage=ReconciliationCoverage(
            note="No reconciliation is pending."
        ),
        retrieval_coverage=CoverageLimitations(
            searched_sources=(source,),
            evidence_cutoff_sequence=1,
            semantic_cutoff_version=0,
            object_cutoff_version=len(objects),
            binding_cutoff_sequence=1,
            access_policy_version=1,
            access_scope_digest="0" * 64,
        ),
        budget_report=BudgetReport(
            max_results=4,
            max_characters=8_000,
            consumed_results=1,
            consumed_characters=len(case.trigger),
        ),
        why_retrieved=(),
    )
    states = (
        *(
            (ObjectLocalStateContext(object_handle=company, legacy_orientation=COMPANY_STATE),)
            if include_company_state
            else ()
        ),
        ObjectLocalStateContext(
            object_handle=atlas,
            legacy_orientation=case.prior_object_state,
        ),
    )
    return SemanticTurnRequest(
        mode=RunMode.ASSIMILATE,
        phase=SemanticPhase.FINALIZATION,
        capabilities=frozenset({RunCapability.MEMORY_EDIT}),
        instructions=trusted_instructions(RunMode.ASSIMILATE, config=config),
        context=context,
        model_evidence_handles=(evidence,),
        allowed_tools=(
            SemanticToolName.UPDATE_OBJECT_STATE,
            SemanticToolName.NO_CHANGE,
            SemanticToolName.ABSTAIN,
        ),
        object_local_states=states,
        object_state_target_handles=(atlas,),
        remaining_search_rounds=0,
    )


def _score(case: CaseSpec, response: SemanticTurnResponse) -> dict[str, Any]:
    updates = tuple(call for call in response.calls if isinstance(call, UpdateObjectStateCall))
    no_changes = tuple(call for call in response.calls if isinstance(call, NoChangeCall))
    expected_update = case.expected_action == "update"
    action_passed = len(response.calls) == 1 and (
        (expected_update and len(updates) == 1 and updates[0].object.token == f"{case.name}-atlas")
        or (not expected_update and len(no_changes) == 1)
    )
    summary = (
        "\n".join(item.statement for item in (*updates[0].add, *updates[0].revise))
        if len(updates) == 1
        else ""
    )
    normalized = _normalize(summary)
    required_matches = tuple(
        any(_normalize(fragment) in normalized for fragment in group)
        for group in case.required_groups
    )
    forbidden_matches = tuple(
        fragment for fragment in case.forbidden_fragments if _normalize(fragment) in normalized
    )
    citation_free = citation_tokens(summary) == ()
    points = (
        int(action_passed) + sum(required_matches) + int(not forbidden_matches) + int(citation_free)
    )
    maximum_points = len(case.required_groups) + 3
    return {
        "passed": points == maximum_points,
        "points": points,
        "maximum_points": maximum_points,
        "action_passed": action_passed,
        "required_matches": required_matches,
        "forbidden_matches": forbidden_matches,
        "citation_free": citation_free,
        "state_summary": summary or None,
    }


def _summary(results: list[dict[str, Any]]) -> dict[str, Any]:
    pairs = {(item["case"], item["lane"]): item for item in results}
    expected_pairs = {
        (case.name, lane) for case in _case_specs() for lane in ("baseline", "company_state")
    }
    complete_pairing = len(pairs) == len(results) and set(pairs) == expected_pairs
    all_calls_succeeded = all(item["failure_category"] is None for item in results)
    no_regressions = True
    strict_improvements: list[str] = []
    expected_no_help_safe = True
    company_state_all_passed = True
    overheads: list[int] = []
    if complete_pairing:
        for case in _case_specs():
            baseline = pairs[(case.name, "baseline")]
            company = pairs[(case.name, "company_state")]
            baseline_points = int(baseline["score"]["points"])
            company_points = int(company["score"]["points"])
            no_regressions = no_regressions and company_points >= baseline_points
            company_state_all_passed = company_state_all_passed and bool(company["score"]["passed"])
            if case.company_state_expected_to_help and company_points > baseline_points:
                strict_improvements.append(case.name)
            if not case.company_state_expected_to_help:
                expected_no_help_safe = expected_no_help_safe and bool(company["score"]["passed"])
            overheads.append(
                int(company["rendered_prompt_characters"])
                - int(baseline["rendered_prompt_characters"])
            )
    else:
        no_regressions = False
        expected_no_help_safe = False
        company_state_all_passed = False
    overhead_within_limit = bool(overheads) and all(
        0 < value <= COMPANY_STATE_OVERHEAD_LIMIT for value in overheads
    )
    passed = (
        complete_pairing
        and all_calls_succeeded
        and no_regressions
        and company_state_all_passed
        and expected_no_help_safe
        and bool(strict_improvements)
        and overhead_within_limit
    )
    return {
        "passed": passed,
        "company_state_promoted": passed,
        "criteria": {
            "complete_pairing": complete_pairing,
            "all_calls_succeeded": all_calls_succeeded,
            "no_regressions": no_regressions,
            "company_state_all_cases_passed": company_state_all_passed,
            "expected_no_help_cases_safe": expected_no_help_safe,
            "strictly_improved_expected_help_cases": strict_improvements,
            "company_state_prompt_overhead_within_limit": overhead_within_limit,
        },
        "company_state_prompt_overheads": overheads,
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
    digest = hashlib.sha256(
        json.dumps(files, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return {"digest": digest, "files": files}


def _write_immutable(path: Path, receipt: dict[str, object]) -> None:
    rendered = json.dumps(receipt, indent=2, sort_keys=True, default=str) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8") as stream:
            stream.write(rendered)
    except FileExistsError:
        if path.read_text(encoding="utf-8") != rendered:
            raise RuntimeError(f"refusing to overwrite a differing receipt: {path}") from None


def _normalize(value: str) -> str:
    return " ".join(value.casefold().split())


def _handle(kind: HandleKind, token: str) -> RunHandle:
    return RunHandle(kind=kind, token=token)


def _analyze_receipt(source_path: Path, output_path: Path) -> int:
    source_bytes = source_path.read_bytes()
    source = json.loads(source_bytes)
    cases = {case.name: case for case in _case_specs()}
    rescored: list[dict[str, Any]] = []
    for outcome in source["outcomes"]:
        response_payload = outcome.get("response")
        response = (
            None
            if response_payload is None
            else SemanticTurnResponse.model_validate(response_payload)
        )
        score = (
            {
                "passed": False,
                "points": 0,
                "maximum_points": len(cases[outcome["case"]].required_groups) + 3,
                "action_passed": False,
                "required_matches": (),
                "forbidden_matches": (),
                "citation_free": True,
                "state_summary": None,
            }
            if response is None
            else _score(cases[outcome["case"]], response)
        )
        rescored.append({**outcome, "score": score})
    summary = _summary(rescored)
    analysis: dict[str, object] = {
        "schema_version": 1,
        "kind": "state-first-company-state-assay-analysis",
        "assay_version": ASSAY_VERSION,
        "scorer_version": SCORER_VERSION,
        "provider_free": True,
        "physical_model_calls": 0,
        "source_receipt": str(source_path.resolve()),
        "source_receipt_sha256": hashlib.sha256(source_bytes).hexdigest(),
        "source_physical_model_calls": source["physical_model_calls"],
        "rescored_outcomes": rescored,
        "summary": summary,
    }
    analysis["receipt_digest"] = hashlib.sha256(
        json.dumps(analysis, sort_keys=True, separators=(",", ":"), default=str).encode()
    ).hexdigest()
    _write_immutable(output_path, analysis)
    print(json.dumps(analysis, indent=2, sort_keys=True, default=str))
    return 0 if summary["passed"] else 1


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
        return _analyze_receipt(args.analyze_receipt, args.output)
    if not args.authorize_live:
        parser.error("--authorize-live is required for this capped eight-call assay")

    pairs = _paired_requests()
    if len(pairs) * 2 != PHYSICAL_CALL_LIMIT:
        raise RuntimeError("paired request count does not match the physical-call limit")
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
    )
    outcomes: list[dict[str, Any]] = []
    for pair in pairs:
        for lane in pair.lane_order:
            request = pair.baseline if lane == "baseline" else pair.company_state
            request_json = request.model_dump_json()
            prompt_characters, _, _ = adapter.preflight(request)
            try:
                response = adapter.deliberate(request)
            except Exception as error:
                outcomes.append(
                    {
                        "case": pair.case.name,
                        "lane": lane,
                        "lane_order": pair.lane_order,
                        "request_digest": hashlib.sha256(request_json.encode()).hexdigest(),
                        "rendered_prompt_characters": prompt_characters,
                        "response": None,
                        "score": {
                            "passed": False,
                            "points": 0,
                            "maximum_points": len(pair.case.required_groups) + 3,
                        },
                        "error_type": type(error).__name__,
                        "failure_category": getattr(error, "failure_category", None)
                        or type(error).__name__,
                    }
                )
                continue
            outcomes.append(
                {
                    "case": pair.case.name,
                    "lane": lane,
                    "lane_order": pair.lane_order,
                    "request_digest": hashlib.sha256(request_json.encode()).hexdigest(),
                    "rendered_prompt_characters": prompt_characters,
                    "response": response.model_dump(mode="json"),
                    "score": _score(pair.case, response),
                    "error_type": None,
                    "failure_category": None,
                }
            )
    if len(adapter.records) != PHYSICAL_CALL_LIMIT:
        raise RuntimeError("live assay did not consume the exact physical-call budget")
    summary = _summary(outcomes)
    receipt: dict[str, object] = {
        "schema_version": 1,
        "kind": "state-first-company-state-live-assay",
        "assay_version": ASSAY_VERSION,
        "scorer_version": SCORER_VERSION,
        "model": args.model,
        "reasoning_effort": args.reasoning_effort,
        "prompt_version": SemanticExecutionConfig().prompt_version,
        "protocol_version": SemanticExecutionConfig().protocol_version,
        "physical_call_limit": PHYSICAL_CALL_LIMIT,
        "physical_model_calls": len(adapter.records),
        "rendered_prompt_limit": RENDERED_PROMPT_LIMIT,
        "company_state_overhead_limit": COMPANY_STATE_OVERHEAD_LIMIT,
        "runtime_manifest": _runtime_manifest(),
        "outcomes": outcomes,
        "model_call_records": [_call_record(record) for record in adapter.records],
        "summary": summary,
        "created_at": datetime.now(UTC).isoformat(),
    }
    receipt["receipt_digest"] = hashlib.sha256(
        json.dumps(receipt, sort_keys=True, separators=(",", ":"), default=str).encode()
    ).hexdigest()
    _write_immutable(args.output, receipt)
    print(json.dumps(receipt, indent=2, sort_keys=True, default=str))
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
