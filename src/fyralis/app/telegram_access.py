from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.connectors import (
    TelegramChatKindV1,
    TelegramInstallationConfigV1,
    TelegramMessageDocumentV1,
    TelegramMessageLifecycleSnapshotV1,
    telegram_authority_digest_v1,
)
from fyralis.evidence import (
    DocumentEntitlement,
    DocumentEntitlementReceipt,
    EntitlementCapability,
    EvidenceLedger,
)
from fyralis.foundation import Contract, PrincipalContext, PrincipalId, SourceInstanceId, TenantId


class TelegramMessageAccessDecisionV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: Annotated[str, Field(min_length=1, max_length=4096)]
    document_key: Annotated[str, Field(min_length=1, max_length=4096)]
    chat_id: int
    dialog_kind: TelegramChatKindV1 | None
    stored_installation_generation: Annotated[int, Field(ge=1)]
    current_installation_generation: Annotated[int, Field(ge=1)]
    session_state: Literal["authorized", "revoked"]
    lifecycle_state: Literal["active", "restricted"]
    access_state: Literal["allowed", "revoked"]
    allowed_principal_ids: tuple[PrincipalId, ...]
    current_authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    access_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    observed_at: datetime

    @model_validator(mode="after")
    def decision_is_canonical(self) -> TelegramMessageAccessDecisionV1:
        if self.observed_at.tzinfo is None:
            raise ValueError("Telegram access observation must be timezone-aware")
        if tuple(sorted(set(self.allowed_principal_ids))) != self.allowed_principal_ids:
            raise ValueError("Telegram allowed principals must be unique and sorted")
        if (self.access_state == "allowed") != bool(self.allowed_principal_ids):
            raise ValueError("Telegram allowed state requires an explicit audience")
        if self.access_digest != _access_digest_payload(
            self.model_dump(mode="python", exclude={"access_digest"})
        ):
            raise ValueError("Telegram access digest does not match decision")
        return self


class TelegramMessageAccessReceiptV1(Contract):
    entitlement: DocumentEntitlementReceipt
    decision: TelegramMessageAccessDecisionV1


class TelegramDuplicateFusionGroupV1(Contract):
    fusion_key: Annotated[str, Field(pattern=r"^telegram-fusion-v1:[a-f0-9]{64}$")]
    representative_document_key: Annotated[str, Field(min_length=1, max_length=4096)]
    equivalent_document_keys: Annotated[tuple[str, ...], Field(min_length=2)]

    @model_validator(mode="after")
    def group_is_canonical(self) -> TelegramDuplicateFusionGroupV1:
        if tuple(sorted(set(self.equivalent_document_keys))) != self.equivalent_document_keys:
            raise ValueError("Telegram equivalent document keys must be unique and sorted")
        if self.representative_document_key != self.equivalent_document_keys[0]:
            raise ValueError("Telegram fusion representative must be canonical")
        return self


class TelegramRetrievalSelectionV1(Contract):
    selected_document_keys: tuple[str, ...]
    fused_groups: tuple[TelegramDuplicateFusionGroupV1, ...]


class TelegramMessageAccessService:
    """Apply current account/dialog authority without releasing a route."""

    def __init__(self, evidence: EvidenceLedger) -> None:
        self._evidence = evidence

    def apply_current(
        self,
        adaptation: TelegramMessageDocumentV1,
        configuration: TelegramInstallationConfigV1,
        *,
        session_authorized: bool,
        lifecycle_snapshot: TelegramMessageLifecycleSnapshotV1,
        observed_at: datetime,
        command_id: str,
    ) -> TelegramMessageAccessReceiptV1:
        document = TelegramMessageDocumentV1.model_validate(
            adaptation.model_dump(mode="python"), strict=True
        )
        current = TelegramInstallationConfigV1.model_validate(
            configuration.model_dump(mode="python"), strict=True
        )
        if not command_id.strip():
            raise ValueError("Telegram access command ID cannot be blank")
        if type(session_authorized) is not bool:
            raise TypeError("Telegram session authorization must be an exact boolean")
        if type(lifecycle_snapshot) is not TelegramMessageLifecycleSnapshotV1:
            raise TypeError("Telegram lifecycle access requires an exact snapshot contract")
        lifecycle = TelegramMessageLifecycleSnapshotV1.model_validate(
            lifecycle_snapshot.model_dump(mode="python"), strict=True
        )
        occurrence = document.occurrence
        attributes = dict(occurrence.attributes)
        if (
            current.tenant_id != occurrence.tenant_id
            or current.source_instance_id != occurrence.source_instance_id
        ):
            raise ValueError("Telegram installation differs from stored source identity")
        chat_id = int(attributes["telegram_chat_id"])
        selected = {item.chat_id: item.kind for item in current.selected_dialogs}
        dialog_kind = selected.get(chat_id)
        audiences = {item.chat_id: item.allowed_principal_ids for item in current.dialog_audiences}
        current_digest = telegram_authority_digest_v1(current)
        message_id = int(attributes["telegram_message_id"])
        topic_identity = (
            None
            if document.topic_reference_value is None
            else json.loads(document.topic_reference_value)
        )
        topic_root_message_id = None if topic_identity is None else int(topic_identity[3])
        lifecycle_matches = (
            lifecycle.tenant_id == occurrence.tenant_id
            and lifecycle.source_instance_id == occurrence.source_instance_id
            and lifecycle.connector_installation_id == current.connector_installation_id
            and lifecycle.installation_generation == current.installation_generation
            and lifecycle.authority_digest == current_digest
            and lifecycle.account_user_id == current.expected_account_user_id
            and lifecycle.chat_id == chat_id
            and lifecycle.message_id == message_id
            and lifecycle.topic_root_message_id == topic_root_message_id
        )
        if not lifecycle_matches:
            raise ValueError("Telegram lifecycle snapshot differs from stored message authority")
        lifecycle_allows = lifecycle.access_state == "active"
        coordinates_match = (
            current.enabled
            and session_authorized
            and current.connector_installation_id
            == attributes["telegram_connector_installation_id"]
            and current.installation_generation
            == int(attributes["telegram_installation_generation"])
            and current.expected_account_user_id == int(attributes["telegram_account_user_id"])
            and dialog_kind is not None
            and current_digest == document.authority_digest
            and lifecycle_allows
        )
        principals: tuple[str, ...] = ()
        if coordinates_match and dialog_kind is TelegramChatKindV1.PRIVATE:
            if current.direct_message_consent:
                principals = (current.account_owner_principal_id,)
        elif coordinates_match and dialog_kind is not None:
            principals = audiences.get(chat_id, ())
        draft = {
            "tenant_id": occurrence.tenant_id,
            "source_instance_id": occurrence.source_instance_id,
            "connector_installation_id": current.connector_installation_id,
            "document_key": occurrence.document_key,
            "chat_id": chat_id,
            "dialog_kind": dialog_kind,
            "stored_installation_generation": int(attributes["telegram_installation_generation"]),
            "current_installation_generation": current.installation_generation,
            "session_state": "authorized" if session_authorized else "revoked",
            "lifecycle_state": lifecycle.access_state,
            "access_state": "allowed" if principals else "revoked",
            "allowed_principal_ids": tuple(sorted(principals)),
            "current_authority_digest": current_digest,
            "observed_at": observed_at,
        }
        decision = TelegramMessageAccessDecisionV1.model_validate(
            {**draft, "access_digest": _access_digest_payload(draft)}, strict=True
        )
        entitlement = DocumentEntitlement(
            capability=(
                EntitlementCapability.FINE_GRAINED
                if principals
                else EntitlementCapability.UNAVAILABLE
            ),
            allowed_principal_ids=decision.allowed_principal_ids,
            source_acl_version=f"telegram-access-v1:{decision.access_digest}",
            observed_at=observed_at,
        )
        receipt = self._evidence.append_document_entitlement(
            occurrence.tenant_id,
            occurrence.source_instance_id,
            occurrence.document_key,
            entitlement,
            command_id,
        )
        return TelegramMessageAccessReceiptV1(entitlement=receipt, decision=decision)


class TelegramRetrievalFusionService:
    """Fuse equivalent account copies only after current visibility filtering."""

    def __init__(self, evidence: EvidenceLedger) -> None:
        self._evidence = evidence

    def select_visible(
        self,
        adaptations: tuple[TelegramMessageDocumentV1, ...],
        *,
        principal: PrincipalContext,
    ) -> TelegramRetrievalSelectionV1:
        values = tuple(
            TelegramMessageDocumentV1.model_validate(item.model_dump(mode="python"), strict=True)
            for item in adaptations
        )
        if any(item.occurrence.tenant_id != principal.tenant_id for item in values):
            raise ValueError("Telegram retrieval candidates must match the requesting tenant")
        coordinates = tuple(
            (item.occurrence.source_instance_id, item.occurrence.document_key) for item in values
        )
        if len(coordinates) != len(set(coordinates)):
            raise ValueError("Telegram retrieval candidates contain duplicate coordinates")
        if len({item.occurrence.document_key for item in values}) != len(values):
            raise ValueError("Telegram retrieval candidates contain ambiguous document keys")
        visible = []
        for item in values:
            occurrence = item.occurrence
            manifest = self._evidence.document_manifest(
                occurrence.tenant_id,
                occurrence.source_instance_id,
                occurrence.document_key,
                principal,
            )
            if manifest is not None:
                if manifest.revision_key != occurrence.revision_key:
                    raise ValueError("Telegram candidate is not the current revision")
                visible.append(item)
        grouped: dict[str, list[str]] = {}
        for item in visible:
            grouped.setdefault(item.duplicate_fusion_key, []).append(item.occurrence.document_key)
        selected = []
        groups = []
        for key, document_keys in grouped.items():
            canonical = tuple(sorted(document_keys))
            selected.append(canonical[0])
            if len(canonical) > 1:
                groups.append(
                    TelegramDuplicateFusionGroupV1(
                        fusion_key=key,
                        representative_document_key=canonical[0],
                        equivalent_document_keys=canonical,
                    )
                )
        return TelegramRetrievalSelectionV1(
            selected_document_keys=tuple(sorted(selected)),
            fused_groups=tuple(sorted(groups, key=lambda item: item.fusion_key)),
        )


def _access_digest_payload(value: dict[str, object]) -> str:
    payload = dict(value)
    payload.pop("observed_at", None)
    return hashlib.sha256(
        json.dumps(
            payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str
        ).encode()
    ).hexdigest()
