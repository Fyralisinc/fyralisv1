"""Run one bounded, read-only GitHub Cloud qualification capture."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from collections import Counter
from collections.abc import Sequence
from datetime import UTC, timedelta
from pathlib import Path

from pydantic import SecretStr, ValidationError

from fyralis.connectors.github import (
    GitHubAccountTypeV1,
    GitHubAcquisitionError,
    GitHubAppPrivateKeyV1,
    GitHubAppTokenExchangeConfigV1,
    GitHubCapabilityV1,
    GitHubCloudAcquisitionConfigV1,
    GitHubCollectionV1,
    GitHubDefaultBranchSnapshotV1,
    GitHubInstallationAuthorityV1,
    GitHubPollOutcomeV1,
    GitHubRateLimitSnapshotV1,
    GitHubSecretReferenceV1,
    discover_github_repositories_v1,
    inspect_github_default_branch_v1,
    inspect_github_rate_limit_v1,
    mint_github_installation_token_v1,
    normalize_github_capture_v1,
    poll_github_collection_v1,
    seal_github_poll_outcomes_v1,
)
from fyralis.connectors.http import SourceHttpLimitsV1
from fyralis.connectors.runtime import TrialCustodyError, TrialFileCustody
from fyralis.foundation import AccessLabel, SourceInstanceId, SystemClock, TenantId
from fyralis.ingestion import (
    EvidenceSnapshotPayloadV1,
    ProducerVersionsV1,
    TrustedGitHubAuthorityV1,
    TrustedGitHubRepositoryAccessV1,
    TrustedSourceAuthorityV1,
    deserialize_normalized_envelope,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
_CAPABILITIES = (
    GitHubCapabilityV1.CONTENTS,
    GitHubCapabilityV1.ISSUES,
    GitHubCapabilityV1.METADATA,
    GitHubCapabilityV1.PULL_REQUESTS,
)
_RESOURCE_KIND_BY_SOURCE_PREFIX = {
    "issue": "issue",
    "issue-comment": "issue_comment",
    "pull-request": "pull_request",
    "pull-review": "pull_request_review",
    "pull-review-comment": "pull_request_review_comment",
}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tenant-id", required=True)
    parser.add_argument("--source-instance-id", required=True)
    parser.add_argument("--connector-installation-id", required=True)
    parser.add_argument("--installation-generation", type=int, required=True)
    parser.add_argument("--app-id", type=int, required=True)
    parser.add_argument("--installation-id", type=int, required=True)
    parser.add_argument("--account-id", type=int, required=True)
    parser.add_argument(
        "--account-type", choices=[item.value for item in GitHubAccountTypeV1], required=True
    )
    parser.add_argument("--repository-id", type=int, required=True)
    parser.add_argument("--private-key-path", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--history-days", type=int, default=365)
    parser.add_argument("--max-pages", type=int, default=500)
    parser.add_argument("--max-resources", type=int, default=100_000)
    parser.add_argument("--max-requests", type=int, default=5_000)
    parser.add_argument("--max-pull-review-parents", type=int, default=2_000)
    parser.add_argument("--acknowledge-live-read", action="store_true")
    return parser


def _external(path: Path, label: str) -> Path:
    if not path.is_absolute():
        raise ValueError(f"{label} must be absolute")
    resolved = path.resolve()
    if resolved == REPOSITORY_ROOT or REPOSITORY_ROOT in resolved.parents:
        raise ValueError(f"{label} must be outside the repository")
    return resolved


def _private_key(path: Path) -> GitHubAppPrivateKeyV1:
    resolved = _external(path, "GitHub private key")
    if path.is_symlink() or not resolved.is_file() or resolved.stat().st_mode & 0o077:
        raise ValueError("GitHub private key is missing or has broad permissions")
    raw = resolved.read_bytes()
    if not raw or len(raw) > 64 * 1024:
        raise ValueError("GitHub private key size is invalid")
    try:
        value = raw.decode("ascii")
    except UnicodeDecodeError as error:
        raise ValueError("GitHub private key is not ASCII PEM") from error
    return GitHubAppPrivateKeyV1(private_key=SecretStr(value))


def _authority(args: argparse.Namespace) -> GitHubInstallationAuthorityV1:
    return GitHubInstallationAuthorityV1(
        tenant_id=TenantId(args.tenant_id),
        source_instance_id=SourceInstanceId(args.source_instance_id),
        connector_installation_id=args.connector_installation_id,
        installation_generation=args.installation_generation,
        enabled=True,
        github_app_id=args.app_id,
        provider_installation_id=args.installation_id,
        provider_account_id=args.account_id,
        provider_account_type=GitHubAccountTypeV1(args.account_type),
        allowed_repository_ids=(args.repository_id,),
        approved_closed_history_days=args.history_days,
        enabled_capabilities=_CAPABILITIES,
        credential_private_key_reference=GitHubSecretReferenceV1(
            secret_id="external-secret://github-app-private-key"
        ),
        webhook_secret_reference=GitHubSecretReferenceV1(
            secret_id="disabled://github-live-qualification"
        ),
        github_api_version="2022-11-28",
        normalizer_policy_version="github-normalizer-v1",
        adapter_policy_version="github-adapter-v1",
        graph_policy_version="github-graph-v1",
    )


def _trusted(authority: GitHubInstallationAuthorityV1) -> TrustedGitHubAuthorityV1:
    tenant = TenantId(authority.tenant_id)
    return TrustedGitHubAuthorityV1(
        installation=TrustedSourceAuthorityV1(
            active=True,
            tenant_id=tenant,
            source_instance_id=SourceInstanceId(authority.source_instance_id),
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            source_type="github",
        ),
        allowed_repository_ids=authority.allowed_repository_ids,
        accepted_repository_access=(
            TrustedGitHubRepositoryAccessV1(
                repository_id=authority.allowed_repository_ids[0],
                access=AccessLabel(
                    tenant_id=tenant,
                    required_compartments=frozenset(
                        {f"github.repository:{authority.allowed_repository_ids[0]}"}
                    ),
                ),
            ),
        ),
    )


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode(
        "utf-8"
    )


def _atomic_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _pull_numbers(outcome: GitHubPollOutcomeV1) -> tuple[int, ...]:
    numbers: set[int] = set()
    for page in outcome.pages:
        for item in page.items:
            number = item.get("number")
            if type(item.get("pull_request")) is dict and type(number) is int and number > 0:
                numbers.add(number)
    return tuple(sorted(numbers))


def _snapshot(value: GitHubDefaultBranchSnapshotV1) -> dict[str, object]:
    return {
        "repository_id": value.repository_id,
        "full_name": value.full_name,
        "private": value.private,
        "archived": value.archived,
        "default_branch": value.default_branch,
        "commit_sha": value.commit_sha,
        "blob_count": value.blob_count,
        "tree_count": value.tree_count,
        "tree_truncated": value.tree_truncated,
        "gitlink_count": value.gitlink_count,
    }


def _rate(value: GitHubRateLimitSnapshotV1) -> dict[str, object]:
    return {
        "limit": value.limit,
        "remaining": value.remaining,
        "used": value.used,
        "reset_at": value.reset_at.astimezone(UTC).isoformat().replace("+00:00", "Z"),
    }


def _run(args: argparse.Namespace) -> dict[str, object]:
    if not args.acknowledge_live_read:
        raise ValueError("live GitHub read was not acknowledged")
    if not 1 <= args.history_days <= 3_650:
        raise ValueError("GitHub history days must be between 1 and 3650")
    if not 1 <= args.max_pull_review_parents <= 10_000:
        raise ValueError("GitHub pull-review parent bound is invalid")
    private_key = _private_key(args.private_key_path)
    output_root = _external(args.output_root, "GitHub qualification output")
    output_root.mkdir(parents=True, exist_ok=True)
    output_root.chmod(0o700)
    receipt_path = output_root / "qualification-receipt.json"
    if receipt_path.exists():
        raise ValueError("GitHub qualification receipt already exists")

    authority = _authority(args)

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
    credential = token.credential
    rate_before = inspect_github_rate_limit_v1(
        configuration, credential, current_authority=current_authority
    )
    discovery = discover_github_repositories_v1(configuration, credential)
    if len(discovery.repositories) != 1:
        raise GitHubAcquisitionError("GitHub exact repository discovery was not singular")
    repository = discovery.repositories[0]
    branch = inspect_github_default_branch_v1(
        configuration,
        credential,
        repository_id=args.repository_id,
        current_authority=current_authority,
    )
    now = SystemClock().now().astimezone(UTC)
    updated_since = now - timedelta(days=args.history_days - 1, hours=23, minutes=59)
    outcomes: list[GitHubPollOutcomeV1] = []
    work_items = poll_github_collection_v1(
        configuration,
        credential,
        repository_id=args.repository_id,
        collection=GitHubCollectionV1.WORK_ITEMS,
        current_authority=current_authority,
        updated_since=updated_since,
    )
    outcomes.append(work_items)
    for collection in (GitHubCollectionV1.ISSUE_COMMENTS, GitHubCollectionV1.REVIEW_COMMENTS):
        outcomes.append(
            poll_github_collection_v1(
                configuration,
                credential,
                repository_id=args.repository_id,
                collection=collection,
                current_authority=current_authority,
                updated_since=updated_since,
            )
        )
    pull_numbers = _pull_numbers(work_items)
    if len(pull_numbers) > args.max_pull_review_parents:
        raise GitHubAcquisitionError("GitHub pull-review parent bound exceeded")
    for number in pull_numbers:
        outcomes.append(
            poll_github_collection_v1(
                configuration,
                credential,
                repository_id=args.repository_id,
                collection=GitHubCollectionV1.PULL_REVIEWS,
                parent_number=number,
                current_authority=current_authority,
            )
        )

    custody = TrialFileCustody(output_root / "capture")
    manifest = seal_github_poll_outcomes_v1(custody, authority=authority, outcomes=tuple(outcomes))
    normalized = normalize_github_capture_v1(
        custody,
        authority=_trusted(authority),
        producer_versions=ProducerVersionsV1(
            connector_version="github-live-v1",
            parser_version="github-rest-v1",
            normalizer_version="github-work-v1",
        ),
        normalized_at=now,
    )
    normalized_root = output_root / "normalized"
    normalized_root.mkdir(parents=True, exist_ok=True)
    normalized_root.chmod(0o700)
    resource_counts: Counter[str] = Counter()
    normalized_digests: list[str] = []
    for item in normalized:
        digest = hashlib.sha256(item.payload).hexdigest()
        path = normalized_root / f"{digest}.json"
        if path.exists() and path.read_bytes() != item.payload:
            raise ValueError("normalized GitHub artifact digest collision")
        if not path.exists():
            _atomic_write(path, item.payload)
        envelope = deserialize_normalized_envelope(item.payload)
        payload = envelope.root.payload
        if not isinstance(payload, EvidenceSnapshotPayloadV1):
            raise ValueError("GitHub normalizer produced a non-Evidence snapshot")
        prefix = payload.source_item_key.split("/", 1)[0]
        resource_counts[_RESOURCE_KIND_BY_SOURCE_PREFIX[prefix]] += 1
        normalized_digests.append(digest)
    stored = {path.stem for path in normalized_root.glob("*.json")}
    if stored != set(normalized_digests):
        raise ValueError("normalized GitHub directory contains unexpected artifacts")
    rate_after = inspect_github_rate_limit_v1(
        configuration, credential, current_authority=current_authority
    )
    consumed = max(0, rate_before.remaining - rate_after.remaining)
    receipt: dict[str, object] = {
        "schema_version": "github-live-qualification-v1",
        "completed_at": now.isoformat().replace("+00:00", "Z"),
        "authority": {
            "tenant_id": authority.tenant_id,
            "source_instance_id": authority.source_instance_id,
            "connector_installation_id": authority.connector_installation_id,
            "installation_generation": authority.installation_generation,
            "github_app_id": authority.github_app_id,
            "provider_installation_id": authority.provider_installation_id,
            "provider_account_id": authority.provider_account_id,
            "provider_account_type": authority.provider_account_type.value,
            "repository_ids": list(authority.allowed_repository_ids),
            "permissions": [item.value for item in authority.enabled_capabilities],
        },
        "repository": _snapshot(branch),
        "repository_discovery": {
            "repository_id": repository.repository_id,
            "full_name": repository.full_name,
            "ignored_repository_count": len(discovery.ignored_repository_ids),
        },
        "history": {
            "approved_days": args.history_days,
            "updated_since": updated_since.isoformat().replace("+00:00", "Z"),
            "qualification": "updated-window; stale open items require a later exact-history gate",
        },
        "capture": {
            "capture_digest": manifest.capture_digest,
            "page_count": len(manifest.receipt_digests),
            "raw_object_count": len(manifest.raw_object_digests),
            "resource_count": sum(item.resource_count for item in outcomes),
            "resource_stream_count": len(outcomes),
        },
        "normalized_count": len(normalized),
        "normalized_digests": sorted(normalized_digests),
        "resource_counts": dict(sorted(resource_counts.items())),
        "rate_limit": {
            "before": _rate(rate_before),
            "after": _rate(rate_after),
            "consumed": consumed,
        },
        "claims": {
            "github_write": False,
            "model_egress": False,
            "think_activation": False,
            "database_write": False,
            "production_qualified": False,
        },
    }
    _atomic_write(receipt_path, _canonical_bytes(receipt))
    return receipt


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        receipt = _run(args)
    except (
        GitHubAcquisitionError,
        TrialCustodyError,
        ValidationError,
        OSError,
        ValueError,
    ) as error:
        print(f"GitHub live qualification failed safely: {error}")
        return 78
    print(
        "GitHub live qualification sealed: "
        f"observations={receipt['normalized_count']} "
        f"credential_logged=false model_calls=0 database_writes=0 github_writes=0"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
