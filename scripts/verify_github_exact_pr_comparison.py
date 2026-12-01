#!/usr/bin/env python3
"""Prepare or verify a provider-free exact-PR Think comparison artifact."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel

from fyralis.app.github_exact_pr_comparison import (
    GitHubCodeContextUseReceiptV4,
    GitHubExactPrComparisonPlanV1,
    prepare_github_exact_pr_comparison_plan_v1,
    verify_github_exact_pr_comparison_v1,
)
from fyralis.app.github_pull_overlay import GitHubPullCodeOverlayV1
from fyralis.app.source_trial import TrialLiveThinkReceiptV2, TrialThinkPreflightV3


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    prepare.add_argument("--preflight", type=Path, required=True)
    prepare.add_argument("--preflight-sha256", required=True)
    prepare.add_argument("--overlay", type=Path, required=True)
    prepare.add_argument("--overlay-sha256", required=True)
    prepare.add_argument("--model", required=True)
    prepare.add_argument("--reasoning-effort", required=True)
    prepare.add_argument("--acknowledge-physical-call-ceiling", type=int, required=True)
    prepare.add_argument("--output", type=Path, required=True)

    verify = commands.add_parser("verify")
    for name in ("plan", "control-receipt", "candidate-receipt"):
        verify.add_argument(f"--{name}", type=Path, required=True)
        verify.add_argument(f"--{name}-sha256", required=True)
    verify.add_argument("--control-code-journal", type=Path, required=True)
    verify.add_argument("--control-code-journal-sha256", required=True)
    verify.add_argument("--candidate-code-journal", type=Path, required=True)
    verify.add_argument("--candidate-code-journal-sha256", required=True)
    verify.add_argument("--output", type=Path, required=True)
    return parser


def _read_exact(path: Path, expected_digest: str, label: str) -> bytes:
    raw = path.read_bytes()
    if len(expected_digest) != 64 or any(
        item not in "0123456789abcdef" for item in expected_digest
    ):
        raise ValueError(f"{label} digest is invalid")
    if hashlib.sha256(raw).hexdigest() != expected_digest:
        raise ValueError(f"{label} digest does not match")
    return raw


def _contract[ContractT: BaseModel](
    path: Path,
    expected_digest: str,
    label: str,
    contract: type[ContractT],
) -> ContractT:
    return contract.model_validate_json(_read_exact(path, expected_digest, label), strict=True)


def _pairs(values: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in values:
        if key in result:
            raise ValueError("code journal contains duplicate JSON members")
        result[key] = value
    return result


def _journal(
    path: Path, expected_digest: str, label: str
) -> tuple[GitHubCodeContextUseReceiptV4, ...]:
    raw = _read_exact(path, expected_digest, label)
    receipts = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        value = json.loads(line, object_pairs_hook=_pairs)
        receipts.append(
            GitHubCodeContextUseReceiptV4.model_validate_json(
                json.dumps(value, separators=(",", ":")), strict=True
            )
        )
    return tuple(receipts)


def _write_immutable(path: Path, value: BaseModel) -> None:
    rendered = value.model_dump_json(indent=2) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8") as stream:
            stream.write(rendered)
    except FileExistsError:
        if path.read_text(encoding="utf-8") != rendered:
            raise ValueError("refusing to overwrite a different comparison artifact") from None


def _prepare(args: argparse.Namespace) -> None:
    preflight = _contract(
        args.preflight,
        args.preflight_sha256,
        "preflight receipt",
        TrialThinkPreflightV3,
    )
    overlay = _contract(
        args.overlay,
        args.overlay_sha256,
        "PR overlay receipt",
        GitHubPullCodeOverlayV1,
    )
    plan = prepare_github_exact_pr_comparison_plan_v1(
        preflight,
        preflight_digest=args.preflight_sha256,
        overlay=overlay,
        overlay_digest=args.overlay_sha256,
        model=args.model,
        reasoning_effort=args.reasoning_effort,
        acknowledged_physical_call_ceiling=args.acknowledge_physical_call_ceiling,
    )
    _write_immutable(args.output, plan)
    print("GitHub exact-PR comparison plan written: model_calls=0")


def _verify(args: argparse.Namespace) -> None:
    plan = _contract(args.plan, args.plan_sha256, "comparison plan", GitHubExactPrComparisonPlanV1)
    control = _contract(
        args.control_receipt,
        args.control_receipt_sha256,
        "control receipt",
        TrialLiveThinkReceiptV2,
    )
    candidate = _contract(
        args.candidate_receipt,
        args.candidate_receipt_sha256,
        "candidate receipt",
        TrialLiveThinkReceiptV2,
    )
    control_code = _journal(
        args.control_code_journal,
        args.control_code_journal_sha256,
        "control code journal",
    )
    candidate_code = _journal(
        args.candidate_code_journal,
        args.candidate_code_journal_sha256,
        "candidate code journal",
    )
    result = verify_github_exact_pr_comparison_v1(
        plan,
        control=control,
        candidate=candidate,
        control_code_receipts=control_code,
        candidate_code_receipts=candidate_code,
    )
    _write_immutable(args.output, result)
    print("GitHub exact-PR comparison is eligible for quality adjudication: model_calls=0")


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "prepare":
            _prepare(args)
        else:
            _verify(args)
        return 0
    except (OSError, ValueError, json.JSONDecodeError):
        print("GitHub exact-PR comparison verification failed safely")
        return 78


if __name__ == "__main__":
    raise SystemExit(main())
