from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.connectors import (
    GoogleCalendarEventAccessSnapshotV1,
    GoogleCalendarEventDocumentV1,
    GoogleCalendarInstallationConfigV1,
    google_calendar_authority_digest_v1,
)
from fyralis.evidence import (
    DocumentEntitlement,
    DocumentEntitlementReceipt,
    EntitlementCapability,
    EvidenceLedger,
)
from fyralis.foundation import Contract, PrincipalContext, PrincipalId, SourceInstanceId, TenantId


class GoogleCalendarEventAccessDecisionV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: Annotated[str, Field(min_length=1, max_length=4_096)]
    document_key: Annotated[str, Field(min_length=1, max_length=4_096)]
    credential_subject: Annotated[str, Field(min_length=3, max_length=320)]
    calendar_id: Annotated[str, Field(min_length=1, max_length=2_048)]
    stored_installation_generation: Annotated[int, Field(ge=1)]
    current_installation_generation: Annotated[int, Field(ge=1)]
    lifecycle_access_state: Literal["active", "restricted"]
    access_state: Literal["allowed", "revoked"]
    allowed_principal_ids: tuple[PrincipalId, ...]
    current_authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    access_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    observed_at: datetime

    @model_validator(mode="after")
    def decision_is_canonical(self) -> GoogleCalendarEventAccessDecisionV1:
        if self.observed_at.tzinfo is None:
            raise ValueError("Google Calendar access observation must be timezone-aware")
        if tuple(sorted(set(self.allowed_principal_ids))) != self.allowed_principal_ids:
            raise ValueError("Google Calendar allowed principals must be unique and sorted")
        if (self.access_state == "allowed") != (len(self.allowed_principal_ids) == 1):
            raise ValueError("only allowed Calendar access has one credential-subject owner")
        if self.access_digest != _access_digest(self):
            raise ValueError("Google Calendar access digest does not match the decision")
        return self


class GoogleCalendarEventAccessReceiptV1(Contract):
    entitlement: DocumentEntitlementReceipt
    decision: GoogleCalendarEventAccessDecisionV1


class GoogleCalendarDuplicateFusionGroupV1(Contract):
    fusion_key: Annotated[str, Field(pattern=r"^google-calendar-fusion-v1:[a-f0-9]{64}$")]
    representative_document_key: Annotated[str, Field(min_length=1, max_length=4_096)]
    equivalent_document_keys: Annotated[tuple[str, ...], Field(min_length=2)]

    @model_validator(mode="after")
    def group_is_canonical(self) -> GoogleCalendarDuplicateFusionGroupV1:
        if tuple(sorted(set(self.equivalent_document_keys))) != self.equivalent_document_keys:
            raise ValueError("Calendar equivalent document keys must be unique and sorted")
        if self.representative_document_key != self.equivalent_document_keys[0]:
            raise ValueError("Calendar fusion representative must be the first canonical copy")
        return self


class GoogleCalendarRetrievalSelectionV1(Contract):
    selected_document_keys: tuple[str, ...]
    fused_groups: tuple[GoogleCalendarDuplicateFusionGroupV1, ...]


class GoogleCalendarEventAccessService:
    """Apply current credential-subject owner access without releasing a route."""

    def __init__(self, evidence: EvidenceLedger) -> None:
        self._evidence = evidence

    def apply_current(
        self,
        adaptation: GoogleCalendarEventDocumentV1,
        configuration: GoogleCalendarInstallationConfigV1,
        *,
        lifecycle: GoogleCalendarEventAccessSnapshotV1,
        observed_at: datetime,
        command_id: str,
    ) -> GoogleCalendarEventAccessReceiptV1:
        if type(adaptation) is not GoogleCalendarEventDocumentV1:
            raise TypeError("Google Calendar access requires an exact document adaptation")
        if type(configuration) is not GoogleCalendarInstallationConfigV1:
            raise TypeError("Google Calendar access requires an exact installation contract")
        if not command_id.strip():
            raise ValueError("Google Calendar access command ID cannot be blank")
        document = GoogleCalendarEventDocumentV1.model_validate(
            adaptation.model_dump(mode="python"), strict=True
        )
        current = GoogleCalendarInstallationConfigV1.model_validate(
            configuration.model_dump(mode="python"), strict=True
        )
        if type(lifecycle) is not GoogleCalendarEventAccessSnapshotV1:
            raise TypeError("Google Calendar access requires an exact lifecycle snapshot")
        lifecycle = GoogleCalendarEventAccessSnapshotV1.model_validate(
            lifecycle.model_dump(mode="python"), strict=True
        )
        occurrence = document.occurrence
        attributes = dict(occurrence.attributes)
        if (
            current.tenant_id != occurrence.tenant_id
            or current.source_instance_id != occurrence.source_instance_id
        ):
            raise ValueError("Google Calendar installation differs from stored source identity")
        subject = attributes["google_calendar_credential_subject"]
        calendar_id = attributes["google_calendar_calendar_id"]
        event_id = attributes["google_calendar_event_id"]
        if (
            lifecycle.tenant_id != occurrence.tenant_id
            or lifecycle.source_instance_id != occurrence.source_instance_id
            or lifecycle.connector_installation_id
            != attributes.get("google_calendar_connector_installation_id")
            or lifecycle.installation_generation
            != int(attributes["google_calendar_installation_generation"])
            or lifecycle.authority_digest != document.authority_digest
            or lifecycle.credential_subject != subject
            or lifecycle.calendar_id != calendar_id
            or lifecycle.event_id != event_id
        ):
            raise ValueError("Google Calendar lifecycle snapshot differs from stored event copy")
        selected = {
            item.email_address: (
                item.owner_principal_id,
                {calendar.calendar_id for calendar in item.selected_calendars},
            )
            for item in current.selected_subjects
        }
        current_digest = google_calendar_authority_digest_v1(current)
        subject_selection = selected.get(subject)
        allowed = (
            current.enabled
            and current.connector_installation_id
            == attributes.get("google_calendar_connector_installation_id")
            and current.installation_generation
            == int(attributes["google_calendar_installation_generation"])
            and subject_selection is not None
            and calendar_id in subject_selection[1]
            and current_digest == document.authority_digest
            and lifecycle.access_state == "active"
        )
        principals = (subject_selection[0],) if allowed and subject_selection is not None else ()
        draft = {
            "tenant_id": occurrence.tenant_id,
            "source_instance_id": occurrence.source_instance_id,
            "connector_installation_id": current.connector_installation_id,
            "document_key": occurrence.document_key,
            "credential_subject": subject,
            "calendar_id": calendar_id,
            "stored_installation_generation": int(
                attributes["google_calendar_installation_generation"]
            ),
            "current_installation_generation": current.installation_generation,
            "lifecycle_access_state": lifecycle.access_state,
            "access_state": "allowed" if allowed else "revoked",
            "allowed_principal_ids": principals,
            "current_authority_digest": current_digest,
            "observed_at": observed_at,
        }
        decision = GoogleCalendarEventAccessDecisionV1.model_validate(
            {**draft, "access_digest": _access_digest_payload(draft)}, strict=True
        )
        entitlement = DocumentEntitlement(
            capability=(
                EntitlementCapability.FINE_GRAINED if allowed else EntitlementCapability.UNAVAILABLE
            ),
            allowed_principal_ids=decision.allowed_principal_ids,
            source_acl_version=f"google-calendar-access-v1:{decision.access_digest}",
            observed_at=decision.observed_at,
        )
        receipt = self._evidence.append_document_entitlement(
            occurrence.tenant_id,
            occurrence.source_instance_id,
            occurrence.document_key,
            entitlement,
            command_id,
        )
        return GoogleCalendarEventAccessReceiptV1(entitlement=receipt, decision=decision)


class GoogleCalendarRetrievalFusionService:
    """Suppress only semantically equal copies after current visibility filtering."""

    def __init__(self, evidence: EvidenceLedger) -> None:
        self._evidence = evidence

    def select_visible(
        self,
        adaptations: tuple[GoogleCalendarEventDocumentV1, ...],
        *,
        principal: PrincipalContext,
    ) -> GoogleCalendarRetrievalSelectionV1:
        values = tuple(
            GoogleCalendarEventDocumentV1.model_validate(
                item.model_dump(mode="python"), strict=True
            )
            for item in adaptations
        )
        if values:
            first = values[0].occurrence
            if any(
                item.occurrence.tenant_id != first.tenant_id
                or item.occurrence.source_instance_id != first.source_instance_id
                for item in values
            ):
                raise ValueError("Calendar retrieval candidates must share one exact source")
        if len({item.occurrence.document_key for item in values}) != len(values):
            raise ValueError("Calendar retrieval candidates contain duplicate document keys")
        visible: list[GoogleCalendarEventDocumentV1] = []
        for item in values:
            occurrence = item.occurrence
            if principal.tenant_id != occurrence.tenant_id:
                continue
            manifest = self._evidence.document_manifest(
                occurrence.tenant_id,
                occurrence.source_instance_id,
                occurrence.document_key,
                principal,
            )
            if manifest is None:
                continue
            if manifest.revision_key != occurrence.revision_key:
                raise ValueError("Calendar retrieval candidate is not the current revision")
            visible.append(item)
        grouped: dict[str, list[str]] = {}
        selected: list[str] = []
        for item in visible:
            if item.duplicate_fusion_key is None:
                selected.append(item.occurrence.document_key)
            else:
                grouped.setdefault(item.duplicate_fusion_key, []).append(
                    item.occurrence.document_key
                )
        groups: list[GoogleCalendarDuplicateFusionGroupV1] = []
        for key, keys in grouped.items():
            canonical = tuple(sorted(keys))
            selected.append(canonical[0])
            if len(canonical) > 1:
                groups.append(
                    GoogleCalendarDuplicateFusionGroupV1(
                        fusion_key=key,
                        representative_document_key=canonical[0],
                        equivalent_document_keys=canonical,
                    )
                )
        return GoogleCalendarRetrievalSelectionV1(
            selected_document_keys=tuple(sorted(selected)),
            fused_groups=tuple(sorted(groups, key=lambda item: item.fusion_key)),
        )


def _access_digest(decision: GoogleCalendarEventAccessDecisionV1) -> str:
    return _access_digest_payload(decision.model_dump(mode="python", exclude={"access_digest"}))


def _access_digest_payload(value: dict[str, object]) -> str:
    payload = dict(value)
    payload.pop("observed_at", None)
    return hashlib.sha256(
        json.dumps(
            payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str
        ).encode()
    ).hexdigest()
