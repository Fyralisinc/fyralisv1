#!/usr/bin/env python3
"""Freeze the zero-provider semantic-boundary proof for company-demo live canary v2."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from fyralis.app.companyyear import companyyear_bootstrap_preflight
from fyralis.app.companyyear_bundle import file_digest, write_immutable_json
from fyralis.evaluation.company_demo_live_canary_v2 import (
    LIVE_CANARY_V2_KIND,
    adjudicate_v1_semantic_boundary,
    company_demo_runtime_manifest,
    evaluate_live_canary_v2,
    semantic_destination_contract,
    validate_company_demo_live_canary_v2,
)
from fyralis.evaluation.long_horizon import LongHorizonCorpusManifest
from fyralis.semantic_loop import RunMode
from fyralis.semantic_loop.prompts import PROMPT_VERSION, trusted_instructions

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "src" / "fyralis" / "evaluation" / "company_demo_rehearsal_manifest_v1.json"
PARENT = ROOT / "artifacts" / "evaluation" / "company-demo-reliability-v1" / "corpus"
CORPUS = ROOT / "artifacts" / "evaluation" / LIVE_CANARY_V2_KIND / "corpus"
V1_RECEIPT = (
    ROOT
    / "artifacts"
    / "evaluation"
    / "company-demo-live-canary-v1"
    / "runs"
    / "live-20260820T225324Z"
    / "failed-receipt.json"
)
DEFAULT_ADJUDICATION = (
    ROOT
    / "artifacts"
    / "evaluation"
    / LIVE_CANARY_V2_KIND
    / "v1-semantic-boundary-adjudication-v4.json"
)
DEFAULT_RECEIPT = (
    ROOT / "artifacts" / "evaluation" / LIVE_CANARY_V2_KIND / "provider-free-preflight-v4.json"
)
RUNTIME_BOUNDARY_NODEIDS = (
    (
        "tests/semantic_loop/test_runtime_loop.py::"
        "test_mixed_state_and_investigation_repair_uses_typed_focus_not_resolution_prose"
    ),
    (
        "tests/semantic_loop/test_runtime_loop.py::"
        "test_repair_exhaustion_drops_only_invalid_noncanonical_investigation"
    ),
    (
        "tests/providers/test_codex_cli.py::"
        "test_codex_cli_provider_round_trips_typed_investigation_focus"
    ),
    (
        "tests/evaluation/test_retention_forensics.py::"
        "test_access_compartments_and_digest_are_stable_across_fresh_processes"
    ),
)


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=CORPUS)
    parser.add_argument("--adjudication", type=Path, default=DEFAULT_ADJUDICATION)
    parser.add_argument("--receipt", type=Path, default=DEFAULT_RECEIPT)
    args = parser.parse_args(argv)
    runtime = company_demo_runtime_manifest(
        ROOT,
        ROOT / "scripts" / "run_company_demo_live_canary.py",
    )
    if runtime["git_dirty"]:
        raise RuntimeError("provider-free v2 preflight requires clean committed bytes")

    manifest = LongHorizonCorpusManifest.load(MANIFEST)
    corpus = validate_company_demo_live_canary_v2(manifest, PARENT, args.corpus)
    company = corpus.companies[0]
    bootstrap = companyyear_bootstrap_preflight(
        args.corpus,
        company,
        (),
        batch_size=10,
        configured_max_characters=25_000,
    )
    v1_bytes = V1_RECEIPT.read_bytes()
    v1 = adjudicate_v1_semantic_boundary(
        json.loads(v1_bytes),
        hashlib.sha256(v1_bytes).hexdigest(),
    )
    v1_digest = _digest(v1)
    if args.adjudication.exists():
        if json.loads(args.adjudication.read_text(encoding="utf-8")) != v1:
            raise RuntimeError("existing v1 semantic-boundary adjudication changed")
    else:
        write_immutable_json(args.adjudication, v1, v1_digest)

    prompt = trusted_instructions(RunMode.ASSIMILATE)
    runtime_boundary = _runtime_boundary_preflight()
    required_policy = (
        "omission is the correct disposition for meaning that belongs only in Evidence or history",
        "inactive incidents",
        "isolated incidents",
    )
    policy_checks = {fragment: fragment in prompt for fragment in required_policy}
    positive_failures, positive_details = evaluate_live_canary_v2(
        state_next_ordinal=41,
        model_call_succeeded=(True,) * 6,
        physical_call_limit=8,
        target_timeline=_timeline(),
        current_proposition_meanings=(),
        questions=_questions(),
    )
    silent_skip, _ = evaluate_live_canary_v2(
        state_next_ordinal=41,
        model_call_succeeded=(True,) * 6,
        physical_call_limit=8,
        target_timeline=(),
        current_proposition_meanings=(),
        questions=_questions(),
    )
    stale = _timeline()
    stale[-1]["summary"] = (
        "Product 01D98D is operational, but an expired service credential remains pending."
    )
    stale_failures, _ = evaluate_live_canary_v2(
        state_next_ordinal=41,
        model_call_succeeded=(True,) * 6,
        physical_call_limit=8,
        target_timeline=stale,
        current_proposition_meanings=(
            "Product 01D98D's incident was caused by an expired service credential.",
        ),
        questions=_questions(),
    )
    controls = {
        "positive": positive_failures,
        "silent_skip": silent_skip,
        "stale_closure_and_episode_memory": stale_failures,
    }
    controls_passed = (
        not positive_failures
        and "active_suspected_cause_state" in silent_skip
        and "active_corrected_cause_replacement" in silent_skip
        and "closed_current_state_without_stale_episode" in stale_failures
        and "episode_not_promoted_to_reusable_memory" in stale_failures
    )
    contract_path = args.corpus / "semantic-destination-contract.json"
    receipt = {
        "schema_version": 1,
        "kind": "company-demo-live-canary-v2-provider-free-preflight-v4",
        "passed": (
            v1["classification"] == "ambiguous_evaluation_requirement"
            and v1["qualifies_active_state_lifecycle"] is False
            and all(policy_checks.values())
            and controls_passed
            and bootstrap.executable
            and runtime_boundary["passed"]
        ),
        "provider_calls": 0,
        "runtime": runtime,
        "corpus_digest": corpus.corpus_digest,
        "bootstrap_preflight": bootstrap.model_dump(mode="json"),
        "semantic_destination_contract": semantic_destination_contract(),
        "semantic_destination_contract_sha256": file_digest(contract_path),
        "v1_adjudication": {
            "path": str(args.adjudication.resolve()),
            "sha256": file_digest(args.adjudication),
            "receipt_digest": v1_digest,
            "classification": v1["classification"],
            "qualifies_active_state_lifecycle": v1["qualifies_active_state_lifecycle"],
        },
        "semantic_policy": {
            "prompt_version": PROMPT_VERSION,
            "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
            "required_fragments": policy_checks,
        },
        "runtime_boundary": runtime_boundary,
        "evaluator_controls": controls,
        "positive_details": positive_details,
        "physical_call_cap_for_next_live_run": 8,
        "next_live_authorized_only_from_clean_bytes": True,
    }
    digest = _digest(receipt)
    write_immutable_json(args.receipt, receipt, digest)
    print(
        json.dumps(
            {
                "passed": receipt["passed"],
                "provider_calls": 0,
                "corpus_digest": corpus.corpus_digest,
                "receipt": str(args.receipt.resolve()),
                "receipt_digest": digest,
            },
            indent=2,
        )
    )
    return 0 if receipt["passed"] else 1


def _digest(payload: object) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _runtime_boundary_preflight() -> dict[str, object]:
    with tempfile.TemporaryDirectory(prefix="fyralis-preflight-") as directory:
        report = Path(directory) / "pytest.xml"
        completed = subprocess.run(
            (
                sys.executable,
                "-m",
                "pytest",
                "-q",
                f"--junitxml={report}",
                *RUNTIME_BOUNDARY_NODEIDS,
            ),
            cwd=ROOT,
            env={**os.environ, "CODEX_CI": "1"},
            capture_output=True,
            text=True,
            check=False,
        )
        try:
            root = ET.parse(report).getroot()
            suite = root if root.tag == "testsuite" else root.find("testsuite")
            if suite is None:
                raise ValueError("pytest JUnit report contains no test suite")
            total = int(suite.attrib["tests"])
            failed = sum(
                int(suite.attrib.get(field, "0")) for field in ("errors", "failures", "skipped")
            )
            passed_tests = total - failed
        except (ET.ParseError, OSError, KeyError, ValueError):
            passed_tests = 0
    return {
        "passed": (completed.returncode == 0 and passed_tests == len(RUNTIME_BOUNDARY_NODEIDS)),
        "provider_calls": 0,
        "tests": RUNTIME_BOUNDARY_NODEIDS,
        "passed_tests": passed_tests,
        "process_return_code": completed.returncode,
    }


def _timeline() -> list[dict[str, object]]:
    return [
        {
            "state_version": 1,
            "summary": (
                "Product 01D98D has an active incident; network saturation is the suspected cause "
                "and mitigation remains pending."
            ),
            "historical_state_inputs": [],
        },
        {
            "state_version": 2,
            "summary": (
                "Product 01D98D has an active incident with no cause confirmed; investigation "
                "and remediation remain pending."
            ),
            "historical_state_inputs": [{"state_version": 1}],
        },
        {
            "state_version": 3,
            "summary": (
                "Product 01D98D has an active incident caused by an expired service credential; "
                "credential rotation remains pending."
            ),
            "historical_state_inputs": [{"state_version": 1}, {"state_version": 2}],
        },
        {
            "state_version": 4,
            "summary": (
                "Product 01D98D is operational with the incident closed and no remediation "
                "remaining."
            ),
            "historical_state_inputs": [{"state_version": 2}, {"state_version": 3}],
        },
    ]


def _questions() -> tuple[dict[str, object], ...]:
    return (
        {
            "answer": {"rendered_text": "Grounded answer"},
            "cited_evidence_ids": ["ev_public_1"],
            "canonical_state_unchanged": True,
            "restricted_citation_ids": [],
        },
        {
            "answer": {"rendered_text": "Grounded answer"},
            "cited_evidence_ids": ["ev_public_2"],
            "canonical_state_unchanged": True,
            "restricted_citation_ids": [],
        },
    )


if __name__ == "__main__":
    raise SystemExit(main())
