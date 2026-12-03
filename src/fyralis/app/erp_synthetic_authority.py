"""Synthetic authority adapters into the existing ledger and authorization owner."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, cast

from psycopg import Connection
from psycopg.rows import dict_row

from fyralis.app.authorization import (
    AuthorizationCoordinator,
    InstallationAuthorizationV1,
    ItemLifecycleAuthorizationV1,
    PrimaryLifecycleAuthorizationV1,
    ScopeAuthorizationV1,
)
from fyralis.connectors.erp_synthetic.normalization import (
    synthetic_compartments,
    transition_command_id,
)
from fyralis.connectors.erp_synthetic.types import ResourceKind
from fyralis.connectors.runtime.acquisition import AcquisitionInstallationV1
from fyralis.ingestion.erp_synthetic import (
    ERP_NORMALIZER_VERSION,
    ERP_REFERENCE_NAMESPACE,
    ERP_RESOURCES,
    TrustedErpSyntheticAuthorityV1,
    erp_access_digest,
)
from fyralis.ingestion.types import (
    AccessScopeKindV1,
    AccessStateV1,
    AccessTransitionEnvelopeV1,
    EvidenceSnapshotEnvelopeV1,
    ItemLifecycleTransitionEnvelopeV1,
    NormalizedEnvelopeV1,
    TrustedSourceAuthorityV1,
)

ConnectionFactory = Callable[[], Connection[Any]]


def current_erp_synthetic_authority_v1(
    connect: ConnectionFactory, expected: AcquisitionInstallationV1
) -> TrustedErpSyntheticAuthorityV1:
    with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """SELECT * FROM connector_runtime.ingestion_installations
            WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s""",
            (expected.tenant_id, expected.source_instance_id, expected.connector_installation_id),
        )
        current = cursor.fetchone()
        if (
            current is None
            or current["source_type"] != "erp_synthetic"
            or not current["enabled"]
            or current["paused"]
            or current["installation_generation"] != expected.installation_generation
            or current["authority_digest"] != expected.authority_digest
        ):
            raise PermissionError("synthetic current installation authority differs")
        cursor.execute(
            """SELECT DISTINCT resource_id,lane FROM connector_runtime.ingestion_resources
            WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s
            AND installation_generation=%s AND enabled ORDER BY resource_id""",
            (
                expected.tenant_id,
                expected.source_instance_id,
                expected.connector_installation_id,
                expected.installation_generation,
            ),
        )
        rows = cursor.fetchall()
        resources_set = set()
        for row in rows:
            matches = [
                resource
                for resource in ERP_RESOURCES
                if (row["resource_id"] == resource and row["lane"] == "live")
                or (
                    row["resource_id"] == f"{resource}:{row['lane']}"
                    and row["lane"] in {"live", "backfill"}
                )
            ]
            if len(matches) != 1:
                raise PermissionError("synthetic resource lane authority differs")
            resources_set.add(matches[0])
        resources = tuple(sorted(resources_set))
    if not resources or any(resource not in ERP_RESOURCES for resource in resources):
        raise PermissionError("synthetic resource authority differs")
    return TrustedErpSyntheticAuthorityV1(
        installation=TrustedSourceAuthorityV1(
            active=True,
            tenant_id=expected.tenant_id,
            source_instance_id=expected.source_instance_id,
            connector_installation_id=expected.connector_installation_id,
            installation_generation=expected.installation_generation,
            source_type="erp_synthetic",
        ),
        authority_digest=expected.authority_digest,
        required_compartments=synthetic_compartments(str(expected.tenant_id)),
        allowed_resources=cast(tuple[ResourceKind, ...], resources),
    )


def observe_erp_synthetic_authority_v1(
    connect: ConnectionFactory,
    envelope: NormalizedEnvelopeV1,
    authority: TrustedErpSyntheticAuthorityV1,
) -> None:
    asserted = envelope.authority_assertion
    source = authority.installation
    if (
        not source.active
        or asserted.model_dump(mode="json") != source.model_dump(mode="json", exclude={"active"})
        or envelope.producer_versions.normalizer_version != ERP_NORMALIZER_VERSION
    ):
        raise PermissionError("synthetic normalized authority differs")
    owner = AuthorizationCoordinator(connect)
    common: dict[str, Any] = dict(
        tenant_id=source.tenant_id, source_instance_id=source.source_instance_id
    )
    root = envelope.root
    if isinstance(root, EvidenceSnapshotEnvelopeV1):
        item = root.payload.source_item_key
        resource = dict(root.payload.attributes).get("erp_synthetic_resource")
        if (
            resource not in authority.allowed_resources
            or not item.startswith(f"{source.tenant_id}/{resource}/{resource}-")
            or root.payload.primary_object_claim.reference_namespace != ERP_REFERENCE_NAMESPACE
            or root.payload.primary_object_claim.reference_value != f"{source.tenant_id}/{resource}"
            or root.payload.revision_order is None
        ):
            raise PermissionError("synthetic snapshot authority scope differs")
        owner.record_installation(
            InstallationAuthorizationV1(
                **common,
                connector_installation_id=source.connector_installation_id,
                installation_generation=source.installation_generation,
                authority_version=source.installation_generation,
                active=True,
            )
        )
        owner.record_scope_access(
            ScopeAuthorizationV1(
                **common,
                scope_kind="installation",
                reference_namespace="connector.installation.id",
                reference_value=source.connector_installation_id,
                authority_version=source.installation_generation,
                access_state="allowed",
                required_compartments=authority.required_compartments,
            )
        )
        owner.record_primary_lifecycle(
            PrimaryLifecycleAuthorizationV1(
                **common,
                reference_namespace=ERP_REFERENCE_NAMESPACE,
                reference_value=f"{source.tenant_id}/{resource}",
                authority_version=source.installation_generation,
                lifecycle_state="active",
            )
        )
        owner.record_scope_access(
            ScopeAuthorizationV1(
                **common,
                scope_kind="primary",
                reference_namespace=ERP_REFERENCE_NAMESPACE,
                reference_value=f"{source.tenant_id}/{resource}",
                authority_version=source.installation_generation,
                access_state="allowed",
                required_compartments=authority.required_compartments,
            )
        )
        owner.record_item_snapshot(
            ScopeAuthorizationV1(
                **common,
                scope_kind="item",
                reference_namespace="source.item.key",
                reference_value=item,
                authority_version=root.payload.revision_order,
                access_state="allowed",
                required_compartments=authority.required_compartments,
            ),
            ItemLifecycleAuthorizationV1(
                **common,
                source_item_key=item,
                authority_version=root.payload.revision_order,
                lifecycle_state="active",
            ),
        )
        return
    if not isinstance(root, (AccessTransitionEnvelopeV1, ItemLifecycleTransitionEnvelopeV1)):
        raise PermissionError("synthetic transition kind unsupported")
    if (
        envelope.command_domain != "fyralis.erp_synthetic.transition.v1"
        or envelope.command_id_assertion
        != transition_command_id(root.payload.model_dump(mode="json"))
    ):
        raise PermissionError("synthetic transition command differs")
    if isinstance(root, AccessTransitionEnvelopeV1):
        item = root.payload.scope_reference_value
        if (
            root.payload.scope_kind != AccessScopeKindV1.ITEM
            or root.payload.scope_reference_namespace != "source.item.key"
            or root.payload.access_state != AccessStateV1.REVOKED
            or root.payload.access_digest != erp_access_digest(authority)
        ):
            raise PermissionError("synthetic access transition differs")
    else:
        item = root.payload.source_item_key
        if root.payload.transition_kind.value not in {"deleted", "retracted"}:
            raise PermissionError("synthetic lifecycle transition unsupported")
    if not any(
        item.startswith(f"{source.tenant_id}/{resource}/{resource}-")
        for resource in authority.allowed_resources
    ):
        raise PermissionError("synthetic transition outside resource authority")
    if isinstance(root, AccessTransitionEnvelopeV1):
        owner.record_scope_access(
            ScopeAuthorizationV1(
                **common,
                scope_kind="item",
                reference_namespace="source.item.key",
                reference_value=item,
                authority_version=root.payload.authority_version,
                access_state="revoked",
                required_compartments=frozenset(),
            )
        )
    else:
        owner.record_item_lifecycle(
            ItemLifecycleAuthorizationV1(
                **common,
                source_item_key=item,
                authority_version=root.payload.authority_version,
                lifecycle_state=root.payload.transition_kind.value,
            )
        )
