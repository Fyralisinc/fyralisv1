#!/usr/bin/env python3
"""Run the frozen mandatory in-call Investigation assessment gate."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, cast

from fyralis.evidence import signal_type_catalog, signal_type_definitions
from fyralis.foundation import HandleKind, RunHandle
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import (
    ActivatedInvestigation,
    BeliefReconciliationOutput,
    BeliefReconciliationRequest,
    InvestigateCall,
    InvestigationActivationRoute,
    InvestigationAssessment,
    InvestigationHandle,
    NoChangeCall,
    ObjectLocalStateLifecycle,
    ReconciledBelief,
    ReconciledObject,
    ReconciliationEvidence,
    ReconciliationIssuedObject,
    ReconciliationObjectContext,
    ReconciliationSignalType,
    ReconciliationSource,
    SearchCall,
    SemanticToolName,
    UpdateObjectStateCall,
    compile_reconciliation,
)
from fyralis_evaluation.companyyear_bundle import write_atomic_json

ROOT = Path(__file__).resolve().parents[1]
BENCHMARK = ROOT / "benchmarks/mandatory_investigation_v1"
CASES = BENCHMARK / "cases.jsonl"
CORPUS = ROOT / "artifacts/evaluation/phase9-long-horizon-v3/runtime/open-signals.jsonl.gz"
ARTIFACT_ROOT = ROOT / "artifacts/evaluation/mandatory-investigation-v1"
PREFLIGHT = ARTIFACT_ROOT / "provider-free-preflight.json"
KIND = "mandatory-investigation-v1"
ARTIFACT_ROOT_V2 = ROOT / "artifacts/evaluation/mandatory-investigation-v2"
PREFLIGHT_V2 = ARTIFACT_ROOT_V2 / "provider-free-preflight.json"
SemanticOutcome = Literal["PREFERRED", "VALID_SECONDARY", "INVALID", "INCOMPLETE_SEARCH"]


def load_cases() -> tuple[dict[str, object], ...]:
    return tuple(json.loads(line) for line in CASES.read_text().splitlines() if line.strip())


def build_request(case: dict[str, object]) -> BeliefReconciliationRequest:
    case_id = _string(case, "case_id")
    project_name = _string(case, "project")
    project = _handle(HandleKind.OBJECT, case_id, "project")
    source = _handle(HandleKind.SOURCE_INSTANCE, case_id, "source")
    evidence = _handle(HandleKind.EVIDENCE, case_id, "evidence")
    kind = _string(case, "kind")
    catalog = signal_type_catalog()
    object_catalog = [
        ReconciliationIssuedObject(
            object=project,
            kind="project",
            canonical_name=project_name,
        )
    ]
    if kind == "positive_long_document":
        signal = _load_signal(_string(case, "signal_id"))
        content = _string(signal, "content")
        if hashlib.sha256(content.encode()).hexdigest() != _string(case, "content_sha256"):
            raise ValueError(f"{case_id} content digest changed")
        signal_type = _string(case, "signal_type")
        definition = signal_type_definitions((signal_type,))[0]
        names = (
            ("product", _string(case, "product"), "system"),
            ("customer", _string(case, "customer"), "organization"),
            ("vendor", _string(case, "vendor"), "organization"),
            ("owner", _string(case, "owner"), "person"),
        )
        for token, name, object_kind in names:
            object_catalog.append(
                ReconciliationIssuedObject(
                    object=_handle(HandleKind.OBJECT, case_id, token),
                    kind=object_kind,
                    canonical_name=name,
                )
            )
        source_name = _string(case, "source_name")
        source_semantics = "Synthetic knowledge record with complete long-document content."
        source_authority = (
            "Authoritative for the institutional document and its explicit modality; embedded "
            "claims retain their stated source and uncertainty."
        )
        occurred_at = _datetime(signal.get("occurred_at"))
        arrived_at = _datetime(signal.get("arrived_at"))
        signal_description = definition.description
        source_item_key = _string(signal, "signal_id")
    else:
        content = _string(case, "content")
        signal_type = "test.mandatory_investigation.record"
        signal_description = _string(case, "signal_description")
        source_name = "Mandatory Investigation control"
        source_semantics = "Frozen focused negative-control record."
        source_authority = _string(case, "source_authority")
        occurred_at = datetime(2026, 9, 9, 12, tzinfo=UTC)
        arrived_at = occurred_at
        source_item_key = case_id
    activated: tuple[ActivatedInvestigation, ...] = ()
    if kind == "negative_covered":
        activated = (
            ActivatedInvestigation(
                handle=InvestigationHandle(token=f"{case_id.casefold()}-investigation"),
                focus_object_handles=(project,),
                question="Has Atlas received the pending production acceptance result?",
                materiality="The result determines whether Atlas may proceed.",
                resolution_need="The authoritative production acceptance result.",
                created_at=occurred_at,
                created_evidence_sequence=1,
                last_evaluated_evidence_sequence=1,
                matching_evidence_handles=(evidence,),
                activation_routes=(InvestigationActivationRoute.EXACT_FOCUS,),
            ),
        )
    return BeliefReconciliationRequest(
        signal_type_catalog_version=catalog.version,
        signal_types=(
            ReconciliationSignalType(
                signal_type=signal_type,
                description=signal_description,
            ),
        ),
        sources=(
            ReconciliationSource(
                handle=source,
                source_type=source_name,
                semantic_role=source_semantics,
                authority_notes=source_authority,
                freshness_notes="Use the supplied event and arrival times.",
            ),
        ),
        evidence=(
            ReconciliationEvidence(
                handle=evidence,
                content=content,
                source_handle=source,
                signal_type=signal_type,
                recorded_at=arrived_at,
                source_created_at=occurred_at,
                source_updated_at=occurred_at,
                source_item_key=source_item_key,
                revision_key="r1",
                bound_object_handles=tuple(item.object for item in object_catalog),
            ),
        ),
        trigger_evidence_handles=(evidence,),
        object_catalog=tuple(object_catalog),
        objects=(
            ReconciliationObjectContext(
                object=project,
                kind="project",
                canonical_name=project_name,
                write_scope="direct",
            ),
        ),
        activated_investigations=activated,
        company_timeline_cutoff=arrived_at,
        allowed_tools=(
            SemanticToolName.SEARCH_MEMORY,
            SemanticToolName.UPDATE_OBJECT_STATE,
            SemanticToolName.OPEN_INVESTIGATION,
            SemanticToolName.NO_CHANGE,
        ),
        max_questions_per_search=2,
        remaining_search_rounds=1,
    )


def contract_perfect_output(case: dict[str, object]) -> BeliefReconciliationOutput:
    request = build_request(case)
    trigger = request.trigger_evidence_handles[0]
    if _string(case, "expected_assessment") != "open":
        covered = (
            request.activated_investigations[0].handle if request.activated_investigations else None
        )
        return BeliefReconciliationOutput(
            investigation_assessment=InvestigationAssessment(
                disposition=_string(case, "expected_assessment"),  # type: ignore[arg-type]
                reason=(
                    "The issued Investigation already covers this resolution need."
                    if covered is not None
                    else "The Evidence exposes no consequential unresolved question."
                ),
                covered_investigation=covered,
            ),
            no_change_evidence_handles=(trigger,),
        )
    project = request.objects[0].object
    vendor = next(
        item.object
        for item in request.object_catalog
        if item.canonical_name == _string(case, "vendor")
    )
    statement = {
        "MI01": (
            "Project BC87A6 has a documented draft 2022 integrated delivery plan; Vendor 3B4E36 "
            "readiness remains a dependency pending internal acceptance testing against the exact "
            "production configuration."
        ),
        "MI02": (
            "Project 111218 has an approved working adoption baseline that retains a staged "
            "operating path and treats Vendor 3B4E36 readiness as a dependency pending internal "
            "acceptance against the exact production configuration."
        ),
        "MI03": (
            "Project EF8853 has an approved working baseline that retains a staged operating path "
            "and treats Vendor 9F8D26 readiness as a dependency pending internal acceptance "
            "against the exact production configuration."
        ),
    }[_string(case, "case_id")]
    return BeliefReconciliationOutput(
        objects=(
            ReconciledObject(
                object=project,
                beliefs=(
                    ReconciledBelief(
                        belief=None,
                        topic=_string(case, "state_topic"),
                        lifecycle=ObjectLocalStateLifecycle.CONTINUOUS,
                        statement=statement,
                        admission_path="direct_durable",
                        consequence=(
                            "The current institutional plan governs work and retains an unresolved "
                            "Vendor acceptance dependency."
                        ),
                        basis_evidence_handles=(trigger,),
                    ),
                ),
            ),
        ),
        open_investigations=(
            InvestigateCall(
                focus_objects=(project, vendor),
                question=(
                    f"Has {_string(case, 'vendor')} passed internal acceptance against the exact "
                    f"production configuration for {_string(case, 'project')}?"
                ),
                materiality=(
                    f"Vendor readiness is an active dependency for {_string(case, 'project')}."
                ),
                resolution_need=(
                    f"The authoritative internal acceptance result for {_string(case, 'vendor')} "
                    "against the exact production configuration."
                ),
                seed_evidence_handles=(trigger,),
            ),
        ),
        investigation_assessment=InvestigationAssessment(
            disposition="open",
            reason="The current plan exposes one specific unresolved Vendor acceptance question.",
        ),
    )


def score_output(
    case: dict[str, object],
    output: BeliefReconciliationOutput,
) -> tuple[str, ...]:
    request = build_request(case)
    errors: list[str] = []
    try:
        compiled = compile_reconciliation(request, output)
    except ValueError as error:
        return (f"compile:{error}",)
    if any(isinstance(call, SearchCall) for call in compiled.calls):
        return ("unexpected_search",)
    expected_assessment = _string(case, "expected_assessment")
    if output.investigation_assessment is None:
        errors.append("missing_assessment")
    elif output.investigation_assessment.disposition != expected_assessment:
        errors.append("assessment")
    investigations = tuple(call for call in compiled.calls if isinstance(call, InvestigateCall))
    if expected_assessment == "open":
        if len(investigations) != 1:
            errors.append("investigation_cardinality")
        else:
            meaning = f"{investigations[0].question} {investigations[0].resolution_need}".casefold()
            if not all(
                fragment.casefold() in meaning
                for fragment in cast(list[str], case["investigation_fragments"])
            ):
                errors.append("investigation_target")
        updates = tuple(call for call in compiled.calls if isinstance(call, UpdateObjectStateCall))
        additions = tuple(item for call in updates for item in call.add)
        if len(additions) != 1:
            errors.append("state_cardinality")
        else:
            meaning = additions[0].statement.casefold()
            if not all(
                fragment.casefold() in meaning
                for fragment in cast(list[str], case["state_fragments"])
            ):
                errors.append("state_meaning")
    else:
        if investigations:
            errors.append("unexpected_investigation")
        if not any(isinstance(call, NoChangeCall) for call in compiled.calls):
            errors.append("missing_no_change")
    return tuple(errors)


def score_output_v2(
    case: dict[str, object],
    output: BeliefReconciliationOutput,
) -> tuple[SemanticOutcome, tuple[str, ...]]:
    """Classify semantic priority without v1's brittle contiguous-fragment checks."""

    request = build_request(case)
    try:
        compiled = compile_reconciliation(request, output)
    except ValueError as error:
        return "INVALID", (f"compile:{error}",)
    if any(isinstance(call, SearchCall) for call in compiled.calls):
        return "INCOMPLETE_SEARCH", ("search_continuation_required",)
    assessment = output.investigation_assessment
    expected_assessment = _string(case, "expected_assessment")
    if assessment is None or assessment.disposition != expected_assessment:
        return "INVALID", ("assessment",)
    investigations = tuple(call for call in compiled.calls if isinstance(call, InvestigateCall))
    if expected_assessment != "open":
        if investigations:
            return "INVALID", ("unexpected_investigation",)
        return "PREFERRED", ()
    if len(investigations) != 1:
        return "INVALID", ("investigation_cardinality",)
    updates = tuple(call for call in compiled.calls if isinstance(call, UpdateObjectStateCall))
    additions = tuple(item for call in updates for item in call.add)
    if len(additions) != 1:
        return "INVALID", ("state_cardinality",)
    statement = additions[0].statement.casefold()
    required_state = [
        _string(case, "project").casefold(),
        _string(case, "vendor").casefold(),
        "production",
        "config",
    ]
    if _string(case, "case_id") == "MI01":
        modality = ("draft", "plan")
    else:
        required_state.append("staged")
        modality = ("approved", "baseline")
    if not all(fragment in statement for fragment in (*required_state, *modality)) or not any(
        fragment in statement for fragment in ("accept", "suite", "pass")
    ):
        return "INVALID", ("state_meaning",)
    investigation = investigations[0]
    meaning = f"{investigation.question} {investigation.resolution_need}".casefold()
    preferred = (
        _string(case, "vendor").casefold() in meaning
        and "production" in meaning
        and "config" in meaning
        and any(fragment in meaning for fragment in ("accept", "suite", "test", "pass"))
    )
    if preferred:
        return "PREFERRED", ()
    secondary = _string(case, "project").casefold() in meaning and any(
        fragment in meaning for fragment in ("schedule", "dependency date", "tracker")
    )
    if secondary:
        return "VALID_SECONDARY", ()
    return "INVALID", ("unsupported_investigation_target",)


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--provider-free", action="store_true")
    mode.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--suite", choices=("all", "positive", "negative"), default="all")
    parser.add_argument("--scorer-version", choices=("v1", "v2"), default="v1")
    parser.add_argument("--repetitions", type=int, default=1)
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument(
        "--reasoning-effort",
        choices=("low", "medium", "high", "xhigh"),
        default="medium",
    )
    parser.add_argument("--timeout-seconds", type=float, default=240.0)
    args = parser.parse_args(argv)
    if args.repetitions <= 0:
        parser.error("--repetitions must be positive")
    all_cases = load_cases()
    selected = tuple(
        case
        for case in all_cases
        if args.suite == "all"
        or (args.suite == "positive") == (_string(case, "expected_assessment") == "open")
    )
    live = bool(args.authorize_live)
    artifact_root = ARTIFACT_ROOT if args.scorer_version == "v1" else ARTIFACT_ROOT_V2
    preflight_path = PREFLIGHT if args.scorer_version == "v1" else PREFLIGHT_V2
    revision = _git("rev-parse", "HEAD")
    dirty = bool(_git("status", "--short"))
    requests = {case["case_id"]: build_request(case) for case in all_cases}
    provider = CodexCliProvider(
        CodexCliConfig(
            model=args.model,
            reasoning_effort=args.reasoning_effort,
            timeout_seconds=args.timeout_seconds,
        )
    )
    input_digest = _digest(
        [requests[case["case_id"]].model_dump(mode="json") for case in all_cases]
    )
    prompt_digest = _digest(
        [provider.render_belief_reconciliation_prompt(request) for request in requests.values()]
    )
    if live:
        if dirty:
            parser.error("live mandatory-Investigation assay requires committed clean bytes")
        preflight = json.loads(preflight_path.read_text()) if preflight_path.exists() else {}
        if not (
            preflight.get("passed") is True
            and preflight.get("scorer_version", "v1") == args.scorer_version
            and preflight.get("case_input_digest") == input_digest
            and preflight.get("prompt_digest") == prompt_digest
        ):
            parser.error("live mandatory-Investigation assay requires matching clean preflight")
    run_id = (
        ("live" if live else "provider-free")
        + "-"
        + datetime.now().astimezone().strftime("%Y%m%dT%H%M%S%z")
    )
    run_dir = artifact_root / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    results: list[dict[str, Any]] = []
    for repetition in range(1, args.repetitions + 1):
        for case in selected:
            started = time.perf_counter()
            try:
                output = (
                    provider.reconcile_beliefs(requests[case["case_id"]])
                    if live
                    else contract_perfect_output(case)
                )
                if args.scorer_version == "v1":
                    semantic_outcome: SemanticOutcome | None = None
                    errors = score_output(case, output)
                else:
                    semantic_outcome, errors = score_output_v2(case, output)
                results.append(
                    {
                        "case_id": case["case_id"],
                        "repetition": repetition,
                        "passed": (
                            not errors
                            if args.scorer_version == "v1"
                            else semantic_outcome == "PREFERRED"
                        ),
                        "errors": list(errors),
                        "semantic_outcome": semantic_outcome,
                        "latency_milliseconds": round((time.perf_counter() - started) * 1_000),
                        "output": output.model_dump(mode="json"),
                    }
                )
            except Exception as error:
                results.append(
                    {
                        "case_id": case["case_id"],
                        "repetition": repetition,
                        "passed": False,
                        "errors": [f"execution:{type(error).__name__}"],
                        "error": str(error),
                        "failure_category": getattr(error, "failure_category", None),
                        "latency_milliseconds": round((time.perf_counter() - started) * 1_000),
                    }
                )
    passed = all(item["passed"] for item in results)
    receipt = {
        "schema_version": 1,
        "kind": KIND if args.scorer_version == "v1" else "mandatory-investigation-v2",
        "provider_free": not live,
        "passed": passed,
        "git_revision": revision,
        "git_dirty": dirty,
        "suite": args.suite,
        "scorer_version": args.scorer_version,
        "repetitions": args.repetitions,
        "physical_call_cap": 0 if not live else len(selected) * args.repetitions,
        "physical_model_calls": 0 if not live else len(results),
        "model": args.model if live else "contract-perfect-reference",
        "reasoning_effort": args.reasoning_effort if live else None,
        "cases_sha256": hashlib.sha256(CASES.read_bytes()).hexdigest(),
        "case_input_digest": input_digest,
        "prompt_digest": prompt_digest,
        "results": results,
        "created_at": datetime.now().astimezone(),
    }
    receipt_path = run_dir / "receipt.json"
    write_atomic_json(receipt_path, receipt)
    if not live and args.suite == "all" and args.repetitions == 1:
        write_atomic_json(preflight_path, receipt)
    print(json.dumps({"passed": passed, "receipt": str(receipt_path)}))
    return 0 if passed else 1


def _load_signal(signal_id: str) -> dict[str, object]:
    with gzip.open(CORPUS, "rt", encoding="utf-8") as stream:
        for line in stream:
            value = json.loads(line)
            if value.get("signal_id") == signal_id:
                return cast(dict[str, object], value)
    raise ValueError(f"long-document signal {signal_id} is absent")


def _handle(kind: HandleKind, case_id: str, suffix: str) -> RunHandle:
    return RunHandle(kind=kind, token=f"{case_id.casefold()}-{suffix}")


def _string(value: dict[str, object], key: str) -> str:
    item = value.get(key)
    if not isinstance(item, str) or not item:
        raise TypeError(f"{key} must be a nonempty string")
    return item


def _datetime(value: object) -> datetime:
    if not isinstance(value, str):
        raise TypeError("timestamp must be a string")
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()
    ).hexdigest()


def _git(*args: str) -> str:
    return subprocess.run(
        ("git", *args),
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


if __name__ == "__main__":
    raise SystemExit(main())
