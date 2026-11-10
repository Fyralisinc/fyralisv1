"""Capture one bounded read-only GitHub PR for exact overlay composition."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Sequence
from datetime import UTC
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from fyralis.connectors.github import (
    GitHubAcquisitionError,
    GitHubAppTokenExchangeConfigV1,
    GitHubCloudAcquisitionConfigV1,
    GitHubInstallationAuthorityV1,
    inspect_github_pull_code_context_v1,
    inspect_github_rate_limit_v1,
    mint_github_installation_token_v1,
    seal_github_pull_code_context_v1,
)
from fyralis.connectors.http import SourceHttpLimitsV1
from fyralis.connectors.runtime import TrialCustodyError, TrialFileCustody
from fyralis.foundation import SystemClock
from scripts.run_github_live_qualification import (
    _atomic_write,
    _authority,
    _canonical_bytes,
    _external,
    _private_key,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tenant-id", required=True)
    parser.add_argument("--source-instance-id", required=True)
    parser.add_argument("--connector-installation-id", required=True)
    parser.add_argument("--installation-generation", type=int, required=True)
    parser.add_argument("--app-id", type=int, required=True)
    parser.add_argument("--installation-id", type=int, required=True)
    parser.add_argument("--account-id", type=int, required=True)
    parser.add_argument("--account-type", choices=("organization", "user"), required=True)
    parser.add_argument("--repository-id", type=int, required=True)
    parser.add_argument("--pull-number", type=int, required=True)
    parser.add_argument("--private-key-path", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--history-days", type=int, default=365)
    parser.add_argument("--max-pages", type=int, default=50)
    parser.add_argument("--max-resources", type=int, default=3_000)
    parser.add_argument("--max-requests", type=int, default=100)
    parser.add_argument("--acknowledge-live-read", action="store_true")
    return parser


def build_authority(args: argparse.Namespace) -> GitHubInstallationAuthorityV1:
    return _authority(args)


def _pull_state(raw: bytes) -> str:
    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        value: dict[str, Any] = {}
        for key, item in items:
            if key in value:
                raise ValueError("GitHub pull response contains duplicate fields")
            value[key] = item
        return value

    try:
        value = json.loads(raw, object_pairs_hook=pairs)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("GitHub pull response is malformed") from error
    if not isinstance(value, dict) or value.get("state") not in {"open", "closed"}:
        raise ValueError("GitHub pull response lacks an exact lifecycle state")
    return str(value["state"])


def _run(args: argparse.Namespace) -> dict[str, object]:
    if not args.acknowledge_live_read:
        raise ValueError("live GitHub PR read was not acknowledged")
    if args.pull_number < 1:
        raise ValueError("GitHub pull number must be positive")
    private_key = _private_key(args.private_key_path)
    output_root = _external(args.output_root, "GitHub pull qualification output")
    output_root.mkdir(parents=True, exist_ok=True)
    output_root.chmod(0o700)
    success_paths = (
        output_root / "acquisition-authority.json",
        output_root / "custody-receipt.json",
        output_root / "qualification-receipt.json",
    )
    if any(path.exists() for path in success_paths):
        raise ValueError("GitHub pull qualification output already exists")

    authority = build_authority(args)

    def current_authority() -> GitHubInstallationAuthorityV1:
        return authority

    limits = SourceHttpLimitsV1()
    token = mint_github_installation_token_v1(
        GitHubAppTokenExchangeConfigV1(authority=authority, http_limits=limits),
        private_key,
        current_authority=current_authority,
        clock=SystemClock(),
    )
    configuration = GitHubCloudAcquisitionConfigV1(
        authority=authority,
        http_limits=limits,
        max_pages=args.max_pages,
        max_resources=args.max_resources,
        max_requests=args.max_requests,
    )
    rate_before = inspect_github_rate_limit_v1(
        configuration, token.credential, current_authority=current_authority
    )
    inspection = inspect_github_pull_code_context_v1(
        configuration,
        token.credential,
        repository_id=args.repository_id,
        pull_number=args.pull_number,
        current_authority=current_authority,
    )
    context = inspection.context
    if _pull_state(inspection.raw_pull_response) != "open":
        raise ValueError("GitHub pull is not open")
    if not context.head_is_target_repository:
        raise ValueError("GitHub pull head is not in the target Repository")
    if context.base.commit_sha == context.head.commit_sha or not context.changed_files:
        raise ValueError("GitHub pull has no distinct changed head")

    custody = TrialFileCustody(output_root / "capture")
    custody_receipt = seal_github_pull_code_context_v1(
        custody,
        authority=authority,
        inspection=inspection,
    )
    rate_after = inspect_github_rate_limit_v1(
        configuration, token.credential, current_authority=current_authority
    )
    authority_bytes = _canonical_bytes(authority.model_dump(mode="json")) + b"\n"
    custody_bytes = _canonical_bytes(custody_receipt.model_dump(mode="json")) + b"\n"
    _atomic_write(output_root / "acquisition-authority.json", authority_bytes)
    _atomic_write(output_root / "custody-receipt.json", custody_bytes)
    now = SystemClock().now().astimezone(UTC)
    receipt: dict[str, object] = {
        "schema_version": "github-pull-overlay-live-qualification-v1",
        "completed_at": now.isoformat().replace("+00:00", "Z"),
        "authority": {
            "tenant_id": authority.tenant_id,
            "source_instance_id": authority.source_instance_id,
            "connector_installation_id": authority.connector_installation_id,
            "installation_generation": authority.installation_generation,
            "repository_id": args.repository_id,
        },
        "pull": {
            "pull_number": context.pull_number,
            "provider_pull_request_id": context.provider_pull_request_id,
            "provider_updated_at": context.provider_updated_at.astimezone(UTC)
            .isoformat()
            .replace("+00:00", "Z"),
            "base_commit_sha": context.base.commit_sha,
            "head_commit_sha": context.head.commit_sha,
            "head_is_target_repository": context.head_is_target_repository,
            "changed_file_count": context.provider_changed_file_count,
            "relationship_digest": custody_receipt.relationship_digest,
        },
        "artifacts": {
            "acquisition_authority_sha256": hashlib.sha256(authority_bytes).hexdigest(),
            "custody_receipt_sha256": hashlib.sha256(custody_bytes).hexdigest(),
            "capture_digest": custody_receipt.capture_digest,
        },
        "rate_limit": {
            "remaining_before": rate_before.remaining,
            "remaining_after": rate_after.remaining,
            "consumed": max(0, rate_before.remaining - rate_after.remaining),
        },
        "claims": {
            "database_write": False,
            "github_write": False,
            "model_egress": False,
            "think_activation": False,
            "production_qualified": False,
        },
    }
    _atomic_write(output_root / "qualification-receipt.json", _canonical_bytes(receipt) + b"\n")
    return receipt


def main(argv: Sequence[str] | None = None) -> int:
    try:
        receipt = _run(build_parser().parse_args(argv))
    except (
        GitHubAcquisitionError,
        OSError,
        TrialCustodyError,
        ValidationError,
        ValueError,
    ):
        print("GitHub pull qualification failed safely: credential_logged=false")
        return 78
    pull = receipt["pull"]
    assert isinstance(pull, dict)
    print(
        "GitHub pull qualification sealed: "
        f"pull={pull['pull_number']} changed_files={pull['changed_file_count']} "
        "credential_logged=false model_calls=0"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
