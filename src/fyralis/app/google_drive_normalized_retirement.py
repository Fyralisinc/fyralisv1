"""Audited completion of proven superseded Drive document deliveries."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import UTC
from typing import TYPE_CHECKING

from fyralis.app.google_drive_native_current_authority import (
    CurrentGoogleDriveApprovalV1,
    DriveAdaptation,
    _assert_drive_selection_payload,
    _current_drive_selection_row,
    _digest,
    load_current_drive_approval_v1,
    load_retired_drive_approval_v1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.connectors import (
    GoogleDriveCurrentDocumentSelectionV1,
    GoogleDriveCurrentFileSelectionV1,
    GoogleDriveDocumentAdaptationV1,
    GoogleDriveMixedContentAdaptationV1,
    google_drive_authority_digest_v1,
)
from fyralis.connectors.document_projection import (
    decode_document_projection_v1,
    document_projection_output_v1,
)
from fyralis.connectors.google_drive.adapter import _microseconds
from fyralis.connectors.google_drive.mixed_content import (
    GoogleDriveMixedContentNormalizationV1,
    GoogleDriveMixedNormalizationStatusV1,
)
from fyralis.connectors.google_drive.normalization import GoogleDocsStructuralNormalizationV1
from fyralis.connectors.google_drive.transport import google_drive_adaptation_custody_v1
from fyralis.connectors.runtime import (
    RawCaptureCommandV2,
    RawCaptureMessageV2,
    RawDeliveryV1,
    raw_object_key_v2,
)
from fyralis.evidence.postgres import ConnectionFactory
from fyralis.ingestion import DocumentProjectionEnvelopeV1

if TYPE_CHECKING:
    from fyralis.app.source_onboarding_google_workspace_runtime import (
        GoogleWorkspaceSourceOnboardingRuntimeConfigV1,
    )

DRIVE_SUPERSEDED_TERMINAL_REASON_V1 = "superseded_managed_drive_delivery"
Selection = GoogleDriveCurrentDocumentSelectionV1 | GoogleDriveCurrentFileSelectionV1


def _selection(payload: dict[str, object], digest: str) -> Selection:
    model = (
        GoogleDriveCurrentDocumentSelectionV1
        if payload.get("schema_version") == "google-drive-current-document-selection-v1"
        else GoogleDriveCurrentFileSelectionV1
    )
    value = model.model_validate_json(json.dumps(payload), strict=True)
    if value.selection_digest != digest:
        raise ValueError("Drive historical selection digest is inconsistent")
    return value


def _body_invariants(adaptation: DriveAdaptation, selection: Selection) -> None:
    occurrence = adaptation.occurrence
    attrs = dict(occurrence.attributes)
    if occurrence.source_updated_at is None:
        raise ValueError("Drive delivery has no provider revision timestamp")
    updated = occurrence.source_updated_at.astimezone(UTC)
    if (
        occurrence.revision_key != updated.isoformat(timespec="microseconds")
        or occurrence.revision_order != _microseconds(updated)
        or occurrence.is_deleted
    ):
        raise ValueError("Drive delivery changed its provider revision contract")
    common = dict(
        tenant_id=selection.tenant_id,
        source_instance_id=selection.source_instance_id,
        connector_installation_id=selection.connector_installation_id,
        installation_generation=selection.installation_generation,
        authority_digest=selection.authority_digest,
        selected_root_file_id=selection.selected_root_file_id,
        file_id=selection.file_id,
        title=occurrence.title,
        source_locator=occurrence.source_locator,
        source_created_at=occurrence.source_created_at,
        source_updated_at=occurrence.source_updated_at,
        root_access_ceiling=occurrence.access,
        blocks=occurrence.blocks,
        structural_content_digest=occurrence.raw_content_digest,
        normalization_digest=adaptation.normalization_digest,
    )
    if isinstance(adaptation, GoogleDriveDocumentAdaptationV1):
        if not isinstance(selection, GoogleDriveCurrentDocumentSelectionV1) or (
            occurrence.mime_type != "application/vnd.google-apps.document"
        ):
            raise ValueError("Drive document delivery changed its content family")
        receipt = selection.document_receipt
        GoogleDocsStructuralNormalizationV1.model_validate(
            {
                **common,
                "stable_inventory_digest": receipt.stable_inventory_digest,
                "inventory_digest": receipt.inventory_digest,
                "root_receipt_digest": receipt.root_receipt_digest,
                "document_custody_digest": _digest(receipt.model_dump(mode="json")),
                "metadata_digest": receipt.metadata_digest,
                "document_digest": receipt.document.page_digest,
            },
            strict=True,
        )
    else:
        if not isinstance(selection, GoogleDriveCurrentFileSelectionV1):
            raise ValueError("Drive mixed delivery changed its content family")
        file = selection.file_receipt
        if occurrence.mime_type != file.mime_type:
            raise ValueError("Drive mixed delivery changed its MIME type")
        GoogleDriveMixedContentNormalizationV1.model_validate(
            {
                **common,
                "stable_inventory_digest": file.stable_inventory_digest,
                "inventory_digest": file.inventory_digest,
                "root_receipt_digest": file.root_receipt_digest,
                "file_custody_digest": _digest(file.model_dump(mode="json")),
                "metadata_digest": file.metadata_digest,
                "content_digest": file.content.page_digest,
                "content_family": file.content_family,
                "status": GoogleDriveMixedNormalizationStatusV1.NORMALIZED,
                "interpreter": attrs.get("google_drive_interpreter"),
                "interpreter_version": attrs.get("google_drive_interpreter_version"),
            },
            strict=True,
        )


def _original_custody(
    delivery: RawDeliveryV1,
    envelope: DocumentProjectionEnvelopeV1,
    adaptation: DriveAdaptation,
    approval: CurrentGoogleDriveApprovalV1,
) -> None:
    authority = approval.configuration.authority
    raw = google_drive_adaptation_custody_v1(adaptation, authority)
    digest = hashlib.sha256(raw).hexdigest()
    file_id = adaptation.primary_object_claim.reference_value
    command = RawCaptureCommandV2(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        capture_id=hashlib.sha256(
            f"{google_drive_authority_digest_v1(authority)}:{file_id}:{digest}".encode()
        ).hexdigest()[:32],
        ingress_kind="google_drive_document_selection",
        resource_kind="google_drive_document_adaptation",
        resource_id=file_id,
        stream_name="fyralis.v1.raw.google_drive",
    )
    lineage = envelope.raw_lineage
    if (
        lineage.raw_content_digest != digest
        or lineage.raw_object_key != raw_object_key_v2(command)
        or lineage.raw_topic != command.stream_name
        or lineage.ingress_kind != command.ingress_kind
        or lineage.delivery_id != f"{lineage.raw_topic}:{lineage.partition}:{lineage.offset}"
    ):
        raise ValueError("Drive superseded delivery does not bind its original V2 custody")
    message = RawCaptureMessageV2(
        schema_version="raw-capture-message-v2",
        **command.model_dump(mode="python"),
        object_key=lineage.raw_object_key,
        object_content_digest=digest,
        object_content_length=len(raw),
    )
    expected = document_projection_output_v1(
        source="google_drive",
        projection_contract=(
            "google_drive.document.v1"
            if isinstance(adaptation, GoogleDriveDocumentAdaptationV1)
            else "google_drive.mixed_content.v1"
        ),
        adaptation=adaptation,
        message=message,
        delivery=RawDeliveryV1(
            stream_name=lineage.raw_topic,
            partition=lineage.partition,
            offset=lineage.offset,
            message=message.model_dump_json().encode(),
        ),
        producer_versions=envelope.producer_versions,
        normalized_at=envelope.normalized_at,
    )
    if expected.payload != delivery.message:
        raise ValueError("Drive superseded normalized wire differs from its original contract")


def retire_drive_document_delivery_v1(
    delivery: RawDeliveryV1,
    envelope: DocumentProjectionEnvelopeV1,
    *,
    configuration: GoogleWorkspaceSourceOnboardingRuntimeConfigV1,
    store: PostgresSourceConnectionStoreV1,
    tenant_id: str,
    connect: ConnectionFactory,
    record_terminal: Callable[[RawDeliveryV1], object],
) -> bool:
    assertion = envelope.authority_assertion
    template = configuration.drive
    if (
        assertion.tenant_id != tenant_id
        or assertion.source_type != "google_drive"
        or assertion.source_instance_id != template.source_instance_id
        or assertion.connector_installation_id != template.connector_installation_id
        or assertion.installation_generation < template.installation_generation
    ):
        raise ValueError("Drive delivery does not belong to the configured native source")
    adaptation = decode_document_projection_v1(envelope)
    if not isinstance(
        adaptation, (GoogleDriveDocumentAdaptationV1, GoogleDriveMixedContentAdaptationV1)
    ):
        raise TypeError("Drive retirement received another document family")
    attrs = dict(adaptation.occurrence.attributes)
    if (
        adaptation.occurrence.tenant_id != assertion.tenant_id
        or adaptation.occurrence.source_instance_id != assertion.source_instance_id
        or attrs.get("google_drive_connector_installation_id")
        != assertion.connector_installation_id
        or attrs.get("google_drive_installation_generation")
        != str(assertion.installation_generation)
        or any(key.startswith("google_drive_native_") for key in attrs)
    ):
        raise ValueError("Drive delivery body does not match its asserted source")
    latest = store.latest_generation(
        connector_installation_id=template.connector_installation_id,
        minimum_generation=template.installation_generation,
    )
    retired_generation = assertion.installation_generation < latest
    if assertion.installation_generation > latest:
        raise ValueError("Drive delivery asserts an unknown future generation")
    approval = (
        load_retired_drive_approval_v1(
            configuration, store=store, tenant_id=tenant_id, assertion=assertion
        )
        if retired_generation
        else load_current_drive_approval_v1(configuration, store=store, tenant_id=tenant_id)
    )
    # Pause, absent authority, or an error is never proof of supersession.
    if approval is None:
        return False
    _original_custody(delivery, envelope, adaptation, approval)
    content_digest = attrs.get(
        "google_drive_document_custody_digest"
        if isinstance(adaptation, GoogleDriveDocumentAdaptationV1)
        else "google_drive_file_custody_digest"
    )
    with connect() as connection:
        rows = connection.execute(
            "SELECT selection_payload,selection_digest "
            "FROM connector_runtime.google_drive_document_state "
            "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s "
            "AND installation_generation=%s AND root_file_id=%s AND file_id=%s "
            "AND document_receipt_digest=%s AND permission_receipt_digest=%s "
            "AND permission_policy_digest=%s "
            "AND (selection_payload->>'observed_at')::timestamptz=%s LIMIT 2",
            (
                assertion.tenant_id,
                assertion.source_instance_id,
                assertion.connector_installation_id,
                assertion.installation_generation,
                attrs.get("google_drive_selected_root_file_id"),
                adaptation.primary_object_claim.reference_value,
                content_digest,
                adaptation.permission_custody_digest,
                approval.permission_policy.policy_digest,
                adaptation.occurrence.entitlement.observed_at,
            ),
        ).fetchall()
    if len(rows) != 1 or type(rows[0][0]) is not dict:
        raise ValueError("Drive delivery lacks an exact immutable selection witness")
    historical = _selection(rows[0][0], rows[0][1])
    _assert_drive_selection_payload(approval, adaptation, rows[0][0], rows[0][1])
    _body_invariants(adaptation, historical)
    if not retired_generation:
        current = _current_drive_selection_row(
            connect, approval, adaptation.primary_object_claim.reference_value
        )
        if current is None:
            return False
        selected = _selection(current[0], current[1])
        if selected.selection_digest == historical.selection_digest:
            return False
        if (
            selected.permission_policy != approval.permission_policy
            or selected.authority_digest != historical.authority_digest
            or selected.observed_at <= historical.observed_at
        ):
            raise ValueError("Drive delivery has no positively newer native selected point")
    record_terminal(delivery)
    return True
