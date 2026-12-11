"""Source-owned Figma file authority over existing native and authorization stores."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import nullcontext
from datetime import UTC
from pathlib import Path
from typing import TYPE_CHECKING, Any

from psycopg import Connection
from pydantic import ValidationError

from fyralis.app.authorization import (
    AuthorizationCoordinator,
    InstallationAuthorizationV1,
    ItemLifecycleAuthorizationV1,
    PrimaryLifecycleAuthorizationV1,
    ScopeAuthorizationV1,
)
from fyralis.connectors import FigmaAuthorityV1
from fyralis.connectors import figma_authority_digest as authority_digest
from fyralis.ingestion import (
    EvidenceSnapshotEnvelopeV1,
    NormalizedEnvelopeV1,
    TrustedBoundedSourceAuthorityV1,
)

if TYPE_CHECKING:
    from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
    from fyralis.app.source_onboarding_machine_runtime import FigmaSourceOnboardingRuntimeConfigV1

ConnectionFactory = Callable[[], Connection[Any]]
CurrentApprovedFigmaAuthorityV1 = Callable[[], FigmaAuthorityV1 | None]


def _load_figma_artifact(path: Path) -> FigmaAuthorityV1 | None:
    try:
        if not path.is_absolute() or path.is_symlink():
            raise PermissionError("Figma activation artifact is unavailable")
        if not path.exists():
            return None
        if not path.is_file():
            raise PermissionError("Figma activation artifact is unavailable")
        metadata = path.stat()
        if metadata.st_mode & 0o077 or metadata.st_size > 1_048_576:
            raise PermissionError("Figma activation artifact is not protected")
        return FigmaAuthorityV1.model_validate_json(path.read_bytes(), strict=True)
    except PermissionError:
        raise
    except (OSError, ValidationError) as error:
        raise PermissionError("Figma activation artifact is unreadable or malformed") from error


def load_current_figma_configuration_v1(
    configuration: FigmaSourceOnboardingRuntimeConfigV1,
    *,
    store: PostgresSourceConnectionStoreV1,
    tenant_id: str,
) -> FigmaAuthorityV1 | None:
    """Use the existing Figma artifact producer, with latest native generation fencing."""
    from fyralis.app.source_connection_lifecycle import (
        SourceConnectionStateV1,
        SourceSecretReferenceV1,
    )

    generation = store.latest_generation(
        connector_installation_id=configuration.connector_installation_id,
        minimum_generation=configuration.installation_generation,
    )
    selected = (
        configuration
        if generation == configuration.installation_generation
        else (
            configuration.model_copy(
                update={
                    "installation_generation": generation,
                    "artifact_directory": configuration.artifact_directory
                    / f"generation-{generation}",
                }
            )
        )
    )
    _, approved_path, enabled_path, _ = selected.artifact_paths()
    artifact = _load_figma_artifact(enabled_path)
    if artifact is None:
        return None
    approved = _load_figma_artifact(approved_path)
    if (
        artifact.tenant_id != tenant_id
        or artifact.source_instance_id != configuration.source_instance_id
        or artifact.connector_installation_id != configuration.connector_installation_id
        or artifact.installation_generation != generation
        or artifact.required_compartments != configuration.required_compartments
        or not artifact.enabled
        or approved is None
        or approved.enabled
        or approved.model_copy(update={"enabled": True}) != artifact
    ):
        raise PermissionError("Figma activation differs from current reviewed authority")
    lifecycle = store.load(
        connector_installation_id=artifact.connector_installation_id,
        installation_generation=generation,
    )
    if lifecycle is None or lifecycle.snapshot.state not in {
        SourceConnectionStateV1.ACTIVE,
        SourceConnectionStateV1.HEALTHY,
    }:
        return None
    target = configuration.target()
    reference = SourceSecretReferenceV1(
        secret_id=f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
    )
    if (
        lifecycle.snapshot.authority_reference != f"organization:{artifact.organization_id}"
        or set(lifecycle.snapshot.selected_scope_ids)
        != (
            {f"file:{key}" for key in artifact.file_keys}
            | {f"project:{key}" for key in artifact.project_ids}
        )
        or lifecycle.snapshot.secret_reference != reference
        or artifact.credential_reference != reference.secret_id
        or (
            artifact.webhook_ids
            and artifact.webhook_passcode_reference
            != (
                f"secret://kubernetes/{configuration.webhook_target().namespace}/"
                f"{configuration.webhook_target().secret_name}/"
                f"{configuration.webhook_target().secret_key}"
            )
        )
    ):
        raise PermissionError("Figma reviewed artifact differs from active native approval")
    return artifact


def load_current_prepared_figma_configuration_v1(
    configuration: FigmaSourceOnboardingRuntimeConfigV1,
    *,
    store: PostgresSourceConnectionStoreV1,
    tenant_id: str,
) -> FigmaAuthorityV1 | None:
    """Allow provider setup PING only for the latest reviewed disabled native selection."""
    from fyralis.app.source_connection_lifecycle import (
        SourceConnectionStateV1,
        SourceSecretReferenceV1,
    )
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
        SourceConnectionStateV1.SCOPE_SELECTED,
        SourceConnectionStateV1.CANARY_PASSED,
        SourceConnectionStateV1.READY,
    }:
        return None
    selected = machine_runtime_generation_v1(configuration, generation)
    _, approved_path, _, _ = selected.artifact_paths()
    artifact = _load_figma_artifact(approved_path)
    if artifact is None:
        return None
    target, webhook_target = selected.target(), selected.webhook_target()
    secret = SourceSecretReferenceV1(
        secret_id=f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
    )
    webhook_reference = (
        f"secret://kubernetes/{webhook_target.namespace}/{webhook_target.secret_name}/"
        f"{webhook_target.secret_key}"
    )
    if (
        artifact.enabled
        or artifact.tenant_id != tenant_id
        or artifact.source_instance_id != selected.source_instance_id
        or artifact.connector_installation_id != selected.connector_installation_id
        or artifact.installation_generation != generation
        or artifact.required_compartments != selected.required_compartments
        or artifact.credential_reference != secret.secret_id
        or lifecycle.snapshot.secret_reference != secret
        or lifecycle.snapshot.authority_reference != f"organization:{artifact.organization_id}"
        or set(lifecycle.snapshot.selected_scope_ids)
        != (
            {f"file:{key}" for key in artifact.file_keys}
            | {f"project:{key}" for key in artifact.project_ids}
        )
    ):
        raise PermissionError(
            "Figma prepared webhook differs from current reviewed native selection"
        )
    if not artifact.webhook_ids:
        return None  # The explicit local polling profile has no provider setup challenge.
    if artifact.webhook_passcode_reference != webhook_reference:
        raise PermissionError("Figma prepared webhook passcode differs from its configured target")
    return artifact


def _assert_current_figma_installation(
    connect: ConnectionFactory, installation: FigmaAuthorityV1
) -> None:
    """Check the injected approved configuration against exact durable native approval."""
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
                  AND native.connector_installation_id=%s AND native.source_type='figma'""",
            (
                installation.tenant_id,
                installation.source_instance_id,
                installation.connector_installation_id,
            ),
        ).fetchone()
    if (
        not installation.enabled
        or row is None
        or row[:5]
        != (
            installation.installation_generation,
            authority_digest(installation),
            True,
            False,
            installation.installation_generation,
        )
        or row[5].get("state") not in {"active", "healthy"}
        or row[5].get("authority_reference") != f"organization:{installation.organization_id}"
        or set(row[5].get("selected_scope_ids", ()))
        != (
            {f"file:{file}" for file in installation.file_keys}
            | {f"project:{folder}" for folder in installation.project_ids}
        )
    ):
        raise PermissionError("Figma authority lacks exact current native approval")


def current_figma_authority_v1(
    connect: ConnectionFactory, installation: FigmaAuthorityV1
) -> TrustedBoundedSourceAuthorityV1:
    """Read exact current explicit roots and normalized custodied folder membership."""
    _assert_current_figma_installation(connect, installation)
    files = set(installation.file_keys)
    with connect() as connection:
        for folder in installation.project_ids:
            row = connection.execute(
                """SELECT inventory.file_keys
                   FROM connector_runtime.figma_folder_inventory_heads inventory
                   JOIN LATERAL (
                       SELECT capture_id,page_digest,cursor_version_before FROM
                           connector_runtime.raw_capture_attempts attempt
                       WHERE attempt.tenant_id=inventory.tenant_id
                         AND attempt.source_instance_id=inventory.source_instance_id
                         AND attempt.connector_installation_id=inventory.connector_installation_id
                         AND attempt.installation_generation=inventory.installation_generation
                         AND attempt.resource_id=inventory.folder_id AND attempt.lane='live'
                         AND attempt.status='complete' AND attempt.cycle_complete
                         AND attempt.receipt_payload IS NOT NULL
                       ORDER BY cursor_version_before DESC LIMIT 1
                   ) latest ON latest.capture_id=inventory.capture_id
                     AND latest.page_digest=inventory.raw_digest
                     AND latest.cursor_version_before=inventory.cursor_version
                   WHERE inventory.tenant_id=%s AND inventory.source_instance_id=%s
                     AND inventory.connector_installation_id=%s
                     AND inventory.installation_generation=%s
                     AND inventory.folder_id=%s AND inventory.authority_digest=%s""",
                (
                    installation.tenant_id,
                    installation.source_instance_id,
                    installation.connector_installation_id,
                    installation.installation_generation,
                    folder,
                    authority_digest(installation),
                ),
            ).fetchone()
            if row is None:
                raise PermissionError(
                    "Figma current folder inventory is pending; "
                    "replay its custodied normalized control"
                )
            files.update(row[0])
    # Empty current folder inventory is an authoritative removal, not missing authority.
    # The historical V1 construction helper continues rejecting a caller-supplied empty scope.
    from fyralis.ingestion import TrustedSourceAuthorityV1

    return TrustedBoundedSourceAuthorityV1(
        installation=TrustedSourceAuthorityV1(
            active=True,
            tenant_id=installation.tenant_id,
            source_instance_id=installation.source_instance_id,
            connector_installation_id=installation.connector_installation_id,
            installation_generation=installation.installation_generation,
            source_type="figma",
        ),
        authority_digest=authority_digest(installation),
        required_compartments=installation.required_compartments,
        allowed_primary_references=tuple(sorted(files)),
        scope_attributes=(("figma_organization_id", installation.organization_id),),
    )


class FigmaAuthorizationProjector:
    def __init__(
        self, connect: ConnectionFactory, load_authority: CurrentApprovedFigmaAuthorityV1
    ) -> None:
        self._connect = connect
        self._load = load_authority

    def prepare_current_authority(self, installation: FigmaAuthorityV1) -> None:
        trusted = current_figma_authority_v1(self._connect, installation)
        key = installation.tenant_id, installation.source_instance_id
        with self._connect() as connection, connection.transaction():
            connection.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                (
                    f"authorization-head:ingestion.installation_authorization_heads:{key[0]}:{key[1]}",
                ),
            )
            current = connection.execute(
                "SELECT connector_installation_id,installation_generation,authority_version "
                "FROM ingestion.installation_authorization_heads WHERE tenant_id=%s AND "
                "source_instance_id=%s",
                key,
            ).fetchone()
            if current is not None and (
                current[0] != installation.connector_installation_id
                or current[1] > installation.installation_generation
            ):
                raise PermissionError("Figma predecessor cannot replace current authorization")
            successor = current is not None and current[1] < installation.installation_generation
            versions = connection.execute(
                "SELECT authority_version FROM ingestion.scope_authorization_heads WHERE "
                "tenant_id=%s AND source_instance_id=%s "
                "UNION ALL SELECT authority_version FROM "
                "ingestion.primary_lifecycle_heads WHERE tenant_id=%s AND source_instance_id=%s",
                (*key, *key),
            ).fetchall()
            version = (
                max(
                    installation.installation_generation - 1,
                    0 if current is None else current[2],
                    *(row[0] for row in versions),
                )
                + 1
            )
            coordinator = AuthorizationCoordinator(lambda: nullcontext(connection))
            known_states = {
                r[0]: r[1]
                for r in connection.execute(
                    "SELECT reference_value,lifecycle_state "
                    "FROM ingestion.primary_lifecycle_heads WHERE "
                    "tenant_id=%s AND source_instance_id=%s AND "
                    "reference_namespace='figma.file.key'",
                    key,
                ).fetchall()
            }
            known = set(known_states)
            common: dict[str, Any] = dict(
                tenant_id=installation.tenant_id, source_instance_id=installation.source_instance_id
            )
            for file in sorted(known | set(trusted.allowed_primary_references)):
                allowed = file in trusted.allowed_primary_references
                if (
                    successor
                    or file not in known
                    or (not allowed and known_states[file] != "removed")
                ):
                    coordinator.record_primary_lifecycle(
                        PrimaryLifecycleAuthorizationV1(
                            **common,
                            reference_namespace="figma.file.key",
                            reference_value=file,
                            authority_version=version,
                            lifecycle_state="active" if allowed else "removed",
                        )
                    )
                scope = connection.execute(
                    "SELECT access_state FROM ingestion.scope_authorization_heads WHERE "
                    "tenant_id=%s AND source_instance_id=%s AND scope_kind='primary' AND "
                    "reference_namespace='figma.file.key' AND reference_value=%s",
                    (*key, file),
                ).fetchone()
                if successor or scope is None or (not allowed and scope[0] != "revoked"):
                    coordinator.record_scope_access(
                        ScopeAuthorizationV1(
                            **common,
                            scope_kind="primary",
                            reference_namespace="figma.file.key",
                            reference_value=file,
                            authority_version=version,
                            access_state="allowed" if allowed else "revoked",
                            required_compartments=installation.required_compartments
                            if allowed
                            else frozenset(),
                            installation_generation=installation.installation_generation,
                        )
                    )
            scope = connection.execute(
                "SELECT 1 FROM ingestion.scope_authorization_heads WHERE tenant_id=%s "
                "AND source_instance_id=%s AND scope_kind='installation' AND "
                "reference_namespace='connector.installation.id' AND reference_value=%s",
                (*key, installation.connector_installation_id),
            ).fetchone()
            if successor or scope is None:
                coordinator.record_scope_access(
                    ScopeAuthorizationV1(
                        **common,
                        scope_kind="installation",
                        reference_namespace="connector.installation.id",
                        required_compartments=installation.required_compartments,
                        reference_value=installation.connector_installation_id,
                        authority_version=version,
                        access_state="allowed",
                        installation_generation=installation.installation_generation,
                    )
                )
            if successor or current is None:
                coordinator.record_installation(
                    InstallationAuthorizationV1(
                        **common,
                        connector_installation_id=installation.connector_installation_id,
                        installation_generation=installation.installation_generation,
                        authority_version=version,
                        active=True,
                    )
                )
            if current_figma_authority_v1(self._connect, installation) != trusted:
                raise PermissionError("Figma authority changed during projection")

    def observe(
        self, envelope: NormalizedEnvelopeV1, authority: TrustedBoundedSourceAuthorityV1
    ) -> None:
        installation = self._load()
        if (
            installation is None
            or current_figma_authority_v1(self._connect, installation) != authority
        ):
            raise PermissionError("Figma snapshot is not current approved authority")
        if envelope.authority_assertion.model_dump() != authority.installation.model_dump(
            exclude={"active"}
        ):
            raise PermissionError("Figma snapshot authority differs")
        root = envelope.root
        if not isinstance(root, EvidenceSnapshotEnvelopeV1):
            raise TypeError("Figma authority supports only current file snapshots")
        payload = root.payload
        claim = payload.primary_object_claim
        file = claim.reference_value
        file_key = f"figma:file:{file}"
        if (
            file not in authority.allowed_primary_references
            or claim.reference_namespace != "figma.file.key"
            or claim.object_kind != "document"
            or payload.source_item_key != file_key
            or claim.relationship != "document_is_figma_file"
            or payload.author_locator is not None
            or payload.access_assertion.tenant_id != installation.tenant_id
            or payload.access_assertion.required_compartments != installation.required_compartments
        ):
            raise PermissionError("Figma snapshot file/access/unknown-author contract differs")
        self.prepare_current_authority(installation)
        observed = root.normalized_at.astimezone(UTC)
        version = int(observed.timestamp()) * 1_000_000 + observed.microsecond + 1
        with self._connect() as connection:
            old = connection.execute(
                "SELECT authority_version,access_state,installation_generation FROM "
                "ingestion.scope_authorization_heads WHERE tenant_id=%s AND "
                "source_instance_id=%s AND scope_kind='item' AND "
                "reference_namespace='source.item.key' AND reference_value=%s",
                (installation.tenant_id, installation.source_instance_id, payload.source_item_key),
            ).fetchone()
            lifecycle = connection.execute(
                "SELECT authority_version,lifecycle_state FROM ingestion.item_lifecycle_heads "
                "WHERE tenant_id=%s AND source_instance_id=%s AND source_item_key=%s",
                (installation.tenant_id, installation.source_instance_id, payload.source_item_key),
            ).fetchone()
        if lifecycle is not None and (
            lifecycle[0] >= version
            or (
                lifecycle[1] != "active"
                and (old is None or old[2] in {None, installation.installation_generation})
            )
        ):
            return
        if old is not None and (
            old[0] >= version
            or (old[1] != "allowed" and old[2] in {None, installation.installation_generation})
        ):
            return
        AuthorizationCoordinator(self._connect).record_item_snapshot(
            ScopeAuthorizationV1(
                tenant_id=installation.tenant_id,
                source_instance_id=installation.source_instance_id,
                scope_kind="item",
                reference_namespace="source.item.key",
                reference_value=payload.source_item_key,
                authority_version=version,
                access_state="allowed",
                required_compartments=installation.required_compartments,
                installation_generation=installation.installation_generation,
            ),
            ItemLifecycleAuthorizationV1(
                tenant_id=installation.tenant_id,
                source_instance_id=installation.source_instance_id,
                source_item_key=payload.source_item_key,
                authority_version=version,
                lifecycle_state="active",
            ),
        )
