import re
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
    EvidenceSnapshotEnvelopeV1,
    ItemLifecycleTransitionEnvelopeV1,
    ItemLifecycleTransitionKindV1,
    NormalizedEnvelopeV1,
    TrustedSlackAuthorityV1,
)

ConnectionFactory = Callable[[], Connection[Any]]
_SOURCE_ITEM = re.compile(r"^([^:]+):[0-9]{1,20}\.[0-9]{1,10}(?::file:[A-Za-z0-9_-]{1,255})?$")


class SlackAuthorizationProjector:
    """Project verified public Slack truth into shared current-authority heads."""

    def __init__(self, connect: ConnectionFactory) -> None:
        self._connect = connect
        self._authorization = AuthorizationCoordinator(connect)

    def reconcile_authority(
        self, authority: TrustedSlackAuthorityV1, *, authority_version: int
    ) -> None:
        trusted = TrustedSlackAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
        if authority_version < 1:
            raise ValueError("Slack authority version must be positive")
        installation = trusted.installation
        accepted = {
            item.channel_id: item.access.required_compartments
            for item in trusted.accepted_channel_access
        }
        with self._connect() as connection:
            rows = connection.execute(
                """SELECT reference_value FROM ingestion.primary_lifecycle_heads
                   WHERE tenant_id=%s AND source_instance_id=%s
                     AND reference_namespace='slack.channel.id'""",
                (str(installation.tenant_id), str(installation.source_instance_id)),
            ).fetchall()
        known = {str(row[0]) for row in rows}
        self._authorization.record_installation(
            InstallationAuthorizationV1(
                tenant_id=installation.tenant_id,
                source_instance_id=installation.source_instance_id,
                connector_installation_id=installation.connector_installation_id,
                installation_generation=installation.installation_generation,
                authority_version=authority_version,
                active=installation.active,
            )
        )
        self._authorization.record_scope_access(
            ScopeAuthorizationV1(
                tenant_id=installation.tenant_id,
                source_instance_id=installation.source_instance_id,
                scope_kind="installation",
                reference_namespace="connector.installation.id",
                reference_value=installation.connector_installation_id,
                authority_version=authority_version,
                access_state="allowed" if installation.active else "revoked",
                required_compartments=frozenset(),
            )
        )
        for channel_id in sorted(known | set(trusted.allowed_channel_ids)):
            current = installation.active and channel_id in trusted.allowed_channel_ids
            required = accepted.get(channel_id)
            self._authorization.record_primary_lifecycle(
                PrimaryLifecycleAuthorizationV1(
                    tenant_id=installation.tenant_id,
                    source_instance_id=installation.source_instance_id,
                    reference_namespace="slack.channel.id",
                    reference_value=channel_id,
                    authority_version=authority_version,
                    lifecycle_state="active" if current else "removed",
                )
            )
            self._authorization.record_scope_access(
                ScopeAuthorizationV1(
                    tenant_id=installation.tenant_id,
                    source_instance_id=installation.source_instance_id,
                    scope_kind="primary",
                    reference_namespace="slack.channel.id",
                    reference_value=channel_id,
                    authority_version=authority_version,
                    access_state=("allowed" if current and required is not None else "unknown")
                    if current
                    else "revoked",
                    required_compartments=(
                        frozenset() if required is None or not current else required
                    ),
                )
            )

    def observe(self, envelope: NormalizedEnvelopeV1, authority: TrustedSlackAuthorityV1) -> None:
        normalized = NormalizedEnvelopeV1.model_validate(
            envelope.model_dump(mode="python"), strict=True
        )
        trusted = TrustedSlackAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
        self._assert_authority(normalized, trusted)
        if isinstance(normalized.root, EvidenceSnapshotEnvelopeV1):
            self._observe_snapshot(normalized.root, trusted)
            return
        if isinstance(normalized.root, ItemLifecycleTransitionEnvelopeV1):
            self._observe_item_lifecycle(normalized.root, trusted)
            return
        raise TypeError("unsupported Slack normalized authority record")

    @staticmethod
    def _assert_authority(
        envelope: NormalizedEnvelopeV1, authority: TrustedSlackAuthorityV1
    ) -> None:
        asserted = envelope.authority_assertion
        installation = authority.installation
        if (
            not installation.active
            or installation.source_type != "slack"
            or asserted.source_type != "slack"
            or asserted.tenant_id != installation.tenant_id
            or asserted.source_instance_id != installation.source_instance_id
            or asserted.connector_installation_id != installation.connector_installation_id
            or asserted.installation_generation != installation.installation_generation
        ):
            raise PermissionError("Slack normalized authority does not match current authority")

    def _observe_snapshot(
        self, root: EvidenceSnapshotEnvelopeV1, authority: TrustedSlackAuthorityV1
    ) -> None:
        payload = root.payload
        claim = payload.primary_object_claim
        channel_id = self._channel_from_item(payload.source_item_key)
        expected_relationship = (
            "file_shared_in_channel"
            if ":file:" in payload.source_item_key
            else "message_belongs_to_channel"
        )
        if (
            claim.relationship != expected_relationship
            or claim.reference_namespace != "slack.channel.id"
            or claim.reference_value not in authority.allowed_channel_ids
            or channel_id != claim.reference_value
            or payload.revision_order is None
        ):
            raise PermissionError("Slack snapshot channel authority is invalid")
        required = self._channel_access(authority, claim.reference_value)
        if (
            payload.access_assertion.tenant_id != authority.installation.tenant_id
            or payload.access_assertion.required_compartments != required
        ):
            raise PermissionError("Slack snapshot access assertion is invalid")
        version = payload.revision_order + 1
        installation = authority.installation
        if self._item_snapshot_is_stale(
            tenant_id=str(installation.tenant_id),
            source_instance_id=str(installation.source_instance_id),
            source_item_key=payload.source_item_key,
            authority_version=version,
        ):
            return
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
                reference_namespace="slack.channel.id",
                reference_value=claim.reference_value,
                authority_version=version,
                lifecycle_state="active",
            )
        )
        scopes: tuple[
            tuple[Literal["primary", "item"], str, str],
            tuple[Literal["primary", "item"], str, str],
        ] = (
            ("primary", "slack.channel.id", claim.reference_value),
            ("item", "source.item.key", payload.source_item_key),
        )
        for scope_kind, namespace, value in scopes:
            self._authorization.record_scope_access(
                ScopeAuthorizationV1(
                    tenant_id=installation.tenant_id,
                    source_instance_id=installation.source_instance_id,
                    scope_kind=scope_kind,
                    reference_namespace=namespace,
                    reference_value=value,
                    authority_version=version,
                    access_state="allowed",
                    required_compartments=required,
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

    def _observe_item_lifecycle(
        self, root: ItemLifecycleTransitionEnvelopeV1, authority: TrustedSlackAuthorityV1
    ) -> None:
        payload = root.payload
        channel_id = self._channel_from_item(payload.source_item_key)
        if (
            payload.transition_kind is not ItemLifecycleTransitionKindV1.DELETED
            or channel_id not in authority.allowed_channel_ids
        ):
            raise PermissionError("Slack item lifecycle is outside current authority")
        installation = authority.installation
        self._authorization.record_item_lifecycle(
            ItemLifecycleAuthorizationV1(
                tenant_id=installation.tenant_id,
                source_instance_id=installation.source_instance_id,
                source_item_key=payload.source_item_key,
                authority_version=payload.authority_version,
                lifecycle_state="deleted",
            )
        )

    @staticmethod
    def _channel_access(authority: TrustedSlackAuthorityV1, channel_id: str) -> frozenset[str]:
        for item in authority.accepted_channel_access:
            if item.channel_id == channel_id:
                return item.access.required_compartments
        raise PermissionError("Slack channel access is not trusted")

    @staticmethod
    def _channel_from_item(source_item_key: str) -> str:
        matched = _SOURCE_ITEM.fullmatch(source_item_key)
        if matched is None:
            raise PermissionError("Slack source-item identity is malformed")
        return matched.group(1)

    def _item_snapshot_is_stale(
        self,
        *,
        tenant_id: str,
        source_instance_id: str,
        source_item_key: str,
        authority_version: int,
    ) -> bool:
        with self._connect() as connection:
            row = connection.execute(
                """SELECT authority_version FROM ingestion.item_lifecycle_heads
                   WHERE tenant_id=%s AND source_instance_id=%s AND source_item_key=%s""",
                (tenant_id, source_instance_id, source_item_key),
            ).fetchone()
        return row is not None and int(row[0]) > authority_version
