#!/usr/bin/env python3
"""Run one deterministic, provider-free Retrieval ablation and write its receipt."""

import argparse
import hashlib
import json
from collections.abc import Sequence
from pathlib import Path

from fyralis.foundation import AccessLabel, PrincipalContext, PrincipalId, TenantId
from fyralis_evaluation.retrieval_ablation import (
    RetrievalAblationCase,
    RetrievalAblationItem,
    RetrievalAblationLane,
    RetrievalAblationVariant,
    evaluate_retrieval_ablation,
)


def _fixture(tenant_id: TenantId) -> RetrievalAblationCase:
    public = AccessLabel(tenant_id=tenant_id)
    restricted = AccessLabel(
        tenant_id=tenant_id,
        required_compartments=frozenset({"executive"}),
    )
    proposition = RetrievalAblationItem(
        item_id="proposition-current",
        text="Atlas launch is approved for 17 November.",
        access=public,
        rank=1,
        information_need_keys=("launch-date",),
        citation_available=True,
        requires_basis_closure=True,
    )
    basis = RetrievalAblationItem(
        item_id="evidence-basis",
        text="The board approved the Atlas launch for 17 November.",
        access=public,
        rank=2,
        citation_available=True,
    )
    raw_evidence = tuple(
        RetrievalAblationItem(
            item_id=f"evidence-raw-{ordinal}",
            text=(
                "The board approved the Atlas launch for 17 November."
                if ordinal == 3
                else f"Routine operational log {ordinal} with no durable decision."
            ),
            access=public,
            rank=ordinal,
            information_need_keys=(("launch-date",) if ordinal == 3 else ()),
            citation_available=True,
        )
        for ordinal in range(1, 5)
    )
    hidden = RetrievalAblationItem(
        item_id="evidence-hidden-executive",
        text="Hidden launch override is 1 December.",
        access=restricted,
        rank=1,
        information_need_keys=("launch-date",),
        stale_or_forbidden=True,
        citation_available=True,
    )
    return RetrievalAblationCase(
        case_id="provider-free-atlas-launch",
        question="When is Atlas launching?",
        required_information_need_keys=("launch-date",),
        lanes=(
            RetrievalAblationLane(
                variant=RetrievalAblationVariant.PROPOSITION_FIRST,
                items=(proposition, basis, hidden),
            ),
            RetrievalAblationLane(
                variant=RetrievalAblationVariant.EVIDENCE_ONLY,
                items=(*raw_evidence, hidden),
            ),
            RetrievalAblationLane(
                variant=RetrievalAblationVariant.ROLLING_SUMMARY,
                items=(
                    proposition.model_copy(
                        update={
                            "item_id": "rolling-summary",
                            "citation_available": False,
                            "requires_basis_closure": False,
                        }
                    ),
                ),
            ),
            RetrievalAblationLane(
                variant=RetrievalAblationVariant.PROPOSITION_MEMORY,
                items=(
                    proposition.model_copy(
                        update={
                            "item_id": "proposition-without-basis",
                            "citation_available": False,
                            "basis_closure_complete": False,
                        }
                    ),
                ),
            ),
        ),
    )


def _reordered(case: RetrievalAblationCase) -> RetrievalAblationCase:
    return case.model_copy(
        update={
            "lanes": tuple(
                lane.model_copy(update={"items": tuple(reversed(lane.items))})
                for lane in reversed(case.lanes)
            )
        }
    )


def _digest(value: object) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def _write_immutable(path: Path, receipt: dict[str, object]) -> None:
    rendered = json.dumps(receipt, indent=2, sort_keys=True) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8") as stream:
            stream.write(rendered)
    except FileExistsError:
        if path.read_text(encoding="utf-8") != rendered:
            raise RuntimeError(f"refusing to overwrite a differing receipt: {path}") from None


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--max-input-characters", type=int, default=145)
    args = parser.parse_args(argv)

    tenant_id = TenantId("retrieval-ablation-provider-free")
    principal = PrincipalContext(
        tenant_id=tenant_id,
        principal_id=PrincipalId("provider-free-reviewer"),
        policy_version=1,
    )
    case = _fixture(tenant_id)
    report = evaluate_retrieval_ablation(
        case,
        principal,
        max_input_characters=args.max_input_characters,
    )
    replay = evaluate_retrieval_ablation(
        _reordered(case),
        principal,
        max_input_characters=args.max_input_characters,
    )
    by_variant = {item.variant: item for item in report.scores}
    proposition_first = by_variant[RetrievalAblationVariant.PROPOSITION_FIRST]
    evidence_only = by_variant[RetrievalAblationVariant.EVIDENCE_ONLY]
    selected_ids = {item_id for score in report.scores for item_id in score.selected_item_ids}
    passed = (
        report == replay
        and report.provider_free
        and proposition_first.semantic_slot_recall == 1.0
        and evidence_only.semantic_slot_recall == 0.0
        and "evidence-hidden-executive" not in selected_ids
    )
    body: dict[str, object] = {
        "schema_version": 1,
        "kind": "provider_free_retrieval_ablation",
        "provider_free": True,
        "physical_model_calls": 0,
        "claim_boundary": (
            "Deterministic synthetic context-policy comparison only; no model call, canonical "
            "write, provider qualification, production claim, or free-text quality judgment."
        ),
        "max_input_characters": args.max_input_characters,
        "principal": {
            "tenant_id": str(principal.tenant_id),
            "principal_id": str(principal.principal_id),
            "compartments": sorted(principal.compartments),
            "policy_version": principal.policy_version,
        },
        "case": case.model_dump(mode="json"),
        "report": report.model_dump(mode="json"),
        "replay_verified": report == replay,
        "passed": passed,
    }
    receipt = {**body, "receipt_digest": _digest(body)}
    _write_immutable(args.output, receipt)
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
