#!/usr/bin/env python3
"""Qualify one challenge-first Scientific Learning revision with at most three live calls."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

from fyralis.evaluation.learning_meaning_fixture import assessed_history_roles, fixture_output
from fyralis.foundation import ObjectId, RunId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop.learning import (
    ActiveSynthesizedEntry,
    LearningStateEntryVersion,
    LearningTrajectory,
)
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryOutput,
    LearningDiscoveryRequest,
    LearningFrontierEntry,
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    LearningOwnerCandidate,
    LearningProposal,
    LearningSearchRound,
    LearningSeedProposal,
    render_learning_discovery_prompt,
    render_learning_hypothesis_prompt,
    validate_learning_discovery,
)

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_ROOT = ROOT / "artifacts" / "evaluation" / "scientific-learning-lifecycle-v2"
PREFLIGHT = ARTIFACT_ROOT / "provider-free-preflight-v1.json"
ASSAY_VERSION = "scientific-learning-lifecycle-v2"
CALL_LIMIT = 3
ACCESS_DIGEST = "c" * 64
TARGET_ID = "learned-companyyear-rollback-v1"
TARGET_DIMENSION = "rollback ownership association with readiness waits"
COMPANYYEAR_ID = ObjectId("companyyear-fyralis")


def _entry(
    token: str, object_id: ObjectId, version: int, statement: str
) -> LearningStateEntryVersion:
    return LearningStateEntryVersion(
        object_id=object_id,
        state_version=version,
        state_effect_digest=hashlib.sha256(f"{token}:{version}".encode()).hexdigest(),
        entry_version_id=f"{token}-v{version}",
        dimension="rollback ownership and readiness outcome",
        statement=statement,
    )


def _trajectory(token: str, object_id: str, initial: str, later: str) -> LearningTrajectory:
    owner = ObjectId(object_id)
    return LearningTrajectory(
        trajectory_id=f"case:{object_id}",
        episode_id=f"object:{object_id}",
        access_scope_digest=ACCESS_DIGEST,
        entries=(
            _entry(token, owner, 1, initial),
            _entry(token, owner, 2, later),
        ),
    )


def _fixture() -> tuple[
    LearningDiscoveryRequest,
    LearningHypothesisRequest,
    LearningTrajectory,
]:
    trajectories = (
        _trajectory(
            "atlas-rollback",
            "project-atlas",
            "Before the ownership policy, Atlas lacked a rollback owner and waited four days.",
            "After the policy, Atlas had a rollback owner and was approved the same day.",
        ),
        _trajectory(
            "beacon-rollback",
            "project-beacon",
            "Before the ownership policy, Beacon lacked a rollback owner and waited three days.",
            "After the policy, Beacon had a rollback owner and was approved the same day.",
        ),
        _trajectory(
            "cedar-rollback",
            "project-cedar",
            "Before the policy, Cedar had a rollback owner and was approved the same day.",
            "After the policy, Cedar still had a rollback owner and was approved the same day.",
        ),
        _trajectory(
            "comet-rollback",
            "project-comet",
            "Before the policy, Comet lacked a rollback owner and was approved immediately.",
            "After the policy, Comet had a rollback owner but still waited four days.",
        ),
    )
    search_trajectory = _trajectory(
        "delta-rollback",
        "project-delta",
        "Before the policy, Delta had a rollback owner and waited two days.",
        "After the policy, Delta retained its rollback owner and still waited two days.",
    )
    active = ActiveSynthesizedEntry(
        owner_object_id=COMPANYYEAR_ID,
        entry_version_id=TARGET_ID,
        dimension=TARGET_DIMENSION,
        statement=(
            "Across company releases, missing rollback ownership is associated with readiness "
            "waits; this is not established as causal."
        ),
    )
    discovery = LearningDiscoveryRequest(
        learning_run_id=RunId("scientific-learning-lifecycle-live-frontier"),
        frontier_entries=tuple(
            LearningFrontierEntry(
                learning_sequence=index,
                entry_id=trajectory.entries[-1].entry_version_id.removesuffix("-v2"),
                entry_version_id=trajectory.entries[-1].entry_version_id,
                object_id=trajectory.entries[-1].object_id,
                object_name=str(trajectory.entries[-1].object_id).replace("-", " ").title(),
                dimension=cast(str, trajectory.entries[-1].dimension),
                statement=trajectory.entries[-1].statement,
                grounded_object_ids=(
                    trajectory.entries[-1].object_id,
                    ObjectId(f"workflow-{index}"),
                ),
            )
            for index, trajectory in enumerate(trajectories, start=1)
        ),
        active_synthesized_entries=(active,),
    )
    hypothesis = LearningHypothesisRequest(
        seed_id="scientific-learning-lifecycle-live-seed",
        hypothesis=(
            "The active company-wide rollback-ownership belief should be narrowed to the "
            "pre-policy reviews in which it was observed."
        ),
        why_useful="Narrowing prevents a historical association from being over-applied.",
        target_entry_version_id=TARGET_ID,
        trajectories=tuple(sorted(trajectories, key=lambda item: item.trajectory_id)),
        owner_candidates=(
            LearningOwnerCandidate(
                object_id=COMPANYYEAR_ID,
                object_name="Fyralis CompanyYear",
                object_kind="organization",
            ),
        ),
        active_synthesized_entries=(active,),
    )
    return discovery, hypothesis, search_trajectory


def _oracle_discovery(request: LearningDiscoveryRequest) -> LearningDiscoveryOutput:
    return LearningDiscoveryOutput(
        seeds=(
            LearningSeedProposal(
                ordinal=1,
                hypothesis=(
                    "The active company-wide rollback-ownership belief should be narrowed to "
                    "the pre-policy reviews in which it was observed."
                ),
                why_useful="Narrowing prevents a historical association from being over-applied.",
                focus_object_ids=(COMPANYYEAR_ID,),
                source_entry_version_ids=tuple(
                    item.entry_version_id for item in request.frontier_entries
                ),
                target_entry_version_id=TARGET_ID,
            ),
        )
    )


def _oracle_hypothesis(request: LearningHypothesisRequest) -> LearningHypothesisOutput:
    return fixture_output(
        request,
        decision="learned_belief",
        grounding_trajectory_ids=("case:project-atlas", "case:project-beacon"),
        basis_entry_version_ids=tuple(
            sorted(
                entry.entry_version_id
                for case in request.trajectories
                if case.trajectory_id in {"case:project-atlas", "case:project-beacon"}
                for entry in case.entries
            )
        ),
        falsification_trajectory_ids=("case:project-cedar", "case:project-comet"),
        counterexample_trajectory_ids=("case:project-comet",),
        proposal=LearningProposal(
            text=(
                "Before the ownership policy, missing rollback ownership was associated with "
                "longer readiness waits in the reviewed cases; later and contrary cases limit "
                "this noncausal observation to that earlier regime."
            ),
            dimension=TARGET_DIMENSION,
            target_entry_version_id=TARGET_ID,
        ),
        reason="Later and contrary cases make the active company-wide wording too broad.",
    )


def _merge_search(
    request: LearningHypothesisRequest,
    output: LearningHypothesisOutput,
    trajectory: LearningTrajectory,
) -> LearningHypothesisRequest:
    round_ = LearningSearchRound(
        ordinal=1,
        questions=output.search_questions,
        trajectories=(trajectory,),
        result_digest=hashlib.sha256(
            json.dumps(trajectory.model_dump(mode="json"), sort_keys=True).encode()
        ).hexdigest(),
    )
    trajectories = {item.trajectory_id: item for item in request.trajectories}
    trajectories[trajectory.trajectory_id] = trajectory
    return request.model_copy(
        update={
            "trajectories": tuple(trajectories[item] for item in sorted(trajectories)),
            "search_rounds": (round_,),
        }
    )


def _validate_terminal(
    request: LearningHypothesisRequest, output: LearningHypothesisOutput
) -> tuple[str, ...]:
    failures: list[str] = []
    from fyralis.semantic_loop.scientific_learning import validate_learning_assessment_references

    try:
        validate_learning_assessment_references(request, output)
    except ValueError:
        failures.append("invalid_establishing_state_basis")
    issued = {item.trajectory_id for item in request.trajectories}
    roles = assessed_history_roles(request, output)
    references = set.union(*roles.values())
    if not references <= issued:
        failures.append("unissued_trajectory_reference")
    if output.decision != "learned_belief" or output.proposal is None:
        failures.append("not_a_learned_belief_revision")
        return tuple(failures)
    if output.proposal.target_entry_version_id != TARGET_ID:
        failures.append("wrong_target")
    if output.proposal.dimension != TARGET_DIMENSION:
        failures.append("changed_dimension")
    if output.proposal.retire:
        failures.append("retired_instead_of_revised")
    if output.assessment is None or not any(case.grounding for case in output.assessment.cases):
        failures.append("missing_assessed_grounding")
    if not roles["falsification_test"]:
        failures.append("no_falsification_case")
    return tuple(failures)


def _runtime_manifest() -> dict[str, object]:
    names = (
        "scripts/run_scientific_learning_lifecycle_assay.py",
        "src/fyralis/providers/codex_cli.py",
        "src/fyralis/semantic_loop/scientific_learning.py",
    )
    return {
        "count_semantics": (
            "model-assessed cases; the frozen metric name is not an independence certificate"
        ),
        "commit": _git("rev-parse", "HEAD"),
        "files": {name: _file_sha256(ROOT / name) for name in names},
    }


def _preflight_payload() -> dict[str, object]:
    discovery, hypothesis, _search = _fixture()
    discovery_output = _oracle_discovery(discovery)
    validate_learning_discovery(discovery, discovery_output)
    hypothesis_output = _oracle_hypothesis(hypothesis)
    failures = _validate_terminal(hypothesis, hypothesis_output)
    discovery_prompt = render_learning_discovery_prompt(discovery)
    hypothesis_prompt = render_learning_hypothesis_prompt(hypothesis)
    return {
        "schema_version": 1,
        "kind": "scientific-learning-lifecycle-provider-free-preflight",
        "assay_version": ASSAY_VERSION,
        "provider_free": True,
        "physical_model_calls": 0,
        "live_call_limit": CALL_LIMIT,
        "runtime": _runtime_manifest(),
        "requests": {
            "discovery_sha256": _canonical_sha256(discovery.model_dump(mode="json")),
            "discovery_prompt_sha256": hashlib.sha256(discovery_prompt.encode()).hexdigest(),
            "hypothesis_sha256": _canonical_sha256(hypothesis.model_dump(mode="json")),
            "hypothesis_prompt_sha256": hashlib.sha256(hypothesis_prompt.encode()).hexdigest(),
        },
        "oracle": {
            "discovery": discovery_output.model_dump(mode="json"),
            "hypothesis": hypothesis_output.model_dump(mode="json"),
        },
        "checks": {
            "challenge_is_first": discovery_output.seeds[0].target_entry_version_id == TARGET_ID,
            "same_companyyear_target": (
                discovery_output.seeds[0].focus_object_ids == (COMPANYYEAR_ID,)
            ),
            "terminal_failures": list(failures),
        },
        "passed": not failures,
    }


def _validate_preflight(path: Path) -> dict[str, object]:
    payload = cast(dict[str, object], json.loads(path.read_text(encoding="utf-8")))
    if not all(
        (
            payload.get("provider_free") is True,
            payload.get("physical_model_calls") == 0,
            payload.get("live_call_limit") == CALL_LIMIT,
            payload.get("passed") is True,
            payload.get("runtime") == _runtime_manifest(),
        )
    ):
        raise RuntimeError("live lifecycle assay requires an exact matching preflight")
    return payload


def _call_record(ordinal: int, stage: str, request: object) -> dict[str, object]:
    model_request = cast(LearningDiscoveryRequest | LearningHypothesisRequest, request)
    prompt = (
        render_learning_discovery_prompt(model_request)
        if isinstance(model_request, LearningDiscoveryRequest)
        else render_learning_hypothesis_prompt(model_request)
    )
    return {
        "ordinal": ordinal,
        "stage": stage,
        "started_at": datetime.now(UTC).isoformat(),
        "request": model_request.model_dump(mode="json"),
        "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
        "prompt_characters": len(prompt),
    }


def _record_error(record: dict[str, object], error: Exception) -> None:
    record.update(
        {
            "succeeded": False,
            "completed_at": datetime.now(UTC).isoformat(),
            "error_type": type(error).__name__,
            "error_message": str(error),
            "failure_category": getattr(error, "failure_category", None),
            "diagnostic_response": (
                getattr(error, "diagnostic_response_bytes", b"").decode(errors="replace")
                if getattr(error, "diagnostic_response_bytes", None)
                else None
            ),
        }
    )


def _display_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT.resolve()))
    except ValueError:
        return str(path.resolve())


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    lane = parser.add_mutually_exclusive_group(required=True)
    lane.add_argument("--provider-free", action="store_true")
    lane.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--preflight", type=Path, default=PREFLIGHT)
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument(
        "--reasoning-effort", choices=("low", "medium", "high", "xhigh"), default="medium"
    )
    parser.add_argument("--timeout-seconds", type=float, default=240.0)
    args = parser.parse_args(argv)
    if args.provider_free:
        payload = _preflight_payload()
        rendered = json.dumps(payload, indent=2, sort_keys=True) + "\n"
        args.preflight.parent.mkdir(parents=True, exist_ok=True)
        if args.preflight.exists() and args.preflight.read_text(encoding="utf-8") != rendered:
            raise RuntimeError("refusing to overwrite an immutable lifecycle preflight")
        args.preflight.write_text(rendered, encoding="utf-8")
        print(json.dumps({"passed": payload["passed"], "receipt": str(args.preflight)}))
        return 0 if payload["passed"] else 1

    _validate_preflight(args.preflight)
    discovery_request, hypothesis_request, search_trajectory = _fixture()
    provider = CodexCliProvider(
        CodexCliConfig(
            model=args.model,
            reasoning_effort=args.reasoning_effort,
            timeout_seconds=args.timeout_seconds,
        )
    )
    calls: list[dict[str, object]] = []
    failures: list[str] = []
    discovery_output: LearningDiscoveryOutput | None = None
    terminal_output: LearningHypothesisOutput | None = None
    try:
        record = _call_record(1, "discovery", discovery_request)
        calls.append(record)
        try:
            discovery_output = provider.discover_learning(discovery_request)
            validate_learning_discovery(discovery_request, discovery_output)
            record.update(
                {
                    "succeeded": True,
                    "completed_at": datetime.now(UTC).isoformat(),
                    "response": discovery_output.model_dump(mode="json"),
                }
            )
        except Exception as error:
            _record_error(record, error)
            failures.append(f"discovery_{type(error).__name__}")
        target_seed = next(
            (
                item
                for item in (() if discovery_output is None else discovery_output.seeds)
                if item.target_entry_version_id == TARGET_ID
            ),
            None,
        )
        if target_seed is None:
            failures.append("active_belief_not_challenged")
        elif discovery_output is not None and discovery_output.seeds[0] != target_seed:
            failures.append("challenge_not_first")
        if not failures and target_seed is not None:
            hypothesis_request = hypothesis_request.model_copy(
                update={
                    "hypothesis": target_seed.hypothesis,
                    "why_useful": target_seed.why_useful,
                }
            )
            for attempt in range(1, 3):
                if len(calls) >= CALL_LIMIT:
                    failures.append("physical_call_limit_exhausted")
                    break
                record = _call_record(
                    len(calls) + 1,
                    "hypothesis" if attempt == 1 else "hypothesis_after_search",
                    hypothesis_request,
                )
                calls.append(record)
                try:
                    output = provider.test_learning_hypothesis(hypothesis_request)
                    record.update(
                        {
                            "succeeded": True,
                            "completed_at": datetime.now(UTC).isoformat(),
                            "response": output.model_dump(mode="json"),
                        }
                    )
                except Exception as error:
                    _record_error(record, error)
                    failures.append(f"hypothesis_{type(error).__name__}")
                    break
                if output.decision != "search":
                    terminal_output = output
                    break
                if attempt == 2:
                    failures.append("search_limit_exceeded")
                    break
                hypothesis_request = _merge_search(hypothesis_request, output, search_trajectory)
            if terminal_output is None and not failures:
                failures.append("missing_terminal_output")
            elif terminal_output is not None:
                failures.extend(_validate_terminal(hypothesis_request, terminal_output))
    finally:
        created_at = datetime.now(UTC)
        run_dir = ARTIFACT_ROOT / "runs" / created_at.strftime("%Y%m%dT%H%M%S%fZ")
        run_dir.mkdir(parents=True, exist_ok=False)
        receipt = {
            "schema_version": 1,
            "kind": "scientific-learning-lifecycle-live-receipt",
            "assay_version": ASSAY_VERSION,
            "created_at": created_at.isoformat(),
            "runtime": _runtime_manifest(),
            "preflight": _display_path(args.preflight),
            "preflight_sha256": _file_sha256(args.preflight),
            "model": args.model,
            "reasoning_effort": args.reasoning_effort,
            "timeout_seconds": args.timeout_seconds,
            "physical_call_limit": CALL_LIMIT,
            "physical_model_calls": len(calls),
            "calls": calls,
            "discovery_output": (
                None if discovery_output is None else discovery_output.model_dump(mode="json")
            ),
            "terminal_output": (
                None if terminal_output is None else terminal_output.model_dump(mode="json")
            ),
            "failures": sorted(set(failures)),
            "passed": not failures,
        }
        receipt_path = run_dir / "receipt.json"
        receipt_path.write_text(
            json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        print(
            json.dumps(
                {
                    "passed": receipt["passed"],
                    "physical_model_calls": len(calls),
                    "receipt": str(receipt_path),
                }
            )
        )
    return 0 if not failures else 1


def _git(*args: str) -> str:
    return subprocess.run(
        ("git", *args), cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _canonical_sha256(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


if __name__ == "__main__":
    raise SystemExit(main())
