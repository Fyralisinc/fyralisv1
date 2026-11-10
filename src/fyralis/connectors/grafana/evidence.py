from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Literal

from fyralis.connectors.grafana.errors import GrafanaMalformedResponse
from fyralis.connectors.grafana.types import (
    GrafanaAlertLifecycleV1,
    GrafanaAlertOccurrenceV1,
    GrafanaAnnotationRevisionV1,
    GrafanaInstallationConfigV1,
    grafana_authority_digest_v1,
)
from fyralis.ingestion import (
    APPEND_COMMAND_DOMAIN_V1,
    EVENT_EVIDENCE_KIND_V1,
    FULL_SNAPSHOT_TOTAL_ORDER_V1,
    AccessAssertionV1,
    AuthorityAssertionV1,
    EvidenceSnapshotEnvelopeV1,
    EvidenceSnapshotPayloadV1,
    NormalizedEnvelopeV1,
    NormalizedRecordKindV1,
    ProducerVersionsV1,
    RawLineageV1,
    SourceGroundedPrimaryObjectClaimV1,
    TrustedGrafanaAuthorityV1,
    TrustedSourceAuthorityV1,
    derive_evidence_append_command_assertion_v1,
)

GRAFANA_ALERT_NAMESPACE_V1: Literal["grafana.alert.occurrence.identity.v1"] = (
    "grafana.alert.occurrence.identity.v1"
)
GRAFANA_ANNOTATION_NAMESPACE_V1: Literal["grafana.annotation.identity.v1"] = (
    "grafana.annotation.identity.v1"
)


def trusted_grafana_authority_v1(
    configuration: GrafanaInstallationConfigV1,
) -> TrustedGrafanaAuthorityV1:
    config = _configuration(configuration)
    return TrustedGrafanaAuthorityV1(
        installation=TrustedSourceAuthorityV1(
            active=config.enabled,
            tenant_id=config.tenant_id,
            source_instance_id=config.source_instance_id,
            connector_installation_id=config.connector_installation_id,
            installation_generation=config.installation_generation,
            source_type="grafana",
        ),
        organization_id=config.expected_organization_id,
        authority_digest=grafana_authority_digest_v1(config),
        selected_dashboard_uids=config.selected_dashboard_uids,
        selected_alert_rule_uids=config.selected_alert_rule_uids,
    )


def normalize_grafana_alert_evidence_v1(
    configuration: GrafanaInstallationConfigV1,
    occurrence: GrafanaAlertOccurrenceV1,
    *,
    raw_lineage: RawLineageV1,
    producer_versions: ProducerVersionsV1,
    normalized_at: datetime,
) -> NormalizedEnvelopeV1:
    config = _configuration(configuration)
    alert = GrafanaAlertOccurrenceV1.model_validate(
        occurrence.model_dump(mode="python"), strict=True
    )
    authority = trusted_grafana_authority_v1(config)
    if (
        alert.organization_id != authority.organization_id
        or alert.rule_uid not in authority.selected_alert_rule_uids
        or (
            alert.dashboard_uid is not None
            and alert.dashboard_uid not in authority.selected_dashboard_uids
        )
    ):
        raise GrafanaMalformedResponse("Grafana alert occurrence is outside trusted authority")
    claim = SourceGroundedPrimaryObjectClaimV1(
        claim_kind="source_grounded_primary_object",
        relationship="alert_is_grafana_occurrence",
        object_kind="other",
        reference_namespace=GRAFANA_ALERT_NAMESPACE_V1,
        reference_value=_identity(
            alert.organization_id, alert.rule_uid, alert.fingerprint, alert.starts_at
        ),
    )
    content = "\n".join(
        (
            f"Grafana alert {alert.lifecycle.value}",
            f"Rule UID: {alert.rule_uid}",
            f"Started at: {alert.starts_at}",
            f"Ended at: {alert.ends_at}",
            *_map_lines("Label", alert.labels),
            *_map_lines("Annotation", alert.annotations),
            f"Dashboard UID: {alert.dashboard_uid or 'none'}",
            f"Panel ID: {alert.panel_id if alert.panel_id is not None else 'none'}",
        )
    )
    return _envelope(
        authority=authority,
        raw_lineage=raw_lineage,
        producer_versions=producer_versions,
        normalized_at=normalized_at,
        source_item_key=f"grafana:alert:{alert.occurrence_id}",
        revision_key=f"grafana-alert-v1:{alert.semantic_revision_digest}",
        revision_order=alert.delivery_revision,
        content=content,
        source_created_at=_instant(alert.starts_at),
        source_updated_at=(
            _instant(alert.ends_at)
            if alert.lifecycle is GrafanaAlertLifecycleV1.RESOLVED
            else _instant(alert.starts_at)
        ),
        author_locator=None,
        source_locator=alert.generator_url,
        attributes=(
            ("grafana_alert_lifecycle", alert.lifecycle.value),
            ("grafana_dashboard_uid", alert.dashboard_uid or "none"),
            ("grafana_alert_fingerprint", alert.fingerprint),
            ("grafana_alert_starts_at", alert.starts_at),
            ("grafana_occurrence_id", alert.occurrence_id),
            ("grafana_organization_id", str(alert.organization_id)),
            ("grafana_panel_id", "none" if alert.panel_id is None else str(alert.panel_id)),
            ("grafana_rule_uid", alert.rule_uid),
            ("ingestion_access_mode", "grafana_pending_authorization_custody_v1"),
            ("native_signal_type", "observability.alert.occurrence"),
        ),
        claim=claim,
    )


def normalize_grafana_annotation_evidence_v1(
    configuration: GrafanaInstallationConfigV1,
    occurrence: GrafanaAnnotationRevisionV1,
    *,
    raw_lineage: RawLineageV1,
    producer_versions: ProducerVersionsV1,
    normalized_at: datetime,
) -> NormalizedEnvelopeV1:
    config = _configuration(configuration)
    annotation = GrafanaAnnotationRevisionV1.model_validate(
        occurrence.model_dump(mode="python"), strict=True
    )
    authority = trusted_grafana_authority_v1(config)
    if annotation.organization_id != authority.organization_id or (
        annotation.dashboard_uid is not None
        and annotation.dashboard_uid not in authority.selected_dashboard_uids
    ):
        raise GrafanaMalformedResponse("Grafana annotation occurrence is outside trusted authority")
    claim = SourceGroundedPrimaryObjectClaimV1(
        claim_kind="source_grounded_primary_object",
        relationship="annotation_is_grafana_occurrence",
        object_kind="other",
        reference_namespace=GRAFANA_ANNOTATION_NAMESPACE_V1,
        reference_value=_identity(annotation.organization_id, annotation.annotation_id),
    )
    source_created_at = datetime.fromtimestamp(annotation.time_milliseconds / 1000, tz=UTC)
    source_updated_at = datetime.fromtimestamp(annotation.time_end_milliseconds / 1000, tz=UTC)
    content = "\n".join(
        (
            "Grafana annotation",
            annotation.text,
            f"Tags: {', '.join(annotation.tags) or 'none'}",
            f"Dashboard UID: {annotation.dashboard_uid or 'none'}",
            f"Panel ID: {annotation.panel_id if annotation.panel_id is not None else 'none'}",
            f"Previous state: {annotation.previous_state or 'none'}",
            f"New state: {annotation.new_state or 'none'}",
        )
    )
    return _envelope(
        authority=authority,
        raw_lineage=raw_lineage,
        producer_versions=producer_versions,
        normalized_at=normalized_at,
        source_item_key=f"grafana:annotation:{annotation.occurrence_id}",
        revision_key=f"grafana-annotation-v1:{annotation.content_digest}",
        revision_order=annotation.poll_revision,
        content=content,
        source_created_at=source_created_at,
        source_updated_at=source_updated_at,
        author_locator=(
            None if annotation.user_id in {None, 0} else f"grafana:user:{annotation.user_id}"
        ),
        source_locator=(
            f"grafana://organization/{annotation.organization_id}/annotations/"
            f"{annotation.annotation_id}"
        ),
        attributes=(
            ("grafana_annotation_id", annotation.annotation_id),
            ("grafana_dashboard_uid", annotation.dashboard_uid or "none"),
            ("grafana_occurrence_id", annotation.occurrence_id),
            ("grafana_organization_id", str(annotation.organization_id)),
            (
                "grafana_panel_id",
                "none" if annotation.panel_id is None else str(annotation.panel_id),
            ),
            ("ingestion_access_mode", "grafana_pending_authorization_custody_v1"),
            ("native_signal_type", "observability.annotation.occurrence"),
        ),
        claim=claim,
    )


def _envelope(
    *,
    authority: TrustedGrafanaAuthorityV1,
    raw_lineage: RawLineageV1,
    producer_versions: ProducerVersionsV1,
    normalized_at: datetime,
    source_item_key: str,
    revision_key: str,
    revision_order: int,
    content: str,
    source_created_at: datetime,
    source_updated_at: datetime,
    author_locator: str | None,
    source_locator: str,
    attributes: tuple[tuple[str, str], ...],
    claim: SourceGroundedPrimaryObjectClaimV1,
) -> NormalizedEnvelopeV1:
    installation = authority.installation
    command = derive_evidence_append_command_assertion_v1(
        installation, source_item_key=source_item_key, revision_key=revision_key
    )
    pending_compartment = f"grafana-pending-authorization:{authority.authority_digest}"
    return NormalizedEnvelopeV1(
        EvidenceSnapshotEnvelopeV1(
            schema_version=1,
            record_kind=NormalizedRecordKindV1.EVIDENCE_SNAPSHOT,
            authority_assertion=AuthorityAssertionV1(
                tenant_id=installation.tenant_id,
                source_instance_id=installation.source_instance_id,
                connector_installation_id=installation.connector_installation_id,
                installation_generation=installation.installation_generation,
                source_type="grafana",
            ),
            raw_lineage=raw_lineage,
            producer_versions=producer_versions,
            command_domain=APPEND_COMMAND_DOMAIN_V1,
            command_id_assertion=str(command.command_id),
            normalized_at=normalized_at,
            payload=EvidenceSnapshotPayloadV1(
                operation="upsert_snapshot",
                source_item_key=source_item_key,
                revision_key=revision_key,
                predecessor_revision_key=None,
                revision_order=revision_order,
                revision_capability=FULL_SNAPSHOT_TOTAL_ORDER_V1,
                kind=EVENT_EVIDENCE_KIND_V1,
                content=content,
                source_created_at=source_created_at,
                source_updated_at=source_updated_at,
                author_locator=author_locator,
                source_locator=source_locator,
                access_assertion=AccessAssertionV1(
                    tenant_id=installation.tenant_id,
                    required_compartments=frozenset({pending_compartment}),
                ),
                attributes=attributes,
                primary_object_claim=claim,
            ),
        )
    )


def _configuration(value: GrafanaInstallationConfigV1) -> GrafanaInstallationConfigV1:
    if type(value) is not GrafanaInstallationConfigV1:
        raise TypeError("Grafana Evidence normalization requires GrafanaInstallationConfigV1")
    result = GrafanaInstallationConfigV1.model_validate(
        value.model_dump(mode="python"), strict=True
    )
    if not result.enabled:
        raise GrafanaMalformedResponse("Grafana Evidence normalization authority is disabled")
    return result


def _identity(*parts: object) -> str:
    return json.dumps(parts, ensure_ascii=False, separators=(",", ":"))


def _map_lines(label: str, values: dict[str, str]) -> tuple[str, ...]:
    return tuple(f"{label} {key}: {value}" for key, value in sorted(values.items()))


def _instant(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))
