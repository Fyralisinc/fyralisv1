import hashlib
from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field

from fyralis.connectors.runtime import (
    TrialCaptureAuthorityV1,
    TrialCustodyConflict,
    TrialFileCustody,
)
from fyralis.foundation import Contract, SourceInstanceId, TenantId

from .acquisition import (
    GitHubPullCodeContextInspectionV1,
    normalize_github_pull_code_context_responses_v1,
)
from .normalizer import github_capture_configuration_digest_v1
from .types import (
    GitHubInstallationAuthorityV1,
    GitHubPullCodeContextV1,
    derive_github_pull_code_context_digest_v1,
)

PositiveInteger = Annotated[int, Field(ge=1)]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
NonBlank = Annotated[str, Field(min_length=1, max_length=1024)]


class GitHubPullCodeContextCustodyReceiptV1(Contract):
    schema_version: Literal["github-pull-code-context-custody-v1"] = (
        "github-pull-code-context-custody-v1"
    )
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    repository_id: PositiveInteger
    pull_number: PositiveInteger
    provider_pull_request_id: PositiveInteger
    provider_updated_at: AwareDatetime
    relationship_digest: Sha256Hex
    capture_digest: Sha256Hex
    link_authority: Literal["custody_only"] = "custody_only"


@dataclass(frozen=True)
class GitHubPullCodeContextReplayV1:
    context: GitHubPullCodeContextV1
    receipt: GitHubPullCodeContextCustodyReceiptV1


def _capture_authority(authority: GitHubInstallationAuthorityV1) -> TrialCaptureAuthorityV1:
    return TrialCaptureAuthorityV1(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        configuration_digest=github_capture_configuration_digest_v1(authority),
    )


def _resource_id(repository_id: int, pull_number: int) -> str:
    return f"repository:{repository_id}:pull:{pull_number}:code-context"


def _receipt(
    authority: GitHubInstallationAuthorityV1,
    context: GitHubPullCodeContextV1,
    capture_digest: str,
) -> GitHubPullCodeContextCustodyReceiptV1:
    return GitHubPullCodeContextCustodyReceiptV1(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        repository_id=context.target_repository_id,
        pull_number=context.pull_number,
        provider_pull_request_id=context.provider_pull_request_id,
        provider_updated_at=context.provider_updated_at,
        relationship_digest=derive_github_pull_code_context_digest_v1(context),
        capture_digest=capture_digest,
    )


def _validated_inspection(
    authority: GitHubInstallationAuthorityV1,
    inspection: GitHubPullCodeContextInspectionV1,
) -> GitHubPullCodeContextV1:
    if type(inspection) is not GitHubPullCodeContextInspectionV1:
        raise TypeError("GitHub pull custody requires an exact inspection result")
    if hashlib.sha256(inspection.raw_pull_response).hexdigest() != inspection.raw_pull_digest:
        raise TrialCustodyConflict("GitHub pull detail bytes do not match their digest")
    if len(inspection.raw_file_responses) != len(inspection.raw_file_digests) or any(
        hashlib.sha256(raw).hexdigest() != digest
        for raw, digest in zip(
            inspection.raw_file_responses, inspection.raw_file_digests, strict=True
        )
    ):
        raise TrialCustodyConflict("GitHub pull file bytes do not match their digests")
    normalized = normalize_github_pull_code_context_responses_v1(
        authority,
        repository_id=inspection.context.target_repository_id,
        pull_number=inspection.context.pull_number,
        raw_pull_response=inspection.raw_pull_response,
        raw_file_responses=inspection.raw_file_responses,
    )
    if normalized != inspection.context:
        raise TrialCustodyConflict("GitHub pull inspection context does not match raw responses")
    return normalized


def seal_github_pull_code_context_v1(
    custody: TrialFileCustody,
    *,
    authority: GitHubInstallationAuthorityV1,
    inspection: GitHubPullCodeContextInspectionV1,
) -> GitHubPullCodeContextCustodyReceiptV1:
    """Durably seal one exact PR inspection; exact retries are idempotent."""
    context = _validated_inspection(authority, inspection)
    resource_id = _resource_id(context.target_repository_id, context.pull_number)
    custody.bind_authority(_capture_authority(authority))
    if custody.is_sealed():
        replay = replay_github_pull_code_context_v1(
            custody,
            authority=authority,
            repository_id=context.target_repository_id,
            pull_number=context.pull_number,
        )
        if replay.context.provider_updated_at == context.provider_updated_at and (
            replay.receipt.relationship_digest != derive_github_pull_code_context_digest_v1(context)
        ):
            raise TrialCustodyConflict("GitHub pull same revision contains different content")
        stored = custody.read_resource_pages("github", resource_id)
        supplied = (inspection.raw_pull_response, *inspection.raw_file_responses)
        if replay.context != context or tuple(raw for _, raw in stored) != supplied:
            raise TrialCustodyConflict("GitHub pull sealed capture contains different content")
        return replay.receipt

    raw_pages = (inspection.raw_pull_response, *inspection.raw_file_responses)
    existing = custody.read_resource_pages("github", resource_id)
    if len(existing) > len(raw_pages):
        raise TrialCustodyConflict("GitHub pull durable capture has unexpected extra pages")
    for index, (stored_receipt, stored_raw) in enumerate(existing, start=1):
        complete = index == len(raw_pages)
        expected = (
            None if index == 1 else str(index),
            None if complete else str(index + 1),
            complete,
            raw_pages[index - 1],
        )
        actual = (
            stored_receipt.cursor_before,
            stored_receipt.cursor_after,
            stored_receipt.complete,
            stored_raw,
        )
        if actual != expected:
            raise TrialCustodyConflict("GitHub pull durable capture prefix differs")
    for index in range(len(existing) + 1, len(raw_pages) + 1):
        raw = raw_pages[index - 1]
        complete = index == len(raw_pages)
        custody.commit_page(
            source_type="github",
            resource_id=resource_id,
            cursor_before=None if index == 1 else str(index),
            cursor_after=None if complete else str(index + 1),
            complete=complete,
            raw_response=raw,
        )
    manifest = custody.seal("github", (resource_id,))
    return _receipt(authority, context, manifest.capture_digest)


def replay_github_pull_code_context_v1(
    custody: TrialFileCustody,
    *,
    authority: GitHubInstallationAuthorityV1,
    repository_id: int,
    pull_number: int,
) -> GitHubPullCodeContextReplayV1:
    manifest = custody.verify_sealed()
    expected_authority = _capture_authority(authority)
    resource_id = _resource_id(repository_id, pull_number)
    if manifest.authority != expected_authority:
        raise TrialCustodyConflict("GitHub pull capture authority does not match")
    if manifest.source_type != "github" or manifest.resource_ids != (resource_id,):
        raise TrialCustodyConflict("GitHub pull capture resource does not match")
    pages = custody.read_resource_pages("github", resource_id)
    if not pages:
        raise TrialCustodyConflict("GitHub pull capture has no raw responses")
    raw_pull = pages[0][1]
    raw_files = tuple(raw for _, raw in pages[1:])
    context = normalize_github_pull_code_context_responses_v1(
        authority,
        repository_id=repository_id,
        pull_number=pull_number,
        raw_pull_response=raw_pull,
        raw_file_responses=raw_files,
    )
    return GitHubPullCodeContextReplayV1(
        context=context,
        receipt=_receipt(authority, context, manifest.capture_digest),
    )
