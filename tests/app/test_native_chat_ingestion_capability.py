from __future__ import annotations

from types import SimpleNamespace
from typing import cast

import pytest

from fyralis.app.authorization import AuthorizationCoordinator
from fyralis.app.ingestion_composition import StaticIngestionCapabilitiesV1
from fyralis.app.native_chat_ingestion_capability import native_chat_ingestion_capability
from fyralis.connectors import RawNormalizer
from fyralis.evidence import RevisionCapability, SourceDescriptor
from fyralis.foundation import AccessLabel
from fyralis.ingestion import (
    AuthorityAssertionV1,
    IngestionCoordinator,
    TrustedNativeChatAuthorityV1,
    TrustedNativeChatReferenceV1,
    TrustedSourceAuthorityV1,
)


def _authority() -> TrustedNativeChatAuthorityV1:
    return TrustedNativeChatAuthorityV1(
        installation=TrustedSourceAuthorityV1(
            active=True,
            tenant_id="tenant-chat",
            source_instance_id="signal:chat",
            connector_installation_id="signal-installation",
            installation_generation=2,
            source_type="signal",
        ),
        authority_digest="d" * 64,
        accepted_references=(
            TrustedNativeChatReferenceV1(
                reference_namespace="signal.conversation.identity.v1",
                reference_value='["account","conversation"]',
                access=AccessLabel(
                    tenant_id="tenant-chat",
                    required_compartments=frozenset({"signal:owner:principal"}),
                ),
            ),
        ),
    )


def _descriptor() -> SourceDescriptor:
    return SourceDescriptor(
        tenant_id="tenant-chat",
        source_instance_id="signal:chat",
        source_type="signal",
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        descriptor_version=1,
        semantic_role="selected Signal conversation",
        authority_notes="provider-free fixture",
        freshness_notes="provider-free fixture",
    )


def test_native_chat_capability_registers_one_full_path_row(connection_factory) -> None:
    trusted = _authority()
    capability = native_chat_ingestion_capability(
        source="signal",
        ingress_kinds=frozenset({"signal_linked_device_event"}),
        normalizer=cast(RawNormalizer, lambda _message, _raw, _delivery: ()),
        authority_loader=lambda _assertion: trusted,
        accepted_normalizer_version="signal-evidence-v1",
        descriptor_loader=lambda _authority: _descriptor(),
        coordinator=cast(IngestionCoordinator, SimpleNamespace()),
        authorization=AuthorizationCoordinator(connection_factory),
    )
    capabilities = StaticIngestionCapabilitiesV1((capability,))
    assertion = AuthorityAssertionV1(
        **trusted.installation.model_dump(exclude={"active"})
    )

    assert capabilities.sources == ("signal",)
    loaded = capability.evidence_capability.authority_loader(assertion)
    assert loaded == trusted
    assert capability.evidence_capability.descriptor_loader(loaded) == _descriptor()
    assert capability.evidence_capability.authority_observer is not None


def test_native_chat_capability_rejects_stale_generation(connection_factory) -> None:
    trusted = _authority()
    capability = native_chat_ingestion_capability(
        source="signal",
        ingress_kinds=frozenset({"signal_linked_device_event"}),
        normalizer=cast(RawNormalizer, lambda _message, _raw, _delivery: ()),
        authority_loader=lambda _assertion: trusted,
        accepted_normalizer_version="signal-evidence-v1",
        descriptor_loader=lambda _authority: _descriptor(),
        coordinator=cast(IngestionCoordinator, SimpleNamespace()),
        authorization=AuthorizationCoordinator(connection_factory),
    )
    stale = AuthorityAssertionV1(
        **trusted.installation.model_dump(
            exclude={"active", "installation_generation"}
        ),
        installation_generation=1,
    )

    with pytest.raises(ValueError, match="authority assertion mismatch"):
        capability.evidence_capability.authority_loader(stale)
