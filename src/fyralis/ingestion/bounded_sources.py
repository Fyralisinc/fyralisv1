from __future__ import annotations

import json

from fyralis.evidence import EvidenceCandidate, SourceDescriptor, stable_payload_digest
from fyralis.foundation import AccessLabel
from fyralis.ingestion.api import AdapterRejectionReasonV1, RejectedNormalizedEnvelopeV1
from fyralis.ingestion.commands import (
    CommandAssertionVerificationV1,
    derive_evidence_append_command_v1,
    verify_evidence_append_command_assertion_v1,
)
from fyralis.ingestion.types import (
    AdaptedEvidenceCommandV1,
    EvidenceSnapshotEnvelopeV1,
    NormalizedEnvelopeV1,
    TrustedBoundedSourceAuthorityV1,
)

_CLAIMS = {
    "ashby": ("document_is_ashby_job_record", "document", "ashby.job.id"),
    "aws": ("resource_is_aws_tagged_resource", "other", "aws.resource.arn"),
    "figma": ("document_is_figma_file", "document", "figma.file.key"),
    "hibob": ("document_is_hibob_employee_profile", "document", "hibob.employee.id"),
    "miro": ({"board_is_miro_board", "item_belongs_to_miro_board"}, "other", "miro.board.id"),
}
_AUTHORITY_DIGEST_KEYS = {
    "ashby": "ashby_authority_digest",
    "aws": "aws_authority_digest",
    "figma": "figma_authority_digest",
    "hibob": "hibob_authority_digest",
    "miro": "miro_authority_digest",
}


def adapt_bounded_source_snapshot_v1(
    envelope: NormalizedEnvelopeV1,
    *,
    authority: TrustedBoundedSourceAuthorityV1,
    active_descriptor: SourceDescriptor,
) -> AdaptedEvidenceCommandV1 | RejectedNormalizedEnvelopeV1:
    if type(envelope) is not NormalizedEnvelopeV1:
        raise TypeError("bounded source adapter requires NormalizedEnvelopeV1")
    if type(authority) is not TrustedBoundedSourceAuthorityV1:
        raise TypeError("bounded source adapter requires TrustedBoundedSourceAuthorityV1")
    if type(active_descriptor) is not SourceDescriptor:
        raise TypeError("bounded source adapter requires SourceDescriptor")
    normalized = NormalizedEnvelopeV1.model_validate(
        envelope.model_dump(mode="python"), strict=True
    )
    trusted = TrustedBoundedSourceAuthorityV1.model_validate(
        authority.model_dump(mode="python"), strict=True
    )
    descriptor = SourceDescriptor.model_validate(
        active_descriptor.model_dump(mode="python"), strict=True
    )
    if not isinstance(normalized.root, EvidenceSnapshotEnvelopeV1):
        return _rejected(AdapterRejectionReasonV1.UNSUPPORTED_RECORD_KIND)
    snapshot = normalized.root
    payload = snapshot.payload
    installation = trusted.installation
    source = installation.source_type
    asserted = snapshot.authority_assertion
    if not installation.active:
        return _rejected(AdapterRejectionReasonV1.INACTIVE_INSTALLATION)
    if asserted.installation_generation != installation.installation_generation:
        return _rejected(AdapterRejectionReasonV1.STALE_INSTALLATION_GENERATION)
    if (
        asserted.tenant_id != installation.tenant_id
        or asserted.source_instance_id != installation.source_instance_id
        or asserted.connector_installation_id != installation.connector_installation_id
        or asserted.source_type != source
    ):
        return _rejected(AdapterRejectionReasonV1.AUTHORITY_ASSERTION_MISMATCH)
    if (
        descriptor.tenant_id != installation.tenant_id
        or descriptor.source_instance_id != installation.source_instance_id
        or descriptor.source_type != source
        or descriptor.revision_capability != payload.revision_capability
    ):
        return _rejected(AdapterRejectionReasonV1.SOURCE_DESCRIPTOR_MISMATCH)

    attributes = dict(payload.attributes)
    if len(attributes) != len(payload.attributes) or any(
        key.casefold().startswith("source_primary_") for key in attributes
    ):
        return _rejected(AdapterRejectionReasonV1.RESERVED_ATTRIBUTE_NAMESPACE_COLLISION)
    if attributes.get(_AUTHORITY_DIGEST_KEYS[source]) != trusted.authority_digest:
        return _rejected(AdapterRejectionReasonV1.AUTHORITY_ASSERTION_MISMATCH)
    expected_access = AccessLabel(
        tenant_id=installation.tenant_id,
        required_compartments=trusted.required_compartments,
    )
    if (
        payload.access_assertion.tenant_id != expected_access.tenant_id
        or payload.access_assertion.required_compartments != expected_access.required_compartments
    ):
        return _rejected(AdapterRejectionReasonV1.ACCESS_ASSERTION_MISMATCH)
    if not _claim_is_valid(source, payload.source_item_key, payload.primary_object_claim, trusted):
        return _rejected(AdapterRejectionReasonV1.PRIMARY_OBJECT_CLAIM_MISMATCH)
    if not _scope_is_valid(source, attributes, trusted):
        return _rejected(AdapterRejectionReasonV1.NATIVE_SIGNAL_SEMANTICS_MISMATCH)

    claim = payload.primary_object_claim
    primary_attributes = (
        ("source_primary_claim_kind", claim.claim_kind),
        ("source_primary_object_kind", claim.object_kind),
        ("source_primary_reference_namespace", claim.reference_namespace),
        ("source_primary_reference_value", claim.reference_value),
        ("source_primary_relationship", claim.relationship),
    )
    # Approval lineage is custody rather than provider content. Validate it above,
    # retain it in the envelope/receipt, and keep unchanged revisions stable across grants.
    candidate_attributes = payload.attributes
    custody_version = {
        "miro": "miro-evidence-v2",
        "figma": "figma-file-snapshot-v2",
        "ashby": "ashby-envelope-v2",
        "hibob": "hibob-envelope-v2",
    }.get(source)
    if (
        custody_version is not None
        and normalized.producer_versions.normalizer_version == custody_version
    ):
        candidate_attributes = tuple(
            (key, value)
            for key, value in candidate_attributes
            if key != _AUTHORITY_DIGEST_KEYS[source]
        )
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
        access=expected_access,
        attributes=tuple(sorted((*candidate_attributes, *primary_attributes))),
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


def _claim_is_valid(
    source: str,
    source_item_key: str,
    claim: object,
    authority: TrustedBoundedSourceAuthorityV1,
) -> bool:
    expected_relationship, object_kind, namespace = _CLAIMS[source]
    relationship = getattr(claim, "relationship", None)
    relationship_valid = (
        relationship in expected_relationship
        if isinstance(expected_relationship, set)
        else relationship == expected_relationship
    )
    reference = getattr(claim, "reference_value", None)
    if not (
        relationship_valid
        and getattr(claim, "object_kind", None) == object_kind
        and getattr(claim, "reference_namespace", None) == namespace
        and isinstance(reference, str)
        and reference
    ):
        return False
    if (
        authority.allowed_primary_references
        and reference not in authority.allowed_primary_references
    ):
        return False
    if source == "hibob":
        return source_item_key == reference
    if source == "ashby":
        return source_item_key == reference
    if source == "aws":
        return source_item_key == f"aws:tagged-resource:{reference}"
    if source == "figma":
        return source_item_key == f"figma:file:{reference}"
    return source_item_key == f"miro:board:{reference}" or source_item_key.startswith(
        f"miro:board:{reference}:item:"
    )


def _scope_is_valid(
    source: str,
    attributes: dict[str, str],
    authority: TrustedBoundedSourceAuthorityV1,
) -> bool:
    scope = dict(authority.scope_attributes)
    if source == "hibob":
        return attributes.get("hibob_company_id") == scope.get("hibob_company_id")
    if source == "ashby":
        return attributes.get("ashby_organization_id") == scope.get("ashby_organization_id")
    if source == "aws":
        arn = attributes.get("aws_resource_arn", "")
        parts = arn.split(":", 5)
        if len(parts) != 6:
            return False
        allowed_regions = _json_string_set(scope.get("aws_selected_regions"))
        allowed_types = _json_string_set(scope.get("aws_selected_resource_types"))
        resource = parts[5]
        resource_type = {
            ("ec2", "instance/"): "ec2:instance",
            ("rds", "db:"): "rds:db",
            ("lambda", "function:"): "lambda:function",
        }
        actual_type = next(
            (
                value
                for (service, prefix), value in resource_type.items()
                if parts[2] == service and resource.startswith(prefix)
            ),
            None,
        )
        return (
            attributes.get("aws_account_id") == scope.get("aws_account_id") == parts[4]
            and attributes.get("aws_region") == parts[3]
            and parts[3] in allowed_regions
            and actual_type in allowed_types
        )
    if source == "figma":
        return attributes.get("figma_organization_id") == scope.get("figma_organization_id")
    return (
        attributes.get("miro_team_id") == scope.get("miro_team_id")
        and attributes.get("miro_board_id") in authority.allowed_primary_references
    )


def _json_string_set(value: str | None) -> frozenset[str]:
    if value is None:
        return frozenset()
    try:
        decoded = json.loads(value)
    except json.JSONDecodeError:
        return frozenset()
    if not isinstance(decoded, list) or not all(isinstance(item, str) for item in decoded):
        return frozenset()
    return frozenset(decoded)


def _rejected(reason: AdapterRejectionReasonV1) -> RejectedNormalizedEnvelopeV1:
    return RejectedNormalizedEnvelopeV1(reason=reason)
