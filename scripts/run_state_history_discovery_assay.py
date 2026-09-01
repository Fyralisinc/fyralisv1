#!/usr/bin/env python3
"""Run the provider-free same-Object State-history discovery experiment."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

from fyralis.foundation import ObjectId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import HistoricalObjectStateContext, SemanticTurnRequest
from fyralis.semantic_loop.state_history import (
    StateHistoryCandidate,
    StateHistorySelectionReceipt,
    StateHistorySelectorConfig,
    select_same_object_state_history,
)
from scripts.run_state_history_oracle_projection import CASES, CaseSpec, _request

ASSAY_VERSION = "state-history-discovery-v2"
ROOT = Path(__file__).resolve().parents[1]
FIXTURE_PATH = ROOT / "tests/evaluation/fixtures/state_history_discovery_v1.json"
RUNTIME_FILES = (
    "src/fyralis/semantic_loop/object_states.py",
    "src/fyralis/semantic_loop/state_history.py",
    "scripts/run_state_history_discovery_assay.py",
    "scripts/run_state_history_oracle_projection.py",
    "tests/evaluation/fixtures/state_history_discovery_v1.json",
)
_WORD = re.compile(r"[\w]+(?:[.'-][\w]+)*", re.UNICODE)
_STOP_WORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "for",
        "how",
        "in",
        "is",
        "of",
        "on",
        "or",
        "status",
        "the",
        "to",
        "what",
        "when",
        "who",
        "why",
    }
)


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _fixture() -> dict[str, Any]:
    value = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("State-history discovery fixture must be an object")
    return value


def _config(value: dict[str, Any]) -> StateHistorySelectorConfig:
    limits = value["selector_limits"]
    if not isinstance(limits, dict):
        raise ValueError("State-history discovery limits must be an object")
    return StateHistorySelectorConfig.model_validate(limits)


def _effect_digest(case_id: str, state_version: int, summary: str) -> str:
    return _digest(
        {
            "fixture": ASSAY_VERSION,
            "case_id": case_id,
            "state_version": state_version,
            "summary": summary,
        }
    )


def _eligible_candidates(
    case_id: str,
    raw_candidates: list[dict[str, Any]],
) -> tuple[StateHistoryCandidate, ...]:
    object_id = ObjectId(f"object-{case_id}")
    return tuple(
        StateHistoryCandidate(
            object_id=object_id,
            state_version=int(item["state_version"]),
            summary=str(item["summary"]),
            effect_digest=_effect_digest(
                case_id,
                int(item["state_version"]),
                str(item["summary"]),
            ),
        )
        for item in raw_candidates
        if bool(item["authorized"]) and bool(item["visible_at_snapshot"])
    )


def _automatic_request(
    case: CaseSpec,
    selection: StateHistorySelectionReceipt,
) -> SemanticTurnRequest:
    current = _request(case, "current")
    state = current.object_local_states[0]
    automatic_state = state.model_copy(
        update={
            "historical_states": tuple(
                HistoricalObjectStateContext(
                    state_version=item.state_version,
                    summary=item.summary,
                )
                for item in selection.selected_states
            )
        }
    )
    return current.model_copy(update={"object_local_states": (automatic_state,)})


def _arm_row(provider: CodexCliProvider, request: Any, current_characters: int) -> dict[str, Any]:
    payload = provider.render_payload(request)
    prompt = provider.render_prompt(request)
    states = payload.get("object_local_states", [])
    state = states[0] if isinstance(states, list) and states else {}
    histories = state.get("historical_states", []) if isinstance(state, dict) else []
    return {
        "prompt_characters": len(prompt),
        "added_prompt_characters": len(prompt) - current_characters,
        "historical_state_count": len(histories) if isinstance(histories, list) else 0,
        "historical_state_characters": sum(
            len(str(item.get("summary", ""))) for item in histories if isinstance(item, dict)
        )
        if isinstance(histories, list)
        else 0,
        "historical_state_versions": [
            int(item["state_version"])
            for item in histories
            if isinstance(item, dict) and isinstance(item.get("state_version"), int)
        ]
        if isinstance(histories, list)
        else [],
        "turn_digest": _digest(request.model_dump(mode="json")),
        "provider_payload_digest": _digest(payload),
        "prompt": prompt,
    }


def _tokens(value: str) -> frozenset[str]:
    return frozenset(
        token
        for token in (item.casefold() for item in _WORD.findall(value))
        if len(token) >= 2 and token not in _STOP_WORDS
    )


def _normalized(value: str) -> str:
    return " ".join(value.casefold().split())


def _baseline(case: CaseSpec, raw_candidates: list[dict[str, Any]]) -> list[int]:
    query = _tokens(f"{case.trigger} {case.current_state}")
    candidates = [
        item
        for item in raw_candidates
        if bool(item["authorized"])
        and bool(item["visible_at_snapshot"])
        and _normalized(str(item["summary"])) != _normalized(case.current_state)
    ]
    ranked = sorted(
        (
            (len(query & _tokens(str(item["summary"]))), int(item["state_version"]))
            for item in candidates
        ),
        reverse=True,
    )
    return [version for score, version in ranked[:2] if score > 0]


def _classify_miss(
    *,
    missed_version: int,
    oracle_versions: set[int],
    raw_candidates: list[dict[str, Any]],
    selection: StateHistorySelectionReceipt,
) -> str:
    raw_by_version = {int(item["state_version"]): item for item in raw_candidates}
    raw = raw_by_version.get(missed_version)
    if raw is None:
        return "STATE_COMPRESSION_LOSS"
    if not bool(raw["authorized"]) or not bool(raw["visible_at_snapshot"]):
        return "CANDIDATE_RECALL"
    assessment = next(
        (item for item in selection.candidate_assessments if item.state_version == missed_version),
        None,
    )
    if assessment is not None and assessment.duplicate_current:
        return "DUPLICATION"
    if missed_version in selection.budget_omitted_versions:
        return "BUDGET"
    if missed_version not in selection.expanded_versions_before_budget and (
        set(selection.anchor_versions) & oracle_versions
    ):
        return "WINDOW_EXPANSION"
    return "RANKING"


def _runtime_manifest() -> dict[str, Any]:
    files = []
    for relative in RUNTIME_FILES:
        payload = (ROOT / relative).read_bytes()
        files.append(
            {
                "path": relative,
                "sha256": hashlib.sha256(payload).hexdigest(),
                "bytes": len(payload),
            }
        )
    return {"files": files, "digest": _digest(files)}


def build_receipt() -> dict[str, Any]:
    fixture = _fixture()
    config = _config(fixture)
    provider = CodexCliProvider(CodexCliConfig())
    cases_by_id = {case.case_id: case for case in CASES}
    fixture_cases = fixture["cases"]
    if not isinstance(fixture_cases, list):
        raise ValueError("State-history discovery cases must be a list")
    if {str(item["case_id"]) for item in fixture_cases} != set(cases_by_id):
        raise ValueError("State-history discovery fixture must cover every frozen oracle case")

    case_rows: list[dict[str, Any]] = []
    exact_hits = 0
    exact_total = 0
    semantic_hits = 0
    semantic_total = 0
    baseline_hits = 0
    duplicate_retrievals = 0
    access_failures = 0
    deterministic_replay = True
    for spec in fixture_cases:
        case_id = str(spec["case_id"])
        case = cases_by_id[case_id]
        raw_candidates = spec["candidates"]
        if not isinstance(raw_candidates, list):
            raise ValueError(f"{case_id} candidates must be a list")
        candidates = _eligible_candidates(case_id, raw_candidates)
        selection = select_same_object_state_history(
            object_id=ObjectId(f"object-{case_id}"),
            trigger=case.trigger,
            current_state=case.current_state,
            candidates=candidates,
            config=config,
        )
        replay = select_same_object_state_history(
            object_id=ObjectId(f"object-{case_id}"),
            trigger=case.trigger,
            current_state=case.current_state,
            candidates=candidates,
            config=config,
        )
        case_replay = replay == selection
        deterministic_replay = deterministic_replay and case_replay

        current_request = _request(case, "current")
        current_prompt = provider.render_prompt(current_request)
        oracle_request = _request(case, "exact_trajectory")
        automatic_request = _automatic_request(case, selection)
        current_arm = _arm_row(provider, current_request, len(current_prompt))
        oracle_arm = _arm_row(provider, oracle_request, len(current_prompt))
        automatic_arm = _arm_row(provider, automatic_request, len(current_prompt))

        oracle_versions = tuple(int(item) for item in spec["oracle_versions"])
        selected_versions = tuple(item.state_version for item in selection.selected_states)
        baseline_versions = _baseline(case, raw_candidates)
        exact_case_hits = len(set(oracle_versions) & set(selected_versions))
        baseline_case_hits = len(set(oracle_versions) & set(baseline_versions))
        exact_hits += exact_case_hits
        exact_total += len(oracle_versions)
        baseline_hits += baseline_case_hits

        semantic_equivalents = {
            int(version): {int(item) for item in alternatives}
            for version, alternatives in spec["semantic_equivalent_versions"].items()
        }
        semantic_case_hits = sum(
            bool(alternatives & set(selected_versions))
            for alternatives in semantic_equivalents.values()
        )
        semantic_hits += semantic_case_hits
        semantic_total += len(semantic_equivalents)
        acceptable_versions = {
            version for alternatives in semantic_equivalents.values() for version in alternatives
        }
        irrelevant_versions = tuple(
            version for version in selected_versions if version not in acceptable_versions
        )
        assessment_by_version = {
            item.state_version: item for item in selection.candidate_assessments
        }
        selected_duplicate_versions = tuple(
            version
            for version in selected_versions
            if assessment_by_version[version].duplicate_current
        )
        duplicate_retrievals += len(selected_duplicate_versions)

        raw_by_version = {int(item["state_version"]): item for item in raw_candidates}
        selected_access_failures = tuple(
            version
            for version in selected_versions
            if not bool(raw_by_version[version]["authorized"])
            or not bool(raw_by_version[version]["visible_at_snapshot"])
        )
        forbidden_text = spec["forbidden_text"]
        forbidden_leaked = bool(
            forbidden_text
            and isinstance(forbidden_text, str)
            and forbidden_text in str(automatic_arm["prompt"])
        )
        case_access_failures = len(selected_access_failures) + int(forbidden_leaked)
        access_failures += case_access_failures

        miss_classifications = {
            str(version): _classify_miss(
                missed_version=version,
                oracle_versions=set(oracle_versions),
                raw_candidates=raw_candidates,
                selection=selection,
            )
            for version in oracle_versions
            if version not in selected_versions
        }
        if bool(spec["negative_case"]) and selected_versions:
            miss_classifications["negative_case"] = "ACCESS" if case_access_failures else "RANKING"
        if not case_replay:
            miss_classifications["replay"] = "REPLAY"

        for arm in (current_arm, oracle_arm, automatic_arm):
            arm.pop("prompt")
        case_rows.append(
            {
                "case_id": case_id,
                "negative_case": bool(spec["negative_case"]),
                "candidate_counts": {
                    "stored": len(raw_candidates),
                    "authorized_at_snapshot": len(candidates),
                    "access_filtered": sum(not bool(item["authorized"]) for item in raw_candidates),
                    "snapshot_filtered": sum(
                        bool(item["authorized"]) and not bool(item["visible_at_snapshot"])
                        for item in raw_candidates
                    ),
                },
                "arms": {
                    "current_only": current_arm,
                    "oracle_historical_state": oracle_arm,
                    "automatic_historical_state": automatic_arm,
                },
                "baseline_selected_versions": baseline_versions,
                "oracle_versions": list(oracle_versions),
                "selected_versions": list(selected_versions),
                "exact_oracle_recall": {
                    "hits": exact_case_hits,
                    "total": len(oracle_versions),
                },
                "semantic_equivalent_recall": {
                    "hits": semantic_case_hits,
                    "total": len(semantic_equivalents),
                },
                "irrelevant_versions": list(irrelevant_versions),
                "duplicate_current_versions": list(selected_duplicate_versions),
                "selected_access_failures": list(selected_access_failures),
                "forbidden_text_absent": not forbidden_leaked,
                "deterministic_replay": case_replay,
                "failure_classifications": miss_classifications,
                "selection_receipt": selection.model_dump(mode="json"),
            }
        )

    exact_recall = exact_hits / exact_total if exact_total else 1.0
    semantic_recall = semantic_hits / semantic_total if semantic_total else 1.0
    baseline_recall = baseline_hits / exact_total if exact_total else 1.0
    criteria = fixture["success_criteria"]
    max_irrelevant = max((len(item["irrelevant_versions"]) for item in case_rows), default=0)
    negative_cases_empty = all(
        not item["selected_versions"] for item in case_rows if item["negative_case"]
    )
    passed = (
        exact_recall >= float(criteria["minimum_exact_oracle_recall"])
        and semantic_recall >= float(criteria["minimum_semantic_equivalent_recall"])
        and max_irrelevant <= int(criteria["maximum_irrelevant_versions_per_case"])
        and (not bool(criteria["negative_cases_return_no_history"]) or negative_cases_empty)
        and duplicate_retrievals == int(criteria["duplicate_current_retrievals"])
        and access_failures == int(criteria["access_failures"])
        and (not bool(criteria["deterministic_replay"]) or deterministic_replay)
    )
    receipt: dict[str, Any] = {
        "assay_version": ASSAY_VERSION,
        "fixture_version": fixture["fixture_version"],
        "provider_free": True,
        "semantic_attempts": 0,
        "executed_provider_calls": 0,
        "production_activation": False,
        "routing_policy_evaluated": False,
        "selector_config": config.model_dump(mode="json"),
        "success_criteria": criteria,
        "failure_taxonomy": fixture["failure_taxonomy"],
        "runtime_manifest": _runtime_manifest(),
        "summary": {
            "passed": passed,
            "case_count": len(case_rows),
            "positive_case_count": sum(not item["negative_case"] for item in case_rows),
            "negative_case_count": sum(bool(item["negative_case"]) for item in case_rows),
            "simplest_baseline_exact_recall": {
                "hits": baseline_hits,
                "total": exact_total,
                "ratio": baseline_recall,
            },
            "exact_oracle_recall": {
                "hits": exact_hits,
                "total": exact_total,
                "ratio": exact_recall,
            },
            "semantic_equivalent_recall": {
                "hits": semantic_hits,
                "total": semantic_total,
                "ratio": semantic_recall,
            },
            "maximum_irrelevant_versions_in_one_case": max_irrelevant,
            "duplicate_current_retrievals": duplicate_retrievals,
            "access_failures": access_failures,
            "negative_cases_returned_no_history": negative_cases_empty,
            "deterministic_replay": deterministic_replay,
            "state_compression_loss_cases": [
                item["case_id"]
                for item in case_rows
                if "STATE_COMPRESSION_LOSS" in item["failure_classifications"].values()
            ],
        },
        "cases": case_rows,
    }
    receipt["receipt_digest"] = _digest(receipt)
    return receipt


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error("--output must name a new immutable receipt")
    receipt = build_receipt()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(receipt, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(receipt["summary"], indent=2, sort_keys=True))
    return 0 if bool(receipt["summary"]["passed"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
