"""Current native jobs/profile authority; no recruiting or employment-history claims."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from psycopg import Connection

from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.connectors.ashby.native import (
    AshbyAuthorityV1,
    trusted_ashby_authority_v1,
)
from fyralis.connectors.ashby.native import (
    authority_digest as ashby_digest,
)
from fyralis.connectors.hibob.native import (
    HiBobInstallationV1,
    hibob_reviewed_scope_ids_v1,
    trusted_hibob_authority_v1,
)
from fyralis.connectors.hibob.native import (
    authority_digest as hibob_digest,
)
from fyralis.foundation import SourceInstanceId, TenantId
from fyralis.ingestion import (
    EvidenceSnapshotEnvelopeV1,
    NormalizedEnvelopeV1,
    TrustedBoundedSourceAuthorityV1,
)
from fyralis.objects import ObjectKind, RegisterObjectRequest, SourceReferenceInput

if TYPE_CHECKING:
    from fyralis.app.grounding import GroundingWorkLease
    from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
    from fyralis.app.source_onboarding_machine_runtime import (
        AshbySourceOnboardingRuntimeConfigV1,
        HiBobSourceOnboardingRuntimeConfigV1,
    )

type HRConfigurationV1 = AshbyAuthorityV1 | HiBobInstallationV1
ConnectionFactory = Callable[[], Connection[Any]]


def _source(installation: HRConfigurationV1) -> str:
    return "ashby" if isinstance(installation, AshbyAuthorityV1) else "hibob"


def _reference(installation: HRConfigurationV1) -> str:
    if isinstance(installation, AshbyAuthorityV1):
        return f"organization:{installation.organization_id}"
    return f"company:{installation.company_id}:service-user:{installation.service_user_id}"


def _scopes(installation: HRConfigurationV1) -> tuple[str, ...]:
    return (
        ("jobs:read",)
        if isinstance(installation, AshbyAuthorityV1)
        else hibob_reviewed_scope_ids_v1(installation)
    )


def _trusted(installation: HRConfigurationV1) -> TrustedBoundedSourceAuthorityV1:
    return (
        trusted_ashby_authority_v1(installation)
        if isinstance(installation, AshbyAuthorityV1)
        else trusted_hibob_authority_v1(installation)
    )


def _digest(installation: HRConfigurationV1) -> str:
    return (
        ashby_digest(installation)
        if isinstance(installation, AshbyAuthorityV1)
        else hibob_digest(installation)
    )


def load_current_hr_configuration_v1(
    configuration: AshbySourceOnboardingRuntimeConfigV1 | HiBobSourceOnboardingRuntimeConfigV1,
    *,
    store: PostgresSourceConnectionStoreV1,
    tenant_id: str,
) -> HRConfigurationV1 | None:
    """Read the exact protected reviewed pair for the latest lifecycle generation."""
    from fyralis.app.source_onboarding_machine_successor import machine_runtime_generation_v1

    generation = store.latest_generation(
        connector_installation_id=configuration.connector_installation_id,
        minimum_generation=configuration.installation_generation,
    )
    lifecycle = store.load(
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=generation,
    )
    if lifecycle is None or lifecycle.snapshot.state not in {
        SourceConnectionStateV1.ACTIVE,
        SourceConnectionStateV1.HEALTHY,
    }:
        return None
    selected = machine_runtime_generation_v1(configuration, generation)
    _, disabled_path, enabled_path, _ = selected.artifact_paths()
    model = AshbyAuthorityV1 if configuration.source_key == "ashby" else HiBobInstallationV1

    def read(path: Path) -> HRConfigurationV1 | None:
        if not path.is_absolute() or path.is_symlink():
            raise PermissionError("HR reviewed artifact is not protected")
        if not path.exists():
            return None
        if not path.is_file() or path.stat().st_mode & 0o077 or path.stat().st_size > 1_048_576:
            raise PermissionError("HR reviewed artifact is not protected")
        try:
            return model.model_validate_json(path.read_bytes(), strict=True)
        except (OSError, ValueError) as error:
            raise PermissionError("HR reviewed artifact is malformed") from error

    artifact, approved = read(enabled_path), read(disabled_path)
    target = configuration.target()
    secret = f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
    credential = (
        secret if configuration.source_key == "ashby" else configuration.native_credential_reference
    )
    if (
        artifact is None
        or approved is None
        or approved.enabled
        or not artifact.enabled
        or approved.model_copy(update={"enabled": True}) != artifact
        or artifact.tenant_id != tenant_id
        or artifact.source_instance_id != configuration.source_instance_id
        or artifact.connector_installation_id != configuration.connector_installation_id
        or artifact.installation_generation != generation
        or artifact.required_compartments != configuration.required_compartments
        or artifact.credential_reference != credential
        or lifecycle.snapshot.secret_reference is None
        or lifecycle.snapshot.secret_reference.secret_id != secret
        or lifecycle.snapshot.authority_reference != _reference(artifact)
        or lifecycle.snapshot.selected_scope_ids != _scopes(artifact)
    ):
        raise PermissionError(
            "HR activation differs from current reviewed authority; reconnect and review"
        )
    return artifact


def current_hr_authority_v1(
    connect: ConnectionFactory, installation: HRConfigurationV1
) -> TrustedBoundedSourceAuthorityV1:
    """Revalidate latest durable native and lifecycle approval on every use."""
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
                  AND native.connector_installation_id=%s AND native.source_type=%s""",
            (
                installation.tenant_id,
                installation.source_instance_id,
                installation.connector_installation_id,
                _source(installation),
            ),
        ).fetchone()
    if (
        not installation.enabled
        or row is None
        or row[:5]
        != (
            installation.installation_generation,
            _digest(installation),
            True,
            False,
            installation.installation_generation,
        )
        or row[5].get("state") not in {"active", "healthy"}
        or row[5].get("authority_reference") != _reference(installation)
        or tuple(row[5].get("selected_scope_ids", ())) != _scopes(installation)
    ):
        raise PermissionError("HR authority lacks exact current native approval")
    return _trusted(installation)


def validate_hr_snapshot_v1(installation: HRConfigurationV1, envelope: NormalizedEnvelopeV1) -> str:
    """The smallest semantic gate before projecting any current access."""
    trusted = _trusted(installation)
    root = envelope.root
    source = _source(installation)
    if (
        not installation.enabled
        or not isinstance(root, EvidenceSnapshotEnvelopeV1)
        or envelope.authority_assertion.model_dump()
        != trusted.installation.model_dump(exclude={"active"})
    ):
        raise PermissionError("HR snapshot differs from current authority")
    payload = root.payload
    claim = payload.primary_object_claim
    attributes = dict(payload.attributes)
    relationship = (
        "document_is_ashby_job_record"
        if source == "ashby"
        else "document_is_hibob_employee_profile"
    )
    namespace = "ashby.job.id" if source == "ashby" else "hibob.employee.id"
    locator = "job" if source == "ashby" else "employee"
    if (
        claim.reference_namespace != namespace
        or claim.object_kind != "document"
        or claim.relationship != relationship
        or claim.reference_value != payload.source_item_key
        or payload.source_locator != f"{source}:{locator}:{payload.source_item_key}"
        or payload.access_assertion.tenant_id != installation.tenant_id
        or payload.access_assertion.required_compartments != installation.required_compartments
        or attributes.get(f"{source}_authority_digest") != trusted.authority_digest
        or (
            isinstance(installation, HiBobInstallationV1)
            and (
                claim.reference_value not in installation.selected_employee_ids
                or attributes.get("hibob_company_id") != str(installation.company_id)
            )
        )
        or (
            isinstance(installation, AshbyAuthorityV1)
            and attributes.get("ashby_organization_id") != installation.organization_id
        )
    ):
        raise PermissionError("HR snapshot primary/access contract differs")
    return claim.reference_value


def hr_primary_registration_v1(lease: GroundingWorkLease) -> RegisterObjectRequest:
    """Provision only the exact intrinsic provider record from accepted custody."""
    from fyralis.ingestion import SourceGroundedPrimaryObjectClaimV1

    claim = SourceGroundedPrimaryObjectClaimV1.model_validate(
        lease.primary_object_claim, strict=True
    )
    if (
        claim.object_kind != "document"
        or claim.reference_value != lease.captured_primary_reference
        or (claim.reference_namespace, claim.relationship)
        not in {
            ("ashby.job.id", "document_is_ashby_job_record"),
            ("hibob.employee.id", "document_is_hibob_employee_profile"),
        }
    ):
        raise ValueError("HR intrinsic primary claim differs from accepted custody")
    label = "Ashby job" if claim.reference_namespace == "ashby.job.id" else "HiBob employee profile"
    return RegisterObjectRequest(
        tenant_id=TenantId(lease.tenant_id),
        kind=ObjectKind.DOCUMENT,
        canonical_name=f"{label} {claim.reference_value}",
        source_reference=SourceReferenceInput(
            source_instance_id=SourceInstanceId(lease.source_instance_id),
            namespace=claim.reference_namespace,
            value=claim.reference_value,
        ),
    )


class HRSourceAuthorizationProjectorV1:
    """Project accepted native HR snapshots into the existing authorization heads."""

    def __init__(
        self, connect: ConnectionFactory, load_authority: Callable[[], HRConfigurationV1 | None]
    ) -> None:
        self._connect = connect
        self._load = load_authority

    def observe(
        self, envelope: NormalizedEnvelopeV1, authority: Any
    ) -> None:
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
            or current_hr_authority_v1(self._connect, installation) != authority
        ):
            raise PermissionError("HR snapshot is not current reviewed authority")
        reference = validate_hr_snapshot_v1(installation, envelope)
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
                or current_hr_authority_v1(self._connect, installation) != authority
            ):
                raise PermissionError("HR current authority changed during projection")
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
                raise PermissionError("HR predecessor cannot replace current authorization")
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
            # No absence, closed job, or omitted employee is a removal assertion.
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
                or current_hr_authority_v1(self._connect, installation) != authority
            ):
                raise PermissionError("HR current authority changed during projection")
