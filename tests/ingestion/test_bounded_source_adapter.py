from __future__ import annotations

from datetime import UTC, datetime

import pytest

from fyralis.evidence import EvidenceKind, RevisionCapability, SourceDescriptor
from fyralis.ingestion import (
    APPEND_COMMAND_DOMAIN_V1,
    AccessAssertionV1,
    AdaptedEvidenceCommandV1,
    AuthorityAssertionV1,
    EvidenceSnapshotEnvelopeV1,
    EvidenceSnapshotPayloadV1,
    NormalizedEnvelopeV1,
    NormalizedRecordKindV1,
    ProducerVersionsV1,
    RawLineageV1,
    RejectedNormalizedEnvelopeV1,
    SourceGroundedPrimaryObjectClaimV1,
    TrustedBoundedSourceAuthorityV1,
    TrustedSourceAuthorityV1,
    adapt_bounded_source_snapshot_v1,
    derive_evidence_append_command_assertion_v1,
)
from fyralis.ingestion.api import AdapterRejectionReasonV1

NOW = datetime(2026, 11, 6, 6, 0, tzinfo=UTC)

CASES = (
    (
        "hibob",
        "employee-7",
        "employee-7",
        "document_is_hibob_employee_profile",
        "document",
        "hibob.employee.id",
        (("hibob_authority_digest", "d" * 64), ("hibob_company_id", "42")),
        (("hibob_company_id", "42"),),
        ("employee-7",),
    ),
    (
        "ashby",
        "job-7",
        "job-7",
        "document_is_ashby_job_record",
        "document",
        "ashby.job.id",
        (("ashby_authority_digest", "d" * 64), ("ashby_organization_id", "org-7")),
        (("ashby_organization_id", "org-7"),),
        (),
    ),
    (
        "aws",
        "aws:tagged-resource:arn:aws:ec2:us-east-1:123456789012:instance/i-7",
        "arn:aws:ec2:us-east-1:123456789012:instance/i-7",
        "resource_is_aws_tagged_resource",
        "other",
        "aws.resource.arn",
        (
            ("aws_account_id", "123456789012"),
            ("aws_authority_digest", "d" * 64),
            ("aws_region", "us-east-1"),
            ("aws_resource_arn", "arn:aws:ec2:us-east-1:123456789012:instance/i-7"),
        ),
        (
            ("aws_account_id", "123456789012"),
            ("aws_selected_regions", '["us-east-1"]'),
            ("aws_selected_resource_types", '["ec2:instance"]'),
        ),
        (),
    ),
    (
        "figma",
        "figma:file:file-7",
        "file-7",
        "document_is_figma_file",
        "document",
        "figma.file.key",
        (("figma_authority_digest", "d" * 64), ("figma_organization_id", "org-7")),
        (("figma_organization_id", "org-7"),),
        ("file-7",),
    ),
    (
        "miro",
        "miro:board:board-7",
        "board-7",
        "board_is_miro_board",
        "other",
        "miro.board.id",
        (
            ("miro_authority_digest", "d" * 64),
            ("miro_board_id", "board-7"),
            ("miro_resource_id", "board-7"),
            ("miro_team_id", "team-7"),
        ),
        (("miro_team_id", "team-7"),),
        ("board-7",),
    ),
)


def _authority(
    source: str,
    *,
    scope: tuple[tuple[str, str], ...],
    references: tuple[str, ...],
) -> TrustedBoundedSourceAuthorityV1:
    return TrustedBoundedSourceAuthorityV1(
        installation=TrustedSourceAuthorityV1(
            active=True,
            tenant_id="tenant-bounded",
            source_instance_id=f"{source}:bounded",
            connector_installation_id=f"{source}-installation",
            installation_generation=2,
            source_type=source,
        ),
        authority_digest="d" * 64,
        required_compartments=frozenset({f"{source}.scope:bounded"}),
        allowed_primary_references=references,
        scope_attributes=scope,
    )


def _envelope(
    source: str,
    source_item_key: str,
    reference: str,
    relationship: str,
    object_kind: str,
    namespace: str,
    attributes: tuple[tuple[str, str], ...],
    authority: TrustedBoundedSourceAuthorityV1,
) -> NormalizedEnvelopeV1:
    installation = authority.installation
    revision_key = "revision-7"
    command = derive_evidence_append_command_assertion_v1(
        installation, source_item_key=source_item_key, revision_key=revision_key
    )
    return NormalizedEnvelopeV1(
        EvidenceSnapshotEnvelopeV1.model_validate(
            {
                "schema_version": 1,
                "record_kind": NormalizedRecordKindV1.EVIDENCE_SNAPSHOT,
                "authority_assertion": AuthorityAssertionV1(
                    tenant_id=installation.tenant_id,
                    source_instance_id=installation.source_instance_id,
                    connector_installation_id=installation.connector_installation_id,
                    installation_generation=installation.installation_generation,
                    source_type=source,
                ),
                "raw_lineage": RawLineageV1(
                    raw_object_key=f"raw/v3/{'a' * 64}",
                    raw_content_digest_algorithm="sha256",
                    raw_content_digest="b" * 64,
                    raw_topic=f"fyralis.v1.raw.{source}",
                    partition=0,
                    offset=1,
                    ingress_kind=f"{source}_poll",
                    delivery_id=f"fyralis.v1.raw.{source}:0:1",
                ),
                "producer_versions": ProducerVersionsV1(
                    connector_version=f"{source}-native-v1",
                    parser_version=f"{source}-native-v1",
                    normalizer_version=f"{source}-evidence-v1",
                ),
                "command_domain": APPEND_COMMAND_DOMAIN_V1,
                "command_id_assertion": str(command.command_id),
                "normalized_at": NOW,
                "payload": EvidenceSnapshotPayloadV1.model_validate(
                    {
                        "operation": "upsert_snapshot",
                        "source_item_key": source_item_key,
                        "revision_key": revision_key,
                        "predecessor_revision_key": None,
                        "revision_order": None,
                        "revision_capability": RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                        "kind": EvidenceKind.DOCUMENT,
                        "content": f"Trusted {source} bounded record",
                        "source_created_at": NOW,
                        "source_updated_at": NOW,
                        "author_locator": None,
                        "source_locator": f"{source}://{reference}",
                        "access_assertion": AccessAssertionV1(
                            tenant_id=installation.tenant_id,
                            required_compartments=authority.required_compartments,
                        ),
                        "attributes": attributes,
                        "primary_object_claim": SourceGroundedPrimaryObjectClaimV1.model_validate(
                            {
                                "claim_kind": "source_grounded_primary_object",
                                "relationship": relationship,
                                "object_kind": object_kind,
                                "reference_namespace": namespace,
                                "reference_value": reference,
                            },
                            strict=True,
                        ),
                    },
                    strict=True,
                ),
            },
            strict=True,
        )
    )


def _descriptor(source: str) -> SourceDescriptor:
    return SourceDescriptor(
        tenant_id="tenant-bounded",
        source_instance_id=f"{source}:bounded",
        source_type=source,
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        descriptor_version=1,
        semantic_role=f"bounded {source} resource",
        authority_notes="selected native provider scope only",
        freshness_notes="provider-free fixture",
    )


@pytest.mark.parametrize(
    (
        "source",
        "source_item_key",
        "reference",
        "relationship",
        "object_kind",
        "namespace",
        "attributes",
        "scope",
        "references",
    ),
    CASES,
)
def test_bounded_adapter_accepts_exact_authority_access_and_scope(
    source: str,
    source_item_key: str,
    reference: str,
    relationship: str,
    object_kind: str,
    namespace: str,
    attributes: tuple[tuple[str, str], ...],
    scope: tuple[tuple[str, str], ...],
    references: tuple[str, ...],
) -> None:
    authority = _authority(source, scope=scope, references=references)
    envelope = _envelope(
        source,
        source_item_key,
        reference,
        relationship,
        object_kind,
        namespace,
        attributes,
        authority,
    )

    first = adapt_bounded_source_snapshot_v1(
        envelope, authority=authority, active_descriptor=_descriptor(source)
    )
    second = adapt_bounded_source_snapshot_v1(
        envelope, authority=authority, active_descriptor=_descriptor(source)
    )

    assert isinstance(first, AdaptedEvidenceCommandV1)
    assert first == second
    assert first.candidate.access.required_compartments == authority.required_compartments
    assert dict(first.candidate.attributes)["source_primary_reference_value"] == reference


@pytest.mark.parametrize(
    (
        "source",
        "source_item_key",
        "reference",
        "relationship",
        "object_kind",
        "namespace",
        "attributes",
        "scope",
        "references",
    ),
    CASES,
)
def test_bounded_adapter_rejects_changed_authority_digest(
    source: str,
    source_item_key: str,
    reference: str,
    relationship: str,
    object_kind: str,
    namespace: str,
    attributes: tuple[tuple[str, str], ...],
    scope: tuple[tuple[str, str], ...],
    references: tuple[str, ...],
) -> None:
    authority = _authority(source, scope=scope, references=references)
    changed = authority.model_copy(update={"authority_digest": "e" * 64})
    result = adapt_bounded_source_snapshot_v1(
        _envelope(
            source,
            source_item_key,
            reference,
            relationship,
            object_kind,
            namespace,
            attributes,
            authority,
        ),
        authority=changed,
        active_descriptor=_descriptor(source),
    )

    assert isinstance(result, RejectedNormalizedEnvelopeV1)
    assert result.reason is AdapterRejectionReasonV1.AUTHORITY_ASSERTION_MISMATCH


def test_bounded_adapter_rejects_forged_access_and_scope() -> None:
    case = CASES[2]
    (
        source,
        item,
        reference,
        relationship,
        object_kind,
        namespace,
        attributes,
        scope,
        references,
    ) = case
    authority = _authority(source, scope=scope, references=references)
    envelope = _envelope(
        source,
        item,
        reference,
        relationship,
        object_kind,
        namespace,
        attributes,
        authority,
    )
    wrong_access = NormalizedEnvelopeV1(
        envelope.root.model_copy(
            update={
                "payload": envelope.root.payload.model_copy(
                    update={
                        "access_assertion": AccessAssertionV1(
                            tenant_id="tenant-bounded",
                            required_compartments=frozenset({"aws.scope:forged"}),
                        )
                    }
                )
            }
        )
    )
    access_result = adapt_bounded_source_snapshot_v1(
        wrong_access, authority=authority, active_descriptor=_descriptor(source)
    )
    forged_scope = authority.model_copy(
        update={
            "scope_attributes": (
                ("aws_account_id", "123456789012"),
                ("aws_selected_regions", '["eu-west-1"]'),
                ("aws_selected_resource_types", '["ec2:instance"]'),
            )
        }
    )
    scope_result = adapt_bounded_source_snapshot_v1(
        envelope, authority=forged_scope, active_descriptor=_descriptor(source)
    )

    assert isinstance(access_result, RejectedNormalizedEnvelopeV1)
    assert access_result.reason is AdapterRejectionReasonV1.ACCESS_ASSERTION_MISMATCH
    assert isinstance(scope_result, RejectedNormalizedEnvelopeV1)
    assert scope_result.reason is AdapterRejectionReasonV1.NATIVE_SIGNAL_SEMANTICS_MISMATCH


def test_miro_v2_validates_custody_digest_without_changing_same_revision_content() -> None:
    source, item, reference, relationship, kind, namespace, attributes, scope, references = CASES[
        -1
    ]
    first = _authority(source, scope=scope, references=references)
    successor = first.model_copy(
        update={
            "installation": first.installation.model_copy(update={"installation_generation": 3}),
            "authority_digest": "e" * 64,
        }
    )
    candidates = []
    for authority in (first, successor):
        current_attributes = tuple(
            (key, authority.authority_digest if key == "miro_authority_digest" else value)
            for key, value in attributes
        )
        legacy = _envelope(
            source, item, reference, relationship, kind, namespace, current_attributes, authority
        )
        versions = legacy.producer_versions.model_copy(
            update={"normalizer_version": "miro-evidence-v2"}
        )
        current = NormalizedEnvelopeV1(
            legacy.root.model_copy(update={"producer_versions": versions})
        )
        adapted = adapt_bounded_source_snapshot_v1(
            current, authority=authority, active_descriptor=_descriptor(source)
        )
        assert isinstance(adapted, AdaptedEvidenceCommandV1)
        assert "miro_authority_digest" not in dict(adapted.candidate.attributes)
        candidates.append(adapted)
        old = adapt_bounded_source_snapshot_v1(
            legacy, authority=authority, active_descriptor=_descriptor(source)
        )
        assert isinstance(old, AdaptedEvidenceCommandV1)
        assert dict(old.candidate.attributes)["miro_authority_digest"] == authority.authority_digest
        bad = authority.model_copy(update={"authority_digest": "f" * 64})
        rejected = adapt_bounded_source_snapshot_v1(
            current, authority=bad, active_descriptor=_descriptor(source)
        )
        assert isinstance(rejected, RejectedNormalizedEnvelopeV1)
        assert rejected.reason == AdapterRejectionReasonV1.AUTHORITY_ASSERTION_MISMATCH
    assert candidates[0].candidate == candidates[1].candidate
    assert candidates[0].command_id == candidates[1].command_id
