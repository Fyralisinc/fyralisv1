from __future__ import annotations

from types import SimpleNamespace
from typing import cast

import pytest

from fyralis.app.bounded_source_ingestion_capability import (
    bounded_source_ingestion_capability,
    trusted_aws_authority_v1,
)
from fyralis.app.ingestion_composition import StaticIngestionCapabilitiesV1
from fyralis.connectors import RawNormalizer
from fyralis.connectors.aws.native import AwsInstallationV1
from fyralis.evidence import RevisionCapability, SourceDescriptor
from fyralis.ingestion import AuthorityAssertionV1, IngestionCoordinator


def _authority() -> AwsInstallationV1:
    return AwsInstallationV1(
        tenant_id="tenant-aws",
        source_instance_id="aws:tenant-aws",
        connector_installation_id="aws-installation",
        installation_generation=4,
        enabled=True,
        account_id="123456789012",
        role_arn="arn:aws:iam::123456789012:role/FyralisReadOnly",
        credential_reference="secret-ref:aws/tenant-aws",
        selected_regions=("us-east-1",),
        selected_resource_types=("ec2:instance",),
        required_compartments=frozenset({"aws.account:123456789012"}),
    )


def _descriptor() -> SourceDescriptor:
    return SourceDescriptor(
        tenant_id="tenant-aws",
        source_instance_id="aws:tenant-aws",
        source_type="aws",
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        descriptor_version=1,
        semantic_role="selected AWS tagged resource",
        authority_notes="selected account, region and resource type",
        freshness_notes="provider-free fixture",
    )


def test_bounded_capability_registers_one_raw_to_evidence_source_row() -> None:
    trusted = trusted_aws_authority_v1(_authority())

    def normalize(_message: object, _raw_page: bytes, _delivery: object) -> tuple[object, ...]:
        return ()

    capability = bounded_source_ingestion_capability(
        source="aws",
        ingress_kinds=frozenset({"aws_poll"}),
        normalizer=cast(RawNormalizer, normalize),
        authority_loader=lambda _assertion: trusted,
        accepted_normalizer_version="aws-evidence-v2",
        descriptor_loader=lambda _authority: _descriptor(),
        coordinator=cast(IngestionCoordinator, SimpleNamespace()),
    )
    capabilities = StaticIngestionCapabilitiesV1((capability,))
    assertion = AuthorityAssertionV1(
        tenant_id=trusted.installation.tenant_id,
        source_instance_id=trusted.installation.source_instance_id,
        connector_installation_id=trusted.installation.connector_installation_id,
        installation_generation=trusted.installation.installation_generation,
        source_type="aws",
    )

    assert capabilities.sources == ("aws",)
    loaded = capability.evidence_capability.authority_loader(assertion)
    assert loaded == trusted
    assert capability.evidence_capability.descriptor_loader(loaded) == _descriptor()


def test_bounded_capability_rejects_assertions_outside_current_generation() -> None:
    trusted = trusted_aws_authority_v1(_authority())
    capability = bounded_source_ingestion_capability(
        source="aws",
        ingress_kinds=frozenset({"aws_poll"}),
        normalizer=cast(RawNormalizer, lambda _message, _raw, _delivery: ()),
        authority_loader=lambda _assertion: trusted,
        accepted_normalizer_version="aws-evidence-v2",
        descriptor_loader=lambda _authority: _descriptor(),
        coordinator=cast(IngestionCoordinator, SimpleNamespace()),
    )
    stale = AuthorityAssertionV1(
        tenant_id=trusted.installation.tenant_id,
        source_instance_id=trusted.installation.source_instance_id,
        connector_installation_id=trusted.installation.connector_installation_id,
        installation_generation=3,
        source_type="aws",
    )

    with pytest.raises(ValueError, match="authority assertion mismatch"):
        capability.evidence_capability.authority_loader(stale)
