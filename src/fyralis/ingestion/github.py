import re
import unicodedata

from fyralis.evidence import (
    EvidenceCandidate,
    EvidenceKind,
    SourceDescriptor,
    stable_payload_digest,
)
from fyralis.ingestion.api import (
    AdapterRejectionReasonV1,
    GitHubAdapterResultV1,
    RejectedNormalizedEnvelopeV1,
)
from fyralis.ingestion.commands import (
    CommandAssertionVerificationV1,
    derive_evidence_append_command_v1,
    verify_evidence_append_command_assertion_v1,
)
from fyralis.ingestion.types import (
    AdaptedEvidenceCommandV1,
    EvidenceSnapshotEnvelopeV1,
    NormalizedEnvelopeV1,
    TrustedGitHubAuthorityV1,
)

SOURCE_PRIMARY_ATTRIBUTE_PREFIX_V1 = "source_primary_"
_SHAPE_BY_RELATIONSHIP = {
    "repository_is_primary_subject": (EvidenceKind.DOCUMENT, r"repository/[1-9][0-9]*"),
    "issue_belongs_to_repository": (
        EvidenceKind.TICKET,
        r"(?:issue/[1-9][0-9]*|issue-v2/[1-9][0-9]*/[1-9][0-9]*)(?:/provider-lifecycle)?",
    ),
    "comment_belongs_to_repository": (EvidenceKind.MESSAGE, r"issue-comment/[1-9][0-9]*"),
    "pr_targets_repository": (
        EvidenceKind.TICKET,
        r"(?:pull-request/[1-9][0-9]*|pull-request-v2/[1-9][0-9]*/[1-9][0-9]*)(?:/provider-lifecycle)?",
    ),
    "review_belongs_to_repository": (
        EvidenceKind.MESSAGE,
        r"pull-review/[1-9][0-9]*(?:/provider-disposition)?",
    ),
    "review_comment_belongs_to_repository": (
        EvidenceKind.MESSAGE,
        r"pull-review-comment/[1-9][0-9]*",
    ),
}

_AUTHORED_SIGNAL_BY_RELATIONSHIP = {
    "issue_belongs_to_repository": "github.issue.authored_content",
    "comment_belongs_to_repository": "github.issue_comment.authored_content",
    "pr_targets_repository": "github.pull_request.authored_content",
    "review_belongs_to_repository": "github.pull_request_review.authored_content",
    "review_comment_belongs_to_repository": "github.pull_request_review_comment.authored_content",
}


def adapt_github_snapshot_v1(
    envelope: NormalizedEnvelopeV1,
    *,
    authority: TrustedGitHubAuthorityV1,
    active_descriptor: SourceDescriptor,
) -> GitHubAdapterResultV1:
    normalized = _validated_envelope(envelope)
    trusted = _validated_authority(authority)
    descriptor = _validated_descriptor(active_descriptor)
    if not isinstance(normalized.root, EvidenceSnapshotEnvelopeV1):
        return _rejected(AdapterRejectionReasonV1.UNSUPPORTED_RECORD_KIND)
    installation = trusted.installation
    snapshot = normalized.root
    payload = snapshot.payload
    if not installation.active:
        return _rejected(AdapterRejectionReasonV1.INACTIVE_INSTALLATION)
    if snapshot.authority_assertion.installation_generation != installation.installation_generation:
        return _rejected(AdapterRejectionReasonV1.STALE_INSTALLATION_GENERATION)
    asserted = snapshot.authority_assertion
    if (
        asserted.tenant_id != installation.tenant_id
        or asserted.source_instance_id != installation.source_instance_id
        or asserted.connector_installation_id != installation.connector_installation_id
        or asserted.source_type != "github"
    ):
        return _rejected(AdapterRejectionReasonV1.AUTHORITY_ASSERTION_MISMATCH)
    if (
        descriptor.tenant_id != installation.tenant_id
        or descriptor.source_instance_id != installation.source_instance_id
        or descriptor.source_type != "github"
        or descriptor.revision_capability != payload.revision_capability
    ):
        return _rejected(AdapterRejectionReasonV1.SOURCE_DESCRIPTOR_MISMATCH)
    claim = payload.primary_object_claim
    if claim.reference_namespace != "github.repository.id" or claim.object_kind != "repository":
        return _rejected(AdapterRejectionReasonV1.PRIMARY_OBJECT_CLAIM_MISMATCH)
    expected_kind, source_key_pattern = _SHAPE_BY_RELATIONSHIP[claim.relationship]
    if (
        payload.kind is not expected_kind
        or re.fullmatch(source_key_pattern, payload.source_item_key) is None
    ):
        return _rejected(AdapterRejectionReasonV1.PRIMARY_OBJECT_CLAIM_MISMATCH)
    repository_id = int(claim.reference_value)
    if repository_id not in trusted.allowed_repository_ids:
        return _rejected(AdapterRejectionReasonV1.PRIMARY_REPOSITORY_NOT_ALLOWLISTED)
    accepted_access = next(
        (
            item.access
            for item in trusted.accepted_repository_access
            if item.repository_id == repository_id
        ),
        None,
    )
    if accepted_access is None:
        return _rejected(AdapterRejectionReasonV1.PRIMARY_REPOSITORY_ACCESS_NOT_ACCEPTED)
    if (
        payload.access_assertion.tenant_id != accepted_access.tenant_id
        or payload.access_assertion.required_compartments != accepted_access.required_compartments
    ):
        return _rejected(AdapterRejectionReasonV1.ACCESS_ASSERTION_MISMATCH)
    source_attributes = tuple(
        (unicodedata.normalize("NFC", key), unicodedata.normalize("NFC", value))
        for key, value in payload.attributes
    )
    if any(
        key.casefold().startswith(SOURCE_PRIMARY_ATTRIBUTE_PREFIX_V1) or key == "native_signal_type"
        for key, _ in source_attributes
    ):
        return _rejected(AdapterRejectionReasonV1.RESERVED_ATTRIBUTE_NAMESPACE_COLLISION)
    primary_attributes = (
        ("source_primary_claim_kind", claim.claim_kind),
        ("source_primary_object_kind", claim.object_kind),
        ("source_primary_reference_namespace", claim.reference_namespace),
        ("source_primary_reference_value", claim.reference_value),
        ("source_primary_relationship", claim.relationship),
    )
    valid_signal_semantics, signal_type = _trusted_signal_type(
        payload.source_item_key,
        claim.relationship,
        repository_id=repository_id,
        content=payload.content,
        author_locator=payload.author_locator,
        attributes=source_attributes,
    )
    if not valid_signal_semantics:
        return _rejected(AdapterRejectionReasonV1.NATIVE_SIGNAL_SEMANTICS_MISMATCH)
    signal_attributes = () if signal_type is None else (("native_signal_type", signal_type),)
    candidate = EvidenceCandidate(
        tenant_id=installation.tenant_id,
        source_instance_id=installation.source_instance_id,
        source_item_key=payload.source_item_key,
        revision_key=payload.revision_key,
        predecessor_revision_key=payload.predecessor_revision_key,
        revision_order=payload.revision_order,
        kind=payload.kind,
        content=payload.content,
        source_created_at=payload.source_created_at,
        source_updated_at=payload.source_updated_at,
        author_locator=payload.author_locator,
        source_locator=payload.source_locator,
        access=accepted_access,
        attributes=tuple(sorted((*source_attributes, *signal_attributes, *primary_attributes))),
    )
    command = derive_evidence_append_command_v1(installation, candidate)
    verification = verify_evidence_append_command_assertion_v1(
        command,
        authority=installation,
        candidate=candidate,
        asserted_domain=snapshot.command_domain,
        asserted_command_id=snapshot.command_id_assertion,
    )
    if verification is CommandAssertionVerificationV1.DOMAIN_MISMATCH:
        return _rejected(AdapterRejectionReasonV1.COMMAND_DOMAIN_MISMATCH)
    if verification is CommandAssertionVerificationV1.COMMAND_ID_MISMATCH:
        return _rejected(AdapterRejectionReasonV1.COMMAND_ASSERTION_MISMATCH)
    return AdaptedEvidenceCommandV1(
        candidate=candidate,
        candidate_digest=stable_payload_digest(candidate),
        primary_object_claim=claim,
        command_id=str(command.command_id),
        command_basis_digest=command.command_basis_digest,
    )


def _trusted_signal_type(
    source_item_key: str,
    relationship: str,
    *,
    repository_id: int,
    content: str,
    author_locator: str | None,
    attributes: tuple[tuple[str, str], ...],
) -> tuple[bool, str | None]:
    if source_item_key.endswith("/provider-lifecycle"):
        values = dict(attributes)
        number = values.get("github_number")
        state = values.get("github_state")
        if (
            len(values) != 2
            or number is None
            or not _positive_ascii_decimal(number)
            or state not in {"open", "closed"}
            or author_locator is not None
        ):
            return False, None
        if relationship == "issue_belongs_to_repository":
            label = "issue"
            signal_type = "github.issue.provider_lifecycle"
        elif relationship == "pr_targets_repository":
            label = "pull request"
            signal_type = "github.pull_request.provider_lifecycle"
        else:
            return False, None
        expected = (
            f"GitHub {label} #{number} provider lifecycle\n"
            f"Repository ID: {repository_id}\n"
            f"State: {state}"
        )
        return content == expected, signal_type
    if (
        source_item_key.endswith("/provider-disposition")
        and relationship == "review_belongs_to_repository"
    ):
        values = dict(attributes)
        parent = values.get("github_parent_number")
        state = values.get("github_review_state")
        commit = values.get("github_commit_sha")
        if (
            len(values) != 3
            or parent is None
            or not _positive_ascii_decimal(parent)
            or state not in {"approved", "changes_requested", "commented", "dismissed"}
            or commit is None
            or re.fullmatch(r"[0-9a-f]{40}", commit) is None
            or author_locator is not None
        ):
            return False, None
        expected = (
            f"GitHub pull request #{parent} submitted review disposition\n"
            f"Repository ID: {repository_id}\n"
            f"State: {state}\n"
            f"Commit: {commit}"
        )
        return content == expected, "github.pull_request_review.provider_disposition"
    return True, _AUTHORED_SIGNAL_BY_RELATIONSHIP.get(relationship)


def _positive_ascii_decimal(value: str) -> bool:
    return value.isascii() and value.isdecimal() and not value.startswith("0")


def _validated_envelope(value: NormalizedEnvelopeV1) -> NormalizedEnvelopeV1:
    if type(value) is not NormalizedEnvelopeV1:
        raise TypeError("GitHub adapter requires NormalizedEnvelopeV1")
    return NormalizedEnvelopeV1.model_validate(value.model_dump(mode="python"), strict=True)


def _validated_authority(value: TrustedGitHubAuthorityV1) -> TrustedGitHubAuthorityV1:
    if type(value) is not TrustedGitHubAuthorityV1:
        raise TypeError("GitHub adapter requires TrustedGitHubAuthorityV1")
    return TrustedGitHubAuthorityV1.model_validate(value.model_dump(mode="python"), strict=True)


def _validated_descriptor(value: SourceDescriptor) -> SourceDescriptor:
    if type(value) is not SourceDescriptor:
        raise TypeError("GitHub adapter requires SourceDescriptor")
    return SourceDescriptor.model_validate(value.model_dump(mode="python"), strict=True)


def _rejected(reason: AdapterRejectionReasonV1) -> RejectedNormalizedEnvelopeV1:
    return RejectedNormalizedEnvelopeV1(reason=reason)
