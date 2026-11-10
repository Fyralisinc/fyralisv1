from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.connectors import (
    GmailInstallationConfigV1,
    GmailMailboxStateV1,
    GmailMessageDocumentV1,
    gmail_authority_digest_v1,
)
from fyralis.evidence import (
    DocumentEntitlement,
    DocumentEntitlementReceipt,
    EntitlementCapability,
    EvidenceLedger,
)
from fyralis.foundation import Contract, PrincipalContext, PrincipalId, SourceInstanceId, TenantId


class GmailMessageAccessDecisionV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: Annotated[str, Field(min_length=1, max_length=4_096)]
    document_key: Annotated[str, Field(min_length=1, max_length=4_096)]
    mailbox_address: Annotated[str, Field(min_length=3, max_length=320)]
    stored_installation_generation: Annotated[int, Field(ge=1)]
    current_installation_generation: Annotated[int, Field(ge=1)]
    access_state: Literal["allowed", "revoked"]
    allowed_principal_ids: tuple[PrincipalId, ...]
    current_authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    mailbox_lifecycle_state: Literal["active", "deleted"] | None = None
    mailbox_lifecycle_revision_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None = (
        None
    )
    access_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    observed_at: datetime

    @model_validator(mode="after")
    def decision_is_canonical(self) -> GmailMessageAccessDecisionV1:
        if self.observed_at.tzinfo is None:
            raise ValueError("Gmail access observation must be timezone-aware")
        if tuple(sorted(set(self.allowed_principal_ids))) != self.allowed_principal_ids:
            raise ValueError("Gmail allowed principals must be unique and sorted")
        if (self.access_state == "allowed") != (len(self.allowed_principal_ids) == 1):
            raise ValueError("only allowed Gmail access has one mailbox owner")
        if (self.mailbox_lifecycle_state is None) != (
            self.mailbox_lifecycle_revision_digest is None
        ):
            raise ValueError("Gmail lifecycle state and revision must be supplied together")
        if self.mailbox_lifecycle_state == "deleted" and self.access_state != "revoked":
            raise ValueError("deleted Gmail lifecycle must revoke document access")
        if self.access_digest != _access_digest(self):
            raise ValueError("Gmail access digest does not match the decision")
        return self


class GmailMessageAccessReceiptV1(Contract):
    entitlement: DocumentEntitlementReceipt
    decision: GmailMessageAccessDecisionV1


class GmailDuplicateFusionGroupV1(Contract):
    fusion_key: Annotated[str, Field(pattern=r"^gmail-fusion-v1:[a-f0-9]{64}$")]
    representative_document_key: Annotated[str, Field(min_length=1, max_length=4_096)]
    equivalent_document_keys: Annotated[tuple[str, ...], Field(min_length=2)]

    @model_validator(mode="after")
    def group_is_canonical(self) -> GmailDuplicateFusionGroupV1:
        if tuple(sorted(set(self.equivalent_document_keys))) != self.equivalent_document_keys:
            raise ValueError("Gmail equivalent document keys must be unique and sorted")
        if self.representative_document_key != self.equivalent_document_keys[0]:
            raise ValueError("Gmail fusion representative must be the first canonical copy")
        return self


class GmailRetrievalSelectionV1(Contract):
    selected_document_keys: tuple[str, ...]
    fused_groups: tuple[GmailDuplicateFusionGroupV1, ...]


class GmailMessageAccessService:
    """Apply current mailbox-owner access without releasing a Think route."""

    def __init__(self, evidence: EvidenceLedger) -> None:
        self._evidence = evidence

    def apply_current(
        self,
        adaptation: GmailMessageDocumentV1,
        configuration: GmailInstallationConfigV1,
        *,
        observed_at: datetime,
        command_id: str,
    ) -> GmailMessageAccessReceiptV1:
        return self._apply(
            adaptation,
            configuration,
            lifecycle=None,
            observed_at=observed_at,
            command_id=command_id,
        )

    def apply_lifecycle(
        self,
        adaptation: GmailMessageDocumentV1,
        configuration: GmailInstallationConfigV1,
        lifecycle: GmailMailboxStateV1,
        *,
        observed_at: datetime,
        command_id: str,
    ) -> GmailMessageAccessReceiptV1:
        """Apply an exact active/deleted mailbox head to an already stored occurrence."""

        if type(lifecycle) is not GmailMailboxStateV1:
            raise TypeError("Gmail lifecycle access requires an exact mailbox-state head")
        return self._apply(
            adaptation,
            configuration,
            lifecycle=GmailMailboxStateV1.model_validate(
                lifecycle.model_dump(mode="python"), strict=True
            ),
            observed_at=observed_at,
            command_id=command_id,
        )

    def _apply(
        self,
        adaptation: GmailMessageDocumentV1,
        configuration: GmailInstallationConfigV1,
        *,
        lifecycle: GmailMailboxStateV1 | None,
        observed_at: datetime,
        command_id: str,
    ) -> GmailMessageAccessReceiptV1:
        if type(adaptation) is not GmailMessageDocumentV1:
            raise TypeError("Gmail access requires an exact document adaptation")
        if type(configuration) is not GmailInstallationConfigV1:
            raise TypeError("Gmail access requires an exact installation contract")
        if not command_id.strip():
            raise ValueError("Gmail access command ID cannot be blank")
        document = GmailMessageDocumentV1.model_validate(
            adaptation.model_dump(mode="python"), strict=True
        )
        current = GmailInstallationConfigV1.model_validate(
            configuration.model_dump(mode="python"), strict=True
        )
        occurrence = document.occurrence
        attributes = dict(occurrence.attributes)
        if (
            current.tenant_id != occurrence.tenant_id
            or current.source_instance_id != occurrence.source_instance_id
        ):
            raise ValueError("Gmail current installation differs from the stored source identity")

        mailbox = attributes["gmail_mailbox_address"]
        if lifecycle is not None and (
            lifecycle.tenant_id != occurrence.tenant_id
            or lifecycle.source_instance_id != occurrence.source_instance_id
            or lifecycle.connector_installation_id != attributes["gmail_connector_installation_id"]
            or lifecycle.installation_generation != int(attributes["gmail_installation_generation"])
            or lifecycle.mailbox_address != mailbox
            or lifecycle.message_id != attributes["gmail_message_id"]
            or lifecycle.thread_id != attributes["gmail_thread_id"]
        ):
            raise ValueError("Gmail lifecycle head differs from the stored occurrence")
        selected = {
            item.email_address: item.owner_principal_id for item in current.selected_mailboxes
        }
        current_digest = gmail_authority_digest_v1(current)
        allowed = (
            current.enabled
            and current.connector_installation_id
            == attributes.get("gmail_connector_installation_id")
            and current.installation_generation == int(attributes["gmail_installation_generation"])
            and mailbox in selected
            and current_digest == document.authority_digest
            and (lifecycle is None or lifecycle.lifecycle_state == "active")
        )
        principals = (selected[mailbox],) if allowed else ()
        draft = {
            "tenant_id": occurrence.tenant_id,
            "source_instance_id": occurrence.source_instance_id,
            "connector_installation_id": current.connector_installation_id,
            "document_key": occurrence.document_key,
            "mailbox_address": mailbox,
            "stored_installation_generation": int(attributes["gmail_installation_generation"]),
            "current_installation_generation": current.installation_generation,
            "access_state": "allowed" if allowed else "revoked",
            "allowed_principal_ids": principals,
            "current_authority_digest": current_digest,
            "mailbox_lifecycle_state": (None if lifecycle is None else lifecycle.lifecycle_state),
            "mailbox_lifecycle_revision_digest": (
                None if lifecycle is None else lifecycle.revision_digest
            ),
            "observed_at": observed_at,
        }
        decision = GmailMessageAccessDecisionV1.model_validate(
            {**draft, "access_digest": _access_digest_payload(draft)}, strict=True
        )
        entitlement = DocumentEntitlement(
            capability=(
                EntitlementCapability.FINE_GRAINED if allowed else EntitlementCapability.UNAVAILABLE
            ),
            allowed_principal_ids=decision.allowed_principal_ids,
            source_acl_version=f"gmail-access-v1:{decision.access_digest}",
            observed_at=decision.observed_at,
        )
        receipt = self._evidence.append_document_entitlement(
            occurrence.tenant_id,
            occurrence.source_instance_id,
            occurrence.document_key,
            entitlement,
            command_id,
        )
        return GmailMessageAccessReceiptV1(entitlement=receipt, decision=decision)


class GmailRetrievalFusionService:
    """Select current visible copies and suppress only guarded equivalent occurrences."""

    def __init__(self, evidence: EvidenceLedger) -> None:
        self._evidence = evidence

    def select_visible(
        self,
        adaptations: tuple[GmailMessageDocumentV1, ...],
        *,
        principal: PrincipalContext,
    ) -> GmailRetrievalSelectionV1:
        values = tuple(
            GmailMessageDocumentV1.model_validate(item.model_dump(mode="python"), strict=True)
            for item in adaptations
        )
        if values:
            first = values[0].occurrence
            if any(
                item.occurrence.tenant_id != first.tenant_id
                or item.occurrence.source_instance_id != first.source_instance_id
                for item in values
            ):
                raise ValueError("Gmail retrieval candidates must share one exact source")
        if len({item.occurrence.document_key for item in values}) != len(values):
            raise ValueError("Gmail retrieval candidates contain duplicate document keys")
        visible: list[GmailMessageDocumentV1] = []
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
                raise ValueError("Gmail retrieval candidate is not the current document revision")
            visible.append(item)

        grouped: dict[str, list[str]] = {}
        unfused: list[str] = []
        for item in visible:
            if item.duplicate_fusion_key is None:
                unfused.append(item.occurrence.document_key)
                continue
            grouped.setdefault(item.duplicate_fusion_key, []).append(item.occurrence.document_key)

        groups: list[GmailDuplicateFusionGroupV1] = []
        selected = list(unfused)
        for key, document_keys in grouped.items():
            canonical = tuple(sorted(document_keys))
            selected.append(canonical[0])
            if len(canonical) > 1:
                groups.append(
                    GmailDuplicateFusionGroupV1(
                        fusion_key=key,
                        representative_document_key=canonical[0],
                        equivalent_document_keys=canonical,
                    )
                )
        return GmailRetrievalSelectionV1(
            selected_document_keys=tuple(sorted(selected)),
            fused_groups=tuple(sorted(groups, key=lambda item: item.fusion_key)),
        )


def _access_digest(decision: GmailMessageAccessDecisionV1) -> str:
    return _access_digest_payload(decision.model_dump(mode="python", exclude={"access_digest"}))


def _access_digest_payload(value: dict[str, object]) -> str:
    payload = dict(value)
    payload.pop("observed_at", None)
    return hashlib.sha256(
        json.dumps(
            payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str
        ).encode()
    ).hexdigest()
