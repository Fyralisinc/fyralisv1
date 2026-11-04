#!/usr/bin/env python3
"""Prove the v21 runtime cutover against the exact passing live prompt bytes."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any, cast

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import RunMode, SemanticExecutionConfig, SemanticToolName
from fyralis.semantic_loop.payload import turn_request_digest
from fyralis.semantic_loop.prompts import PROMPT_VERSION, trusted_instructions
from scripts.run_typed_state_projection_adversarial_assay import (
    REQUEST_ORDER,
    build_requests,
)

ROOT = Path(__file__).resolve().parents[1]
INTEGRATION_VERSION = "typed-state-prompt-production-integration-v1"
SOURCE_LIVE_RECEIPT = (
    ROOT / "artifacts/evaluation/typed-state-projection-adversarial-v1/live-run-1.json"
)
SOURCE_LIVE_RECEIPT_SHA256 = "4ddffc4791bed5ea39085ac6f78765095ac3398dc5a6d11aa0b22ae14b83f6b4"
SOURCE_LIVE_PROMPTS = (
    ROOT / "artifacts/evaluation/typed-state-projection-adversarial-v1/live-run-1.prompts.jsonl"
)
SOURCE_LIVE_PROMPTS_SHA256 = "e794baa51ef2496bc2c2e80b4849e69d1550d71e17e5498012f06527f7da0428"
DEFAULT_OUTPUT = (
    ROOT / "artifacts/evaluation/typed-state-prompt-production-integration-v1/"
    "provider-free-receipt.json"
)

_RUNTIME_FILES = (
    "src/fyralis/semantic_loop/prompts.py",
    "src/fyralis/semantic_loop/runtime.py",
    "src/fyralis/semantic_loop/types.py",
    "fyralis_evaluation/companyyear.py",
)


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_json(path: Path) -> dict[str, Any]:
    return cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))


def _load_jsonl(path: Path) -> tuple[dict[str, Any], ...]:
    return tuple(
        cast(dict[str, Any], json.loads(line))
        for line in path.read_text(encoding="utf-8").splitlines()
        if line
    )


def _module_proof() -> dict[str, bool]:
    base_tools = (
        SemanticToolName.REMEMBER,
        SemanticToolName.UPDATE_OBJECT_STATE,
        SemanticToolName.NO_CHANGE,
        SemanticToolName.ABSTAIN,
    )
    base = trusted_instructions(RunMode.ASSIMILATE, allowed_tools=base_tools)
    search = trusted_instructions(
        RunMode.ASSIMILATE,
        allowed_tools=(SemanticToolName.SEARCH_MEMORY, *base_tools),
    )
    history = trusted_instructions(
        RunMode.ASSIMILATE,
        allowed_tools=base_tools,
        historical_state_present=True,
    )
    lifecycle = trusted_instructions(
        RunMode.ASSIMILATE,
        allowed_tools=(
            SemanticToolName.REMEMBER,
            SemanticToolName.REPLACE,
            SemanticToolName.RETIRE,
            SemanticToolName.UPDATE_OBJECT_STATE,
            SemanticToolName.NO_CHANGE,
        ),
    )
    reconciliation = trusted_instructions(
        RunMode.RECONCILE,
        allowed_tools=(SemanticToolName.REPLACE, SemanticToolName.RETIRE),
    )
    question = trusted_instructions(
        RunMode.QUESTION,
        allowed_tools=(SemanticToolName.ANSWER, SemanticToolName.ABSTAIN),
    )
    return {
        "typed_state_rule_always_on": "CURRENT-STATE PROJECTION" in base,
        "scope_guard_always_on": "CONDITIONAL SCOPE" in base,
        "search_absent_without_capability": "\nSEARCH\n" not in base,
        "search_present_with_capability": search.count("\nSEARCH\n") == 1,
        "history_absent_without_context": "HISTORICAL STATE" not in base,
        "history_present_with_context": history.count("HISTORICAL STATE") == 1,
        "lifecycle_absent_without_targets": "LIFECYCLE" not in base,
        "lifecycle_present_with_targets": lifecycle.count("LIFECYCLE\n") == 1,
        "lifecycle_action_present_with_targets": (
            lifecycle.count("LIFECYCLE ACTION DECISION") == 1
        ),
        "reconciliation_present_only_in_mode": (
            "RECONCILIATION" not in base and reconciliation.count("RECONCILIATION") == 1
        ),
        "question_prompt_preserved_separately": (
            "Question answering:" in question and "CURRENT-STATE PROJECTION" not in question
        ),
        "runtime_budget_prose_removed": "Finalization budget" not in base,
    }


def build_receipt() -> dict[str, Any]:
    if _file_sha256(SOURCE_LIVE_RECEIPT) != SOURCE_LIVE_RECEIPT_SHA256:
        raise RuntimeError("passing live receipt drifted")
    if _file_sha256(SOURCE_LIVE_PROMPTS) != SOURCE_LIVE_PROMPTS_SHA256:
        raise RuntimeError("passing live prompt log drifted")

    live_receipt = _load_json(SOURCE_LIVE_RECEIPT)
    live_prompts = {str(row["name"]): row for row in _load_jsonl(SOURCE_LIVE_PROMPTS)}
    requests = build_requests()
    provider = CodexCliProvider(CodexCliConfig())
    config = SemanticExecutionConfig()
    rows: list[dict[str, Any]] = []

    for name in REQUEST_ORDER:
        source = requests[name]
        instructions = trusted_instructions(
            source.mode,
            config=config,
            allowed_tools=source.allowed_tools,
            historical_state_present=any(
                item.historical_states for item in source.object_local_states
            ),
        )
        production = source.model_copy(update={"instructions": instructions})
        rendered_prompt = provider.render_prompt(production)
        live = live_prompts[name]
        instruction_match = instructions == source.instructions
        request_digest_match = turn_request_digest(production) == live["request_digest"]
        rendered_prompt_match = rendered_prompt == live["rendered_prompt"]
        rendered_prompt_sha256 = hashlib.sha256(rendered_prompt.encode()).hexdigest()
        rendered_prompt_digest_match = rendered_prompt_sha256 == live["rendered_prompt_sha256"]
        rows.append(
            {
                "name": name,
                "instruction_characters": len(instructions),
                "instruction_sha256": hashlib.sha256(instructions.encode()).hexdigest(),
                "instruction_match": instruction_match,
                "request_digest": turn_request_digest(production),
                "request_digest_match": request_digest_match,
                "rendered_prompt_sha256": rendered_prompt_sha256,
                "rendered_prompt_match": rendered_prompt_match,
                "rendered_prompt_digest_match": rendered_prompt_digest_match,
                "passed": all(
                    (
                        instruction_match,
                        request_digest_match,
                        rendered_prompt_match,
                        rendered_prompt_digest_match,
                    )
                ),
            }
        )

    modules = _module_proof()
    source_passed = (
        live_receipt["classification"] == "TYPED_STATE_ADVERSARIAL_PASS"
        and live_receipt["executed_provider_calls"] == len(REQUEST_ORDER)
        and not live_receipt["call_failures"]
    )
    passed = (
        PROMPT_VERSION == "semantic-state-history-context-v21"
        and config.prompt_version == PROMPT_VERSION
        and source_passed
        and all(row["passed"] for row in rows)
        and all(modules.values())
    )
    return {
        "kind": "typed-state-prompt-production-integration",
        "integration_version": INTEGRATION_VERSION,
        "provider_free": True,
        "executed_provider_calls": 0,
        "active_prompt_version": PROMPT_VERSION,
        "runtime_cutover_implemented": True,
        "production_prompt_promoted": True,
        "deployed": False,
        "production_operation_proven": False,
        "live_semantic_quality_reexecuted": False,
        "fifty_signal_trajectory_executed": False,
        "h2_or_h3_resumed": False,
        "source_live_receipt": str(SOURCE_LIVE_RECEIPT.relative_to(ROOT)),
        "source_live_receipt_sha256": _file_sha256(SOURCE_LIVE_RECEIPT),
        "source_live_prompt_log": str(SOURCE_LIVE_PROMPTS.relative_to(ROOT)),
        "source_live_prompt_log_sha256": _file_sha256(SOURCE_LIVE_PROMPTS),
        "source_live_classification": live_receipt["classification"],
        "source_live_provider_calls": live_receipt["executed_provider_calls"],
        "exact_live_case_count": len(rows),
        "exact_live_matches": rows,
        "module_proof": modules,
        "runtime_files": {path: _file_sha256(ROOT / path) for path in _RUNTIME_FILES},
        "preserved": [
            "question-answering prompt behavior",
            "capability-calls-v6 protocol and trusted schema enforcement",
            "all v20 journals, evaluation scripts, scorers, and immutable receipts",
        ],
        "superseded": ["v20 as the prompt for new assimilation and reconciliation runs"],
        "retired_or_deleted": [],
        "proof_boundary": (
            "Provider-free code cutover and exact replay identity only. The source live quality "
            "result remains immutable; this receipt is not a deployment, live rerun, longitudinal "
            "trajectory, H2/H3, or production-operation claim."
        ),
        "passed": passed,
    }


def write_receipt(path: Path = DEFAULT_OUTPUT) -> dict[str, Any]:
    receipt = build_receipt()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return receipt


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    receipt = write_receipt(args.output)
    print("TYPED_STATE_PROMPT_PRODUCTION_INTEGRATION_PASS" if receipt["passed"] else "FAIL")
    return 0 if receipt["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
