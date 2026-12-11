from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Annotated, Any, Literal

from psycopg import Connection
from psycopg.rows import dict_row
from pydantic import Field, model_validator

from fyralis.foundation import (
    Clock,
    Contract,
    EvidenceId,
    PrincipalContext,
    SourceInstanceId,
    SystemClock,
    TenantId,
)

Positive = Annotated[int, Field(ge=1)]


class InstallationAuthorizationV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: str
    installation_generation: Positive
    authority_version: Positive
    active: bool


class ScopeAuthorizationV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    scope_kind: Literal["installation", "primary", "item"]
    reference_namespace: str
    reference_value: str
    authority_version: Positive
    access_state: Literal["allowed", "revoked", "unknown"]
    required_compartments: frozenset[str]
    installation_generation: Positive | None = None

    @model_validator(mode="after")
    def reserved_scope_namespaces(self) -> ScopeAuthorizationV1:
        expected = {
            "installation": "connector.installation.id",
            "item": "source.item.key",
        }.get(self.scope_kind)
        if expected is not None and self.reference_namespace != expected:
            raise ValueError(f"{self.scope_kind} scope namespace must be {expected}")
        return self


class ItemLifecycleAuthorizationV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    source_item_key: str
    authority_version: Positive
    lifecycle_state: Literal["active", "deleted", "retracted", "moved"]
    destination_reference_namespace: str | None = None
    destination_reference_value: str | None = None

    @model_validator(mode="after")
    def destination_matches_move(self) -> ItemLifecycleAuthorizationV1:
        destination = (
            self.destination_reference_namespace is not None
            and self.destination_reference_value is not None
        )
        if destination != (self.lifecycle_state == "moved"):
            raise ValueError("only moved lifecycle state requires one complete destination")
        return self


class PrimaryLifecycleAuthorizationV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    reference_namespace: str
    reference_value: str
    authority_version: Positive
    lifecycle_state: Literal["active", "removed"]


class AuthorizationDecisionV1(Contract):
    decision: Literal["READY_FOR_THINK", "ACCESS_PARKED"]
    tenant_id: TenantId
    grounding_work_id: str
    route_event_id: str
    evidence_id: EvidenceId
    principal_digest: str | None
    decided_at: datetime


class _StaleAuthorityVersion(ValueError):
    pass


class AuthorizationCoordinator:
    """Current-authority evaluator and sole governed READY writer."""

    def __init__(self, connect: Any, *, clock: Clock | None = None) -> None:
        self._connect = connect
        self._clock = clock or SystemClock()

    def record_installation(self, item: InstallationAuthorizationV1) -> None:
        payload = item.model_dump(mode="json")
        with self._connect() as connection, connection.transaction():
            changed = self._record_head(
                connection,
                transition_table="ingestion.installation_authorization_transitions",
                head_table="ingestion.installation_authorization_heads",
                identity=("tenant_id", "source_instance_id"),
                values=payload,
            )
            if changed:
                self._invalidate(
                    connection,
                    "work.tenant_id = %s AND work.source_instance_id = %s",
                    (str(item.tenant_id), str(item.source_instance_id)),
                    reason=f"installation_authority_changed:v{item.authority_version}",
                )

    def record_scope_access(self, item: ScopeAuthorizationV1) -> None:
        self.record_scope_access_batch((item,))

    def record_scope_access_batch(self, items: tuple[ScopeAuthorizationV1, ...]) -> None:
        """Atomically project one source-authority revision across multiple scopes."""
        if not items:
            return
        values = tuple(
            sorted(
                (
                    ScopeAuthorizationV1.model_validate(item.model_dump(mode="python"), strict=True)
                    for item in items
                ),
                key=lambda item: (
                    item.scope_kind,
                    item.reference_namespace,
                    item.reference_value,
                ),
            )
        )
        first = values[0]
        if any(
            item.tenant_id != first.tenant_id
            or item.source_instance_id != first.source_instance_id
            or item.authority_version != first.authority_version
            for item in values
        ):
            raise ValueError("batched access scopes must share source authority identity")
        identities = tuple(
            (item.scope_kind, item.reference_namespace, item.reference_value) for item in values
        )
        if len(set(identities)) != len(identities):
            raise ValueError("batched access scope identities must be unique")
        with self._connect() as connection, connection.transaction():
            for item in values:
                payload = item.model_dump(mode="json")
                payload["required_compartments"] = sorted(item.required_compartments)
                changed = self._record_head(
                    connection,
                    transition_table="ingestion.scope_authorization_transitions",
                    head_table="ingestion.scope_authorization_heads",
                    identity=(
                        "tenant_id",
                        "source_instance_id",
                        "scope_kind",
                        "reference_namespace",
                        "reference_value",
                    ),
                    values=payload,
                )
                if not changed:
                    continue
                if item.scope_kind == "installation":
                    predicate = "work.tenant_id = %s AND work.source_instance_id = %s"
                    parameters: tuple[object, ...] = (
                        str(item.tenant_id),
                        str(item.source_instance_id),
                    )
                elif item.scope_kind == "primary":
                    predicate = (
                        "work.tenant_id = %s AND work.source_instance_id = %s "
                        "AND work.primary_object_claim->>'reference_namespace' = %s "
                        "AND work.primary_object_claim->>'reference_value' = %s"
                    )
                    parameters = (
                        str(item.tenant_id),
                        str(item.source_instance_id),
                        item.reference_namespace,
                        item.reference_value,
                    )
                else:
                    predicate = (
                        "work.tenant_id = %s AND work.source_instance_id = %s "
                        "AND evidence.source_item_key = %s"
                    )
                    parameters = (
                        str(item.tenant_id),
                        str(item.source_instance_id),
                        item.reference_value,
                    )
                self._invalidate(
                    connection,
                    predicate,
                    parameters,
                    reason=(
                        f"access_scope_changed:{item.scope_kind}:"
                        f"{item.reference_namespace}:{item.reference_value}:"
                        f"v{item.authority_version}"
                    ),
                )

    def record_item_lifecycle(self, item: ItemLifecycleAuthorizationV1) -> None:
        self.record_item_lifecycle_batch((item,))

    def record_item_lifecycle_batch(self, items: tuple[ItemLifecycleAuthorizationV1, ...]) -> None:
        """Atomically project one source-authority revision across item lifecycles."""
        if not items:
            return
        values = tuple(
            sorted(
                (
                    ItemLifecycleAuthorizationV1.model_validate(
                        item.model_dump(mode="python"), strict=True
                    )
                    for item in items
                ),
                key=lambda item: item.source_item_key,
            )
        )
        first = values[0]
        if any(
            item.tenant_id != first.tenant_id
            or item.source_instance_id != first.source_instance_id
            or item.authority_version != first.authority_version
            for item in values
        ):
            raise ValueError("batched item lifecycles must share source authority identity")
        if len({item.source_item_key for item in values}) != len(values):
            raise ValueError("batched item lifecycle identities must be unique")
        with self._connect() as connection, connection.transaction():
            for item in values:
                changed = self._record_head(
                    connection,
                    transition_table="ingestion.item_lifecycle_transitions",
                    head_table="ingestion.item_lifecycle_heads",
                    identity=("tenant_id", "source_instance_id", "source_item_key"),
                    values=item.model_dump(mode="json"),
                )
                if changed:
                    self._invalidate(
                        connection,
                        "work.tenant_id = %s AND work.source_instance_id = %s "
                        "AND evidence.source_item_key = %s",
                        (
                            str(item.tenant_id),
                            str(item.source_instance_id),
                            item.source_item_key,
                        ),
                        reason=f"item_{item.lifecycle_state}:v{item.authority_version}",
                    )

    def record_item_snapshot(
        self,
        access: ScopeAuthorizationV1,
        lifecycle: ItemLifecycleAuthorizationV1,
        *,
        replay_exact_history: bool = False,
    ) -> None:
        """Atomically project one snapshot's item access and lifecycle heads."""
        if (
            access.scope_kind != "item"
            or access.access_state != "allowed"
            or lifecycle.lifecycle_state != "active"
            or access.tenant_id != lifecycle.tenant_id
            or access.source_instance_id != lifecycle.source_instance_id
            or access.reference_value != lifecycle.source_item_key
            or access.authority_version != lifecycle.authority_version
        ):
            raise ValueError("item snapshot access and lifecycle identities must match")
        access_payload = access.model_dump(mode="json")
        access_payload["required_compartments"] = sorted(access.required_compartments)
        lifecycle_payload = lifecycle.model_dump(mode="json")
        with self._connect() as connection:
            try:
                with connection.transaction():
                    access_changed = self._record_head(
                        connection,
                        transition_table="ingestion.scope_authorization_transitions",
                        head_table="ingestion.scope_authorization_heads",
                        identity=(
                            "tenant_id",
                            "source_instance_id",
                            "scope_kind",
                            "reference_namespace",
                            "reference_value",
                        ),
                        values=access_payload,
                    )
                    lifecycle_changed = self._record_head(
                        connection,
                        transition_table="ingestion.item_lifecycle_transitions",
                        head_table="ingestion.item_lifecycle_heads",
                        identity=("tenant_id", "source_instance_id", "source_item_key"),
                        values=lifecycle_payload,
                    )
                    if access_changed or lifecycle_changed:
                        self._invalidate(
                            connection,
                            "work.tenant_id = %s AND work.source_instance_id = %s "
                            "AND evidence.source_item_key = %s",
                            (
                                str(lifecycle.tenant_id),
                                str(lifecycle.source_instance_id),
                                lifecycle.source_item_key,
                            ),
                            reason=f"item_snapshot_changed:v{lifecycle.authority_version}",
                        )
            except _StaleAuthorityVersion:
                # The transaction rolled back both changes before checking durable history.
                if not replay_exact_history:
                    raise
                history = connection.execute(
                    """
                    SELECT access.payload_digest, lifecycle.payload_digest
                    FROM ingestion.scope_authorization_transitions AS access
                    JOIN ingestion.item_lifecycle_transitions AS lifecycle
                      ON lifecycle.tenant_id = access.tenant_id
                     AND lifecycle.source_instance_id = access.source_instance_id
                     AND lifecycle.source_item_key = access.reference_value
                     AND lifecycle.authority_version = access.authority_version
                    JOIN ingestion.scope_authorization_heads AS access_head
                      ON access_head.tenant_id = access.tenant_id
                     AND access_head.source_instance_id = access.source_instance_id
                     AND access_head.scope_kind = access.scope_kind
                     AND access_head.reference_namespace = access.reference_namespace
                     AND access_head.reference_value = access.reference_value
                    JOIN ingestion.item_lifecycle_heads AS lifecycle_head
                      ON lifecycle_head.tenant_id = lifecycle.tenant_id
                     AND lifecycle_head.source_instance_id = lifecycle.source_instance_id
                     AND lifecycle_head.source_item_key = lifecycle.source_item_key
                    WHERE access.tenant_id = %s AND access.source_instance_id = %s
                      AND access.scope_kind = 'item' AND access.reference_namespace = %s
                      AND access.reference_value = %s AND access.authority_version = %s
                      AND access_head.authority_version >= access.authority_version
                      AND lifecycle_head.authority_version >= lifecycle.authority_version
                    """,
                    (
                        access.tenant_id,
                        access.source_instance_id,
                        access.reference_namespace,
                        access.reference_value,
                        access.authority_version,
                    ),
                ).fetchone()
                if history != (
                    _authority_digest(access_payload),
                    _authority_digest(lifecycle_payload),
                ):
                    raise

    def record_primary_lifecycle(self, item: PrimaryLifecycleAuthorizationV1) -> None:
        payload = item.model_dump(mode="json")
        with self._connect() as connection, connection.transaction():
            changed = self._record_head(
                connection,
                transition_table="ingestion.primary_lifecycle_transitions",
                head_table="ingestion.primary_lifecycle_heads",
                identity=(
                    "tenant_id",
                    "source_instance_id",
                    "reference_namespace",
                    "reference_value",
                ),
                values=payload,
            )
            if changed:
                self._invalidate(
                    connection,
                    "work.tenant_id = %s AND work.source_instance_id = %s "
                    "AND work.primary_object_claim->>'reference_namespace' = %s "
                    "AND work.primary_object_claim->>'reference_value' = %s",
                    (
                        str(item.tenant_id),
                        str(item.source_instance_id),
                        item.reference_namespace,
                        item.reference_value,
                    ),
                    reason=f"primary_{item.lifecycle_state}:v{item.authority_version}",
                )

    def evaluate(
        self,
        *,
        tenant_id: TenantId,
        grounding_work_id: str,
        principal: PrincipalContext,
    ) -> AuthorizationDecisionV1:
        if principal.tenant_id != tenant_id:
            raise ValueError("authorization principal cannot cross tenants")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT work.*, evidence.source_item_key, descriptor.source_type,
                       source.current_head_evidence_id,
                       reference.object_id AS primary_object_id
                FROM ingestion.grounding_readiness_work AS work
                JOIN evidence.items AS evidence
                  ON evidence.tenant_id = work.tenant_id
                 AND evidence.evidence_id = work.evidence_id
                JOIN evidence.source_items AS source
                  ON source.tenant_id = evidence.tenant_id
                 AND source.source_instance_id = evidence.source_instance_id
                 AND source.source_item_key = evidence.source_item_key
                JOIN evidence.source_descriptors descriptor
                  ON descriptor.tenant_id=evidence.tenant_id
                 AND descriptor.source_instance_id=evidence.source_instance_id
                 AND descriptor.descriptor_version=evidence.source_descriptor_version
                LEFT JOIN ingestion.grounding_reference_decisions AS reference
                  ON reference.tenant_id = work.tenant_id
                 AND reference.grounding_work_id = work.grounding_work_id
                 AND reference.attempt_number = work.attempt_number
                 AND reference.reference_role = 'primary'
                 AND reference.resolution_kind = 'resolved'
                WHERE work.tenant_id = %s AND work.grounding_work_id = %s
                FOR UPDATE OF work
                """,
                (str(tenant_id), grounding_work_id),
            )
            work = cursor.fetchone()
            if work is None:
                raise ValueError("grounding work does not exist")
            if work["current_state"] not in {
                "GROUNDING_COMPLETE_PENDING_AUTHORIZATION",
                "ACCESS_PARKED",
                "READY_FOR_THINK",
            }:
                raise ValueError("grounding work is not authorization eligible")
            snapshot, required, reason = self._authority_snapshot(cursor, work, principal)
            if reason is not None:
                return self._decide(cursor, work, principal=None, snapshot=snapshot, reason=reason)
            return self._decide(
                cursor,
                work,
                principal=principal,
                snapshot={**snapshot, "required_compartments": sorted(required)},
                reason=None,
            )

    def route_is_currently_authorized(
        self,
        *,
        tenant_id: TenantId,
        route_event_id: str,
        principal: PrincipalContext,
    ) -> bool:
        if principal.tenant_id != tenant_id:
            return False
        digest = _principal_digest(principal)
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT 1
                FROM evidence.route_authorization_heads AS auth_head
                JOIN evidence.route_readiness AS readiness
                  ON readiness.tenant_id = auth_head.tenant_id
                 AND readiness.route_event_id = auth_head.route_event_id
                WHERE auth_head.tenant_id = %s
                  AND auth_head.route_event_id = %s
                  AND auth_head.authorized
                  AND evidence.current_native_source_authority_valid(
                      auth_head.tenant_id, (SELECT evidence_id FROM evidence.route_outbox
                        WHERE tenant_id=auth_head.tenant_id
                          AND event_id=auth_head.route_event_id))
                  AND auth_head.principal_digest = %s
                  AND readiness.current_decision = 'READY_FOR_THINK'
                  AND NOT EXISTS (
                    SELECT 1 FROM evidence.route_outbox route
                    JOIN evidence.items item ON item.tenant_id=route.tenant_id
                      AND item.evidence_id=route.evidence_id
                    JOIN evidence.source_descriptors descriptor ON descriptor.tenant_id=item.tenant_id
                      AND descriptor.source_instance_id=item.source_instance_id
                      AND descriptor.descriptor_version=item.source_descriptor_version
                    WHERE route.tenant_id=auth_head.tenant_id AND route.event_id=auth_head.route_event_id
                      AND descriptor.source_type IN ('erp_synthetic','sap_b1') AND NOT EXISTS (
                        SELECT 1 FROM connector_runtime.ingestion_installations runtime
                        JOIN ingestion.normalized_delivery_receipts receipt
                          ON receipt.tenant_id=runtime.tenant_id AND receipt.evidence_id=item.evidence_id
                          AND receipt.validated_authority->>'connector_installation_id'=runtime.connector_installation_id
                          AND receipt.validated_authority->>'installation_generation'=runtime.installation_generation::text
                          AND receipt.validated_authority->>'authority_digest'=runtime.authority_digest
                        WHERE runtime.tenant_id=item.tenant_id AND runtime.source_instance_id=item.source_instance_id
                          AND runtime.source_type=descriptor.source_type AND runtime.enabled AND NOT runtime.paused
                          AND receipt.outcome='EVIDENCE_STORED_PENDING_GROUNDING'
                          AND EXISTS (SELECT 1 FROM connector_runtime.ingestion_resources resource
                            WHERE resource.tenant_id=runtime.tenant_id AND resource.source_instance_id=runtime.source_instance_id
                              AND resource.connector_installation_id=runtime.connector_installation_id
                              AND resource.installation_generation=runtime.installation_generation AND resource.enabled
                              AND resource.resource_id IN (split_part(item.source_item_key,'/',2),
                                split_part(item.source_item_key,'/',2)||':live',split_part(item.source_item_key,'/',2)||':backfill'))
                      )
                  )
                """,
                (str(tenant_id), route_event_id, digest),
            ).fetchone()
        return row is not None

    def _authority_snapshot(
        self, cursor: Any, work: dict[str, Any], principal: PrincipalContext
    ) -> tuple[dict[str, object], frozenset[str], str | None]:
        tenant = str(work["tenant_id"])
        source = str(work["source_instance_id"])
        installation = cursor.execute(
            "SELECT * FROM ingestion.installation_authorization_heads "
            "WHERE tenant_id = %s AND source_instance_id = %s",
            (tenant, source),
        ).fetchone()
        claim = work["primary_object_claim"]
        primary = cursor.execute(
            """
            SELECT * FROM ingestion.primary_lifecycle_heads
            WHERE tenant_id = %s AND source_instance_id = %s
              AND reference_namespace = %s AND reference_value = %s
            """,
            (tenant, source, claim["reference_namespace"], claim["reference_value"]),
        ).fetchone()
        item = cursor.execute(
            "SELECT * FROM ingestion.item_lifecycle_heads "
            "WHERE tenant_id = %s AND source_instance_id = %s AND source_item_key = %s",
            (tenant, source, work["source_item_key"]),
        ).fetchone()
        scopes = []
        for kind, namespace, value in (
            ("installation", "connector.installation.id", work["connector_installation_id"]),
            ("primary", claim["reference_namespace"], claim["reference_value"]),
            ("item", "source.item.key", work["source_item_key"]),
        ):
            scope = cursor.execute(
                """
                SELECT * FROM ingestion.scope_authorization_heads
                WHERE tenant_id = %s AND source_instance_id = %s AND scope_kind = %s
                  AND reference_value = %s AND reference_namespace = %s
                """,
                (tenant, source, kind, value, namespace),
            ).fetchone()
            scopes.append(scope)
        snapshot: dict[str, object] = {
            "installation_version": (
                None if installation is None else installation["authority_version"]
            ),
            "primary_lifecycle_version": (
                None if primary is None else primary["authority_version"]
            ),
            "item_lifecycle_version": None if item is None else item["authority_version"],
            "scope_versions": [
                None if scope is None else scope["authority_version"] for scope in scopes
            ],
            "primary_object_id": work["primary_object_id"],
            "current_head_evidence_id": work["current_head_evidence_id"],
        }
        if installation is None or not installation["active"]:
            return snapshot, frozenset(), "installation_inactive_or_unknown"
        if installation["connector_installation_id"] != work["connector_installation_id"]:
            return snapshot, frozenset(), "installation_generation_mismatch"
        witness = cursor.execute(
            """SELECT cluster_id, stream_name, partition_id, offset_id, validated_authority
               FROM ingestion.normalized_delivery_receipts
               WHERE tenant_id=%s AND evidence_id=%s AND grounding_work_id=%s
                 AND outcome='EVIDENCE_STORED_PENDING_GROUNDING'
                 AND validated_authority @> %s::jsonb
               ORDER BY committed_at, cluster_id, stream_name, partition_id, offset_id LIMIT 1""",
            (
                tenant,
                work["evidence_id"],
                work["grounding_work_id"],
                json.dumps(
                    {
                        "tenant_id": tenant,
                        "source_instance_id": source,
                        "connector_installation_id": work["connector_installation_id"],
                        "installation_generation": installation["installation_generation"],
                        "source_type": work["source_type"],
                    }
                ),
            ),
        ).fetchone()
        snapshot["verified_recapture"] = witness
        if (
            installation["installation_generation"] != work["installation_generation"]
            and witness is None
        ):
            return snapshot, frozenset(), "installation_generation_mismatch"
        if work["source_type"] in {"erp_synthetic", "sap_b1"}:
            # Synthetic approval starts at the existing acquisition ledger; there is no
            # provider onboarding snapshot. Never let a missing lifecycle JOIN bypass it.
            runtime = cursor.execute(
                """SELECT installation_generation,authority_digest,enabled,paused
                   FROM connector_runtime.ingestion_installations
                   WHERE tenant_id=%s AND source_instance_id=%s
                     AND connector_installation_id=%s AND source_type=%s
                     AND EXISTS (SELECT 1 FROM connector_runtime.ingestion_resources resource
                       WHERE resource.tenant_id=ingestion_installations.tenant_id
                         AND resource.source_instance_id=ingestion_installations.source_instance_id
                         AND resource.connector_installation_id=ingestion_installations.connector_installation_id
                         AND resource.installation_generation=ingestion_installations.installation_generation
                         AND resource.enabled AND resource.resource_id IN (%s,%s,%s))""",
                (
                    tenant,
                    source,
                    work["connector_installation_id"],
                    work["source_type"],
                    claim["reference_value"].split("/")[-1],
                    claim["reference_value"].split("/")[-1] + ":live",
                    claim["reference_value"].split("/")[-1] + ":backfill",
                ),
            ).fetchone()
            if (
                runtime is None
                or not runtime["enabled"]
                or runtime["paused"]
                or runtime["installation_generation"] != installation["installation_generation"]
                or witness is None
                or witness["validated_authority"].get("authority_digest")
                != runtime["authority_digest"]
            ):
                return snapshot, frozenset(), "synthetic_source_inactive_or_unverified"
            snapshot[
                "synthetic_authority_digest"
                if work["source_type"] == "erp_synthetic"
                else "sap_b1_authority_digest"
            ] = runtime["authority_digest"]
        native = cursor.execute(
            """SELECT runtime.installation_generation, runtime.authority_digest,
                      runtime.enabled, runtime.paused,
                      lifecycle.installation_generation AS generation,
                      lifecycle.snapshot->>'state' AS state, lifecycle.snapshot AS lifecycle_snapshot
               FROM connector_runtime.ingestion_installations runtime
               JOIN LATERAL (
                   SELECT installation_generation, snapshot
                   FROM connector_runtime.source_connection_snapshots
                   WHERE tenant_id=runtime.tenant_id
                     AND connector_installation_id=runtime.connector_installation_id
                   ORDER BY installation_generation DESC LIMIT 1
               ) lifecycle ON true
               WHERE runtime.tenant_id=%s AND runtime.source_instance_id=%s
                 AND runtime.connector_installation_id=%s
                 AND runtime.source_type IN ('github','jira','slack','miro','figma','grafana',
                                             'discord','telegram','ashby','hibob','aws')
                 AND runtime.source_type=%s""",
            (tenant, source, work["connector_installation_id"], work["source_type"]),
        ).fetchone()
        if native is not None:
            managed_source = {
                "generation": native["generation"],
                "authority_digest": native["authority_digest"],
            }
            snapshot["managed_source"] = managed_source
            if work["source_type"] == "aws":
                managed_source["aws_authority_reference"] = native["lifecycle_snapshot"].get(
                    "authority_reference"
                )
            if (
                not native["enabled"]
                or native["paused"]
                or native["state"] not in {"active", "healthy"}
                or native["generation"] != installation["installation_generation"]
                or native["installation_generation"] != installation["installation_generation"]
                or witness is None
                or witness["validated_authority"].get("source_type") != work["source_type"]
            ):
                return snapshot, frozenset(), "managed_source_inactive_or_unverified"
        if primary is None or primary["lifecycle_state"] != "active":
            return snapshot, frozenset(), "primary_inactive_or_unknown"
        if item is None or item["lifecycle_state"] != "active":
            return snapshot, frozenset(), "item_inactive_or_unknown"
        if work["current_head_evidence_id"] != work["evidence_id"]:
            return snapshot, frozenset(), "evidence_is_not_current_head"
        if work["primary_object_id"] is None:
            return snapshot, frozenset(), "required_primary_is_not_resolved"
        arrival = work["arrival_access_assertion"]
        custody_fence = arrival.get("custody_fence_compartments", [])
        if not isinstance(custody_fence, list) or not all(
            isinstance(item, str) for item in custody_fence
        ):
            return snapshot, frozenset(), "custody_fence_malformed"
        visibility_compartments = principal.compartments.union(custody_fence)
        cursor.execute(
            "SELECT evidence.current_grounding_evidence_visible(%s,%s,%s,%s::text[]) AS visible",
            (
                tenant,
                work["evidence_id"],
                str(principal.principal_id),
                sorted(visibility_compartments),
            ),
        )
        visibility = cursor.fetchone()
        if visibility is None or not visibility["visible"]:
            return snapshot, frozenset(), "document_entitlement_denied"
        if any(scope is None or scope["access_state"] != "allowed" for scope in scopes):
            return snapshot, frozenset(), "access_scope_denied_or_unknown"
        required = frozenset(arrival["required_compartments"]).union(
            *(frozenset(scope["required_compartments"]) for scope in scopes)
        )
        if not required <= principal.compartments:
            return snapshot, required, "principal_lacks_current_compartments"
        return snapshot, required, None

    def _decide(
        self,
        cursor: Any,
        work: dict[str, Any],
        *,
        principal: PrincipalContext | None,
        snapshot: dict[str, object],
        reason: str | None,
    ) -> AuthorizationDecisionV1:
        now = self._clock.now()
        ready = principal is not None
        decision: Literal["READY_FOR_THINK", "ACCESS_PARKED"] = (
            "READY_FOR_THINK" if ready else "ACCESS_PARKED"
        )
        principal_digest = None if principal is None else _principal_digest(principal)
        snapshot = {**snapshot, "reason": reason}
        decision_id = _digest(
            {
                "work": work["grounding_work_id"],
                "decision": decision,
                "principal_digest": principal_digest,
                "snapshot": snapshot,
            }
        )
        cursor.execute(
            """
            INSERT INTO evidence.route_authorization_decisions (
                tenant_id, authorization_decision_id, route_event_id, grounding_work_id,
                decision, principal_id, principal_policy_version, principal_digest,
                authority_snapshot, decided_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (tenant_id, authorization_decision_id) DO NOTHING
            """,
            (
                work["tenant_id"],
                decision_id,
                work["route_event_id"],
                work["grounding_work_id"],
                decision,
                None if principal is None else str(principal.principal_id),
                None if principal is None else principal.policy_version,
                principal_digest,
                json.dumps(snapshot, sort_keys=True),
                now,
            ),
        )
        cursor.execute(
            """
            INSERT INTO evidence.route_authorization_heads (
                tenant_id, route_event_id, authorization_decision_id, authorized,
                principal_id, principal_policy_version, principal_digest, updated_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (tenant_id, route_event_id) DO UPDATE
            SET authorization_decision_id = EXCLUDED.authorization_decision_id,
                authorized = EXCLUDED.authorized, principal_id = EXCLUDED.principal_id,
                principal_policy_version = EXCLUDED.principal_policy_version,
                principal_digest = EXCLUDED.principal_digest, updated_at = EXCLUDED.updated_at
            """,
            (
                work["tenant_id"],
                work["route_event_id"],
                decision_id,
                ready,
                None if principal is None else str(principal.principal_id),
                None if principal is None else principal.policy_version,
                principal_digest,
                now,
            ),
        )
        required = snapshot.get("required_compartments", []) if ready else []
        cursor.execute(
            """
            UPDATE evidence.evidence_authorization_heads
            SET authorized = %s, required_compartments = %s, principal_id = %s,
                principal_policy_version = %s, principal_digest = %s,
                authority_snapshot = %s, updated_at = %s
            WHERE tenant_id = %s AND evidence_id = %s
            """,
            (
                ready,
                required,
                None if principal is None else str(principal.principal_id),
                None if principal is None else principal.policy_version,
                principal_digest,
                json.dumps(snapshot, sort_keys=True),
                now,
                work["tenant_id"],
                work["evidence_id"],
            ),
        )
        cursor.execute(
            "UPDATE evidence.route_readiness SET current_decision = %s, updated_at = %s "
            "WHERE tenant_id = %s AND route_event_id = %s",
            (
                "READY_FOR_THINK" if ready else None,
                now,
                work["tenant_id"],
                work["route_event_id"],
            ),
        )
        cursor.execute(
            "UPDATE ingestion.grounding_readiness_work SET current_state = %s, updated_at = %s "
            "WHERE tenant_id = %s AND grounding_work_id = %s",
            (decision, now, work["tenant_id"], work["grounding_work_id"]),
        )
        return AuthorizationDecisionV1(
            decision=decision,
            tenant_id=TenantId(work["tenant_id"]),
            grounding_work_id=work["grounding_work_id"],
            route_event_id=work["route_event_id"],
            evidence_id=EvidenceId(work["evidence_id"]),
            principal_digest=principal_digest,
            decided_at=now,
        )

    def _record_head(
        self,
        connection: Connection[Any],
        *,
        transition_table: str,
        head_table: str,
        identity: tuple[str, ...],
        values: dict[str, object],
    ) -> bool:
        lock_key = ":".join(str(values[column]) for column in identity)
        connection.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
            (f"authorization-head:{head_table}:{lock_key}",),
        )
        digest = _authority_digest(values)
        now = self._clock.now()
        columns = (*values.keys(), "payload_digest", "recorded_at")
        placeholders = ", ".join(["%s"] * len(columns))
        connection.execute(
            f"INSERT INTO {transition_table} ({', '.join(columns)}) "
            f"VALUES ({placeholders}) ON CONFLICT DO NOTHING",
            (*values.values(), digest, now),
        )
        where = " AND ".join(f"{column} = %s" for column in identity)
        keys = tuple(values[column] for column in identity)
        generation_column = (
            ", installation_generation" if "installation_generation" in values else ""
        )
        existing = connection.execute(
            f"SELECT authority_version, payload_digest{generation_column} "
            f"FROM {head_table} WHERE {where} FOR UPDATE",
            keys,
        ).fetchone()
        version_value = values["authority_version"]
        if not isinstance(version_value, int):
            raise TypeError("authority version must be an integer")
        version = version_value
        if existing is not None:
            proposed_generation = values.get("installation_generation")
            if (
                isinstance(proposed_generation, int)
                and existing[2] is not None
                and proposed_generation < int(existing[2])
            ):
                raise ValueError("installation generation is stale")
            current_version, current_digest = int(existing[0]), str(existing[1])
            if version < current_version:
                raise _StaleAuthorityVersion("authority version is stale")
            if version == current_version:
                if digest != current_digest:
                    raise ValueError("authority version conflict")
                return False
        head_values = {**values, "payload_digest": digest, "updated_at": now}
        head_columns = tuple(head_values)
        updates = ", ".join(
            f"{column} = EXCLUDED.{column}" for column in head_columns if column not in identity
        )
        connection.execute(
            f"INSERT INTO {head_table} ({', '.join(head_columns)}) "
            f"VALUES ({', '.join(['%s'] * len(head_columns))}) "
            f"ON CONFLICT ({', '.join(identity)}) DO UPDATE SET {updates}",
            tuple(head_values.values()),
        )
        return True

    def _invalidate(
        self,
        connection: Connection[Any],
        predicate: str,
        parameters: tuple[object, ...],
        *,
        reason: str,
    ) -> None:
        now = self._clock.now()
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                f"""
                SELECT work.tenant_id, work.grounding_work_id, work.route_event_id,
                       work.evidence_id
                FROM ingestion.grounding_readiness_work AS work
                JOIN evidence.items AS evidence
                  ON evidence.tenant_id = work.tenant_id
                 AND evidence.evidence_id = work.evidence_id
                WHERE {predicate}
                  AND work.current_state IN (
                      'GROUNDING_COMPLETE_PENDING_AUTHORIZATION',
                      'ACCESS_PARKED', 'READY_FOR_THINK'
                  )
                FOR UPDATE OF work
                """,
                parameters,
            )
            rows = cursor.fetchall()
            for work in rows:
                decision_id = _digest(
                    {"work": work["grounding_work_id"], "reason": reason, "at": now.isoformat()}
                )
                cursor.execute(
                    """
                    INSERT INTO evidence.route_authorization_decisions (
                        tenant_id, authorization_decision_id, route_event_id,
                        grounding_work_id, decision, authority_snapshot, decided_at
                    ) VALUES (%s, %s, %s, %s, 'ACCESS_PARKED', %s, %s)
                    """,
                    (
                        work["tenant_id"],
                        decision_id,
                        work["route_event_id"],
                        work["grounding_work_id"],
                        json.dumps({"reason": reason}),
                        now,
                    ),
                )
                cursor.execute(
                    """
                    INSERT INTO evidence.route_authorization_heads (
                        tenant_id, route_event_id, authorization_decision_id,
                        authorized, updated_at
                    ) VALUES (%s, %s, %s, false, %s)
                    ON CONFLICT (tenant_id, route_event_id) DO UPDATE
                    SET authorization_decision_id = EXCLUDED.authorization_decision_id,
                        authorized = false, principal_id = NULL,
                        principal_policy_version = NULL, principal_digest = NULL,
                        updated_at = EXCLUDED.updated_at
                    """,
                    (work["tenant_id"], work["route_event_id"], decision_id, now),
                )
            cursor.execute(
                f"""
                UPDATE evidence.evidence_authorization_heads AS auth_head
                SET authorized = false, required_compartments = ARRAY[]::text[],
                    principal_id = NULL, principal_policy_version = NULL,
                    principal_digest = NULL,
                    authority_snapshot = %s, updated_at = %s
                FROM ingestion.grounding_readiness_work AS work
                JOIN evidence.items AS evidence
                  ON evidence.tenant_id = work.tenant_id
                 AND evidence.evidence_id = work.evidence_id
                WHERE auth_head.tenant_id = work.tenant_id
                  AND auth_head.evidence_id = work.evidence_id
                  AND {predicate}
                """,
                (json.dumps({"reason": reason}), now, *parameters),
            )
            cursor.execute(
                f"""
                UPDATE evidence.route_readiness AS readiness
                SET current_decision = NULL, updated_at = %s
                FROM ingestion.grounding_readiness_work AS work
                JOIN evidence.items AS evidence
                  ON evidence.tenant_id = work.tenant_id
                 AND evidence.evidence_id = work.evidence_id
                WHERE readiness.tenant_id = work.tenant_id
                  AND readiness.route_event_id = work.route_event_id
                  AND {predicate}
                """,
                (now, *parameters),
            )
            cursor.execute(
                f"""
                UPDATE ingestion.grounding_readiness_work AS work
                SET current_state = 'ACCESS_PARKED', updated_at = %s
                FROM evidence.items AS evidence
                WHERE evidence.tenant_id = work.tenant_id
                  AND evidence.evidence_id = work.evidence_id
                  AND work.current_state IN (
                      'GROUNDING_COMPLETE_PENDING_AUTHORIZATION',
                      'ACCESS_PARKED', 'READY_FOR_THINK'
                  )
                  AND {predicate}
                """,
                (now, *parameters),
            )


def _authority_digest(values: dict[str, object]) -> str:
    # Keep pre-007 scope digests byte-compatible with the nullable generation column.
    return _digest(
        {
            key: value
            for key, value in values.items()
            if key != "installation_generation" or value is not None
        }
    )


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def _principal_digest(principal: PrincipalContext) -> str:
    return _digest(principal.model_dump(mode="json"))
