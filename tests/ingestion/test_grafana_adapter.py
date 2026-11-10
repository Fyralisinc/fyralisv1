from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from fyralis.app.grounding import ExactGroundingWorker
from fyralis.connectors.grafana import (
    GrafanaAnnotationScopeV1,
    GrafanaApiProfileV1,
    GrafanaInstallationConfigV1,
    GrafanaRawPageKindV1,
    GrafanaRawPageV1,
    GrafanaVerifiedWebhookV1,
    GrafanaWebhookConfigV1,
    grafana_authority_digest_v1,
    normalize_grafana_alert_evidence_v1,
    normalize_grafana_annotation_evidence_v1,
    normalize_grafana_annotation_page_v1,
    normalize_grafana_webhook_v1,
    trusted_grafana_authority_v1,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.evidence import EvidenceKind, EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import FrozenClock
from fyralis.ingestion import (
    EvidenceStoredPendingGroundingV1,
    IngestionCoordinator,
    NormalizedDeliveryV1,
    ProducerVersionsV1,
    RawLineageV1,
    RejectedNormalizedEnvelopeV1,
    SourceGroundedPrimaryObjectClaimV1,
    TrustedGrafanaAuthorityV1,
    adapt_grafana_snapshot_v1,
    serialize_normalized_envelope_v1,
)

NOW = datetime(2026, 11, 3, 8, 0, tzinfo=UTC)
FIXTURES = Path(__file__).parents[1] / "connectors" / "fixtures" / "grafana"


def _configuration(**changes: object) -> GrafanaInstallationConfigV1:
    values: dict[str, object] = {
        "tenant_id": "tenant-synthetic",
        "source_instance_id": "grafana:synthetic",
        "connector_installation_id": "grafana-installation-synthetic",
        "installation_generation": 3,
        "enabled": True,
        "base_url": "https://grafana.example.invalid",
        "credential_reference": EnvironmentSecretReferenceV1(variable_name="FYRALIS_GRAFANA_TOKEN"),
        "expected_organization_id": 42,
        "expected_organization_name": "Synthetic Operations",
        "api_profile": GrafanaApiProfileV1.APP_PLATFORM_V1,
        "expected_major_version": 12,
        "selected_folder_uids": ("folder-ops",),
        "selected_dashboard_uids": ("dashboard-checkout",),
        "selected_alert_rule_uids": ("rule-checkout-latency",),
        "annotation_scopes": (GrafanaAnnotationScopeV1(dashboard_uid="dashboard-checkout"),),
        "webhook": GrafanaWebhookConfigV1(
            enabled=True,
            signing_secret_reference=EnvironmentSecretReferenceV1(
                variable_name="FYRALIS_GRAFANA_WEBHOOK_SECRET"
            ),
        ),
    }
    values.update(changes)
    return GrafanaInstallationConfigV1.model_validate(values, strict=True)


def _authority(configuration: GrafanaInstallationConfigV1) -> TrustedGrafanaAuthorityV1:
    return trusted_grafana_authority_v1(configuration)


def _descriptor() -> SourceDescriptor:
    return SourceDescriptor(
        tenant_id="tenant-synthetic",
        source_instance_id="grafana:synthetic",
        descriptor_version=1,
        source_type="grafana",
        semantic_role="Grafana alert and annotation occurrence",
        authority_notes="selected Grafana organization resources only",
        freshness_notes="provider-free fixture; no live freshness claim",
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    )


def _lineage(offset: int = 7) -> RawLineageV1:
    return RawLineageV1(
        raw_object_key=f"raw/grafana/{'a' * 64}",
        raw_content_digest_algorithm="sha256",
        raw_content_digest="b" * 64,
        raw_topic="fyralis.v1.raw.grafana",
        partition=1,
        offset=offset,
        ingress_kind="grafana_webhook",
        delivery_id=f"fyralis.v1.raw.grafana:1:{offset}",
    )


def _versions() -> ProducerVersionsV1:
    return ProducerVersionsV1(
        connector_version="grafana-v1",
        parser_version="grafana-provider-v1",
        normalizer_version="grafana-normalizer-v1",
    )


def _alert_envelope():
    configuration = _configuration()
    raw = (FIXTURES / "normalization_v1" / "default_webhook.json").read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    delivery = GrafanaVerifiedWebhookV1(
        installation_generation=3,
        authority_digest=grafana_authority_digest_v1(configuration),
        ingress_request_id="request-alert",
        signature_timestamp=1_800_000_000,
        received_at_seconds=1_800_000_001,
        signed_payload_digest=hashlib.sha256(b"1800000000:" + raw).hexdigest(),
        delivery_identity_digest=hashlib.sha256(b"delivery:" + raw).hexdigest(),
        raw_body=raw,
        raw_digest=digest,
    )
    occurrence = normalize_grafana_webhook_v1(
        configuration, delivery, delivery_revision=1_800_000_000
    )[0]
    return normalize_grafana_alert_evidence_v1(
        configuration,
        occurrence,
        raw_lineage=_lineage(),
        producer_versions=_versions(),
        normalized_at=NOW,
    )


def _annotation_envelope():
    configuration = _configuration()
    raw = (FIXTURES / "normalization_v1" / "annotations.json").read_bytes()
    page = GrafanaRawPageV1(
        installation_generation=3,
        authority_digest=grafana_authority_digest_v1(configuration),
        kind=GrafanaRawPageKindV1.ANNOTATIONS,
        resource_id="annotation-scope:test",
        window_from_milliseconds=1_793_699_000_000,
        window_to_milliseconds=1_793_701_000_000,
        item_count=1,
        raw_response=raw,
        raw_digest=hashlib.sha256(raw).hexdigest(),
    )
    occurrence = normalize_grafana_annotation_page_v1(configuration, page, poll_revision=11)[0]
    return normalize_grafana_annotation_evidence_v1(
        configuration,
        occurrence,
        raw_lineage=_lineage(offset=8),
        producer_versions=_versions(),
        normalized_at=NOW,
    )


def test_alert_and_annotation_use_exact_source_claims_and_fail_closed_access() -> None:
    configuration = _configuration()
    authority = _authority(configuration)

    alert = adapt_grafana_snapshot_v1(
        _alert_envelope(), authority=authority, active_descriptor=_descriptor()
    )
    annotation = adapt_grafana_snapshot_v1(
        _annotation_envelope(), authority=authority, active_descriptor=_descriptor()
    )

    assert not isinstance(alert, RejectedNormalizedEnvelopeV1)
    assert not isinstance(annotation, RejectedNormalizedEnvelopeV1)
    assert alert.candidate.kind is EvidenceKind.EVENT
    assert alert.primary_object_claim.reference_namespace == (
        "grafana.alert.occurrence.identity.v1"
    )
    assert alert.primary_object_claim.reference_value == (
        '[42,"rule-checkout-latency","c6eadffa33fcdf37","2026-11-03T04:15:00Z"]'
    )
    assert annotation.primary_object_claim.reference_namespace == "grafana.annotation.identity.v1"
    assert annotation.primary_object_claim.reference_value == '[42,"501"]'
    expected = frozenset({f"grafana-pending-authorization:{authority.authority_digest}"})
    assert alert.candidate.access.required_compartments == expected
    assert annotation.candidate.access.required_compartments == expected


def test_alert_wire_volatility_does_not_change_evidence_canonical_payload() -> None:
    configuration = _configuration()
    first = _alert_envelope()
    changed_lineage = first.root.model_copy(
        update={
            "raw_lineage": first.root.raw_lineage.model_copy(
                update={"offset": 99, "delivery_id": "fyralis.v1.raw.grafana:1:99"}
            ),
            "normalized_at": NOW + timedelta(minutes=1),
        }
    )
    second = type(first)(changed_lineage)

    adapted_first = adapt_grafana_snapshot_v1(
        first, authority=_authority(configuration), active_descriptor=_descriptor()
    )
    adapted_second = adapt_grafana_snapshot_v1(
        second, authority=_authority(configuration), active_descriptor=_descriptor()
    )

    assert not isinstance(adapted_first, RejectedNormalizedEnvelopeV1)
    assert not isinstance(adapted_second, RejectedNormalizedEnvelopeV1)
    assert adapted_first.candidate_digest == adapted_second.candidate_digest
    assert adapted_first.command_id == adapted_second.command_id


def test_adapter_rejects_generation_claim_and_access_substitution() -> None:
    configuration = _configuration()
    authority = _authority(configuration)
    envelope = _alert_envelope()
    root = envelope.root
    stale = type(envelope)(
        root.model_copy(
            update={
                "authority_assertion": root.authority_assertion.model_copy(
                    update={"installation_generation": 2}
                )
            }
        )
    )
    forged_claim = SourceGroundedPrimaryObjectClaimV1(
        claim_kind="source_grounded_primary_object",
        relationship="annotation_is_grafana_occurrence",
        object_kind="other",
        reference_namespace="grafana.annotation.identity.v1",
        reference_value='[42,"501"]',
    )
    substituted = type(envelope)(
        root.model_copy(
            update={
                "payload": root.payload.model_copy(update={"primary_object_claim": forged_claim})
            }
        )
    )
    broadened = type(envelope)(
        root.model_copy(
            update={
                "payload": root.payload.model_copy(
                    update={
                        "access_assertion": root.payload.access_assertion.model_copy(
                            update={"required_compartments": frozenset()}
                        )
                    }
                )
            }
        )
    )

    outcomes = tuple(
        adapt_grafana_snapshot_v1(candidate, authority=authority, active_descriptor=_descriptor())
        for candidate in (stale, substituted, broadened)
    )

    assert all(isinstance(item, RejectedNormalizedEnvelopeV1) for item in outcomes)
    assert [
        item.reason.value for item in outcomes if isinstance(item, RejectedNormalizedEnvelopeV1)
    ] == [
        "stale_installation_generation",
        "primary_object_claim_mismatch",
        "access_assertion_mismatch",
    ]


def test_coordinator_stores_pending_grounding_and_duplicate_resumes_receipt(
    connection_factory,
) -> None:
    configuration = _configuration()
    authority = _authority(configuration)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    ledger.register_source(_descriptor())
    coordinator = IngestionCoordinator(
        connection_factory,
        ledger,
        clock=lambda: NOW,
        source_grounding_policy_version="grafana-occurrence-v1",
        accepted_normalizer_version="grafana-normalizer-v1",
    )
    delivery = NormalizedDeliveryV1(
        cluster_id="synthetic-cluster",
        stream_name="fyralis.v1.normalized.grafana",
        partition=1,
        offset=7,
        envelope_bytes=serialize_normalized_envelope_v1(_alert_envelope()),
    )

    first = coordinator.coordinate_grafana_v1(
        delivery, authority=authority, active_descriptor=_descriptor()
    )
    replay = coordinator.coordinate_grafana_v1(
        delivery, authority=authority, active_descriptor=_descriptor()
    )

    assert isinstance(first, EvidenceStoredPendingGroundingV1)
    assert replay == first
    with connection_factory() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone()[0] == 1
        work = connection.execute(
            "SELECT current_state, primary_object_claim FROM ingestion.grounding_readiness_work"
        ).fetchone()
        assert work[0] == "PENDING_GROUNDING"
        assert work[1]["reference_namespace"] == "grafana.alert.occurrence.identity.v1"
        assert (
            connection.execute(
                "SELECT count(*) FROM evidence.route_readiness WHERE current_decision IS NOT NULL"
            ).fetchone()[0]
            == 0
        )


@pytest.mark.parametrize("envelope_factory", [_alert_envelope, _annotation_envelope])
def test_exact_occurrence_object_grounding_stops_before_authorization(
    connection_factory, envelope_factory
) -> None:
    configuration = _configuration()
    authority = _authority(configuration)
    envelope = envelope_factory()
    adapted = adapt_grafana_snapshot_v1(
        envelope, authority=authority, active_descriptor=_descriptor()
    )
    assert not isinstance(adapted, RejectedNormalizedEnvelopeV1)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    ledger.register_source(_descriptor())
    coordinator = IngestionCoordinator(
        connection_factory,
        ledger,
        clock=lambda: NOW,
        source_grounding_policy_version="grafana-occurrence-v1",
        accepted_normalizer_version="grafana-normalizer-v1",
    )
    coordinator.coordinate_grafana_v1(
        NormalizedDeliveryV1(
            cluster_id="synthetic-cluster",
            stream_name="fyralis.v1.normalized.grafana",
            partition=1,
            offset=envelope.root.raw_lineage.offset,
            envelope_bytes=serialize_normalized_envelope_v1(envelope),
        ),
        authority=authority,
        active_descriptor=_descriptor(),
    )
    result = ExactGroundingWorker(connection_factory, ledger, clock=FrozenClock(NOW)).run_batch(
        worker_id="grafana-grounder", limit=1, lease_until=NOW + timedelta(minutes=1)
    )

    assert result.completed_pending_authorization == 1
    with connection_factory() as connection:
        assert (
            connection.execute(
                "SELECT current_state FROM ingestion.grounding_readiness_work"
            ).fetchone()[0]
            == "GROUNDING_COMPLETE_PENDING_AUTHORIZATION"
        )
        assert (
            connection.execute(
                "SELECT count(*) FROM evidence.route_readiness WHERE current_decision IS NOT NULL"
            ).fetchone()[0]
            == 0
        )
        source_reference = connection.execute(
            "SELECT reference_namespace, reference_value FROM objects.object_source_refs"
        ).fetchone()
        assert source_reference == (
            adapted.primary_object_claim.reference_namespace,
            adapted.primary_object_claim.reference_value,
        )


def test_same_revision_different_content_is_quarantined(connection_factory) -> None:
    configuration = _configuration()
    authority = _authority(configuration)
    original = _alert_envelope()
    payload = original.root.payload.model_copy(
        update={"content": original.root.payload.content + "!"}
    )
    conflicting = type(original)(original.root.model_copy(update={"payload": payload}))
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    ledger.register_source(_descriptor())
    coordinator = IngestionCoordinator(
        connection_factory,
        ledger,
        clock=lambda: NOW,
        source_grounding_policy_version="grafana-occurrence-v1",
        accepted_normalizer_version="grafana-normalizer-v1",
    )

    coordinator.coordinate_grafana_v1(
        NormalizedDeliveryV1(
            cluster_id="synthetic-cluster",
            stream_name="fyralis.v1.normalized.grafana",
            partition=1,
            offset=7,
            envelope_bytes=serialize_normalized_envelope_v1(original),
        ),
        authority=authority,
        active_descriptor=_descriptor(),
    )
    outcome = coordinator.coordinate_grafana_v1(
        NormalizedDeliveryV1(
            cluster_id="synthetic-cluster",
            stream_name="fyralis.v1.normalized.grafana",
            partition=1,
            offset=9,
            envelope_bytes=serialize_normalized_envelope_v1(conflicting),
        ),
        authority=authority,
        active_descriptor=_descriptor(),
    )

    assert outcome.outcome == "QUARANTINED"
    assert outcome.reason in {
        "adapter_rejected:command_assertion_mismatch",
        "evidence_payload_conflict",
    }
