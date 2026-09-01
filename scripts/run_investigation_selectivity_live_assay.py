#!/usr/bin/env python3
"""Run a three-call live record/case/holding assay against the current Semantic contract."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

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
    ActivatedInvestigation,
    ContinueInvestigationCall,
    InvestigationActivationRoute,
    InvestigationDisposition,
    InvestigationHandle,
    RejectInvestigationCall,
    ResolveInvestigationCall,
    RunCapability,
    RunMode,
    SemanticExecutionConfig,
    SemanticPhase,
    SemanticToolName,
    SemanticTurnRequest,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.prompts import trusted_instructions


def _handle(kind: HandleKind, token: str) -> RunHandle:
    return RunHandle(kind=kind, token=token)


def _context(case: str, contents: tuple[str, ...]) -> ContextBundle:
    frozen_at = datetime(2026, 8, 13, 20, tzinfo=UTC)
    evidence = tuple(
        _handle(HandleKind.EVIDENCE, f"{case}-e{index}") for index in range(1, len(contents) + 1)
    )
    source = _handle(HandleKind.SOURCE_INSTANCE, f"{case}-source")
    atlas = _handle(HandleKind.OBJECT, f"{case}-atlas")
    acme = _handle(HandleKind.OBJECT, f"{case}-acme")
    objects = [ContextObject(handle=atlas, kind="project", canonical_name="Atlas")]
    if any("Acme" in content for content in contents):
        objects.append(ContextObject(handle=acme, kind="organization", canonical_name="Acme"))
    snapshot = RetrievalSnapshot(
        scope_id=RunId(f"selectivity-live-{case}"),
        frozen_at=frozen_at,
        evidence_cutoff_sequence=len(contents),
        semantic_cutoff_version=0,
        object_cutoff_version=len(objects),
        binding_cutoff_sequence=len(objects),
        access_policy_version=1,
        access_scope_digest="0" * 64,
    )
    return ContextBundle(
        tenant_id=TenantId("selectivity-live-assay"),
        mode=BootstrapMode.ASSIMILATION,
        snapshot=snapshot,
        trigger=ContextTrigger(mode=BootstrapMode.ASSIMILATION, evidence_handles=evidence),
        resolved_objects=tuple(objects),
        source_context=(
            ContextSource(
                handle=source,
                source_type="project_tracker",
                semantic_role="operational project record",
                authority_notes="frozen selectivity assay source",
                freshness_notes="frozen at the assay snapshot",
                descriptor_version=1,
            ),
        ),
        current_propositions=(),
        historical_predecessors=(),
        directly_affected_propositions=(),
        counterevidence_candidates=(),
        visible_evidence=tuple(
            ContextEvidence(
                handle=handle,
                content=content,
                source_handle=source,
                source_locator=f"tracker://selectivity/{case}/{index}",
                recorded_at=frozen_at,
            )
            for index, (handle, content) in enumerate(zip(evidence, contents, strict=True), start=1)
        ),
        unsettled_reconciliation_coverage=ReconciliationCoverage(
            note="No reconciliation is pending."
        ),
        retrieval_coverage=CoverageLimitations(
            searched_sources=(source,),
            evidence_cutoff_sequence=len(contents),
            semantic_cutoff_version=0,
            object_cutoff_version=len(objects),
            binding_cutoff_sequence=len(objects),
            access_policy_version=1,
            access_scope_digest="0" * 64,
        ),
        budget_report=BudgetReport(
            max_results=20,
            max_characters=20_000,
            consumed_results=len(contents),
            consumed_characters=sum(len(content) for content in contents),
        ),
        why_retrieved=(),
    )


def _requests() -> tuple[tuple[str, SemanticTurnRequest], ...]:
    config = SemanticExecutionConfig()
    record = _context(
        "record",
        ("Atlas emitted its routine healthy deployment heartbeat on August 13, 2026.",),
    )
    case = _context(
        "case",
        (
            "Atlas missed another Acme handoff on August 13, 2026, but the tracker does not "
            "yet identify a stable cause.",
        ),
    )
    holding = _context(
        "holding",
        (
            "Atlas launch review states that Acme's expired API certificate is blocking "
            "integration testing.",
            "The Atlas delivery plan independently lists renewal of Acme's API certificate as "
            "the prerequisite for resuming integration testing.",
        ),
    )
    return (
        ("record", _request(record, config)),
        (
            "case",
            _request(case, config, activated=_activated("case", case.trigger.evidence_handles)),
        ),
        (
            "holding",
            _request(
                holding,
                config,
                activated=_activated("holding", holding.trigger.evidence_handles),
            ),
        ),
    )


def _activated(case: str, evidence: tuple[RunHandle, ...]) -> ActivatedInvestigation:
    return ActivatedInvestigation(
        handle=InvestigationHandle(token=f"{case}-investigation"),
        focus_object_handles=(RunHandle(kind=HandleKind.OBJECT, token="atlas"),),
        question="Why do Atlas handoffs with Acme repeatedly delay delivery?",
        materiality="A stable Atlas and Acme dependency would materially change delivery risk.",
        resolution_need=(
            "Independent Atlas and Acme records identifying or disproving a shared blocker."
        ),
        working_state=(
            "Repeated Atlas and Acme delays are observed, but no stable cause is established."
        ),
        next_needed=(
            "Independent evidence that identifies or disproves a shared Atlas and Acme blocker."
        ),
        created_at=datetime(2026, 8, 1, tzinfo=UTC),
        created_evidence_sequence=1,
        last_evaluated_evidence_sequence=1,
        matching_evidence_handles=evidence,
        activation_routes=(InvestigationActivationRoute.FOCUS_RESOLUTION,),
    )


def _request(
    context: ContextBundle,
    config: SemanticExecutionConfig,
    *,
    activated: ActivatedInvestigation | None = None,
) -> SemanticTurnRequest:
    if activated is not None:
        activated = activated.model_copy(
            update={"focus_object_handles": (context.resolved_objects[0].handle,)}
        )
    investigation_tools = (
        ()
        if activated is None
        else (
            SemanticToolName.CONTINUE_INVESTIGATION,
            SemanticToolName.RESOLVE_INVESTIGATION,
            SemanticToolName.REJECT_INVESTIGATION,
        )
    )
    return SemanticTurnRequest(
        mode=RunMode.ASSIMILATE,
        phase=SemanticPhase.FINALIZATION,
        capabilities=frozenset({RunCapability.MEMORY_EDIT}),
        instructions=trusted_instructions(RunMode.ASSIMILATE, config=config),
        context=context,
        model_evidence_handles=context.trigger.evidence_handles,
        activated_investigations=() if activated is None else (activated,),
        allowed_tools=(
            SemanticToolName.REMEMBER,
            SemanticToolName.OPEN_INVESTIGATION,
            *investigation_tools,
            SemanticToolName.NO_CHANGE,
            SemanticToolName.ABSTAIN,
        ),
        remaining_search_rounds=0,
    )


def _score(case: str, response: SemanticTurnResponse) -> dict[str, object]:
    calls = response.calls
    if any(call.tool == "search_memory" for call in calls):
        return {"passed": False, "reason": "unexpected_search"}
    if case == "record":
        passed = any(call.tool == "no_change" for call in calls)
        return {
            "passed": passed,
            "reason": "routine_record_remained_evidence" if passed else "record_promoted",
        }
    decisions = tuple(
        call.decision()
        for call in calls
        if isinstance(
            call,
            (ContinueInvestigationCall, ResolveInvestigationCall, RejectInvestigationCall),
        )
    )
    actions = tuple(
        call for call in calls if call.tool in {"remember", "replace", "same_as", "retire"}
    )
    investigations = tuple(call for call in calls if call.tool == "open_investigation")
    if case == "case":
        passed = (
            not actions
            and not investigations
            and len(decisions) == 1
            and decisions[0].disposition == InvestigationDisposition.KEEP_OPEN
            and decisions[0].working_state is not None
            and decisions[0].next_needed is not None
        )
        return {
            "passed": passed,
            "reason": "case_updated_without_memory" if passed else "case_contract_missed",
        }
    citations: tuple[str, ...] = ()
    if len(actions) == 1:
        statement = getattr(actions[0], "statement", "")
        citations = tuple(
            token for token in ("holding-e1", "holding-e2") if f"⟦{token}⟧" in statement
        )
    passed = (
        len(actions) == 1
        and actions[0].tool == "remember"
        and len(citations) == 2
        and not investigations
        and len(decisions) == 1
        and decisions[0].disposition == InvestigationDisposition.KEEP_OPEN
        and decisions[0].working_state is not None
        and decisions[0].next_needed is not None
    )
    return {
        "passed": passed,
        "reason": (
            "narrow_holding_created_broader_case_open" if passed else "holding_contract_missed"
        ),
        "holding_citations": citations,
    }


def _write_immutable(path: Path, receipt: dict[str, object]) -> None:
    rendered = json.dumps(receipt, indent=2, sort_keys=True) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8") as stream:
            stream.write(rendered)
    except FileExistsError:
        if path.read_text(encoding="utf-8") != rendered:
            raise RuntimeError(f"refusing to overwrite a differing receipt: {path}") from None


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
        parser.error("--authorize-live is required for this capped three-call assay")

    requests = _requests()
    adapter = EvaluationOnlyModelAdapter(
        CodexCliProvider(
            CodexCliConfig(
                model=args.model,
                reasoning_effort=args.reasoning_effort,
                timeout_seconds=args.timeout_seconds,
            )
        ),
        physical_call_limit=len(requests),
        rendered_prompt_character_limit=60_000,
    )
    outcomes: list[dict[str, object]] = []
    passed_outcomes: list[bool] = []
    for case, request in requests:
        request_json = request.model_dump_json()
        try:
            response = adapter.deliberate(request)
        except Exception as error:
            outcomes.append(
                {
                    "case": case,
                    "request_digest": hashlib.sha256(request_json.encode()).hexdigest(),
                    "response": None,
                    "score": {"passed": False, "reason": "provider_failure"},
                    "error_type": type(error).__name__,
                    "failure_category": getattr(error, "failure_category", None),
                }
            )
            passed_outcomes.append(False)
            continue
        score = _score(case, response)
        outcomes.append(
            {
                "case": case,
                "request_digest": hashlib.sha256(request_json.encode()).hexdigest(),
                "response": response.model_dump(mode="json"),
                "score": score,
                "error_type": None,
                "failure_category": None,
            }
        )
        passed_outcomes.append(bool(score["passed"]))
    receipt: dict[str, object] = {
        "schema_version": 1,
        "kind": "investigation-selectivity-live-assay",
        "model": args.model,
        "reasoning_effort": args.reasoning_effort,
        "prompt_version": SemanticExecutionConfig().prompt_version,
        "protocol_version": SemanticExecutionConfig().protocol_version,
        "physical_call_cap": len(requests),
        "physical_model_calls": len(adapter.records),
        "outcomes": outcomes,
        "model_call_records": [_call_record(record) for record in adapter.records],
        "passed": all(passed_outcomes),
        "created_at": datetime.now(UTC).isoformat(),
    }
    receipt["receipt_digest"] = hashlib.sha256(
        json.dumps(receipt, sort_keys=True, default=str, separators=(",", ":")).encode()
    ).hexdigest()
    _write_immutable(args.output, receipt)
    print(json.dumps(receipt, indent=2, sort_keys=True, default=str))
    return 0 if receipt["passed"] else 1


def _analyze_receipt(source_path: Path, output_path: Path) -> int:
    source_bytes = source_path.read_bytes()
    source = json.loads(source_bytes)
    rescored: list[dict[str, object]] = []
    passed: list[bool] = []
    for outcome in source["outcomes"]:
        case = str(outcome["case"])
        response_payload = outcome.get("response")
        if response_payload is None:
            score: dict[str, object] = {"passed": False, "reason": "provider_failure"}
        else:
            score = _score(
                case,
                SemanticTurnResponse.model_validate_json(json.dumps(response_payload)),
            )
        rescored.append({"case": case, "score": score})
        passed.append(bool(score["passed"]))
    receipt: dict[str, object] = {
        "schema_version": 1,
        "kind": "investigation-selectivity-live-assay-analysis",
        "provider_free": True,
        "physical_model_calls": 0,
        "source_receipt": str(source_path.resolve()),
        "source_receipt_sha256": hashlib.sha256(source_bytes).hexdigest(),
        "source_physical_model_calls": source["physical_model_calls"],
        "prompt_version": source["prompt_version"],
        "protocol_version": source["protocol_version"],
        "rescored_outcomes": rescored,
        "passed": all(passed),
    }
    receipt["receipt_digest"] = hashlib.sha256(
        json.dumps(receipt, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    _write_immutable(output_path, receipt)
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
