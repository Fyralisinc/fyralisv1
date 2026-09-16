#!/usr/bin/env python3
"""Qualify the exact CompanyYear long plan as State plus one Investigation."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Any, cast

from fyralis.evidence import signal_type_catalog, signal_type_definitions
from fyralis.foundation import HandleKind, RunHandle
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import (
    BeliefReconciliationOutput,
    BeliefReconciliationRequest,
    InvestigateCall,
    InvestigationAssessment,
    ObjectLocalStateLifecycle,
    ReconciledBelief,
    ReconciledObject,
    ReconciliationEvidence,
    ReconciliationIssuedObject,
    ReconciliationObjectContext,
    ReconciliationSignalType,
    ReconciliationSource,
    SemanticToolName,
    UpdateObjectStateCall,
    compile_reconciliation,
)
from fyralis_evaluation.companyyear_bundle import write_atomic_json

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "artifacts/evaluation/phase9-long-horizon-v3/runtime/open-signals.jsonl.gz"
ARTIFACT_ROOT = ROOT / "artifacts/evaluation/long-plan-investigation-v1"
SIGNAL_ID = "sig-f5969d336d5473da2f4759a2"
SIGNAL_TYPE = "wiki.page_with_block_children.children"
CONTENT_SHA256 = "070680531391cbdaf761f46bf895fe66106e8991b7000809fdcfe5328be993c7"

PROJECT = RunHandle(kind=HandleKind.OBJECT, token="long-plan-project-bc87a6")
PRODUCT = RunHandle(kind=HandleKind.OBJECT, token="long-plan-product-08c2f4")
CUSTOMER = RunHandle(kind=HandleKind.OBJECT, token="long-plan-customer-a41490")
VENDOR = RunHandle(kind=HandleKind.OBJECT, token="long-plan-vendor-3b4e36")
OWNER = RunHandle(kind=HandleKind.OBJECT, token="long-plan-owner-elena-164")
SOURCE = RunHandle(kind=HandleKind.SOURCE_INSTANCE, token="long-plan-notion")
EVIDENCE = RunHandle(kind=HandleKind.EVIDENCE, token="long-plan-evidence")


def build_request() -> BeliefReconciliationRequest:
    signal = _load_signal()
    content = cast(str, signal["content"])
    if hashlib.sha256(content.encode()).hexdigest() != CONTENT_SHA256:
        raise ValueError("long-plan content digest changed")
    occurred_at = _datetime(signal["occurred_at"])
    arrived_at = _datetime(signal["arrived_at"])
    catalog = signal_type_catalog()
    definition = signal_type_definitions((SIGNAL_TYPE,))[0]
    object_catalog = (
        ReconciliationIssuedObject(
            object=PROJECT,
            kind="project",
            canonical_name="Project BC87A6",
        ),
        ReconciliationIssuedObject(
            object=PRODUCT,
            kind="system",
            canonical_name="Product 08C2F4",
        ),
        ReconciliationIssuedObject(
            object=CUSTOMER,
            kind="organization",
            canonical_name="Customer A41490",
        ),
        ReconciliationIssuedObject(
            object=VENDOR,
            kind="organization",
            canonical_name="Vendor 3B4E36",
        ),
        ReconciliationIssuedObject(
            object=OWNER,
            kind="person",
            canonical_name="Elena Nguyen 164",
        ),
    )
    return BeliefReconciliationRequest(
        signal_type_catalog_version=catalog.version,
        signal_types=(
            ReconciliationSignalType(
                signal_type=definition.signal_type,
                description=definition.description,
            ),
        ),
        sources=(
            ReconciliationSource(
                handle=SOURCE,
                source_type="Notion",
                semantic_role="Synthetic knowledge operational record",
                authority_notes=(
                    "Authoritative only for fields owned by this source; human commentary "
                    "remains a perspective."
                ),
                freshness_notes=(
                    "Deterministic four-year synthetic source with explicit event and arrival time."
                ),
            ),
        ),
        evidence=(
            ReconciliationEvidence(
                handle=EVIDENCE,
                content=content,
                source_handle=SOURCE,
                signal_type=SIGNAL_TYPE,
                recorded_at=arrived_at,
                source_created_at=occurred_at,
                source_updated_at=occurred_at,
                source_item_key="long-document-001",
                revision_key="r1",
                bound_object_handles=(PROJECT, PRODUCT, CUSTOMER, VENDOR, OWNER),
            ),
        ),
        trigger_evidence_handles=(EVIDENCE,),
        object_catalog=object_catalog,
        objects=(
            ReconciliationObjectContext(
                object=PROJECT,
                kind="project",
                canonical_name="Project BC87A6",
                write_scope="direct",
            ),
        ),
        company_timeline_cutoff=arrived_at,
        allowed_tools=(
            SemanticToolName.UPDATE_OBJECT_STATE,
            SemanticToolName.OPEN_INVESTIGATION,
            SemanticToolName.NO_CHANGE,
        ),
        remaining_search_rounds=0,
    )


def contract_perfect_output() -> BeliefReconciliationOutput:
    return BeliefReconciliationOutput(
        objects=(
            ReconciledObject(
                object=PROJECT,
                beliefs=(
                    ReconciledBelief(
                        belief=None,
                        topic="draft integrated delivery plan",
                        lifecycle=ObjectLocalStateLifecycle.CONTINUOUS,
                        statement=(
                            "Project BC87A6 has a documented draft 2022 integrated delivery plan; "
                            "Vendor 3B4E36 readiness remains a dependency pending internal "
                            "acceptance testing against the exact production configuration."
                        ),
                        admission_path="direct_durable",
                        consequence=(
                            "The accountable plan governs current delivery work. An unresolved "
                            "Vendor readiness dependency can still affect execution."
                        ),
                        basis_evidence_handles=(EVIDENCE,),
                    ),
                ),
            ),
        ),
        open_investigations=(
            InvestigateCall(
                focus_objects=(PROJECT, VENDOR),
                question=(
                    "Has Vendor 3B4E36 passed the internal acceptance suite against the exact "
                    "production configuration for Project BC87A6?"
                ),
                materiality=(
                    "Vendor readiness is an active Project BC87A6 dependency whose failure could "
                    "invalidate the staged delivery plan."
                ),
                resolution_need=(
                    "The authoritative internal acceptance-suite result for Vendor 3B4E36 against "
                    "the exact production configuration."
                ),
                seed_evidence_handles=(EVIDENCE,),
            ),
        ),
        investigation_assessment=InvestigationAssessment(
            disposition="open",
            reason=(
                "The draft plan exposes a consequential unresolved Vendor acceptance question."
            ),
        ),
    )


def score_output(output: BeliefReconciliationOutput) -> tuple[str, ...]:
    request = build_request()
    try:
        compiled = compile_reconciliation(request, output)
    except ValueError as error:
        return (f"compile:{error}",)
    errors: list[str] = []
    if tuple(call.tool for call in compiled.calls) != (
        "update_object_state",
        "open_investigation",
    ):
        errors.append("tools")
    state_calls = tuple(call for call in compiled.calls if isinstance(call, UpdateObjectStateCall))
    additions = tuple(item for call in state_calls for item in call.add)
    if len(state_calls) != 1 or state_calls[0].object != PROJECT or len(additions) != 1:
        errors.append("state_shape")
    else:
        statement = additions[0].statement.casefold()
        required = (
            "project bc87a6",
            "draft",
            "integrated delivery plan",
            "vendor 3b4e36",
            "acceptance",
            "exact production",
        )
        if not all(fragment in statement for fragment in required):
            errors.append("state_meaning")
        if additions[0].basis_evidence_handles != (EVIDENCE,):
            errors.append("state_basis")
    investigations = tuple(call for call in compiled.calls if isinstance(call, InvestigateCall))
    if len(investigations) != 1:
        errors.append("investigation_shape")
    else:
        investigation = investigations[0]
        if not {PROJECT, VENDOR} <= set(investigation.focus_objects):
            errors.append("investigation_focus")
        resolution = f"{investigation.question} {investigation.resolution_need}".casefold()
        if not all(
            fragment in resolution
            for fragment in ("vendor 3b4e36", "acceptance", "exact production")
        ):
            errors.append("investigation_resolution_need")
        if investigation.seed_evidence_handles != (EVIDENCE,):
            errors.append("investigation_seed")
    return tuple(errors)


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--provider-free", action="store_true")
    mode.add_argument("--authorize-live", action="store_true")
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
    live = bool(args.authorize_live)
    revision = _git("rev-parse", "HEAD")
    dirty = bool(_git("status", "--short"))
    if live and dirty:
        parser.error("live long-plan assay requires committed clean bytes")
    provider = (
        CodexCliProvider(
            CodexCliConfig(
                model=args.model,
                reasoning_effort=args.reasoning_effort,
                timeout_seconds=args.timeout_seconds,
            )
        )
        if live
        else None
    )
    request = build_request()
    run_id = (
        ("live" if live else "provider-free")
        + "-"
        + datetime.now().astimezone().strftime("%Y%m%dT%H%M%S%z")
    )
    run_dir = ARTIFACT_ROOT / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    results: list[dict[str, Any]] = []
    for repetition in range(1, args.repetitions + 1):
        started = time.perf_counter()
        try:
            output = (
                contract_perfect_output()
                if provider is None
                else provider.reconcile_beliefs(request)
            )
            errors = score_output(output)
            results.append(
                {
                    "repetition": repetition,
                    "passed": not errors,
                    "errors": list(errors),
                    "latency_milliseconds": round((time.perf_counter() - started) * 1_000),
                    "output": output.model_dump(mode="json"),
                }
            )
        except Exception as error:
            results.append(
                {
                    "repetition": repetition,
                    "passed": False,
                    "errors": [f"execution:{type(error).__name__}"],
                    "error": str(error),
                    "failure_category": getattr(error, "failure_category", None),
                    "latency_milliseconds": round((time.perf_counter() - started) * 1_000),
                }
            )
    passed = all(item["passed"] for item in results)
    prompt = (
        request.model_dump_json()
        if provider is None
        else provider.render_belief_reconciliation_prompt(request)
    )
    receipt = {
        "schema_version": 1,
        "kind": "long-plan-investigation-v1",
        "provider_free": not live,
        "passed": passed,
        "git_revision": revision,
        "git_dirty": dirty,
        "model": args.model if live else "contract-perfect-reference",
        "reasoning_effort": args.reasoning_effort if live else None,
        "repetitions": args.repetitions,
        "physical_call_cap": args.repetitions if live else 0,
        "physical_model_calls": args.repetitions if live else 0,
        "signal_id": SIGNAL_ID,
        "content_sha256": CONTENT_SHA256,
        "request_digest": hashlib.sha256(request.model_dump_json().encode()).hexdigest(),
        "prompt_digest": hashlib.sha256(prompt.encode()).hexdigest(),
        "prompt_characters": len(prompt),
        "results": results,
        "created_at": datetime.now().astimezone(),
    }
    receipt_path = run_dir / "receipt.json"
    write_atomic_json(receipt_path, receipt)
    print(json.dumps({"passed": passed, "receipt": str(receipt_path), "results": results}))
    return 0 if passed else 1


def _load_signal() -> dict[str, object]:
    with gzip.open(CORPUS, "rt", encoding="utf-8") as stream:
        for line in stream:
            value = json.loads(line)
            if value.get("signal_id") == SIGNAL_ID:
                return cast(dict[str, object], value)
    raise ValueError(f"long-plan signal {SIGNAL_ID} is absent")


def _datetime(value: object) -> datetime:
    if not isinstance(value, str):
        raise TypeError("long-plan timestamp must be a string")
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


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
