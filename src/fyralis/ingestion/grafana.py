from __future__ import annotations

import hashlib
import json
import unicodedata
from collections.abc import Callable
from typing import Any

from fyralis.evidence import (
    EvidenceCandidate,
    EvidenceKind,
    SourceDescriptor,
    stable_payload_digest,
)
from fyralis.foundation import AccessLabel
from fyralis.ingestion.api import (
    AdapterRejectionReasonV1,
    GrafanaAdapterResultV1,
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
    TrustedGrafanaAuthorityV1,
)

_ALERT_NAMESPACE = "grafana.alert.occurrence.identity.v1"
_ANNOTATION_NAMESPACE = "grafana.annotation.identity.v1"
_PENDING_PREFIX = "grafana-pending-authorization:"


def adapt_grafana_snapshot_v1(
    envelope: NormalizedEnvelopeV1,
    *,
    authority: TrustedGrafanaAuthorityV1,
    active_descriptor: SourceDescriptor,
) -> GrafanaAdapterResultV1:
    if type(envelope) is not NormalizedEnvelopeV1:
        raise TypeError("Grafana adapter requires NormalizedEnvelopeV1")
    if type(authority) is not TrustedGrafanaAuthorityV1:
        raise TypeError("Grafana adapter requires TrustedGrafanaAuthorityV1")
    if type(active_descriptor) is not SourceDescriptor:
        raise TypeError("Grafana adapter requires SourceDescriptor")
    normalized = NormalizedEnvelopeV1.model_validate(
        envelope.model_dump(mode="python"), strict=True
    )
    trusted = TrustedGrafanaAuthorityV1.model_validate(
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
    asserted = snapshot.authority_assertion
    if not installation.active:
        return _rejected(AdapterRejectionReasonV1.INACTIVE_INSTALLATION)
    if asserted.installation_generation != installation.installation_generation:
        return _rejected(AdapterRejectionReasonV1.STALE_INSTALLATION_GENERATION)
    if (
        asserted.tenant_id != installation.tenant_id
        or asserted.source_instance_id != installation.source_instance_id
        or asserted.connector_installation_id != installation.connector_installation_id
        or asserted.source_type != "grafana"
    ):
        return _rejected(AdapterRejectionReasonV1.AUTHORITY_ASSERTION_MISMATCH)
    if (
        descriptor.tenant_id != installation.tenant_id
        or descriptor.source_instance_id != installation.source_instance_id
        or descriptor.source_type != "grafana"
        or descriptor.revision_capability != payload.revision_capability
    ):
        return _rejected(AdapterRejectionReasonV1.SOURCE_DESCRIPTOR_MISMATCH)
    if payload.kind is not EvidenceKind.EVENT:
        return _rejected(AdapterRejectionReasonV1.UNSUPPORTED_EVIDENCE_KIND)

    attributes = dict(payload.attributes)
    if len(attributes) != len(payload.attributes) or any(
        key.casefold().startswith("source_primary_") for key in attributes
    ):
        return _rejected(AdapterRejectionReasonV1.RESERVED_ATTRIBUTE_NAMESPACE_COLLISION)
    claim = payload.primary_object_claim
    try:
        reference = json.loads(claim.reference_value)
    except json.JSONDecodeError:
        return _rejected(AdapterRejectionReasonV1.PRIMARY_OBJECT_CLAIM_MISMATCH)
    if type(reference) is not list:
        return _rejected(AdapterRejectionReasonV1.PRIMARY_OBJECT_CLAIM_MISMATCH)
    organization = attributes.get("grafana_organization_id")
    occurrence_id = attributes.get("grafana_occurrence_id")
    signal_type = attributes.get("native_signal_type")
    access_mode = attributes.get("ingestion_access_mode")
    alert = signal_type == "observability.alert.occurrence"
    annotation = signal_type == "observability.annotation.occurrence"
    alert_valid = (
        alert
        and claim.relationship == "alert_is_grafana_occurrence"
        and claim.reference_namespace == _ALERT_NAMESPACE
        and len(reference) == 4
        and reference[0] == trusted.organization_id
        and reference[1] == attributes.get("grafana_rule_uid")
        and reference[1] in trusted.selected_alert_rule_uids
        and reference[2] == attributes.get("grafana_alert_fingerprint")
        and reference[3] == attributes.get("grafana_alert_starts_at")
        and occurrence_id
        == _digest(
            {
                "organization_id": reference[0],
                "rule_uid": reference[1],
                "fingerprint": reference[2],
                "starts_at": reference[3],
            }
        )
        and payload.source_item_key == f"grafana:alert:{occurrence_id}"
        and payload.revision_key.startswith("grafana-alert-v1:")
    )
    dashboard_uid = attributes.get("grafana_dashboard_uid")
    annotation_valid = (
        annotation
        and claim.relationship == "annotation_is_grafana_occurrence"
        and claim.reference_namespace == _ANNOTATION_NAMESPACE
        and len(reference) == 2
        and reference[0] == trusted.organization_id
        and reference[1] == attributes.get("grafana_annotation_id")
        and occurrence_id
        == _digest({"annotation_id": reference[1], "organization_id": reference[0]})
        and payload.source_item_key == f"grafana:annotation:{occurrence_id}"
        and payload.revision_key.startswith("grafana-annotation-v1:")
        and (dashboard_uid == "none" or dashboard_uid in trusted.selected_dashboard_uids)
    )
    if (
        claim.object_kind != "other"
        or organization != str(trusted.organization_id)
        or access_mode != "grafana_pending_authorization_custody_v1"
        or not (alert_valid or annotation_valid)
        or (
            payload.author_locator is not None
            and not payload.author_locator.startswith("grafana:user:")
        )
    ):
        return _rejected(AdapterRejectionReasonV1.PRIMARY_OBJECT_CLAIM_MISMATCH)
    expected_access = AccessLabel(
        tenant_id=installation.tenant_id,
        required_compartments=frozenset({_PENDING_PREFIX + trusted.authority_digest}),
    )
    if (
        payload.access_assertion.tenant_id != expected_access.tenant_id
        or payload.access_assertion.required_compartments != expected_access.required_compartments
    ):
        return _rejected(AdapterRejectionReasonV1.ACCESS_ASSERTION_MISMATCH)

    # V2 separates immutable semantic custody from a rotating installation grant.
    # The exact current payload fence above remains mandatory before this derivation.
    candidate_access = expected_access
    if snapshot.producer_versions.normalizer_version == "grafana-normalizer-v2":
        candidate_access = AccessLabel(
            tenant_id=installation.tenant_id,
            required_compartments=frozenset(
                {
                    _PENDING_PREFIX
                    + _digest(
                        {
                            "tenant_id": installation.tenant_id,
                            "source_instance_id": installation.source_instance_id,
                            "organization_id": trusted.organization_id,
                        }
                    )
                }
            ),
        )

    source_attributes = tuple(
        (unicodedata.normalize("NFC", key), unicodedata.normalize("NFC", value))
        for key, value in payload.attributes
    )
    primary_attributes = (
        ("source_primary_claim_kind", claim.claim_kind),
        ("source_primary_object_kind", claim.object_kind),
        ("source_primary_reference_namespace", claim.reference_namespace),
        ("source_primary_reference_value", claim.reference_value),
        ("source_primary_relationship", claim.relationship),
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
        access=candidate_access,
        attributes=tuple(sorted((*source_attributes, *primary_attributes))),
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
        custody_fence_compartments=candidate_access.required_compartments,
    )


def _rejected(reason: AdapterRejectionReasonV1) -> RejectedNormalizedEnvelopeV1:
    return RejectedNormalizedEnvelopeV1(reason=reason)


def _digest(value: object) -> str:
    raw = json.dumps(
        value, allow_nan=False, ensure_ascii=False, separators=(",", ":"), sort_keys=True
    ).encode()
    return hashlib.sha256(raw).hexdigest()


def reconcile_grafana_managed_revision_v2(
    connect: Callable[[], Any],
    adapted: AdaptedEvidenceCommandV1,
) -> AdaptedEvidenceCommandV1:
    """Bind repeated source observations to the already immutable semantic revision."""
    candidate = adapted.candidate
    with connect() as connection:
        stored = connection.execute(
            "SELECT revision_order,predecessor_revision_key FROM evidence.items "
            "WHERE tenant_id=%s AND source_instance_id=%s AND source_item_key=%s "
            "AND revision_key=%s",
            (
                candidate.tenant_id,
                candidate.source_instance_id,
                candidate.source_item_key,
                candidate.revision_key,
            ),
        ).fetchone()
        head = connection.execute(
            "SELECT current_head_revision_key FROM evidence.source_items WHERE tenant_id=%s "
            "AND source_instance_id=%s AND source_item_key=%s",
            (candidate.tenant_id, candidate.source_instance_id, candidate.source_item_key),
        ).fetchone()
    candidate = candidate.model_copy(
        update={
            "revision_order": stored[0] if stored is not None else candidate.revision_order,
            "predecessor_revision_key": stored[1]
            if stored is not None
            else (None if head is None else head[0]),
        }
    )
    return adapted.model_copy(
        update={"candidate": candidate, "candidate_digest": stable_payload_digest(candidate)}
    )
