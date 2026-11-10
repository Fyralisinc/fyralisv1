from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal

from psycopg import Connection

from fyralis.app.authorization import (
    AuthorizationCoordinator,
    InstallationAuthorizationV1,
    ItemLifecycleAuthorizationV1,
    PrimaryLifecycleAuthorizationV1,
    ScopeAuthorizationV1,
)
from fyralis.ingestion import (
    AccessScopeKindV1,
    AccessStateV1,
    AccessTransitionEnvelopeV1,
    EvidenceSnapshotEnvelopeV1,
    ItemLifecycleTransitionEnvelopeV1,
    ItemLifecycleTransitionKindV1,
    NormalizedEnvelopeV1,
    ProjectLifecycleTransitionEnvelopeV1,
    ProjectLifecycleTransitionKindV1,
    TrustedJiraAuthorityV1,
)

ConnectionFactory = Callable[[], Connection[Any]]


class JiraAuthorizationProjector:
    """Project verified Jira provider truth into the shared current-authority heads."""

    def __init__(self, connect: ConnectionFactory) -> None:
        self._connect = connect
        self._authorization = AuthorizationCoordinator(connect)

    def observe(
        self,
        envelope: NormalizedEnvelopeV1,
        authority: TrustedJiraAuthorityV1,
    ) -> None:
        envelope = NormalizedEnvelopeV1.model_validate(
            envelope.model_dump(mode="python"), strict=True
        )
        authority = TrustedJiraAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
        self._assert_authority(envelope, authority)
        root = envelope.root
        if isinstance(root, EvidenceSnapshotEnvelopeV1):
            self._observe_snapshot(root, authority)
        elif isinstance(root, AccessTransitionEnvelopeV1):
            self._observe_access(root, authority)
        elif isinstance(root, ItemLifecycleTransitionEnvelopeV1):
            self._observe_item_lifecycle(root, authority)
        elif isinstance(root, ProjectLifecycleTransitionEnvelopeV1):
            self._observe_project_lifecycle(root, authority)
        else:  # pragma: no cover - exhaustive over the closed v1 union
            raise TypeError("unsupported Jira normalized envelope")

    @staticmethod
    def _assert_authority(
        envelope: NormalizedEnvelopeV1, authority: TrustedJiraAuthorityV1
    ) -> None:
        asserted = envelope.authority_assertion
        trusted = authority.installation
        if (
            not trusted.active
            or trusted.source_type != "jira"
            or asserted.source_type != "jira"
            or asserted.tenant_id != trusted.tenant_id
            or asserted.source_instance_id != trusted.source_instance_id
            or asserted.connector_installation_id != trusted.connector_installation_id
            or asserted.installation_generation != trusted.installation_generation
        ):
            raise PermissionError("Jira normalized authority does not match current authority")

    def _observe_snapshot(
        self, root: EvidenceSnapshotEnvelopeV1, authority: TrustedJiraAuthorityV1
    ) -> None:
        payload = root.payload
        claim = payload.primary_object_claim
        if (
            claim.reference_namespace != "jira.project.id"
            or claim.reference_value not in authority.allowed_project_ids
            or payload.revision_order is None
        ):
            raise PermissionError("Jira snapshot primary authority is invalid")
        project_access = self._project_access(authority, claim.reference_value)
        version = payload.revision_order + 1
        installation = authority.installation
        self._authorization.record_installation(
            InstallationAuthorizationV1(
                tenant_id=installation.tenant_id,
                source_instance_id=installation.source_instance_id,
                connector_installation_id=installation.connector_installation_id,
                installation_generation=installation.installation_generation,
                authority_version=installation.installation_generation,
                active=True,
            )
        )
        self._authorization.record_scope_access(
            ScopeAuthorizationV1(
                tenant_id=installation.tenant_id,
                source_instance_id=installation.source_instance_id,
                scope_kind="installation",
                reference_namespace="connector.installation.id",
                reference_value=installation.connector_installation_id,
                authority_version=installation.installation_generation,
                access_state="allowed",
                required_compartments=frozenset(),
            )
        )
        self._authorization.record_primary_lifecycle(
            PrimaryLifecycleAuthorizationV1(
                tenant_id=installation.tenant_id,
                source_instance_id=installation.source_instance_id,
                reference_namespace="jira.project.id",
                reference_value=claim.reference_value,
                authority_version=version,
                lifecycle_state="active",
            )
        )
        self._authorization.record_scope_access(
            ScopeAuthorizationV1(
                tenant_id=installation.tenant_id,
                source_instance_id=installation.source_instance_id,
                scope_kind="primary",
                reference_namespace="jira.project.id",
                reference_value=claim.reference_value,
                authority_version=version,
                access_state="allowed",
                required_compartments=project_access,
            )
        )
        self._authorization.record_item_lifecycle(
            ItemLifecycleAuthorizationV1(
                tenant_id=installation.tenant_id,
                source_instance_id=installation.source_instance_id,
                source_item_key=payload.source_item_key,
                authority_version=version,
                lifecycle_state="active",
            )
        )
        self._authorization.record_scope_access(
            ScopeAuthorizationV1(
                tenant_id=installation.tenant_id,
                source_instance_id=installation.source_instance_id,
                scope_kind="item",
                reference_namespace="source.item.key",
                reference_value=payload.source_item_key,
                authority_version=version,
                access_state="allowed",
                required_compartments=project_access,
            )
        )

    def _observe_access(
        self, root: AccessTransitionEnvelopeV1, authority: TrustedJiraAuthorityV1
    ) -> None:
        payload = root.payload
        installation = authority.installation
        state = self._access_state(payload.access_state)
        required: frozenset[str] = frozenset()
        scope_kind: Literal["installation", "primary", "item"]
        if payload.scope_kind is AccessScopeKindV1.INSTALLATION:
            if (
                payload.scope_reference_namespace != "connector.installation.id"
                or payload.scope_reference_value != installation.connector_installation_id
            ):
                raise PermissionError("Jira installation access transition is outside authority")
            scope_kind = "installation"
            namespace = "connector.installation.id"
        elif payload.scope_kind is AccessScopeKindV1.PROJECT:
            if payload.scope_reference_namespace != "jira.project.id":
                raise PermissionError("Jira Project access transition namespace is invalid")
            scope_kind = "primary"
            namespace = "jira.project.id"
            if state == "allowed":
                required = self._project_access(authority, payload.scope_reference_value)
        else:
            if payload.scope_reference_namespace != "source.item.key":
                raise PermissionError("Jira item access transition namespace is invalid")
            scope_kind = "item"
            namespace = "source.item.key"
            if state == "allowed":
                project_id = self._item_project(
                    str(installation.tenant_id),
                    str(installation.source_instance_id),
                    payload.scope_reference_value,
                )
                required = self._project_access(authority, project_id)
        self._authorization.record_scope_access(
            ScopeAuthorizationV1(
                tenant_id=installation.tenant_id,
                source_instance_id=installation.source_instance_id,
                scope_kind=scope_kind,
                reference_namespace=namespace,
                reference_value=payload.scope_reference_value,
                authority_version=payload.authority_version,
                access_state=state,
                required_compartments=required,
            )
        )
        if scope_kind == "installation":
            self._authorization.record_installation(
                InstallationAuthorizationV1(
                    tenant_id=installation.tenant_id,
                    source_instance_id=installation.source_instance_id,
                    connector_installation_id=installation.connector_installation_id,
                    installation_generation=installation.installation_generation,
                    authority_version=payload.authority_version,
                    active=state == "allowed",
                )
            )

    def _observe_item_lifecycle(
        self, root: ItemLifecycleTransitionEnvelopeV1, authority: TrustedJiraAuthorityV1
    ) -> None:
        payload = root.payload
        installation = authority.installation
        moved = payload.transition_kind is ItemLifecycleTransitionKindV1.MOVED
        destination = payload.destination_primary_object_claim
        if moved and (
            destination is None
            or destination.reference_namespace != "jira.project.id"
            or destination.reference_value not in authority.allowed_project_ids
        ):
            raise PermissionError("Jira move destination is outside current authority")
        self._authorization.record_item_lifecycle(
            ItemLifecycleAuthorizationV1(
                tenant_id=installation.tenant_id,
                source_instance_id=installation.source_instance_id,
                source_item_key=payload.source_item_key,
                authority_version=payload.authority_version,
                lifecycle_state=payload.transition_kind.value,
                destination_reference_namespace=(
                    None if destination is None else destination.reference_namespace
                ),
                destination_reference_value=(
                    None if destination is None else destination.reference_value
                ),
            )
        )

    def _observe_project_lifecycle(
        self, root: ProjectLifecycleTransitionEnvelopeV1, authority: TrustedJiraAuthorityV1
    ) -> None:
        payload = root.payload
        if (
            payload.project_reference_namespace != "jira.project.id"
            or (
                payload.transition_kind is ProjectLifecycleTransitionKindV1.RESTORED
                and payload.project_reference_value not in authority.allowed_project_ids
            )
        ):
            raise PermissionError("Jira Project lifecycle transition is outside authority")
        installation = authority.installation
        self._authorization.record_primary_lifecycle(
            PrimaryLifecycleAuthorizationV1(
                tenant_id=installation.tenant_id,
                source_instance_id=installation.source_instance_id,
                reference_namespace="jira.project.id",
                reference_value=payload.project_reference_value,
                authority_version=payload.authority_version,
                lifecycle_state=(
                    "removed"
                    if payload.transition_kind is ProjectLifecycleTransitionKindV1.REMOVED
                    else "active"
                ),
            )
        )

    @staticmethod
    def _access_state(value: AccessStateV1) -> Literal["allowed", "revoked", "unknown"]:
        if value in {
            AccessStateV1.TENANT_VISIBLE,
            AccessStateV1.RESTRICTED,
            AccessStateV1.PRIVATE,
        }:
            return "allowed"
        if value is AccessStateV1.REVOKED:
            return "revoked"
        return "unknown"

    @staticmethod
    def _project_access(authority: TrustedJiraAuthorityV1, project_id: str) -> frozenset[str]:
        if project_id not in authority.allowed_project_ids:
            raise PermissionError("Jira Project is outside current authority")
        for item in authority.accepted_project_access:
            if item.project_id == project_id:
                return item.access.required_compartments
        raise PermissionError("Jira Project access is not trusted")

    def _item_project(self, tenant_id: str, source_instance_id: str, item_key: str) -> str:
        with self._connect() as connection:
            row = connection.execute(
                """SELECT primary_object_claim->>'reference_value'
                   FROM ingestion.grounding_readiness_work
                   WHERE tenant_id=%s AND source_instance_id=%s
                     AND primary_object_claim->>'reference_namespace'='jira.project.id'
                     AND EXISTS (
                        SELECT 1 FROM evidence.items AS item
                        WHERE item.tenant_id=grounding_readiness_work.tenant_id
                          AND item.evidence_id=grounding_readiness_work.evidence_id
                          AND item.source_item_key=%s
                     )
                   ORDER BY updated_at DESC LIMIT 1""",
                (tenant_id, source_instance_id, item_key),
            ).fetchone()
        if row is None:
            raise PermissionError("Jira item access has no trusted Project relationship")
        return str(row[0])
