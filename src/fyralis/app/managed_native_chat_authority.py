"""Current managed Discord/Telegram custody authority, using existing authorization heads."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import nullcontext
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
    EvidenceSnapshotEnvelopeV1,
    NormalizedEnvelopeV1,
    TrustedNativeChatAuthorityV1,
)

type CurrentManagedChatAuthorityV2 = Callable[[], TrustedNativeChatAuthorityV1 | None]
type ConnectionFactory = Callable[[], Connection[Any]]


def current_managed_chat_authority_v2(
    connect: ConnectionFactory, load: CurrentManagedChatAuthorityV2
) -> TrustedNativeChatAuthorityV1 | None:
    authority = load()
    if authority is None:
        return None
    installation = authority.installation
    if installation.source_type not in {"discord", "telegram"} or not installation.active:
        raise PermissionError("Managed chat authority is not active")
    with connect() as c:
        row = c.execute(
            """SELECT native.installation_generation,native.authority_digest,
                      native.enabled,native.paused,latest.installation_generation,
                      latest.snapshot->>'state'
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
                installation.source_type,
            ),
        ).fetchone()
    if (
        row is None
        or row[:5]
        != (
            installation.installation_generation,
            authority.authority_digest,
            True,
            False,
            installation.installation_generation,
        )
        or row[5] not in {"active", "healthy"}
    ):
        raise PermissionError("Managed chat lacks exact current native approval")
    return authority


class ManagedNativeChatAuthorizationProjectorV2:
    """Attest only an accepted snapshot; never clear an explicit same-grant denial."""

    def __init__(self, connect: ConnectionFactory, load: CurrentManagedChatAuthorityV2) -> None:
        self._connect, self._load = connect, load

    def observe(
        self, envelope: NormalizedEnvelopeV1, authority: TrustedNativeChatAuthorityV1
    ) -> None:
        if current_managed_chat_authority_v2(self._connect, self._load) != authority:
            raise PermissionError("Managed chat snapshot authority changed")
        root = envelope.root
        if not isinstance(root, EvidenceSnapshotEnvelopeV1):
            raise TypeError("Managed chat authorization requires an accepted snapshot")
        installation = authority.installation
        payload, claim = root.payload, root.payload.primary_object_claim
        access = next(
            (
                item.access
                for item in authority.accepted_references
                if (item.reference_namespace, item.reference_value)
                == (claim.reference_namespace, claim.reference_value)
            ),
            None,
        )
        if (
            access is None
            or envelope.authority_assertion.model_dump()
            != installation.model_dump(exclude={"active"})
            or payload.access_assertion.tenant_id != access.tenant_id
            or payload.access_assertion.required_compartments != access.required_compartments
            or dict(payload.attributes).get(f"{installation.source_type}_authority_digest")
            != authority.authority_digest
            or root.producer_versions.normalizer_version != f"{installation.source_type}-native-v2"
        ):
            raise PermissionError("Managed chat snapshot differs from selected custody authority")
        captured = root.normalized_at
        version = int(captured.timestamp()) * 1_000_000 + captured.microsecond + 1
        key = installation.tenant_id, installation.source_instance_id
        common: dict[str, Any] = dict(tenant_id=key[0], source_instance_id=key[1])
        with self._connect() as c, c.transaction():
            c.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                (
                    f"authorization-head:ingestion.installation_authorization_heads:{key[0]}:{key[1]}",
                ),
            )
            if current_managed_chat_authority_v2(self._connect, self._load) != authority:
                raise PermissionError("Managed chat changed during access projection")
            coordinator = AuthorizationCoordinator(lambda: nullcontext(c))
            old = c.execute(
                "SELECT connector_installation_id,installation_generation,authority_version "
                "FROM ingestion.installation_authorization_heads "
                "WHERE tenant_id=%s AND source_instance_id=%s",
                key,
            ).fetchone()
            if old is not None and (
                old[0] != installation.connector_installation_id
                or old[1] > installation.installation_generation
            ):
                raise PermissionError("Managed chat predecessor cannot replace current authority")
            if old is None or old[1] < installation.installation_generation:
                coordinator.record_installation(
                    InstallationAuthorizationV1(
                        **common,
                        connector_installation_id=installation.connector_installation_id,
                        installation_generation=installation.installation_generation,
                        authority_version=max(version, 0 if old is None else old[2] + 1),
                        active=True,
                    )
                )
            scopes: tuple[tuple[Literal["installation", "primary", "item"], str, str], ...] = (
                (
                    "installation",
                    "connector.installation.id",
                    installation.connector_installation_id,
                ),
                ("primary", claim.reference_namespace, claim.reference_value),
                ("item", "source.item.key", payload.source_item_key),
            )
            for kind, namespace, reference in scopes:
                previous = c.execute(
                    "SELECT authority_version,access_state,installation_generation "
                    "FROM ingestion.scope_authorization_heads WHERE tenant_id=%s "
                    "AND source_instance_id=%s AND scope_kind=%s AND reference_namespace=%s "
                    "AND reference_value=%s",
                    (*key, kind, namespace, reference),
                ).fetchone()
                if previous is not None and (
                    previous[0] >= version
                    or (
                        previous[1] != "allowed"
                        and previous[2]
                        in {
                            None,
                            installation.installation_generation,
                        }
                    )
                ):
                    continue
                coordinator.record_scope_access(
                    ScopeAuthorizationV1(
                        **common,
                        scope_kind=kind,
                        reference_namespace=namespace,
                        reference_value=reference,
                        authority_version=version,
                        access_state="allowed",
                        required_compartments=access.required_compartments,
                        installation_generation=installation.installation_generation,
                    )
                )
            primary = c.execute(
                "SELECT lifecycle_state FROM ingestion.primary_lifecycle_heads "
                "WHERE tenant_id=%s AND source_instance_id=%s AND reference_namespace=%s "
                "AND reference_value=%s",
                (*key, claim.reference_namespace, claim.reference_value),
            ).fetchone()
            if primary is None:
                coordinator.record_primary_lifecycle(
                    PrimaryLifecycleAuthorizationV1(
                        **common,
                        reference_namespace=claim.reference_namespace,
                        reference_value=claim.reference_value,
                        authority_version=version,
                        lifecycle_state="active",
                    )
                )
            lifecycle = c.execute(
                "SELECT authority_version,lifecycle_state FROM ingestion.item_lifecycle_heads "
                "WHERE tenant_id=%s AND source_instance_id=%s AND source_item_key=%s",
                (*key, payload.source_item_key),
            ).fetchone()
            if lifecycle is None or (
                lifecycle[0] < version
                and (
                    lifecycle[1] == "active"
                    or (installation.source_type == "discord" and lifecycle[1] == "retracted")
                )
            ):
                coordinator.record_item_lifecycle(
                    ItemLifecycleAuthorizationV1(
                        **common,
                        source_item_key=payload.source_item_key,
                        authority_version=version,
                        lifecycle_state="active",
                    )
                )
            if current_managed_chat_authority_v2(self._connect, self._load) != authority:
                raise PermissionError("Managed chat changed during access projection")
