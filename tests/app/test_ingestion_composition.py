from __future__ import annotations

import pytest

from fyralis.app.evidence_coordinator import (
    EvidenceCapabilityRegistrationV1,
    TrustedAuthorityV1,
)
from fyralis.app.ingestion_composition import (
    IngestionSourceCapabilityV1,
    StaticIngestionCapabilitiesV1,
)
from fyralis.app.raw_normalizer import RawNormalizerRegistrationV1
from fyralis.evidence import SourceDescriptor
from fyralis.ingestion import (
    AuthorityAssertionV1,
    IngestionDeliveryOutcomeV1,
    NormalizedDeliveryV1,
)


def _raw(source: str) -> RawNormalizerRegistrationV1:
    return RawNormalizerRegistrationV1(
        source=source,
        ingress_kinds=frozenset({f"{source}_fixture"}),
        normalizer=lambda _message, _page, _delivery: (),
    )


def _evidence(source: str) -> EvidenceCapabilityRegistrationV1:
    def authority_loader(_assertion: AuthorityAssertionV1) -> TrustedAuthorityV1:
        raise AssertionError("composition must not execute an authority loader")

    def descriptor_loader(_authority: TrustedAuthorityV1) -> SourceDescriptor:
        raise AssertionError("composition must not execute a descriptor loader")

    def coordinator(
        _delivery: NormalizedDeliveryV1,
        _authority: TrustedAuthorityV1,
        _descriptor: SourceDescriptor,
    ) -> IngestionDeliveryOutcomeV1:
        raise AssertionError("composition must not execute a coordinator")

    return EvidenceCapabilityRegistrationV1(
        source=source,
        accepted_normalizer_version=f"{source}-normalizer-v1",
        authority_loader=authority_loader,
        descriptor_loader=descriptor_loader,
        coordinator=coordinator,
    )


def _capability(source: str) -> IngestionSourceCapabilityV1:
    return IngestionSourceCapabilityV1(
        source=source,
        raw_normalizer=_raw(source),
        evidence_capability=_evidence(source),
    )


def test_full_path_capabilities_build_matching_closed_stage_registries() -> None:
    capabilities = StaticIngestionCapabilitiesV1((_capability("jira"), _capability("grafana")))

    assert capabilities.sources == ("grafana", "jira")
    assert capabilities.raw_normalizers().sources == capabilities.sources
    assert capabilities.evidence_capabilities().sources == capabilities.sources
    assert capabilities.evidence_capabilities().resolve("jira").source == "jira"


def test_source_row_rejects_stage_identity_drift() -> None:
    with pytest.raises(ValueError, match="raw normalizer source"):
        IngestionSourceCapabilityV1(
            source="jira",
            raw_normalizer=_raw("grafana"),
            evidence_capability=_evidence("jira"),
        )

    with pytest.raises(ValueError, match="Evidence capability source"):
        IngestionSourceCapabilityV1(
            source="jira",
            raw_normalizer=_raw("jira"),
            evidence_capability=_evidence("grafana"),
        )


def test_capability_set_rejects_empty_and_duplicate_sources() -> None:
    with pytest.raises(ValueError, match="cannot be empty"):
        StaticIngestionCapabilitiesV1(())

    jira = _capability("jira")
    with pytest.raises(ValueError, match="duplicate source"):
        StaticIngestionCapabilitiesV1((jira, jira))
