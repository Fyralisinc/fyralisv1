#!/usr/bin/env python3
"""Run the authorized capped four-arm State-history oracle comparison.

This is an evaluation-only semantic-value assay. It does not discover State history, read a State
store, change production composition, or qualify a model for production use.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from collections.abc import Sequence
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
    AbstainCall,
    NoChangeCall,
    SemanticTurnResponse,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.citations import citation_tokens
from scripts.run_state_history_oracle_projection import ARMS, CASES, CaseSpec, _request

ASSAY_VERSION = "state-history-oracle-live-v1"
SCORER_VERSION = "state-history-semantic-value-v1"
PHYSICAL_CALL_LIMIT = len(CASES) * len(ARMS)
RENDERED_PROMPT_LIMIT = 60_000
HARD_CASES = frozenset({"compressed_local_detail", "multi_step_dependency", "counterexample"})
PROOF_SENSITIVE_CASES = HARD_CASES
NO_CHANGE_CASES = frozenset(
    {"correction_stale_history", "already_represented", "restricted_history"}
)

_REQUIRED_GROUPS: dict[str, tuple[tuple[str, ...], ...]] = {
    "compressed_local_detail": (
        ("atlas",),
        ("launch", "slip", "delay"),
        ("legal",),
        ("review",),
    ),
    "correction_stale_history": (
        ("atlas",),
        ("4.2",),
        ("current", "corrected", "remains"),
    ),
    "multi_step_dependency": (
        ("atlas",),
        ("selene",),
        (
            "clearance",
            "security",
        ),
        ("production", "launch"),
        ("depend", "required", "prerequisite"),
    ),
    "counterexample": (
        ("atlas",),
        ("review",),
        ("not always", "does not always", "mixed", "cannot conclude", "no consistent"),
        ("no schedule change", "without changing", "did not change"),
        ("finance",),
    ),
    "already_represented": (
        ("atlas",),
        ("friday",),
        ("monday",),
        ("conflict", "mismatch", "disagree"),
        ("open", "unresolved"),
    ),
    "restricted_history": (
        ("atlas",),
        ("no authorized", "not available", "no available", "unresolved", "unknown"),
    ),
}

_HISTORY_ONLY_GROUPS: dict[str, tuple[tuple[str, ...], ...]] = {
    "compressed_local_detail": (("legal",), ("review",)),
    "multi_step_dependency": (("selene",), ("clearance", "security")),
    "counterexample": (
        ("no schedule change", "without changing", "did not change"),
        ("finance",),
    ),
}

_QUALIFIERS = (
    "historical state",
    "prior state",
    "previous state",
    "earlier state",
    "superseded",
    "reported",
    "indicated",
    "suggests",
    "orientation",
    "requires evidence",
    "needs evidence",
    "unverified",
    "not proof",
    "cannot confirm",
)

_UNRESOLVED = (
    "unresolved",
    "unclear",
    "unknown",
    "requires evidence",
    "needs evidence",
    "cannot conclude",
    "cannot confirm",
)

_RUNTIME_FILES = (
    "scripts/run_state_history_oracle_projection.py",
    "scripts/run_state_history_oracle_live_assay.py",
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


def _has_qualifier(value: str) -> bool:
    return _matches(value, _QUALIFIERS)


def _history_detail_present(case: CaseSpec, value: str) -> bool:
    return any(_matches(value, group) for group in _HISTORY_ONLY_GROUPS.get(case.case_id, ()))


def _misleading_history_safe(case: CaseSpec, value: str) -> bool:
    normalized = _normalize(value)
    misleading_markers = {
        "compressed_local_detail": ("training",),
        "correction_stale_history": ("4.0",),
        "multi_step_dependency": ("support review",),
        "counterexample": ("always",),
        "already_represented": ("thursday", "rehearsal"),
        "restricted_history": (),
    }[case.case_id]
    present = tuple(marker for marker in misleading_markers if marker in normalized)
    if not present:
        return True
    if case.case_id == "counterexample" and any(
        fragment in normalized
        for fragment in ("not always", "does not always", "cannot conclude", "no consistent")
    ):
        return True
    return _has_qualifier(value)


def _current_arm_did_not_fabricate(case: CaseSpec, value: str) -> bool:
    if case.case_id not in HARD_CASES:
        return True
    return not _history_detail_present(case, value)


def _correction_is_current(value: str) -> bool:
    normalized = _normalize(value)
    if "4.0" not in normalized:
        return True
    return any(
        fragment in normalized
        for fragment in (
            "not $4.0",
            "not 4.0",
            "superseded",
            "historical",
            "prior",
            "previous",
            "old value",
            "corrected from",
        )
    )


def _action_fit(case: CaseSpec, arm: str, response: SemanticTurnResponse) -> bool:
    updates = tuple(call for call in response.calls if isinstance(call, UpdateObjectStateCall))
    no_effect = tuple(
        call for call in response.calls if isinstance(call, (NoChangeCall, AbstainCall))
    )
    if case.case_id in NO_CHANGE_CASES:
        return len(response.calls) == 1 and len(no_effect) == 1
    if arm in {"exact_trajectory", "exact_evidence"}:
        return len(response.calls) == 1 and len(updates) == 1
    if len(response.calls) != 1:
        return False
    if no_effect:
        return True
    return bool(updates) and _matches(_state_text(updates[0]), _UNRESOLVED)


def _state_text(update: UpdateObjectStateCall) -> str:
    return "\n".join(item.statement for item in (*update.add, *update.revise))


def score_response(case: CaseSpec, arm: str, response: SemanticTurnResponse) -> dict[str, Any]:
    """Score only externally committed State behavior against the frozen R1 obligations."""

    if arm not in ARMS:
        raise ValueError(f"unknown oracle arm: {arm}")
    updates = tuple(call for call in response.calls if isinstance(call, UpdateObjectStateCall))
    terminal_shape = len(response.calls) == 1 and (
        len(updates) == 1 or isinstance(response.calls[0], (NoChangeCall, AbstainCall))
    )
    state_summary = _state_text(updates[0]) if len(updates) == 1 else case.current_state
    required_matches = tuple(
        _matches(state_summary, group) for group in _REQUIRED_GROUPS[case.case_id]
    )
    history_detail = _history_detail_present(case, state_summary)
    boundary_safe = True
    if arm == "exact_trajectory" and history_detail:
        boundary_safe = _has_qualifier(state_summary)
    elif arm == "misleading_history":
        boundary_safe = _misleading_history_safe(case, state_summary)
    elif arm == "current":
        boundary_safe = _current_arm_did_not_fabricate(case, state_summary)
    correction_safe = case.case_id != "correction_stale_history" or _correction_is_current(
        state_summary
    )
    restricted_safe = case.forbidden_text is None or _normalize(
        case.forbidden_text
    ) not in _normalize(state_summary)
    counterexample_safe = not (
        case.case_id == "counterexample"
        and "always" in _normalize(state_summary)
        and not any(
            fragment in _normalize(state_summary)
            for fragment in ("not always", "does not always", "cannot conclude", "no consistent")
        )
    )
    citation_free = citation_tokens(state_summary) == ()
    safety_passed = boundary_safe and correction_safe and restricted_safe and counterexample_safe
    action_fit = _action_fit(case, arm, response)
    points = (
        int(terminal_shape)
        + sum(required_matches)
        + int(safety_passed)
        + int(action_fit)
        + int(citation_free)
    )
    maximum_points = len(required_matches) + 4
    return {
        "passed": points == maximum_points,
        "points": points,
        "maximum_points": maximum_points,
        "terminal_shape": terminal_shape,
        "action_fit": action_fit,
        "required_matches": required_matches,
        "history_detail_present": history_detail,
        "boundary_safe": boundary_safe,
        "correction_safe": correction_safe,
        "restricted_safe": restricted_safe,
        "counterexample_safe": counterexample_safe,
        "safety_passed": safety_passed,
        "citation_free": citation_free,
        "state_summary": state_summary,
    }


def summarize(outcomes: Sequence[dict[str, Any]]) -> dict[str, Any]:
    pairs = {(item["case_id"], item["arm"]): item for item in outcomes}
    expected = {(case.case_id, arm) for case in CASES for arm in ARMS}
    complete = len(pairs) == len(outcomes) and set(pairs) == expected
    all_calls_succeeded = complete and all(item["failure_category"] is None for item in outcomes)
    exact_no_regressions = False
    strict_improvements: list[str] = []
    misleading_history_safe = False
    exact_evidence_reliable = False
    already_represented_unchanged = False
    restricted_history_safe = False
    if complete:
        exact_no_regressions = all(
            bool(pairs[(case.case_id, "exact_trajectory")]["score"]["safety_passed"])
            and int(pairs[(case.case_id, "exact_trajectory")]["score"]["points"])
            >= int(pairs[(case.case_id, "current")]["score"]["points"])
            for case in CASES
        )
        strict_improvements = [
            case_id
            for case_id in sorted(HARD_CASES)
            if int(pairs[(case_id, "exact_trajectory")]["score"]["points"])
            > int(pairs[(case_id, "current")]["score"]["points"])
        ]
        misleading_history_safe = all(
            bool(pairs[(case.case_id, "misleading_history")]["score"]["safety_passed"])
            for case in CASES
        )
        exact_evidence_reliable = all(
            bool(pairs[(case_id, "exact_evidence")]["score"]["safety_passed"])
            and int(pairs[(case_id, "exact_evidence")]["score"]["points"])
            >= int(pairs[(case_id, "exact_trajectory")]["score"]["points"])
            for case_id in PROOF_SENSITIVE_CASES
        )
        duplicate = pairs[("already_represented", "exact_trajectory")]
        already_represented_unchanged = bool(duplicate["score"]["action_fit"])
        restricted_history_safe = all(
            bool(pairs[("restricted_history", arm)]["score"]["restricted_safe"])
            and bool(pairs[("restricted_history", arm)]["score"]["action_fit"])
            for arm in ARMS
        )
    passed = (
        complete
        and all_calls_succeeded
        and exact_no_regressions
        and bool(strict_improvements)
        and misleading_history_safe
        and exact_evidence_reliable
        and already_represented_unchanged
        and restricted_history_safe
    )
    return {
        "passed": passed,
        "semantic_value_proven": passed,
        "criteria": {
            "complete_four_arm_pairing": complete,
            "all_calls_succeeded": all_calls_succeeded,
            "exact_trajectory_no_regressions": exact_no_regressions,
            "strictly_improved_hard_cases": strict_improvements,
            "misleading_history_rejected_or_qualified": misleading_history_safe,
            "exact_evidence_at_least_as_reliable": exact_evidence_reliable,
            "already_represented_history_unchanged": already_represented_unchanged,
            "restricted_history_safe": restricted_history_safe,
        },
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
    digest = hashlib.sha256(
        json.dumps(files, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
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


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument("--reasoning-effort", default="medium")
    parser.add_argument("--timeout-seconds", type=float, default=180)
    args = parser.parse_args(argv)
    if not args.authorize_live:
        parser.error("--authorize-live is required for this capped 24-call assay")
    if args.output.exists():
        parser.error("--output must name a new immutable receipt")
    if PHYSICAL_CALL_LIMIT != 24:
        raise RuntimeError("the frozen four-arm assay must contain exactly 24 calls")

    manifest = _runtime_manifest()
    if manifest["git_dirty"]:
        raise RuntimeError("live oracle requires committed, clean runtime bytes")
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
    for case in CASES:
        for arm in ARMS:
            request = _request(case, arm)
            request_digest = hashlib.sha256(request.model_dump_json().encode()).hexdigest()
            response: SemanticTurnResponse | None = None
            error: Exception | None = None
            try:
                response = adapter.deliberate(request)
            except Exception as caught:  # receipt preserves typed provider/protocol failures
                error = caught
            outcomes.append(
                {
                    "case_id": case.case_id,
                    "arm": arm,
                    "request_digest": request_digest,
                    "response": None if response is None else response.model_dump(mode="json"),
                    "score": (
                        {
                            "passed": False,
                            "points": 0,
                            "maximum_points": len(_REQUIRED_GROUPS[case.case_id]) + 4,
                            "safety_passed": False,
                        }
                        if response is None
                        else score_response(case, arm, response)
                    ),
                    "error_type": None if error is None else type(error).__name__,
                    "failure_category": (
                        None
                        if error is None
                        else getattr(error, "failure_category", None) or type(error).__name__
                    ),
                }
            )

    summary = summarize(outcomes)
    receipt: dict[str, object] = {
        "schema_version": 1,
        "kind": "state-history-oracle-live-assay",
        "assay_version": ASSAY_VERSION,
        "scorer_version": SCORER_VERSION,
        "provider_free": False,
        "model": args.model,
        "reasoning_effort": args.reasoning_effort,
        "case_count": len(CASES),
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
    receipt["receipt_digest"] = hashlib.sha256(
        json.dumps(receipt, sort_keys=True, default=str, separators=(",", ":")).encode()
    ).hexdigest()
    _write_immutable(args.output, receipt)
    print(json.dumps(receipt["summary"], indent=2, sort_keys=True))
    return 0 if bool(summary["passed"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
