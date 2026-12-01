"""Managed Grafana occurrence authority and the existing sole canonical writer."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import nullcontext
from datetime import datetime
from typing import Any, Literal, cast

from psycopg import Connection

from fyralis.app.authorization import (
    AuthorizationCoordinator,
    InstallationAuthorizationV1,
    ItemLifecycleAuthorizationV1,
    PrimaryLifecycleAuthorizationV1,
    ScopeAuthorizationV1,
)
from fyralis.app.evidence_coordinator import EvidenceCapabilityRegistrationV1, TrustedAuthorityV1
from fyralis.app.grafana_authority import GrafanaAuthorizationProjectorV1
from fyralis.app.ingestion_composition import IngestionSourceCapabilityV1
from fyralis.app.raw_normalizer import RawNormalizerRegistrationV1
from fyralis.connectors.grafana import (
    GrafanaInstallationConfigV1,
    grafana_authority_digest_v1,
    normalize_grafana_raw_capture_v1,
    trusted_grafana_authority_v1,
)
from fyralis.connectors.runtime import NormalizationOutputV1, RawCaptureMessage, RawDeliveryV1
from fyralis.evidence import SourceDescriptor
from fyralis.ingestion import (
    AuthorityAssertionV1,
    EvidenceSnapshotEnvelopeV1,
    IngestionCoordinator,
    IngestionDeliveryOutcomeV1,
    NormalizedDeliveryV1,
    NormalizedEnvelopeV1,
    ProducerVersionsV1,
    RejectedNormalizedEnvelopeV1,
    TrustedGrafanaAuthorityV1,
    adapt_grafana_snapshot_v1,
)

ConnectionFactory = Callable[[], Connection[Any]]
GRAFANA_MANAGED_NORMALIZER_VERSION = "grafana-normalizer-v2"
GRAFANA_MANAGED_PRODUCER_VERSIONS = ProducerVersionsV1(
    connector_version="grafana-v1",
    parser_version="grafana-provider-v1",
    normalizer_version=GRAFANA_MANAGED_NORMALIZER_VERSION,
)
CurrentApprovedGrafanaConfigurationV1 = Callable[[], GrafanaInstallationConfigV1 | None]


def current_grafana_authority_v1(
    connect: ConnectionFactory, configuration: GrafanaInstallationConfigV1
) -> TrustedGrafanaAuthorityV1:
    """Require the exact active native generation and reviewed source-owned audience."""
    c = configuration
    expected = frozenset({f"grafana.organization:{c.expected_organization_id}"})
    selected = {
        *(("folder", uid) for uid in c.selected_folder_uids),
        *(("dashboard", uid) for uid in c.selected_dashboard_uids),
        *(("alert_rule", uid) for uid in c.selected_alert_rule_uids),
    }
    if (
        {(a.resource_kind, a.resource_uid) for a in c.resource_audiences} != selected
        or any(a.required_compartments != expected for a in c.resource_audiences)
        or c.organization_annotation_required_compartments is not None
    ):
        raise PermissionError("Grafana managed audience differs from reviewed organization scope")
    with connect() as connection:
        row = connection.execute(
            """SELECT native.installation_generation,native.authority_digest,
                native.enabled,native.paused,latest.installation_generation,latest.snapshot
                FROM connector_runtime.ingestion_installations native
                JOIN LATERAL (SELECT installation_generation,snapshot
                    FROM connector_runtime.source_connection_snapshots
                    WHERE tenant_id=native.tenant_id
                      AND connector_installation_id=native.connector_installation_id
                    ORDER BY installation_generation DESC LIMIT 1) latest ON true
                WHERE native.tenant_id=%s AND native.source_instance_id=%s
                  AND native.connector_installation_id=%s AND native.source_type='grafana'""",
            (c.tenant_id, c.source_instance_id, c.connector_installation_id),
        ).fetchone()
    scopes = {
        *(f"folder:{v}" for v in c.selected_folder_uids),
        *(f"dashboard:{v}" for v in c.selected_dashboard_uids),
        *(f"alert:{v}" for v in c.selected_alert_rule_uids),
    }
    if (
        not c.enabled
        or row is None
        or row[:5]
        != (
            c.installation_generation,
            grafana_authority_digest_v1(c),
            True,
            False,
            c.installation_generation,
        )
        or row[5].get("state") not in {"active", "healthy"}
        or row[5].get("authority_reference") != f"org:{c.expected_organization_id}"
        or set(row[5].get("selected_scope_ids", ())) != scopes
    ):
        raise PermissionError("Grafana authority lacks exact current native approval")
    return trusted_grafana_authority_v1(c)


class ManagedGrafanaAuthorizationProjectorV1:
    def __init__(
        self, connect: ConnectionFactory, load_authority: CurrentApprovedGrafanaConfigurationV1
    ) -> None:
        self._connect, self._load = connect, load_authority

    def observe(self, envelope: NormalizedEnvelopeV1, authority: Any) -> None:
        c = self._load()
        if c is None or current_grafana_authority_v1(self._connect, c) != authority:
            raise PermissionError("Grafana snapshot is not current approved authority")
        if not isinstance(envelope.root, EvidenceSnapshotEnvelopeV1):
            raise PermissionError("Grafana requires a current occurrence snapshot")
        descriptor = SourceDescriptor(
            tenant_id=c.tenant_id,
            source_instance_id=c.source_instance_id,
            source_type="grafana",
            descriptor_version=1,
            revision_capability=envelope.root.payload.revision_capability,
            semantic_role="Grafana occurrence",
            authority_notes="reviewed organization scope",
            freshness_notes="bounded source occurrence",
        )
        adapted = adapt_grafana_snapshot_v1(
            envelope, authority=authority, active_descriptor=descriptor
        )
        if isinstance(adapted, RejectedNormalizedEnvelopeV1):
            raise PermissionError("Grafana snapshot fails current occurrence contract")
        attributes = dict(adapted.candidate.attributes)
        access, compartments = GrafanaAuthorizationProjectorV1._current_audience(c, attributes)
        if access != "allowed":
            raise PermissionError("Grafana occurrence is outside reviewed audience")
        claim, item = adapted.primary_object_claim, adapted.candidate.source_item_key
        key = c.tenant_id, c.source_instance_id
        with self._connect() as connection, connection.transaction():
            connection.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                (
                    f"authorization-head:ingestion.installation_authorization_heads:{key[0]}:{key[1]}",
                ),
            )
            current = connection.execute(
                "SELECT installation_generation,active FROM "
                "ingestion.installation_authorization_heads "
                "WHERE tenant_id=%s AND source_instance_id=%s",
                key,
            ).fetchone()
            if current is not None and (
                current[0] > c.installation_generation
                or (current[0] == c.installation_generation and not current[1])
            ):
                return
            same_grant = current is not None and current[0] == c.installation_generation
            scopes = (
                ("installation", "connector.installation.id", c.connector_installation_id),
                ("primary", claim.reference_namespace, claim.reference_value),
                ("item", "source.item.key", item),
            )
            if same_grant:
                for kind, namespace, value in scopes:
                    row = connection.execute(
                        "SELECT access_state FROM ingestion.scope_authorization_heads "
                        "WHERE tenant_id=%s AND source_instance_id=%s AND scope_kind=%s "
                        "AND reference_namespace=%s AND reference_value=%s",
                        (*key, kind, namespace, value),
                    ).fetchone()
                    if row is not None and row[0] != "allowed":
                        return
                if (
                    connection.execute(
                        "SELECT 1 FROM ingestion.item_lifecycle_heads WHERE tenant_id=%s "
                        "AND source_instance_id=%s AND source_item_key=%s AND "
                        "lifecycle_state<>'active'",
                        (*key, item),
                    ).fetchone()
                    is not None
                ):
                    return
                if (
                    connection.execute(
                        "SELECT 1 FROM ingestion.primary_lifecycle_heads WHERE tenant_id=%s "
                        "AND source_instance_id=%s AND reference_namespace=%s "
                        "AND reference_value=%s AND lifecycle_state<>'active'",
                        (*key, claim.reference_namespace, claim.reference_value),
                    ).fetchone()
                    is not None
                ):
                    return
            rows = connection.execute(
                "SELECT authority_version FROM ingestion.installation_authorization_heads "
                "WHERE tenant_id=%s AND source_instance_id=%s "
                "UNION ALL SELECT authority_version FROM "
                "ingestion.scope_authorization_heads WHERE tenant_id=%s AND "
                "source_instance_id=%s "
                "UNION ALL SELECT authority_version FROM "
                "ingestion.primary_lifecycle_heads WHERE tenant_id=%s AND "
                "source_instance_id=%s "
                "UNION ALL SELECT authority_version FROM ingestion.item_lifecycle_heads "
                "WHERE tenant_id=%s AND source_instance_id=%s",
                (*key, *key, *key, *key),
            ).fetchall()
            version = max([c.installation_generation - 1, *(r[0] for r in rows)]) + 1

            def factory() -> Any:
                return nullcontext(connection)

            coordinator = AuthorizationCoordinator(factory)
            common = dict(
                tenant_id=c.tenant_id,
                source_instance_id=c.source_instance_id,
                authority_version=version,
            )
            coordinator.record_installation(
                InstallationAuthorizationV1(
                    **common,
                    connector_installation_id=c.connector_installation_id,
                    installation_generation=c.installation_generation,
                    active=True,
                )
            )
            coordinator.record_scope_access_batch(
                tuple(
                    ScopeAuthorizationV1(
                        **common,
                        scope_kind=cast(Literal["installation", "primary", "item"], kind),
                        reference_namespace=namespace,
                        reference_value=value,
                        installation_generation=c.installation_generation,
                        access_state="allowed",
                        required_compartments=compartments if kind == "primary" else frozenset(),
                    )
                    for kind, namespace, value in scopes
                )
            )
            coordinator.record_primary_lifecycle(
                PrimaryLifecycleAuthorizationV1(
                    **common,
                    reference_namespace=claim.reference_namespace,
                    reference_value=claim.reference_value,
                    lifecycle_state="active",
                )
            )
            coordinator.record_item_lifecycle(
                ItemLifecycleAuthorizationV1(
                    **common, source_item_key=item, lifecycle_state="active"
                )
            )
            # Recheck durable approval before committing any projection or catalog mutation.
            current_grafana_authority_v1(factory, c)


def build_grafana_ingestion_capability(
    *,
    connect: ConnectionFactory,
    authority_connect: ConnectionFactory,
    load_authority: CurrentApprovedGrafanaConfigurationV1,
    descriptor_loader: Callable[[TrustedGrafanaAuthorityV1], SourceDescriptor],
    coordinator: IngestionCoordinator,
    now: Callable[[], datetime],
    retire_delivery: Callable[[RawDeliveryV1, NormalizedEnvelopeV1], bool] | None = None,
) -> IngestionSourceCapabilityV1:
    def load(assertion: AuthorityAssertionV1) -> TrustedGrafanaAuthorityV1:
        c = load_authority()
        if c is None:
            raise PermissionError("Grafana canonical authority is unavailable")
        authority = current_grafana_authority_v1(authority_connect, c)
        if assertion.model_dump() != authority.installation.model_dump(exclude={"active"}):
            raise PermissionError("Grafana canonical authority assertion differs")
        return authority

    def normalize(
        message: RawCaptureMessage, raw_page: bytes, delivery: RawDeliveryV1
    ) -> tuple[NormalizationOutputV1, ...]:
        c = load_authority()
        if c is None:
            raise PermissionError("Grafana normalization authority is unavailable")
        current_grafana_authority_v1(connect, c)
        return normalize_grafana_raw_capture_v1(
            message,
            raw_page,
            delivery,
            configuration=c,
            producer_versions=GRAFANA_MANAGED_PRODUCER_VERSIONS,
            normalized_at=now(),
        )

    def descriptor(authority: TrustedAuthorityV1) -> SourceDescriptor:
        if not isinstance(authority, TrustedGrafanaAuthorityV1):
            raise TypeError("Grafana requires Grafana authority")
        return descriptor_loader(authority)

    def coordinate(
        delivery: NormalizedDeliveryV1,
        authority: TrustedAuthorityV1,
        active_descriptor: SourceDescriptor,
    ) -> IngestionDeliveryOutcomeV1:
        if not isinstance(authority, TrustedGrafanaAuthorityV1):
            raise TypeError("Grafana requires Grafana authority")
        return coordinator.coordinate_grafana_v1(
            delivery, authority=authority, active_descriptor=active_descriptor
        )

    return IngestionSourceCapabilityV1(
        source="grafana",
        raw_normalizer=RawNormalizerRegistrationV1(
            source="grafana",
            ingress_kinds=frozenset({"grafana_poll", "grafana_webhook"}),
            normalizer=normalize,
        ),
        evidence_capability=EvidenceCapabilityRegistrationV1(
            source="grafana",
            accepted_normalizer_version=GRAFANA_MANAGED_NORMALIZER_VERSION,
            authority_loader=load,
            descriptor_loader=descriptor,
            coordinator=coordinate,
            retire_delivery=retire_delivery,
            authority_observer=ManagedGrafanaAuthorizationProjectorV1(
                authority_connect, load_authority
            ).observe,
        ),
    )
