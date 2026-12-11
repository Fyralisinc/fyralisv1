"""Source-owned Miro board authority over the existing native and authorization stores."""

from collections.abc import Callable
from contextlib import nullcontext
from datetime import UTC
from typing import Any

from psycopg import Connection

from fyralis.app.authorization import (
    AuthorizationCoordinator,
    InstallationAuthorizationV1,
    ItemLifecycleAuthorizationV1,
    PrimaryLifecycleAuthorizationV1,
    ScopeAuthorizationV1,
)
from fyralis.connectors import (
    MiroInstallationV1,
    trusted_miro_authority_v1,
)
from fyralis.connectors import (
    miro_authority_digest as authority_digest,
)
from fyralis.ingestion import (
    EvidenceSnapshotEnvelopeV1,
    NormalizedEnvelopeV1,
    TrustedBoundedSourceAuthorityV1,
)

ConnectionFactory = Callable[[], Connection[Any]]
CurrentApprovedMiroInstallationV1 = Callable[[], MiroInstallationV1 | None]


def current_miro_authority_v1(
    connect: ConnectionFactory, installation: MiroInstallationV1
) -> TrustedBoundedSourceAuthorityV1:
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
                  AND native.connector_installation_id=%s AND native.source_type='miro'""",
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
        or row[5].get("authority_reference")
        != f"team:{installation.team_id}:user:{installation.user_id}"
        or set(row[5].get("selected_scope_ids", ()))
        != {f"board:{board}" for board in installation.selected_board_ids}
    ):
        raise PermissionError("Miro authority lacks exact current native approval")
    return trusted_miro_authority_v1(installation)


class MiroAuthorizationProjector:
    def __init__(
        self, connect: ConnectionFactory, load_authority: CurrentApprovedMiroInstallationV1
    ) -> None:
        self._connect = connect
        self._load = load_authority

    def prepare_current_authority(self, installation: MiroInstallationV1) -> None:
        trusted = current_miro_authority_v1(self._connect, installation)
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
                raise PermissionError("Miro predecessor cannot replace current authorization")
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
            known = {
                r[0]
                for r in connection.execute(
                    "SELECT reference_value FROM ingestion.primary_lifecycle_heads WHERE "
                    "tenant_id=%s AND source_instance_id=%s AND "
                    "reference_namespace='miro.board.id'",
                    key,
                ).fetchall()
            }
            common: dict[str, Any] = dict(
                tenant_id=installation.tenant_id, source_instance_id=installation.source_instance_id
            )
            for board in sorted(known | set(installation.selected_board_ids)):
                allowed = board in installation.selected_board_ids
                if successor or board not in known:
                    coordinator.record_primary_lifecycle(
                        PrimaryLifecycleAuthorizationV1(
                            **common,
                            reference_namespace="miro.board.id",
                            reference_value=board,
                            authority_version=version,
                            lifecycle_state="active" if allowed else "removed",
                        )
                    )
                scope = connection.execute(
                    "SELECT 1 FROM ingestion.scope_authorization_heads WHERE "
                    "tenant_id=%s AND source_instance_id=%s AND scope_kind='primary' AND "
                    "reference_namespace='miro.board.id' AND reference_value=%s",
                    (*key, board),
                ).fetchone()
                if successor or scope is None:
                    coordinator.record_scope_access(
                        ScopeAuthorizationV1(
                            **common,
                            scope_kind="primary",
                            reference_namespace="miro.board.id",
                            reference_value=board,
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
            if current_miro_authority_v1(self._connect, installation) != trusted:
                raise PermissionError("Miro authority changed during projection")

    def observe(
        self, envelope: NormalizedEnvelopeV1, authority: TrustedBoundedSourceAuthorityV1
    ) -> None:
        installation = self._load()
        if (
            installation is None
            or current_miro_authority_v1(self._connect, installation) != authority
        ):
            raise PermissionError("Miro snapshot is not current approved authority")
        if envelope.authority_assertion.model_dump() != authority.installation.model_dump(
            exclude={"active"}
        ):
            raise PermissionError("Miro snapshot authority differs")
        root = envelope.root
        if not isinstance(root, EvidenceSnapshotEnvelopeV1):
            raise TypeError("Miro authority supports only current board/item snapshots")
        payload = root.payload
        claim = payload.primary_object_claim
        board = claim.reference_value
        board_key = f"miro:board:{board}"
        if (
            board not in installation.selected_board_ids
            or claim.reference_namespace != "miro.board.id"
            or claim.object_kind != "other"
            or not (
                (
                    payload.source_item_key == board_key
                    and claim.relationship == "board_is_miro_board"
                )
                or (
                    payload.source_item_key.startswith(board_key + ":item:")
                    and claim.relationship == "item_belongs_to_miro_board"
                )
            )
            or payload.author_locator is not None
            or payload.access_assertion.tenant_id != installation.tenant_id
            or payload.access_assertion.required_compartments != installation.required_compartments
        ):
            raise PermissionError("Miro snapshot board/access/unknown-author contract differs")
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
