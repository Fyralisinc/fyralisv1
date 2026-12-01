"""Unwired employee read core; service ingestion authority is never employee access proof.

Composition must supply a verified server-owned identity and an employee-scoped provider verifier.
No caller compartments, credential cache, SSO implementation or publication path is provided here.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Protocol

from psycopg import Connection
from psycopg.rows import dict_row

from fyralis.app.jira_installation_authority import jira_authority_digest_v1
from fyralis.app.source_activation_jira import jira_activation_authority_v1
from fyralis.app.source_poll_runtime_environment import _load_enabled_jira
from fyralis.evidence import Evidence, EvidenceLedger
from fyralis.foundation import EvidenceId, PrincipalContext, PrincipalId, SourceInstanceId, TenantId


@dataclass(frozen=True)
class EmployeeSourceBindingV1:
    tenant_id: TenantId
    principal_id: PrincipalId
    source_instance_id: SourceInstanceId
    source_type: Literal["jira", "slack"]
    connector_installation_id: str
    installation_generation: int
    provider_tenant_id: str
    provider_user_id: str


@dataclass(frozen=True)
class VerifiedEmployeeIdentityV1:
    principal: PrincipalContext
    bindings: tuple[EmployeeSourceBindingV1, ...]


@dataclass(frozen=True)
class EmployeeEvidenceItemV1:
    tenant_id: TenantId
    evidence_id: EvidenceId
    source_instance_id: SourceInstanceId
    source_type: Literal["jira", "slack"]
    source_item_key: str
    source_locator: str
    revision_key: str
    stable_payload_digest: str
    attributes: tuple[tuple[str, str], ...]
    connector_installation_id: str
    installation_generation: int
    provider_tenant_id: str
    primary_reference_namespace: str
    primary_reference_value: str
    evidence_kind: str


class ProviderEmployeeAccessVerifier(Protocol):
    def verify(self, binding: EmployeeSourceBindingV1, item: EmployeeEvidenceItemV1) -> bool: ...


class EmployeeEvidenceReaderV1:
    """Explicit IDs only, at most eight per use; no unguarded EvidenceReader fallback.

    Identity and provider facts are rechecked per invocation and after the native read. Provider
    denial/errors affect this response only, never shared READY state or source route authority.
    These are fresh bounded observations, not an atomic cross-system snapshot or a zero-latency
    revocation guarantee: a provider or identity can change after the final observation.
    """

    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        *,
        load_identity: Callable[[], VerifiedEmployeeIdentityV1],
        verifier: ProviderEmployeeAccessVerifier,
        load_jira_configuration_paths: Callable[
            [TenantId, SourceInstanceId, str, int], tuple[Path, Path] | None
        ]
        | None = None,
    ) -> None:
        self._connect = connect
        self._identity = load_identity
        self._verifier = verifier
        self._jira_paths = load_jira_configuration_paths
        self._ledger = EvidenceLedger(connect)

    def get(self, tenant_id: TenantId, evidence_id: EvidenceId) -> Evidence | None:
        values = self.get_many(tenant_id, (evidence_id,))
        return values[0] if values else None

    def visible_ids(
        self, tenant_id: TenantId, evidence_ids: tuple[EvidenceId, ...]
    ) -> frozenset[EvidenceId]:
        return frozenset(item.evidence_id for item in self.get_many(tenant_id, evidence_ids))

    def get_many(
        self, tenant_id: TenantId, evidence_ids: tuple[EvidenceId, ...]
    ) -> tuple[Evidence, ...]:
        if len(evidence_ids) > 8:
            raise ValueError("employee Evidence reads allow at most eight explicit IDs")
        if not evidence_ids:
            return ()
        try:
            identity = self._identity()
        except Exception:
            return ()
        if (
            not isinstance(identity, VerifiedEmployeeIdentityV1)
            or identity.principal.tenant_id != tenant_id
        ):
            return ()
        before = self._metadata(tenant_id, evidence_ids, identity.principal)
        allowed = {
            item.evidence_id: (item, binding)
            for item in before
            if (binding := self._binding(identity, item)) is not None
            and self._verify(binding, item)
        }
        if not allowed:
            return ()
        values = self._ledger.get_many(tenant_id, tuple(allowed), identity.principal)
        try:
            if self._identity() != identity:
                return ()
        except Exception:
            return ()
        after = {
            item.evidence_id: item
            for item in self._metadata(tenant_id, tuple(allowed), identity.principal)
        }
        result = []
        for value in values:
            item, binding = allowed[value.evidence_id]
            if after.get(value.evidence_id) != item or not self._matches(value, item):
                continue
            if self._verify(binding, item):
                result.append(value)
        if not result:
            return ()
        # Provider I/O may outlive a source pause or identity revocation. Recheck native current
        # visibility and immutable metadata after that I/O, without loading content again.
        final = {
            item.evidence_id: item
            for item in self._metadata(
                tenant_id, tuple(value.evidence_id for value in result), identity.principal
            )
        }
        try:
            if self._identity() != identity:
                return ()
        except Exception:
            return ()
        return tuple(
            value
            for value in result
            if final.get(value.evidence_id) == allowed[value.evidence_id][0]
        )

    def _verify(self, binding: EmployeeSourceBindingV1, item: EmployeeEvidenceItemV1) -> bool:
        try:
            return self._verifier.verify(binding, item) is True
        except Exception:
            return False

    @staticmethod
    def _binding(
        identity: VerifiedEmployeeIdentityV1, item: EmployeeEvidenceItemV1
    ) -> EmployeeSourceBindingV1 | None:
        matching = tuple(
            binding
            for binding in identity.bindings
            if binding.tenant_id == item.tenant_id == identity.principal.tenant_id
            and binding.principal_id == identity.principal.principal_id
            and binding.source_instance_id == item.source_instance_id
            and binding.source_type == item.source_type
            and binding.connector_installation_id == item.connector_installation_id
            and type(binding.installation_generation) is int
            and binding.installation_generation == item.installation_generation
            and binding.provider_tenant_id == item.provider_tenant_id
            and binding.provider_tenant_id.strip()
            and binding.provider_user_id.strip()
        )
        return matching[0] if len(matching) == 1 else None

    @staticmethod
    def _matches(value: Evidence, item: EmployeeEvidenceItemV1) -> bool:
        candidate = value.candidate
        return (
            value.evidence_id == item.evidence_id
            and candidate.tenant_id == item.tenant_id
            and candidate.source_instance_id == item.source_instance_id
            and candidate.source_item_key == item.source_item_key
            and candidate.source_locator == item.source_locator
            and candidate.revision_key == item.revision_key
            and value.stable_payload_digest == item.stable_payload_digest
            and candidate.attributes == item.attributes
            and candidate.kind.value == item.evidence_kind
        )

    def _metadata(
        self, tenant_id: TenantId, evidence_ids: tuple[EvidenceId, ...], principal: PrincipalContext
    ) -> tuple[EmployeeEvidenceItemV1, ...]:
        # Content is deliberately absent. Native current visibility is checked before any provider
        # call, with the same server-owned principal the subsequent native ledger read receives.
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT item.tenant_id, item.evidence_id, item.source_instance_id,
                       descriptor.source_type, item.source_item_key, item.source_locator,
                       item.revision_key, item.stable_payload_digest, item.attributes,
                       item.evidence_kind, receipt.validated_authority,
                       runtime.authority_digest AS current_authority_digest,
                       lifecycle.snapshot->>'authority_reference' AS source_authority_reference,
                       slack.authority_payload AS slack_authority,
                       jira.authority_payload AS jira_authority
                FROM evidence.items AS item
                JOIN evidence.source_descriptors AS descriptor
                  ON descriptor.tenant_id=item.tenant_id
                 AND descriptor.source_instance_id=item.source_instance_id
                 AND descriptor.descriptor_version=item.source_descriptor_version
                JOIN LATERAL (
                    SELECT validated_authority
                    FROM ingestion.normalized_delivery_receipts
                    WHERE tenant_id=item.tenant_id AND evidence_id=item.evidence_id
                      AND validated_authority IS NOT NULL
                    ORDER BY (validated_authority->>'installation_generation')::bigint DESC,
                             committed_at DESC
                    LIMIT 1
                ) AS receipt ON true
                JOIN connector_runtime.ingestion_installations AS runtime
                  ON runtime.tenant_id=item.tenant_id
                 AND runtime.source_instance_id=item.source_instance_id
                 AND runtime.connector_installation_id=
                     receipt.validated_authority->>'connector_installation_id'
                 AND runtime.installation_generation=
                     (receipt.validated_authority->>'installation_generation')::bigint
                 AND runtime.source_type=descriptor.source_type AND runtime.enabled
                JOIN connector_runtime.source_connection_snapshots AS lifecycle
                  ON lifecycle.tenant_id=runtime.tenant_id
                 AND lifecycle.connector_installation_id=runtime.connector_installation_id
                 AND lifecycle.installation_generation=runtime.installation_generation
                 AND lifecycle.snapshot->>'state' IN ('active', 'healthy')
                 AND NOT EXISTS (
                     SELECT 1 FROM connector_runtime.source_connection_snapshots AS newer
                     WHERE newer.tenant_id=lifecycle.tenant_id
                       AND newer.connector_installation_id=lifecycle.connector_installation_id
                       AND newer.installation_generation>lifecycle.installation_generation
                 )
                LEFT JOIN connector_runtime.slack_installation_authorities AS slack
                  ON slack.tenant_id=runtime.tenant_id
                 AND slack.source_instance_id=runtime.source_instance_id
                 AND slack.connector_installation_id=runtime.connector_installation_id
                 AND slack.installation_generation=runtime.installation_generation
                 AND slack.authority_digest=runtime.authority_digest
                LEFT JOIN connector_runtime.jira_installation_authorities AS jira
                  ON jira.tenant_id=runtime.tenant_id
                 AND jira.source_instance_id=runtime.source_instance_id
                 AND jira.connector_installation_id=runtime.connector_installation_id
                 AND jira.installation_generation=runtime.installation_generation
                 AND jira.authority_digest=runtime.authority_digest
                WHERE item.tenant_id=%s AND item.evidence_id=ANY(%s)
                  AND descriptor.source_type IN ('jira', 'slack')
                  AND evidence.current_document_evidence_visible(
                      item.tenant_id,item.evidence_id,%s,%s::text[])
                ORDER BY item.evidence_id
                """,
                (
                    str(tenant_id),
                    list(map(str, evidence_ids)),
                    str(principal.principal_id),
                    sorted(principal.compartments),
                ),
            )
            items = []
            for row in cursor.fetchall():
                authority = row.pop("validated_authority")
                typed = (
                    row.pop("slack_authority")
                    if row["source_type"] == "slack"
                    else row.get("jira_authority")
                )
                row.pop("jira_authority", None)
                row.pop("slack_authority", None)
                if not isinstance(typed, dict):
                    continue
                current_digest = row.pop("current_authority_digest")
                source_reference = row.pop("source_authority_reference")
                # Jira authority/snapshot bind projects/account, not Cloud ID. Its realm comes
                # only from the exact existing protected approval pair, never employee inputs.
                realm = (
                    typed.get("workspace_id")
                    if row["source_type"] == "slack"
                    else self._jira_realm(row, authority, current_digest, source_reference)
                )
                if not isinstance(realm, str) or not realm.strip():
                    continue
                if row["source_type"] == "slack" and realm != source_reference:
                    continue
                if (
                    authority.get("tenant_id") != row["tenant_id"]
                    or authority.get("source_instance_id") != row["source_instance_id"]
                    or authority.get("source_type") != row["source_type"]
                ):
                    continue
                row["attributes"] = tuple(tuple(pair) for pair in row["attributes"])
                attributes = dict(row["attributes"])
                namespace = attributes.get("source_primary_reference_namespace")
                primary = attributes.get("source_primary_reference_value")
                if row["source_type"] == "slack":
                    allowed = {
                        item["channel_id"]
                        for item in typed.get("public_channels", [])
                        if item.get("conversation_kind", "public_channel") == "public_channel"
                    }
                    expected_namespace = "slack.channel.id"
                else:
                    allowed = set(typed.get("allowed_project_ids", []))
                    expected_namespace = "jira.project.id"
                if namespace != expected_namespace or not primary or primary not in allowed:
                    continue
                items.append(
                    EmployeeEvidenceItemV1(
                        **row,
                        connector_installation_id=authority["connector_installation_id"],
                        installation_generation=authority["installation_generation"],
                        provider_tenant_id=realm,
                        primary_reference_namespace=namespace,
                        primary_reference_value=primary,
                    )
                )
            return tuple(items)

    def _jira_realm(
        self, row: dict[str, Any], authority: dict[str, Any], digest: str, account_id: str
    ) -> str | None:
        if self._jira_paths is None:
            return None
        try:
            paths = self._jira_paths(
                row["tenant_id"],
                row["source_instance_id"],
                authority["connector_installation_id"],
                authority["installation_generation"],
            )
            if paths is None:
                return None
            active_path, approved_path = paths
            config = _load_enabled_jira(active_path, approved_path=approved_path)
            if config is None or (
                config.expected_account_id != account_id
                or config.tenant_id != row["tenant_id"]
                or config.source_instance_id != row["source_instance_id"]
                or config.connector_installation_id != authority["connector_installation_id"]
                or config.installation_generation != authority["installation_generation"]
                or jira_authority_digest_v1(jira_activation_authority_v1(config)) != digest
            ):
                return None
            return config.cloud_id
        except Exception:
            return None
