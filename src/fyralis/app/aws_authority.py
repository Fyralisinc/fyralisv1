"""AWS accepted-observation authority over the existing native authorization stores."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from typing import TYPE_CHECKING, Any, Literal

from psycopg import Connection

from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.connectors import AwsInstallationV1, trusted_aws_authority_v1
from fyralis.connectors import aws_authority_digest as authority_digest
from fyralis.evidence import RevisionCapability, SourceDescriptor
from fyralis.foundation import SourceInstanceId, TenantId
from fyralis.ingestion import (
    AdaptedEvidenceCommandV1,
    EvidenceSnapshotEnvelopeV1,
    NormalizedEnvelopeV1,
    SourceGroundedPrimaryObjectClaimV1,
    TrustedBoundedSourceAuthorityV1,
    adapt_bounded_source_snapshot_v1,
)
from fyralis.objects import ObjectKind, RegisterObjectRequest, SourceReferenceInput

if TYPE_CHECKING:
    from fyralis.app.grounding import GroundingWorkLease
ConnectionFactory = Callable[[], Connection[Any]]
CurrentAwsAuthorityV1 = Callable[[], AwsInstallationV1 | None]


def load_current_aws_configuration_v1(
    configuration: Any, *, store: PostgresSourceConnectionStoreV1, tenant_id: str
) -> AwsInstallationV1:
    # Local import avoids the existing poll/runtime composition import cycle.
    from fyralis.app.source_poll_runtime_environment import _load_enabled_aws

    _recovery, _disabled, enabled, _canary = configuration.artifact_paths()
    value = _load_enabled_aws(enabled)
    if value is None:
        raise PermissionError("AWS enabled authority is unavailable")
    if (
        not value.enabled
        or value.tenant_id != tenant_id
        or value.source_instance_id != configuration.source_instance_id
        or value.connector_installation_id != configuration.connector_installation_id
        or value.installation_generation != configuration.installation_generation
        or value.credential_reference != configuration.native_credential_reference
        or store.latest_generation(
            connector_installation_id=value.connector_installation_id,
            minimum_generation=value.installation_generation,
        )
        != value.installation_generation
    ):
        raise PermissionError("AWS enabled authority differs from current source")
    lifecycle = store.load(
        connector_installation_id=value.connector_installation_id,
        installation_generation=value.installation_generation,
    )
    target = configuration.target()
    expected_secret = (
        f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
    )
    expected_scope = tuple(
        sorted(
            [f"region:{region}" for region in value.selected_regions]
            + [f"type:{kind}" for kind in value.selected_resource_types]
        )
    )
    if (
        lifecycle is None
        or lifecycle.snapshot.state
        not in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
        or lifecycle.snapshot.secret_reference is None
        or lifecycle.snapshot.secret_reference.secret_id != expected_secret
        or lifecycle.snapshot.authority_reference
        != f"account:{value.account_id}:role:{value.role_arn}"
        or lifecycle.snapshot.selected_scope_ids != expected_scope
    ):
        raise PermissionError("AWS authority differs from reviewed lifecycle")
    return value


def current_aws_authority_v1(
    connect: ConnectionFactory, value: AwsInstallationV1
) -> TrustedBoundedSourceAuthorityV1:
    installed = value.acquisition_installation()
    with connect() as c:
        row = c.execute(
            """SELECT native.installation_generation,native.authority_digest,native.credential_reference,
            native.enabled,native.paused,latest.installation_generation,latest.snapshot
            FROM connector_runtime.ingestion_installations native JOIN LATERAL (
              SELECT installation_generation,snapshot FROM connector_runtime.source_connection_snapshots
              WHERE tenant_id=native.tenant_id AND connector_installation_id=native.connector_installation_id
              ORDER BY installation_generation DESC LIMIT 1) latest ON true
            WHERE native.tenant_id=%s AND native.source_instance_id=%s AND native.connector_installation_id=%s
              AND native.source_type='aws'""",
            (value.tenant_id, value.source_instance_id, value.connector_installation_id),
        ).fetchone()
    scopes = tuple(
        sorted(
            [f"region:{r}" for r in value.selected_regions]
            + [f"type:{t}" for t in value.selected_resource_types]
        )
    )
    if (
        not value.enabled
        or row is None
        or row[:6]
        != (
            value.installation_generation,
            authority_digest(value),
            installed.credential_reference,
            True,
            False,
            value.installation_generation,
        )
        or row[6].get("state") not in {"active", "healthy"}
        or row[6].get("authority_reference") != f"account:{value.account_id}:role:{value.role_arn}"
        or tuple(row[6].get("selected_scope_ids", ())) != scopes
    ):
        raise PermissionError("AWS authority differs from current acquisition grant")
    return trusted_aws_authority_v1(value)


def validate_aws_snapshot_v1(value: AwsInstallationV1, envelope: NormalizedEnvelopeV1) -> str:
    if (
        not isinstance(envelope.root, EvidenceSnapshotEnvelopeV1)
        or envelope.producer_versions.normalizer_version != "aws-evidence-v2"
    ):
        raise PermissionError("AWS requires an accepted observation snapshot")
    descriptor = SourceDescriptor(
        tenant_id=value.tenant_id,
        source_instance_id=value.source_instance_id,
        source_type="aws",
        descriptor_version=1,
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        semantic_role="AWS observed resource",
        authority_notes="reviewed native grant",
        freshness_notes="acquisition observation",
    )
    adapted = adapt_bounded_source_snapshot_v1(
        envelope, authority=trusted_aws_authority_v1(value), active_descriptor=descriptor
    )
    payload = envelope.root.payload
    arn = payload.primary_object_claim.reference_value
    if (
        not isinstance(adapted, AdaptedEvidenceCommandV1)
        or arn != dict(payload.attributes).get("aws_resource_arn")
        or payload.source_locator != arn
        or payload.source_item_key != f"aws:tagged-resource:{arn}"
    ):
        raise PermissionError("AWS snapshot primary/access contract differs")
    return arn


def aws_primary_registration_v1(lease: GroundingWorkLease) -> RegisterObjectRequest:
    claim = SourceGroundedPrimaryObjectClaimV1.model_validate(
        lease.primary_object_claim, strict=True
    )
    if (
        (claim.reference_namespace, claim.object_kind, claim.relationship)
        != ("aws.resource.arn", "other", "resource_is_aws_tagged_resource")
        or claim.reference_value != lease.captured_primary_reference
        or not claim.reference_value.startswith("arn:aws:")
    ):
        raise ValueError("AWS intrinsic primary claim differs from accepted custody")
    return RegisterObjectRequest(
        tenant_id=TenantId(lease.tenant_id),
        kind=ObjectKind.OTHER,
        canonical_name="AWS resource "
        + hashlib.sha256(claim.reference_value.encode()).hexdigest()[:16],
        source_reference=SourceReferenceInput(
            source_instance_id=SourceInstanceId(lease.source_instance_id),
            namespace=claim.reference_namespace,
            value=claim.reference_value,
        ),
    )


class AwsSourceAuthorizationProjectorV1:
    """Project accepted native AWS snapshots into the existing authorization heads."""

    def __init__(
        self, connect: ConnectionFactory, load_authority: Callable[[], AwsInstallationV1 | None]
    ) -> None:
        self._connect = connect
        self._load = load_authority

    def observe(self, envelope: NormalizedEnvelopeV1, authority: Any) -> None:
        from contextlib import nullcontext
        from datetime import UTC

        from fyralis.app.authorization import (
            AuthorizationCoordinator,
            InstallationAuthorizationV1,
            ItemLifecycleAuthorizationV1,
            PrimaryLifecycleAuthorizationV1,
            ScopeAuthorizationV1,
        )

        installation = self._load()
        if (
            installation is None
            or current_aws_authority_v1(self._connect, installation) != authority
        ):
            raise PermissionError("AWS snapshot is not current reviewed authority")
        reference = validate_aws_snapshot_v1(installation, envelope)
        root = envelope.root
        assert isinstance(root, EvidenceSnapshotEnvelopeV1)
        namespace = root.payload.primary_object_claim.reference_namespace
        key = installation.tenant_id, installation.source_instance_id
        captured = root.normalized_at.astimezone(UTC)
        version = int(captured.timestamp()) * 1_000_000 + captured.microsecond + 1
        with self._connect() as connection, connection.transaction():
            connection.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                (
                    f"authorization-head:ingestion.installation_authorization_heads:{key[0]}:{key[1]}",
                ),
            )
            if (
                self._load() != installation
                or current_aws_authority_v1(self._connect, installation) != authority
            ):
                raise PermissionError("AWS current authority changed during projection")
            previous = connection.execute(
                "SELECT connector_installation_id,installation_generation,authority_version "
                "FROM ingestion.installation_authorization_heads "
                "WHERE tenant_id=%s AND source_instance_id=%s",
                key,
            ).fetchone()
            if previous is not None and (
                previous[0] != installation.connector_installation_id
                or previous[1] > installation.installation_generation
            ):
                raise PermissionError("AWS predecessor cannot replace current authorization")
            successor = previous is not None and previous[1] < installation.installation_generation
            coordinator = AuthorizationCoordinator(lambda: nullcontext(connection))
            common: dict[str, Any] = dict(
                tenant_id=installation.tenant_id, source_instance_id=installation.source_instance_id
            )
            if previous is None or successor:
                install_version = max(version, 0 if previous is None else previous[2] + 1)
                coordinator.record_installation(
                    InstallationAuthorizationV1(
                        **common,
                        connector_installation_id=installation.connector_installation_id,
                        installation_generation=installation.installation_generation,
                        authority_version=install_version,
                        active=True,
                    )
                )
            # A provider re-read may attest the same item in a reviewed successor; it must
            # never clear a newer or explicitly denied head in the current generation.
            scopes: tuple[tuple[Literal["installation", "primary", "item"], str, str], ...] = (
                (
                    "installation",
                    "connector.installation.id",
                    installation.connector_installation_id,
                ),
                ("primary", namespace, reference),
                ("item", "source.item.key", root.payload.source_item_key),
            )
            for kind, ns, value in scopes:
                old = connection.execute(
                    "SELECT authority_version,access_state,installation_generation "
                    "FROM ingestion.scope_authorization_heads WHERE tenant_id=%s AND "
                    "source_instance_id=%s AND scope_kind=%s AND reference_namespace=%s "
                    "AND reference_value=%s",
                    (*key, kind, ns, value),
                ).fetchone()
                if old is not None and (
                    old[0] >= version
                    or (
                        old[1] != "allowed"
                        and old[2] in {None, installation.installation_generation}
                    )
                ):
                    continue
                coordinator.record_scope_access(
                    ScopeAuthorizationV1(
                        **common,
                        scope_kind=kind,
                        reference_namespace=ns,
                        reference_value=value,
                        authority_version=version,
                        access_state="allowed",
                        required_compartments=installation.required_compartments,
                        installation_generation=installation.installation_generation,
                    )
                )
            primary = connection.execute(
                "SELECT authority_version,lifecycle_state FROM ingestion.primary_lifecycle_heads "
                "WHERE tenant_id=%s AND source_instance_id=%s AND reference_namespace=%s "
                "AND reference_value=%s",
                (*key, namespace, reference),
            ).fetchone()
            if primary is None:
                coordinator.record_primary_lifecycle(
                    PrimaryLifecycleAuthorizationV1(
                        **common,
                        reference_namespace=namespace,
                        reference_value=reference,
                        authority_version=version,
                        lifecycle_state="active",
                    )
                )
            # No absence, omitted resource is a removal assertion.
            lifecycle = connection.execute(
                "SELECT authority_version,lifecycle_state FROM ingestion.item_lifecycle_heads "
                "WHERE tenant_id=%s AND source_instance_id=%s AND source_item_key=%s",
                (*key, root.payload.source_item_key),
            ).fetchone()
            if lifecycle is None or (lifecycle[0] < version and lifecycle[1] == "active"):
                coordinator.record_item_lifecycle(
                    ItemLifecycleAuthorizationV1(
                        **common,
                        source_item_key=root.payload.source_item_key,
                        authority_version=version,
                        lifecycle_state="active",
                    )
                )
            if (
                self._load() != installation
                or current_aws_authority_v1(self._connect, installation) != authority
            ):
                raise PermissionError("AWS current authority changed during projection")
