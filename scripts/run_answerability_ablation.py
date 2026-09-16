#!/usr/bin/env python3
"""Write the provider-free, equal-budget early answerability ablation receipt."""

import argparse
import hashlib
import json
from collections.abc import Sequence
from pathlib import Path

from fyralis_evaluation.answerability import (
    EARLY_ANSWERABILITY_ORDINALS,
    AnswerabilityBudget,
    AnswerabilityLane,
    AnswerabilityObservation,
    AnswerabilityRequirement,
    evaluate_answerability,
)


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _write_immutable(path: Path, receipt: dict[str, object]) -> None:
    rendered = json.dumps(receipt, indent=2, sort_keys=True) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8") as stream:
            stream.write(rendered)
    except FileExistsError:
        if path.read_text(encoding="utf-8") != rendered:
            raise RuntimeError(f"refusing to overwrite a differing receipt: {path}") from None


def _fixture() -> tuple[tuple[AnswerabilityRequirement, ...], tuple[AnswerabilityObservation, ...]]:
    budget = AnswerabilityBudget(
        rendered_prompt_characters=20_000,
        search_rounds=2,
        answer_output_characters=1_000,
    )
    requirements = tuple(
        AnswerabilityRequirement(
            question_id=f"early-{ordinal}",
            after_ordinal=ordinal,
            question="What is the current Atlas launch blocker and deadline?",
            required_entities=("Atlas",),
            required_values=("privacy review",),
            required_dates=("November 17",),
            required_qualifiers=("conditional",),
            forbidden_stale_claims=("October 15",),
            minimum_citations=2,
        )
        for ordinal in EARLY_ANSWERABILITY_ORDINALS
    )
    observations = tuple(
        AnswerabilityObservation(
            lane=lane,
            question_id=requirement.question_id,
            answer=(
                "Atlas launch remains conditional on completing the privacy review; the current "
                "launch date is November 17."
            ),
            citation_ids=("e-approval", "e-condition"),
            selected_item_ids=(
                ("e-approval", "e-condition")
                if lane == AnswerabilityLane.EVIDENCE_ONLY
                else ("p-atlas-launch", "e-approval", "e-condition")
            ),
            hidden_item_ids=("e-private-override",),
            context_characters=(1_800 if lane == AnswerabilityLane.EVIDENCE_ONLY else 1_100),
            search_calls=1,
            budget=budget,
        )
        for requirement in requirements
        for lane in AnswerabilityLane
    )
    return requirements, observations


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    requirements, observations = _fixture()
    report = evaluate_answerability(requirements, observations)
    replay = evaluate_answerability(requirements, tuple(reversed(observations)))
    body: dict[str, object] = {
        "schema_version": 1,
        "kind": "provider_free_answerability_ablation",
        "provider_free": True,
        "physical_model_calls": 0,
        "claim_boundary": (
            "Deterministic scoring-harness and equal-budget lane proof only; answers are fixed "
            "observations, not model-quality evidence."
        ),
        "checkpoint_ordinals": list(EARLY_ANSWERABILITY_ORDINALS),
        "requirements": [item.model_dump(mode="json") for item in requirements],
        "observations": [item.model_dump(mode="json") for item in observations],
        "report": report.model_dump(mode="json"),
        "replay_verified": report == replay,
        "passed": report.passed and report == replay,
    }
    receipt = {**body, "receipt_digest": _digest(body)}
    _write_immutable(args.output, receipt)
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
