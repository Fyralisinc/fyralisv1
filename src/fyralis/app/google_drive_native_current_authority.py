"""Current native Drive approval and exact selected content/permission lineage."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionSnapshotV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.connectors import (
    GoogleDriveDocumentAdaptationV1,
    GoogleDriveMixedContentAdaptationV1,
    GoogleDrivePermissionPolicyV1,
    GoogleDriveProviderFreeConfigV1,
    google_drive_authority_digest_v1,
)
from fyralis.evidence import Evidence, EvidenceLedger
from fyralis.evidence.postgres import ConnectionFactory
from fyralis.foundation import EvidenceId, PrincipalContext, TenantId
from fyralis.ingestion import AuthorityAssertionV1

if TYPE_CHECKING:
    from fyralis.app.source_onboarding_google_workspace_runtime import (
        GoogleWorkspaceSourceOnboardingRuntimeConfigV1,
    )

DriveAdaptation = GoogleDriveDocumentAdaptationV1 | GoogleDriveMixedContentAdaptationV1


@dataclass(frozen=True)
class CurrentGoogleDriveApprovalV1:
    configuration: GoogleDriveProviderFreeConfigV1
    permission_policy: GoogleDrivePermissionPolicyV1
    native_issuer_reference: str


def google_drive_runtime_generation_v1(
    configuration: GoogleWorkspaceSourceOnboardingRuntimeConfigV1, generation: int
) -> GoogleWorkspaceSourceOnboardingRuntimeConfigV1:
    floor = configuration.drive.installation_generation
    if type(generation) is not int or generation < floor:
        raise ValueError("Drive generation precedes configured floor")
    if generation == floor:
        return configuration
    path = configuration.drive_disabled_configuration_path
    return configuration.model_copy(
        update={
            "drive": configuration.drive.model_copy(update={"installation_generation": generation}),
            "drive_disabled_configuration_path": path.parent
            / f"generation-{generation}"
            / path.name,
            "drive_activation_directory": configuration.drive_activation_directory
            / f"generation-{generation}",
        }
    )


def drive_native_authority_reference_v1(
    configuration: GoogleWorkspaceSourceOnboardingRuntimeConfigV1,
) -> str:
    raw = (
        configuration.gmail.authority.model_dump_json()
        + "\n"
        + configuration.drive.model_dump_json()
        + "\n"
        + configuration.drive_impersonation_subject.casefold()
    )
    return "google-dwd-drive:" + hashlib.sha256(raw.encode()).hexdigest()


def drive_managed_acl_version_v1(
    approval: CurrentGoogleDriveApprovalV1, selection_digest: str
) -> str:
    """Server-owned current authorization; independent of immutable provider content."""
    return (
        "google-drive-managed-v1:"
        + google_drive_authority_digest_v1(approval.configuration.authority)
        + ":"
        + selection_digest
        + ":"
        + approval.native_issuer_reference
    )


def _protected(path: Path) -> bytes | None:
    if not path.exists():
        return None
    if (
        not path.is_absolute()
        or path.is_symlink()
        or not path.is_file()
        or path.stat().st_mode & 0o077
        or path.stat().st_size > 1_048_576
    ):
        raise PermissionError("Drive approved artifact is not protected")
    return path.read_bytes()


def load_current_drive_approval_v1(
    configuration: GoogleWorkspaceSourceOnboardingRuntimeConfigV1,
    *,
    store: PostgresSourceConnectionStoreV1,
    tenant_id: str,
) -> CurrentGoogleDriveApprovalV1 | None:
    template = configuration.drive
    generation = store.latest_generation(
        connector_installation_id=template.connector_installation_id,
        minimum_generation=template.installation_generation,
    )
    lifecycle = store.load(
        connector_installation_id=template.connector_installation_id,
        installation_generation=generation,
    )
    if lifecycle is None or lifecycle.snapshot.state not in {
        SourceConnectionStateV1.ACTIVE,
        SourceConnectionStateV1.HEALTHY,
    }:
        return None
    selected = google_drive_runtime_generation_v1(configuration, generation)
    return _reviewed_drive_pair(selected, lifecycle.snapshot, tenant_id)


def _reviewed_drive_pair(
    configuration: GoogleWorkspaceSourceOnboardingRuntimeConfigV1,
    snapshot: SourceConnectionSnapshotV1,
    tenant_id: str,
) -> CurrentGoogleDriveApprovalV1 | None:
    selected = configuration
    generation = selected.drive.installation_generation
    enabled = _protected(selected.drive_activation_directory / "google-drive-installation.json")
    disabled = _protected(selected.drive_disabled_configuration_path)
    policy_raw = _protected(
        selected.drive_activation_directory / "google-drive-permission-policy.json"
    )
    if enabled is None or disabled is None or policy_raw is None:
        return None
    artifact = GoogleDriveProviderFreeConfigV1.model_validate_json(enabled, strict=True)
    reviewed = GoogleDriveProviderFreeConfigV1.model_validate_json(disabled, strict=True)
    policy = GoogleDrivePermissionPolicyV1.model_validate_json(policy_raw, strict=True)
    authority = artifact.authority
    delegated = selected.gmail.authority
    expected = selected.drive.configuration(
        provider_principal_id=authority.provider_principal_id,
        selected_roots=authority.selected_roots,
        enabled=True,
    )
    bindings = {
        (b.grantee_type, b.provider_email_address, b.fyralis_subject_id) for b in policy.bindings
    }
    expected_bindings = {
        (b.grantee_type, b.email_address, b.fyralis_subject_id)
        for b in selected.drive.directory_bindings
    }
    own = [
        b
        for b in policy.bindings
        if b.grantee_type == "user"
        and b.provider_email_address == selected.drive_impersonation_subject.casefold()
    ]
    reference = drive_native_authority_reference_v1(selected)
    if (
        artifact != expected
        or not authority.enabled
        or authority.tenant_id != tenant_id
        or delegated.tenant_id != tenant_id
        or not delegated.enabled
        or selected.drive_impersonation_subject.casefold() not in delegated.allowed_subjects
        or reviewed.authority.enabled
        or reviewed.model_copy(
            update={"authority": reviewed.authority.model_copy(update={"enabled": True})}
        )
        != artifact
        or any(
            root.access_ceiling != selected.drive.root_access_ceiling
            for root in authority.selected_roots
        )
        or snapshot.selected_scope_ids != tuple(r.root_file_id for r in authority.selected_roots)
        or snapshot.authority_reference != reference
        or snapshot.secret_reference
        != SourceSecretReferenceV1(secret_id=delegated.key_reference.secret_id)
        or policy.authority_digest != google_drive_authority_digest_v1(authority)
        or (
            policy.tenant_id,
            policy.source_instance_id,
            policy.connector_installation_id,
            policy.installation_generation,
        )
        != (
            authority.tenant_id,
            authority.source_instance_id,
            authority.connector_installation_id,
            authority.installation_generation,
        )
        or policy.policy_version != f"workspace-dwd-generation-{generation}"
        or bindings != expected_bindings
        or len(own) != 1
        or own[0].permission_id != authority.provider_principal_id
    ):
        raise PermissionError(
            "Drive artifact or mapping differs from current reviewed native authority"
        )
    return CurrentGoogleDriveApprovalV1(artifact, policy, reference)


def load_retired_drive_approval_v1(
    configuration: GoogleWorkspaceSourceOnboardingRuntimeConfigV1,
    *,
    store: PostgresSourceConnectionStoreV1,
    tenant_id: str,
    assertion: AuthorityAssertionV1,
) -> CurrentGoogleDriveApprovalV1 | None:
    template = configuration.drive
    if (
        assertion.tenant_id != tenant_id
        or assertion.source_type != "google_drive"
        or assertion.source_instance_id != template.source_instance_id
        or assertion.connector_installation_id != template.connector_installation_id
        or assertion.installation_generation < template.installation_generation
    ):
        return None
    latest = store.latest_generation(
        connector_installation_id=template.connector_installation_id,
        minimum_generation=template.installation_generation,
    )
    if latest <= assertion.installation_generation:
        return None
    old = store.load(
        connector_installation_id=template.connector_installation_id,
        installation_generation=assertion.installation_generation,
    )
    successor = store.load(
        connector_installation_id=template.connector_installation_id, installation_generation=latest
    )
    if (
        old is None
        or successor is None
        or old.snapshot.state is not SourceConnectionStateV1.DISCONNECTED
    ):
        return None
    return _reviewed_drive_pair(
        google_drive_runtime_generation_v1(configuration, assertion.installation_generation),
        old.snapshot,
        tenant_id,
    )


def _digest(payload: object) -> str:
    return hashlib.sha256(
        json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _current_drive_selection_row(
    connect: ConnectionFactory,
    approval: CurrentGoogleDriveApprovalV1,
    file_id: str,
) -> tuple[dict[str, object], str] | None:
    authority = approval.configuration.authority
    with connect() as connection:
        row = connection.execute(
            "SELECT state.selection_payload,state.selection_digest "
            "FROM connector_runtime.current_google_drive_document_state head "
            "JOIN connector_runtime.google_drive_document_state state "
            "USING(tenant_id,source_instance_id,connector_installation_id,"
            "installation_generation,file_id,selection_digest) "
            "JOIN connector_runtime.current_google_drive_root_custody root "
            "ON root.tenant_id=state.tenant_id "
            "AND root.source_instance_id=state.source_instance_id "
            "AND root.connector_installation_id=state.connector_installation_id "
            "AND root.installation_generation=state.installation_generation "
            "AND root.root_file_id=state.root_file_id "
            "AND root.stable_inventory_digest=state.stable_inventory_digest "
            "AND root.receipt_digest=state.root_receipt_digest "
            "JOIN connector_runtime.ingestion_installations native "
            "ON native.tenant_id=state.tenant_id "
            "AND native.source_instance_id=state.source_instance_id "
            "AND native.connector_installation_id=state.connector_installation_id "
            "AND native.installation_generation=state.installation_generation "
            "AND native.source_type='google_drive' AND native.enabled AND NOT native.paused "
            "AND native.authority_digest=%s "
            "JOIN LATERAL (SELECT latest.installation_generation,latest.snapshot "
            "FROM connector_runtime.source_connection_snapshots latest "
            "WHERE latest.tenant_id=native.tenant_id "
            "AND latest.connector_installation_id=native.connector_installation_id "
            "ORDER BY installation_generation DESC LIMIT 1) managed "
            "ON managed.installation_generation=native.installation_generation "
            "AND managed.snapshot->>'state' IN ('active','healthy') "
            "AND managed.snapshot->>'authority_reference'=%s "
            "AND managed.snapshot->'secret_reference'->>'secret_id'=native.credential_reference "
            "AND managed.snapshot->'selected_scope_ids' ? state.root_file_id "
            "WHERE head.tenant_id=%s AND head.source_instance_id=%s "
            "AND head.connector_installation_id=%s AND head.installation_generation=%s "
            "AND head.file_id=%s",
            (
                google_drive_authority_digest_v1(authority),
                approval.native_issuer_reference,
                authority.tenant_id,
                authority.source_instance_id,
                authority.connector_installation_id,
                authority.installation_generation,
                file_id,
            ),
        ).fetchone()
    if row is None:
        return None
    if type(row[0]) is not dict or _digest(row[0]) != row[1]:
        raise PermissionError("Drive current selected witness is corrupted")
    return row[0], str(row[1])


def assert_drive_current_selection_v1(
    connect: ConnectionFactory,
    approval: CurrentGoogleDriveApprovalV1,
    adaptation: DriveAdaptation,
) -> str:
    row = _current_drive_selection_row(
        connect, approval, adaptation.primary_object_claim.reference_value
    )
    if row is None:
        raise PermissionError("Drive file has no current verified selection")
    return _assert_drive_selection_payload(approval, adaptation, row[0], row[1])


def _assert_drive_selection_payload(
    approval: CurrentGoogleDriveApprovalV1,
    adaptation: DriveAdaptation,
    selection: dict[str, object],
    selection_digest: str,
) -> str:
    if _digest(selection) != selection_digest:
        raise PermissionError("Drive selected witness is corrupted")
    authority = approval.configuration.authority
    attrs = dict(adaptation.occurrence.attributes)
    root_id = attrs.get("google_drive_selected_root_file_id")
    content_key = (
        "document_receipt"
        if isinstance(adaptation, GoogleDriveDocumentAdaptationV1)
        else "file_receipt"
    )
    content_attr = (
        "google_drive_document_custody_digest"
        if content_key == "document_receipt"
        else "google_drive_file_custody_digest"
    )
    permission = selection.get("permission_receipt")
    if (
        root_id not in {r.root_file_id for r in authority.selected_roots}
        or adaptation.occurrence.access
        != next(
            root.access_ceiling for root in authority.selected_roots if root.root_file_id == root_id
        )
        or not set(adaptation.occurrence.entitlement.allowed_principal_ids)
        <= {
            binding.fyralis_subject_id
            for binding in approval.permission_policy.bindings
            if binding.grantee_type == "user"
        }
        or not set(adaptation.occurrence.entitlement.allowed_group_ids)
        <= {
            binding.fyralis_subject_id
            for binding in approval.permission_policy.bindings
            if binding.grantee_type == "group"
        }
        or selection.get("selected_root_file_id") != root_id
        or selection.get("authority_digest") != google_drive_authority_digest_v1(authority)
        or selection.get("permission_policy") != approval.permission_policy.model_dump(mode="json")
        or adaptation.occurrence.entitlement.observed_at
        != datetime.fromisoformat(str(selection.get("observed_at")))
        or attrs.get("google_drive_authority_digest") != google_drive_authority_digest_v1(authority)
        or attrs.get("google_drive_connector_installation_id")
        != authority.connector_installation_id
        or attrs.get("google_drive_installation_generation")
        != str(authority.installation_generation)
        or attrs.get(content_attr) != _digest(selection.get(content_key))
        or attrs.get("google_drive_permission_custody_digest") != _digest(permission)
        or not isinstance(permission, dict)
        or attrs.get("google_drive_permissions_digest") != permission.get("permissions_digest")
        or adaptation.occurrence.entitlement.source_acl_version
        != "google-drive-v1:"
        + str(permission.get("permissions_digest"))
        + ":"
        + approval.permission_policy.policy_digest
    ):
        raise PermissionError("Drive projection differs from current selected permission lineage")
    return selection_digest


class DriveStructuralEvidenceReaderV1:
    """Pending sections for exact source-owned file binding, never ordinary serving."""

    def __init__(
        self,
        connect: ConnectionFactory,
        evidence: EvidenceLedger,
        current_approval: Callable[[], CurrentGoogleDriveApprovalV1 | None],
    ) -> None:
        self._connect = connect
        self._evidence = evidence
        self._approval = current_approval

    def source_locators(
        self, tenant_id: TenantId, evidence_ids: tuple[EvidenceId, ...], principal: PrincipalContext
    ) -> dict[EvidenceId, str]:
        return {
            item.evidence_id: item.candidate.source_locator
            for evidence_id in dict.fromkeys(evidence_ids)
            if (item := self.get(tenant_id, evidence_id, principal)) is not None
        }

    def get(
        self, tenant_id: TenantId, evidence_id: EvidenceId, principal: PrincipalContext
    ) -> Evidence | None:
        approval = self._approval()
        if approval is None or tenant_id != approval.configuration.authority.tenant_id:
            return None
        authority = approval.configuration.authority
        with self._connect() as connection:
            row = connection.execute(
                "SELECT current_selection.selection_digest,entitlement.source_acl_version "
                "FROM evidence.document_revision_sections section "
                "JOIN evidence.document_heads head "
                "USING(tenant_id,source_instance_id,document_key) "
                "JOIN evidence.document_entitlement_heads eh "
                "ON eh.tenant_id=head.tenant_id AND eh.source_instance_id=head.source_instance_id "
                "AND eh.document_key=head.document_key AND eh.is_active "
                "JOIN evidence.document_entitlement_transitions entitlement "
                "ON entitlement.tenant_id=eh.tenant_id AND "
                "entitlement.source_instance_id=eh.source_instance_id "
                "AND entitlement.document_key=eh.document_key AND "
                "entitlement.entitlement_version=eh.entitlement_version "
                "JOIN evidence.document_revision_attributes file_reference "
                "ON file_reference.tenant_id=section.tenant_id "
                "AND file_reference.source_instance_id=section.source_instance_id "
                "AND file_reference.document_key=section.document_key "
                "AND file_reference.revision_key=section.revision_key "
                "AND file_reference.attribute_key='source_primary_reference_value' "
                "JOIN connector_runtime.current_google_drive_document_state current_selection "
                "ON current_selection.tenant_id=section.tenant_id "
                "AND current_selection.source_instance_id=section.source_instance_id "
                "AND current_selection.connector_installation_id=%s "
                "AND current_selection.installation_generation=%s "
                "AND current_selection.file_id=file_reference.attribute_value "
                "JOIN connector_runtime.google_drive_document_state state "
                "ON state.tenant_id=current_selection.tenant_id "
                "AND state.source_instance_id=current_selection.source_instance_id "
                "AND state.connector_installation_id=current_selection.connector_installation_id "
                "AND state.installation_generation=current_selection.installation_generation "
                "AND state.file_id=current_selection.file_id "
                "AND state.selection_digest=current_selection.selection_digest "
                "JOIN connector_runtime.current_google_drive_root_custody root "
                "ON root.tenant_id=state.tenant_id AND "
                "root.source_instance_id=state.source_instance_id "
                "AND root.connector_installation_id=state.connector_installation_id "
                "AND root.installation_generation=state.installation_generation "
                "AND root.root_file_id=state.root_file_id "
                "AND root.stable_inventory_digest=state.stable_inventory_digest "
                "AND root.receipt_digest=state.root_receipt_digest "
                "JOIN connector_runtime.ingestion_installations native "
                "ON native.tenant_id=state.tenant_id AND "
                "native.source_instance_id=state.source_instance_id "
                "AND native.connector_installation_id=state.connector_installation_id "
                "AND native.installation_generation=state.installation_generation "
                "AND native.enabled AND NOT native.paused AND native.source_type='google_drive' "
                "AND native.authority_digest=%s "
                "WHERE section.tenant_id=%s AND section.evidence_id=%s "
                "AND section.source_instance_id=%s AND "
                "head.current_revision_key=section.revision_key "
                "AND head.is_active",
                (
                    authority.connector_installation_id,
                    authority.installation_generation,
                    google_drive_authority_digest_v1(authority),
                    tenant_id,
                    evidence_id,
                    authority.source_instance_id,
                ),
            ).fetchone()
        if row is None or row[1] != drive_managed_acl_version_v1(approval, str(row[0])):
            return None
        value = self._evidence.get_for_grounding(tenant_id, evidence_id, principal)
        if self._approval() != approval:
            return None
        return value

    def get_many(
        self, tenant_id: TenantId, evidence_ids: tuple[EvidenceId, ...], principal: PrincipalContext
    ) -> tuple[Evidence, ...]:
        return tuple(
            value
            for key in evidence_ids
            if (value := self.get(tenant_id, key, principal)) is not None
        )

    def visible_ids(
        self, tenant_id: TenantId, evidence_ids: tuple[EvidenceId, ...], principal: PrincipalContext
    ) -> frozenset[EvidenceId]:
        return frozenset(
            value.evidence_id for value in self.get_many(tenant_id, evidence_ids, principal)
        )

    def through_sequence(
        self, tenant_id: TenantId, maximum_sequence: int, principal: PrincipalContext
    ) -> tuple[Evidence, ...]:
        return self._evidence.through_sequence(tenant_id, maximum_sequence, principal)
