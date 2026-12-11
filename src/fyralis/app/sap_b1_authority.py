"""SAP-specific trusted native scope; no synthetic correction or transition powers."""

from collections.abc import Callable
from datetime import datetime
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row

from fyralis.app.authorization import (
    AuthorizationCoordinator,
    InstallationAuthorizationV1,
    ItemLifecycleAuthorizationV1,
    PrimaryLifecycleAuthorizationV1,
    ScopeAuthorizationV1,
)
from fyralis.connectors import (
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    PostgresAcquisitionState,
    SapB1AlternateConfig,
    SapB1RealConfigV2,
    SapB1Resource,
    guard_acquisition_effects_v1,
    sap_b1_alternate_authority_digest,
    sap_b1_real_authority_digest,
)
from fyralis.connectors.sap_b1.real_types_v3 import (
    SapB1ExpandedConfigV3,
    sap_b1_expanded_authority_digest,
)
from fyralis.connectors.sap_b1.resource_catalog import RESOURCE_CATALOG
from fyralis.connectors.sap_b1.types import SapB1Resource
from fyralis.ingestion.sap_b1 import (
    SAP_REFERENCE_NAMESPACE,
    SAP_RESOURCES,
    TrustedSapB1AlternateAuthorityV1,
    TrustedSapB1AuthorityV1,
    TrustedSapB1ExpandedAuthorityV3,
    TrustedSapB1RealAuthorityV2,
    sap_b1_envelope_format_matches,
    sap_b1_expanded_binding_configs_v3,
    sap_b1_real_binding_configs_v2,
    sap_compartments,
    sap_source_prefix,
)
from fyralis.ingestion.types import (
    EvidenceSnapshotEnvelopeV1,
    NormalizedEnvelopeV1,
    TrustedSourceAuthorityV1,
)

ConnectionFactory = Callable[[], Connection[Any]]


def set_sap_b1_collection_access_v1(
    connect: ConnectionFactory,
    expected: AcquisitionInstallationV1,
    *,
    resource: str,
    enabled: bool,
    operator_id: str,
    reason: str,
    now: datetime,
) -> None:
    """Audit reported permission loss or explicitly validated restoration.

    This manual operator decision does not discover or prove remote SAP permissions.
    Only existing aliases change; installation pause state remains independent.
    """
    if expected.source_type != "sap_b1":
        raise PermissionError("SAP resource access requires a SAP installation")
    if not isinstance(resource, str) or resource not in RESOURCE_CATALOG:
        raise ValueError("SAP resource access requires an approved collection")
    PostgresAcquisitionState(connect).set_resource_access(
        expected,
        resource_bindings=(
            (resource, AcquisitionLaneV1.LIVE),
            (resource + ":live", AcquisitionLaneV1.LIVE),
            (resource + ":backfill", AcquisitionLaneV1.BACKFILL),
        ),
        enabled=enabled,
        operator_id=operator_id,
        reason=reason,
        now=now,
    )


def current_sap_b1_authority_v1(
    connect: ConnectionFactory, expected: AcquisitionInstallationV1
) -> TrustedSapB1AuthorityV1:
    return _current_sap_b1_scope_v1(
        connect,
        TrustedSourceAuthorityV1(
            active=True,
            tenant_id=expected.tenant_id,
            source_instance_id=expected.source_instance_id,
            connector_installation_id=expected.connector_installation_id,
            installation_generation=expected.installation_generation,
            source_type="sap_b1",
        ),
        expected.authority_digest,
    )


def _current_sap_b1_scope_v1(
    connect: ConnectionFactory, expected: TrustedSourceAuthorityV1, authority_digest: str
) -> TrustedSapB1AuthorityV1:
    with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """SELECT * FROM connector_runtime.ingestion_installations
            WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s""",
            (expected.tenant_id, expected.source_instance_id, expected.connector_installation_id),
        )
        row = cursor.fetchone()
        if (
            row is None
            or row["source_type"] != "sap_b1"
            or not row["enabled"]
            or row["paused"]
            or row["installation_generation"] != expected.installation_generation
            or row["authority_digest"] != authority_digest
        ):
            raise PermissionError("SAP current installation authority differs")
        cursor.execute(
            """SELECT resource_id,lane FROM connector_runtime.ingestion_resources
            WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s
            AND installation_generation=%s AND enabled""",
            (
                expected.tenant_id,
                expected.source_instance_id,
                expected.connector_installation_id,
                expected.installation_generation,
            ),
        )
        resources: set[SapB1Resource] = set()
        for resource in cursor.fetchall():
            matches = [
                r
                for r in SAP_RESOURCES
                if (resource["resource_id"] == r and resource["lane"] == "live")
                or resource["resource_id"] == r + ":" + resource["lane"]
            ]
            if len(matches) != 1:
                raise PermissionError("SAP current resource binding differs")
            resources.add(matches[0])
    if not resources:
        raise PermissionError("SAP approved resources absent")
    source = str(expected.source_instance_id)
    return TrustedSapB1AuthorityV1(
        installation=expected,
        authority_digest=authority_digest,
        required_compartments=sap_compartments(source),
        allowed_resources=tuple(sorted(resources)),
    )


def current_sap_b1_alternate_authority_v1(
    connect: ConnectionFactory,
    expected: AcquisitionInstallationV1,
    config: SapB1AlternateConfig,
) -> TrustedSapB1AlternateAuthorityV1:
    if (
        expected.authority_digest != sap_b1_alternate_authority_digest(config)
        or expected.credential_reference != config.credential_ref
    ):
        raise PermissionError("SAP alternate approved configuration differs")
    current = current_sap_b1_authority_v1(connect, expected)
    return TrustedSapB1AlternateAuthorityV1(
        **current.model_dump(mode="python"), approved_config=config
    )


def current_sap_b1_real_authority_v2(
    connect: ConnectionFactory,
    expected: AcquisitionInstallationV1,
    configs: tuple[SapB1RealConfigV2, ...],
) -> TrustedSapB1RealAuthorityV2:
    configs = sap_b1_real_binding_configs_v2(configs)
    if (
        expected.authority_digest != sap_b1_real_authority_digest(configs[0])
        or expected.credential_reference != configs[0].credential_ref
    ):
        raise PermissionError("SAP V2 approved configuration differs")
    current = current_sap_b1_authority_v1(connect, expected)
    approved_resources = {c.resource for c in configs}
    allowed = tuple(r for r in current.allowed_resources if r in approved_resources)
    if not allowed:
        raise PermissionError("SAP V2 approved resources absent")
    return TrustedSapB1RealAuthorityV2(
        **current.model_dump(mode="python", exclude={"allowed_resources"}),
        allowed_resources=allowed,
        approved_configs=configs,
    )


def current_sap_b1_expanded_authority_v3(
    connect: ConnectionFactory,
    expected: AcquisitionInstallationV1,
    configs: tuple[SapB1ExpandedConfigV3, ...],
) -> TrustedSapB1ExpandedAuthorityV3:
    configs = sap_b1_expanded_binding_configs_v3(configs)
    if (
        expected.authority_digest != sap_b1_expanded_authority_digest(configs[0])
        or expected.credential_reference != configs[0].credential_ref
    ):
        raise PermissionError("SAP V3 approved configuration differs")
    current = current_sap_b1_authority_v1(connect, expected)
    allowed = tuple(r for r in current.allowed_resources if r in {c.resource for c in configs})
    if not allowed:
        raise PermissionError("SAP V3 approved resources absent")
    return TrustedSapB1ExpandedAuthorityV3(
        **current.model_dump(mode="python", exclude={"allowed_resources"}),
        allowed_resources=allowed,
        approved_configs=configs,
    )


def observe_sap_b1_authority_v1(
    connect: ConnectionFactory, envelope: NormalizedEnvelopeV1, authority: TrustedSapB1AuthorityV1
) -> None:
    source = authority.installation
    root = envelope.root
    if (
        not source.active
        or not isinstance(root, EvidenceSnapshotEnvelopeV1)
        or envelope.authority_assertion.model_dump(mode="json")
        != source.model_dump(mode="json", exclude={"active"})
        or not sap_b1_envelope_format_matches(envelope, authority)
    ):
        raise PermissionError("SAP observation authority differs")
    source_prefix = sap_source_prefix(str(source.source_instance_id))
    resource = dict(root.payload.attributes).get("sap_b1_resource")
    claim = root.payload.primary_object_claim
    if (
        resource not in authority.allowed_resources
        or not root.payload.source_item_key.startswith(f"{source_prefix}/{resource}/")
        or claim.reference_namespace != SAP_REFERENCE_NAMESPACE
        or claim.reference_value != f"{source_prefix}/{resource}"
        or root.payload.revision_order is None
    ):
        raise PermissionError("SAP observation scope differs")
    with guard_acquisition_effects_v1(connect, source):
        current = _current_sap_b1_scope_v1(connect, source, authority.authority_digest)
        if resource not in current.allowed_resources:
            raise PermissionError("SAP current observation resource differs")
        owner = AuthorizationCoordinator(connect)
        owner.record_installation(
            InstallationAuthorizationV1(
                tenant_id=source.tenant_id,
                source_instance_id=source.source_instance_id,
                connector_installation_id=source.connector_installation_id,
                installation_generation=source.installation_generation,
                authority_version=source.installation_generation,
                active=True,
            )
        )
        owner.record_scope_access(
            ScopeAuthorizationV1(
                tenant_id=source.tenant_id,
                source_instance_id=source.source_instance_id,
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
                tenant_id=source.tenant_id,
                source_instance_id=source.source_instance_id,
                reference_namespace=SAP_REFERENCE_NAMESPACE,
                reference_value=f"{source_prefix}/{resource}",
                authority_version=source.installation_generation,
                lifecycle_state="active",
            )
        )
        owner.record_scope_access(
            ScopeAuthorizationV1(
                tenant_id=source.tenant_id,
                source_instance_id=source.source_instance_id,
                scope_kind="primary",
                reference_namespace=SAP_REFERENCE_NAMESPACE,
                reference_value=f"{source_prefix}/{resource}",
                authority_version=source.installation_generation,
                access_state="allowed",
                required_compartments=authority.required_compartments,
            )
        )
        owner.record_item_snapshot(
            ScopeAuthorizationV1(
                tenant_id=source.tenant_id,
                source_instance_id=source.source_instance_id,
                scope_kind="item",
                reference_namespace="source.item.key",
                reference_value=root.payload.source_item_key,
                authority_version=root.payload.revision_order,
                access_state="allowed",
                required_compartments=authority.required_compartments,
            ),
            ItemLifecycleAuthorizationV1(
                tenant_id=source.tenant_id,
                source_instance_id=source.source_instance_id,
                source_item_key=root.payload.source_item_key,
                authority_version=root.payload.revision_order,
                lifecycle_state="active",
            ),
            replay_exact_history=True,
        )
