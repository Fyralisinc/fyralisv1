from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, nullcontext
from datetime import datetime
from typing import Any, Protocol, cast

from psycopg import Connection, sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.evidence.document_types import (
    DocumentCitationMetadata,
    DocumentEntitlement,
    DocumentEntitlementReceipt,
    DocumentHeadLineage,
    DocumentIngestReceipt,
    DocumentManifest,
    DocumentRouteEvent,
    NormalizedDocumentRevision,
    PriorDocumentSection,
)
from fyralis.evidence.errors import (
    EvidenceCommandConflict,
    EvidencePayloadConflict,
    OutboxClaimConflict,
    SourceDescriptorConflict,
    SourceDescriptorNotFound,
)
from fyralis.evidence.payload import (
    evidence_id_for,
    route_event_id,
    source_descriptor_digest,
    stable_payload_digest,
)
from fyralis.evidence.revision import classify_revision
from fyralis.evidence.types import (
    AppendDisposition,
    AppendResult,
    Evidence,
    EvidenceCandidate,
    EvidenceKind,
    EvidenceRouteEvent,
    OutboxStatus,
    RevisionCapability,
    RouteReadinessPolicy,
    SemanticRoute,
    SourceDescriptor,
    SourceHead,
)
from fyralis.foundation import (
    AccessLabel,
    Clock,
    EvidenceId,
    PrincipalContext,
    SourceInstanceId,
    SystemClock,
    TenantId,
    can_read,
)

ConnectionFactory = Callable[[], AbstractContextManager[Connection[Any]]]


class FaultInjector(Protocol):
    def hit(self, point: str) -> None: ...


class EvidenceLedger:
    """The sole PostgreSQL writer and canonical reader for Evidence."""

    def __init__(
        self,
        connect: ConnectionFactory,
        *,
        clock: Clock | None = None,
        fault_injector: FaultInjector | None = None,
    ) -> None:
        self._connect = connect
        self._clock = clock or SystemClock()
        self._fault_injector = fault_injector

    def on_connection(self, connection: Connection[Any]) -> "EvidenceLedger":
        """Use the caller's transaction for nested Evidence operations."""
        return EvidenceLedger(
            lambda: nullcontext(connection),
            clock=self._clock,
            fault_injector=self._fault_injector,
        )

    def register_source(self, descriptor: SourceDescriptor) -> SourceDescriptor:
        digest = source_descriptor_digest(descriptor)
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(
                cursor,
                f"source-descriptor:{descriptor.tenant_id}:{descriptor.source_instance_id}",
            )
            cursor.execute(
                """
                    SELECT revision_capability
                    FROM evidence.source_descriptors
                    WHERE tenant_id = %s AND source_instance_id = %s
                    ORDER BY descriptor_version DESC
                    LIMIT 1
                    """,
                (str(descriptor.tenant_id), str(descriptor.source_instance_id)),
            )
            prior = cursor.fetchone()
            if (
                prior is not None
                and prior["revision_capability"] != descriptor.revision_capability.value
            ):
                raise SourceDescriptorConflict(
                    "revision capability cannot change for an existing source instance"
                )
            cursor.execute(
                """
                    SELECT payload_digest
                    FROM evidence.source_descriptors
                    WHERE tenant_id = %s
                      AND source_instance_id = %s
                      AND descriptor_version = %s
                    """,
                (
                    str(descriptor.tenant_id),
                    str(descriptor.source_instance_id),
                    descriptor.descriptor_version,
                ),
            )
            existing = cursor.fetchone()
            if existing is not None:
                if existing["payload_digest"] != digest:
                    raise SourceDescriptorConflict(
                        "source descriptor replay changed immutable fields"
                    )
                return descriptor
            cursor.execute(
                """
                    INSERT INTO evidence.source_descriptors (
                        tenant_id,
                        source_instance_id,
                        descriptor_version,
                        source_type,
                        semantic_role,
                        authority_notes,
                        freshness_notes,
                        revision_capability,
                        payload_digest,
                        registered_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                (
                    str(descriptor.tenant_id),
                    str(descriptor.source_instance_id),
                    descriptor.descriptor_version,
                    descriptor.source_type,
                    descriptor.semantic_role,
                    descriptor.authority_notes,
                    descriptor.freshness_notes,
                    descriptor.revision_capability.value,
                    digest,
                    now,
                ),
            )
            self._hit("after_source_descriptor_insert")
        return descriptor

    def descriptor(
        self, tenant_id: TenantId, source_instance_id: SourceInstanceId, version: int
    ) -> SourceDescriptor:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                    SELECT * FROM evidence.source_descriptors
                    WHERE tenant_id = %s
                      AND source_instance_id = %s
                      AND descriptor_version = %s
                    """,
                (str(tenant_id), str(source_instance_id), version),
            )
            row = cursor.fetchone()
            if row is None:
                raise SourceDescriptorNotFound(
                    f"no SourceDescriptor {source_instance_id} version {version}"
                )
            return _row_to_descriptor(row)

    def append_for_identity(self, candidate: EvidenceCandidate, command_id: str) -> AppendResult:
        """Append durably with an unclaimable route until this command completes identity."""
        return self._append(candidate, command_id, identity_hold=True)

    def release_identity_route(self, tenant_id: TenantId, command_id: str) -> None:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            receipt = _load_receipt(cursor, tenant_id, command_id)
            if receipt is None:
                raise EvidenceCommandConflict("identity append receipt is absent")
            result = _result_from_receipt(cursor, receipt)
            self._check_identity_route(cursor, result, command_id)
            cursor.execute(
                "UPDATE evidence.route_outbox SET identity_ready=true "
                "WHERE tenant_id=%s AND identity_command_id=%s",
                (str(tenant_id), command_id),
            )

    @staticmethod
    def _check_identity_route(cursor: Any, result: AppendResult, command_id: str) -> None:
        cursor.execute(
            "SELECT identity_command_id FROM evidence.route_outbox "
            "WHERE tenant_id=%s AND evidence_id=%s AND reassessment_of_event_id IS NULL",
            (str(result.evidence.candidate.tenant_id), str(result.evidence.evidence_id)),
        )
        rows = cursor.fetchall()
        if any(row["identity_command_id"] != command_id for row in rows):
            raise EvidenceCommandConflict("Evidence route is owned by another ingestion path")

    def append(
        self,
        candidate: EvidenceCandidate,
        command_id: str,
        *,
        route_readiness_policy: RouteReadinessPolicy | None = None,
    ) -> AppendResult:
        return self._append(
            candidate,
            command_id,
            identity_hold=False,
            route_readiness_policy=route_readiness_policy,
        )

    def _append(
        self,
        candidate: EvidenceCandidate,
        command_id: str,
        *,
        identity_hold: bool,
        route_readiness_policy: RouteReadinessPolicy | None = None,
    ) -> AppendResult:
        if not command_id.strip():
            raise ValueError("command_id cannot be blank")
        digest = stable_payload_digest(candidate)
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(cursor, f"append:{candidate.tenant_id}:{command_id}")
            receipt = _load_receipt(cursor, candidate.tenant_id, command_id)
            if receipt is not None:
                if receipt["request_digest"] != digest:
                    raise EvidenceCommandConflict(
                        "command replay changed its EvidenceCandidate payload"
                    )
                result = _result_from_receipt(cursor, receipt)
                if identity_hold:
                    self._check_identity_route(cursor, result, command_id)
                return result

            descriptor = _latest_descriptor(
                cursor, candidate.tenant_id, candidate.source_instance_id
            )
            cursor.execute(
                """
                    INSERT INTO evidence.source_items (
                        tenant_id,
                        source_instance_id,
                        source_item_key,
                        revision_capability,
                        updated_at
                    ) VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (tenant_id, source_instance_id, source_item_key) DO NOTHING
                    """,
                (
                    str(candidate.tenant_id),
                    str(candidate.source_instance_id),
                    candidate.source_item_key,
                    descriptor.revision_capability.value,
                    now,
                ),
            )
            self._hit("after_source_item_upsert")
            cursor.execute(
                """
                    SELECT * FROM evidence.source_items
                    WHERE tenant_id = %s
                      AND source_instance_id = %s
                      AND source_item_key = %s
                    FOR UPDATE
                    """,
                (
                    str(candidate.tenant_id),
                    str(candidate.source_instance_id),
                    candidate.source_item_key,
                ),
            )
            source_item = cursor.fetchone()
            if source_item is None:
                raise RuntimeError("source item disappeared after insert")
            if source_item["revision_capability"] != descriptor.revision_capability.value:
                raise SourceDescriptorConflict(
                    "selected descriptor conflicts with the source item's revision capability"
                )
            head = _source_head_from_row(source_item)

            cursor.execute(
                """
                    SELECT * FROM evidence.items
                    WHERE tenant_id = %s
                      AND source_instance_id = %s
                      AND source_item_key = %s
                      AND revision_key = %s
                    """,
                (
                    str(candidate.tenant_id),
                    str(candidate.source_instance_id),
                    candidate.source_item_key,
                    candidate.revision_key,
                ),
            )
            existing = cursor.fetchone()
            if existing is not None:
                if existing["stable_payload_digest"] != digest:
                    raise EvidencePayloadConflict(
                        "the same source revision has different immutable payload fields"
                    )
                result = AppendResult(
                    evidence=_row_to_evidence(existing),
                    disposition=AppendDisposition.DUPLICATE,
                    semantic_route=SemanticRoute.NONE,
                    old_head_evidence_id=None if head is None else head.evidence_id,
                    new_head_evidence_id=None if head is None else head.evidence_id,
                )
                if identity_hold:
                    self._check_identity_route(cursor, result, command_id)
                _insert_receipt(cursor, candidate.tenant_id, command_id, digest, result, now)
                self._hit("after_receipt_insert")
                return result

            predecessor_is_known = _revision_exists(
                cursor,
                candidate,
                candidate.predecessor_revision_key,
            )
            decision = classify_revision(
                descriptor.revision_capability,
                candidate,
                head,
                predecessor_is_known,
            )
            sequence = _next_sequence(cursor, candidate.tenant_id)
            self._hit("after_sequence_increment")
            evidence_id = EvidenceId(evidence_id_for(candidate))
            cursor.execute(
                """
                    INSERT INTO evidence.items (
                        tenant_id,
                        evidence_id,
                        evidence_sequence,
                        source_instance_id,
                        source_descriptor_version,
                        source_item_key,
                        revision_key,
                        predecessor_revision_key,
                        revision_order,
                        evidence_kind,
                        content,
                        source_created_at,
                        source_updated_at,
                        author_locator,
                        source_locator,
                        access_compartments,
                        attributes,
                        stable_payload_digest,
                        recorded_at,
                        historical_no_semantic_route
                    ) VALUES (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                    )
                    """,
                (
                    str(candidate.tenant_id),
                    str(evidence_id),
                    sequence,
                    str(candidate.source_instance_id),
                    descriptor.descriptor_version,
                    candidate.source_item_key,
                    candidate.revision_key,
                    candidate.predecessor_revision_key,
                    candidate.revision_order,
                    candidate.kind.value,
                    candidate.content,
                    candidate.source_created_at,
                    candidate.source_updated_at,
                    candidate.author_locator,
                    candidate.source_locator,
                    sorted(candidate.access.required_compartments),
                    Jsonb([list(item) for item in candidate.attributes]),
                    digest,
                    now,
                    decision.suppress_semantic_route,
                ),
            )
            self._hit("after_evidence_insert")
            old_head_id = None if head is None else head.evidence_id
            if decision.move_head:
                cursor.execute(
                    """
                        UPDATE evidence.source_items
                        SET current_head_evidence_id = %s,
                            current_head_revision_key = %s,
                            current_head_revision_order = %s,
                            updated_at = %s
                        WHERE tenant_id = %s
                          AND source_instance_id = %s
                          AND source_item_key = %s
                        """,
                    (
                        str(evidence_id),
                        candidate.revision_key,
                        candidate.revision_order,
                        now,
                        str(candidate.tenant_id),
                        str(candidate.source_instance_id),
                        candidate.source_item_key,
                    ),
                )
                self._hit("after_head_update")
                new_head_id: EvidenceId | None = evidence_id
            else:
                new_head_id = old_head_id

            if decision.anomaly is not None:
                anomaly_kind = (
                    "revision_gap"
                    if decision.disposition == AppendDisposition.INSERTED_REVISION_GAP
                    else "revision_conflict"
                )
                cursor.execute(
                    """
                        INSERT INTO evidence.revision_anomalies (
                            tenant_id,
                            evidence_id,
                            anomaly_kind,
                            head_evidence_id,
                            detail,
                            recorded_at
                        ) VALUES (%s, %s, %s, %s, %s, %s)
                        """,
                    (
                        str(candidate.tenant_id),
                        str(evidence_id),
                        anomaly_kind,
                        None if old_head_id is None else str(old_head_id),
                        decision.anomaly,
                        now,
                    ),
                )
                self._hit("after_anomaly_insert")

            result = AppendResult(
                evidence=Evidence(
                    evidence_id=evidence_id,
                    evidence_sequence=sequence,
                    source_descriptor_version=descriptor.descriptor_version,
                    candidate=candidate,
                    stable_payload_digest=digest,
                    recorded_at=now,
                    historical_no_semantic_route=decision.suppress_semantic_route,
                ),
                disposition=decision.disposition,
                semantic_route=decision.route,
                old_head_evidence_id=old_head_id,
                new_head_evidence_id=new_head_id,
            )
            if decision.route != SemanticRoute.NONE:
                if new_head_id is None:
                    raise RuntimeError("a semantic route requires a new head")
                _insert_outbox(cursor, result, now, route_readiness_policy)
                if identity_hold:
                    cursor.execute(
                        "UPDATE evidence.route_outbox "
                        "SET identity_ready=false, identity_command_id=%s "
                        "WHERE tenant_id=%s AND evidence_id=%s "
                        "AND reassessment_of_event_id IS NULL",
                        (command_id, str(candidate.tenant_id), str(evidence_id)),
                    )
                self._hit("after_outbox_insert")
            _insert_receipt(cursor, candidate.tenant_id, command_id, digest, result, now)
            self._hit("after_receipt_insert")
            return result

    def get(
        self, tenant_id: TenantId, evidence_id: EvidenceId, principal: PrincipalContext
    ) -> Evidence | None:
        return self._get_with_visibility(
            tenant_id,
            evidence_id,
            principal,
            visibility_function="current_document_evidence_visible",
        )

    def get_for_grounding(
        self, tenant_id: TenantId, evidence_id: EvidenceId, principal: PrincipalContext
    ) -> Evidence | None:
        """Read pending source Evidence for exact grounding without granting ordinary visibility."""
        return self._get_with_visibility(
            tenant_id,
            evidence_id,
            principal,
            visibility_function="current_grounding_evidence_visible",
        )

    def _get_with_visibility(
        self,
        tenant_id: TenantId,
        evidence_id: EvidenceId,
        principal: PrincipalContext,
        *,
        visibility_function: str,
    ) -> Evidence | None:
        if principal.tenant_id != tenant_id:
            return None
        if visibility_function not in {
            "current_document_evidence_visible",
            "current_grounding_evidence_visible",
        }:
            raise ValueError("unsupported Evidence visibility function")
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT item.*, (auth_head.authorized AND auth_head.principal_id = %s
                       AND auth_head.principal_policy_version = %s
                       AND auth_head.required_compartments <@ %s::text[]) AS current_authorized
                FROM evidence.items AS item
                LEFT JOIN evidence.evidence_authorization_heads AS auth_head
                  ON auth_head.tenant_id = item.tenant_id
                 AND auth_head.evidence_id = item.evidence_id
                WHERE item.tenant_id = %s AND item.evidence_id = %s
                """,
                (
                    str(principal.principal_id),
                    principal.policy_version,
                    sorted(principal.compartments),
                    str(tenant_id),
                    str(evidence_id),
                ),
            )
            row = cursor.fetchone()
            if row is None:
                return None
            evidence = _row_to_evidence(row)
            cursor.execute(
                sql.SQL("SELECT evidence.{}(%s, %s, %s, %s::text[]) AS visible").format(
                    sql.Identifier(visibility_function)
                ),
                (
                    str(tenant_id),
                    str(evidence_id),
                    str(principal.principal_id),
                    sorted(principal.compartments),
                ),
            )
            visibility = cursor.fetchone()
            if visibility is None or not visibility["visible"]:
                return None
            if can_read(evidence.candidate.access, principal):
                return evidence
            if visibility_function != "current_document_evidence_visible" or not _custody_fenced(
                evidence.candidate
            ):
                return None
            return evidence if row["current_authorized"] is True else None

    def visible_ids(
        self, tenant_id: TenantId, evidence_ids: tuple[EvidenceId, ...], principal: PrincipalContext
    ) -> frozenset[EvidenceId]:
        return frozenset(
            EvidenceId(row["evidence_id"])
            for row in self._visible_source_rows(tenant_id, evidence_ids, principal)
        )

    def source_locators(
        self, tenant_id: TenantId, evidence_ids: tuple[EvidenceId, ...], principal: PrincipalContext
    ) -> dict[EvidenceId, str]:
        """Read citation metadata with the same current authority as full evidence."""
        return {
            EvidenceId(row["evidence_id"]): row["source_locator"]
            for row in self._visible_source_rows(tenant_id, evidence_ids, principal, locators=True)
        }

    def _visible_source_rows(
        self,
        tenant_id: TenantId,
        evidence_ids: tuple[EvidenceId, ...],
        principal: PrincipalContext,
        *,
        locators: bool = False,
    ) -> Iterator[dict[str, Any]]:
        if principal.tenant_id != tenant_id or not evidence_ids:
            return
        groups = sorted(principal.compartments)
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            # Ordinary evidence needs neither citation metadata nor custody attributes.
            cursor.execute(
                """
                WITH readable AS MATERIALIZED (
                    SELECT evidence_id FROM evidence.current_document_evidence_visible_ids(
                        %s, %s, %s, %s::text[]
                    ) visible(evidence_id)
                )
                SELECT item.evidence_id, item.source_locator, item.access_compartments,
                       item.custody_attributes,
                       (auth_head.authorized AND auth_head.principal_id = %s
                       AND auth_head.principal_policy_version = %s
                       AND auth_head.required_compartments <@ %s::text[]) AS current_authorized
                FROM readable
                JOIN LATERAL (
                    SELECT item.evidence_id, item.access_compartments,
                           CASE WHEN %s THEN item.source_locator END AS source_locator,
                           CASE WHEN NOT item.access_compartments <@ %s::text[]
                                THEN item.attributes END AS custody_attributes
                    FROM evidence.items item
                    WHERE item.tenant_id = %s AND item.evidence_id = readable.evidence_id
                    LIMIT 1
                ) item ON true
                LEFT JOIN evidence.evidence_authorization_heads AS auth_head
                  ON auth_head.tenant_id = %s
                 AND auth_head.evidence_id = item.evidence_id
                ORDER BY item.evidence_id
                """,
                (
                    str(tenant_id),
                    list(map(str, evidence_ids)),
                    str(principal.principal_id),
                    groups,
                    str(principal.principal_id),
                    principal.policy_version,
                    groups,
                    locators,
                    groups,
                    str(tenant_id),
                    str(tenant_id),
                ),
            )
            for row in cursor.fetchall():
                required = frozenset(row["access_compartments"])
                if required <= principal.compartments or (
                    _custody_fenced_access(row["custody_attributes"], required)
                    and row["current_authorized"] is True
                ):
                    yield row

    def get_many(
        self, tenant_id: TenantId, evidence_ids: tuple[EvidenceId, ...], principal: PrincipalContext
    ) -> tuple[Evidence, ...]:
        if principal.tenant_id != tenant_id or not evidence_ids:
            return ()
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT item.*, (auth_head.authorized AND auth_head.principal_id = %s
                       AND auth_head.principal_policy_version = %s
                       AND auth_head.required_compartments <@ %s::text[]) AS current_authorized
                FROM evidence.items AS item
                LEFT JOIN evidence.evidence_authorization_heads AS auth_head
                  ON auth_head.tenant_id = item.tenant_id
                 AND auth_head.evidence_id = item.evidence_id
                WHERE item.tenant_id = %s AND item.evidence_id = ANY(%s)
                  AND evidence.current_document_evidence_visible(
                      item.tenant_id, item.evidence_id, %s, %s::text[]
                  )
                ORDER BY item.evidence_id
                """,
                (
                    str(principal.principal_id),
                    principal.policy_version,
                    sorted(principal.compartments),
                    str(tenant_id),
                    list(map(str, evidence_ids)),
                    str(principal.principal_id),
                    sorted(principal.compartments),
                ),
            )
            visible: list[Evidence] = []
            for row in cursor.fetchall():
                evidence = _row_to_evidence(row)
                if can_read(evidence.candidate.access, principal) or (
                    _custody_fenced(evidence.candidate) and row["current_authorized"] is True
                ):
                    visible.append(evidence)
            return tuple(visible)

    def through_sequence(
        self, tenant_id: TenantId, maximum_sequence: int, principal: PrincipalContext
    ) -> tuple[Evidence, ...]:
        if maximum_sequence < 0:
            raise ValueError("maximum_sequence cannot be negative")
        if principal.tenant_id != tenant_id:
            return ()
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                    SELECT item.*, (auth_head.authorized AND auth_head.principal_id = %s
                       AND auth_head.principal_policy_version = %s
                       AND auth_head.required_compartments <@ %s::text[]) AS current_authorized
                    FROM evidence.items AS item
                    LEFT JOIN evidence.evidence_authorization_heads AS auth_head
                      ON auth_head.tenant_id = item.tenant_id
                     AND auth_head.evidence_id = item.evidence_id
                    WHERE item.tenant_id = %s AND item.evidence_sequence <= %s
                      AND evidence.current_document_evidence_visible(
                          item.tenant_id, item.evidence_id, %s, %s::text[]
                      )
                    ORDER BY item.evidence_sequence
                    """,
                (
                    str(principal.principal_id),
                    principal.policy_version,
                    sorted(principal.compartments),
                    str(tenant_id),
                    maximum_sequence,
                    str(principal.principal_id),
                    sorted(principal.compartments),
                ),
            )
            result: list[Evidence] = []
            for row in cursor.fetchall():
                evidence = _row_to_evidence(row)
                if can_read(evidence.candidate.access, principal):
                    result.append(evidence)
                    continue
                if not _custody_fenced(evidence.candidate):
                    continue
                if row["current_authorized"] is True:
                    result.append(evidence)
            return tuple(result)

    def append_document_revision(
        self,
        revision: NormalizedDocumentRevision,
        command_id: str,
    ) -> DocumentIngestReceipt:
        from fyralis.evidence.document_store import append_document_revision

        return append_document_revision(
            self._connect,
            self._clock,
            self._fault_injector,
            revision,
            command_id,
        )

    def verify_current_document_revision(
        self, revision: NormalizedDocumentRevision
    ) -> DocumentIngestReceipt | None:
        from fyralis.evidence.document_store import verify_current_document_revision

        return verify_current_document_revision(self._connect, revision)

    def append_document_entitlement(
        self,
        tenant_id: TenantId,
        source_instance_id: SourceInstanceId,
        document_key: str,
        entitlement: DocumentEntitlement,
        command_id: str,
        *,
        legacy_command_id: str | None = None,
    ) -> DocumentEntitlementReceipt:
        from fyralis.evidence.document_store import append_document_entitlement

        return append_document_entitlement(
            self._connect,
            self._clock,
            self._fault_injector,
            tenant_id,
            source_instance_id,
            document_key,
            entitlement,
            command_id,
            legacy_command_id=legacy_command_id,
        )

    def append_document_entitlement_if_current_attribute(
        self,
        tenant_id: TenantId,
        source_instance_id: SourceInstanceId,
        document_key: str,
        entitlement: DocumentEntitlement,
        command_id: str,
        *,
        attribute_key: str,
        attribute_value: str,
    ) -> DocumentEntitlementReceipt | None:
        from fyralis.evidence.document_store import (
            append_document_entitlement_if_current_attribute,
        )

        return append_document_entitlement_if_current_attribute(
            self._connect,
            self._clock,
            self._fault_injector,
            tenant_id,
            source_instance_id,
            document_key,
            entitlement,
            command_id,
            attribute_key=attribute_key,
            attribute_value=attribute_value,
        )

    def prior_document_sections(
        self,
        tenant_id: TenantId,
        source_instance_id: SourceInstanceId,
        document_key: str,
        revision_key: str | None,
    ) -> tuple[PriorDocumentSection, ...]:
        from fyralis.evidence.document_store import prior_document_sections

        return prior_document_sections(
            self._connect,
            tenant_id,
            source_instance_id,
            document_key,
            revision_key,
        )

    def current_document_lineage(
        self,
        tenant_id: TenantId,
        source_instance_id: SourceInstanceId,
        document_key: str,
    ) -> DocumentHeadLineage | None:
        from fyralis.evidence.document_store import current_document_lineage

        return current_document_lineage(
            self._connect,
            tenant_id,
            source_instance_id,
            document_key,
        )

    def current_document_keys_by_attribute(
        self,
        tenant_id: TenantId,
        source_instance_id: SourceInstanceId,
        attribute_key: str,
        attribute_value: str,
    ) -> tuple[str, ...]:
        from fyralis.evidence.document_store import current_document_keys_by_attribute

        return current_document_keys_by_attribute(
            self._connect,
            tenant_id,
            source_instance_id,
            attribute_key,
            attribute_value,
        )

    def document_manifest(
        self,
        tenant_id: TenantId,
        source_instance_id: SourceInstanceId,
        document_key: str,
        principal: PrincipalContext,
        *,
        revision_key: str | None = None,
    ) -> DocumentManifest | None:
        from fyralis.evidence.document_store import get_document_manifest

        return get_document_manifest(
            self._connect,
            tenant_id,
            source_instance_id,
            document_key,
            principal,
            revision_key=revision_key,
        )

    def claim_document_outbox(
        self,
        tenant_id: TenantId,
        worker_id: str,
        limit: int,
        lease_until: datetime,
        *,
        event_ids: tuple[str, ...] | None = None,
        source_instance_id: SourceInstanceId | None = None,
    ) -> tuple[DocumentRouteEvent, ...]:
        from fyralis.evidence.document_store import claim_document_outbox

        return claim_document_outbox(
            self._connect,
            self._clock,
            tenant_id,
            worker_id,
            limit,
            lease_until,
            event_ids=event_ids,
            source_instance_id=source_instance_id,
        )

    def acknowledge_document_outbox(
        self,
        tenant_id: TenantId,
        event_id: str,
        worker_id: str,
    ) -> None:
        from fyralis.evidence.document_store import acknowledge_document_outbox

        acknowledge_document_outbox(
            self._connect,
            self._clock,
            tenant_id,
            event_id,
            worker_id,
        )

    def current_document_versions(self, tenant_id: TenantId) -> tuple[int, int]:
        from fyralis.evidence.document_store import current_document_versions

        return current_document_versions(self._connect, tenant_id)

    def visible_evidence_ids(
        self,
        tenant_id: TenantId,
        evidence_ids: frozenset[EvidenceId],
        principal: PrincipalContext,
        *,
        catalog_version: int | None = None,
        entitlement_version: int | None = None,
    ) -> frozenset[EvidenceId]:
        from fyralis.evidence.document_store import visible_evidence_ids

        return visible_evidence_ids(
            self._connect,
            tenant_id,
            evidence_ids,
            principal,
            catalog_version=catalog_version,
            entitlement_version=entitlement_version,
        )

    def document_citation(
        self,
        tenant_id: TenantId,
        evidence_id: EvidenceId,
        *,
        catalog_version: int,
    ) -> DocumentCitationMetadata | None:
        return next(
            iter(
                self.document_citations(tenant_id, (evidence_id,), catalog_version=catalog_version)
            ),
            None,
        )

    def document_citations(
        self,
        tenant_id: TenantId,
        evidence_ids: tuple[EvidenceId, ...],
        *,
        catalog_version: int,
    ) -> tuple[DocumentCitationMetadata, ...]:
        from fyralis.evidence.document_store import document_citations

        return document_citations(
            self._connect, tenant_id, evidence_ids, catalog_version=catalog_version
        )

    def head(
        self,
        tenant_id: TenantId,
        source_instance_id: SourceInstanceId,
        source_item_key: str,
    ) -> SourceHead | None:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                    SELECT * FROM evidence.source_items
                    WHERE tenant_id = %s
                      AND source_instance_id = %s
                      AND source_item_key = %s
                    """,
                (str(tenant_id), str(source_instance_id), source_item_key),
            )
            row = cursor.fetchone()
            return None if row is None else _source_head_from_row(row)

    def claim_outbox(
        self,
        tenant_id: TenantId,
        worker_id: str,
        limit: int,
        lease_until: datetime,
        *,
        semantic_route: SemanticRoute | None = None,
        minimum: int = 1,
        source_instance_id: SourceInstanceId | None = None,
        source_principal: PrincipalContext | None = None,
    ) -> tuple[EvidenceRouteEvent, ...]:
        now = self._clock.now()
        if (source_instance_id is None) != (source_principal is None) or (
            source_principal is not None and source_principal.tenant_id != tenant_id
        ):
            raise ValueError("A scoped route claim requires an exact source and tenant principal")
        if not worker_id.strip():
            raise ValueError("worker_id cannot be blank")
        if not 1 <= limit <= 100:
            raise ValueError("outbox claim limit must be between 1 and 100")
        if not 1 <= minimum <= limit:
            raise ValueError("outbox claim minimum must be between 1 and limit")
        if lease_until.tzinfo is None or lease_until <= now:
            raise ValueError("lease_until must be a future timezone-aware instant")
        source_groups = sorted(source_principal.compartments) if source_principal else []
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                    WITH selected AS (
                        SELECT tenant_id, event_id
                        FROM evidence.route_outbox
                        WHERE identity_ready AND tenant_id = %s
                          AND evidence.current_native_source_authority_valid(
                              route_outbox.tenant_id, route_outbox.evidence_id)
                          AND (%s::text IS NULL OR semantic_route = %s)
                          AND (%s::text IS NULL OR EXISTS (
                              SELECT 1 FROM evidence.items item
                              WHERE item.tenant_id = route_outbox.tenant_id
                                AND item.evidence_id = route_outbox.evidence_id
                                AND item.source_instance_id = %s
                                AND item.access_compartments <@ %s::text[]
                                AND evidence.current_grounding_evidence_visible(
                                    item.tenant_id, item.evidence_id, %s, %s::text[])
                          ))
                          AND (
                              route_readiness_policy IS NULL
                              OR (
                                  route_readiness_policy = 'source_ingestion_v1'
                                  AND EXISTS (
                                      SELECT 1
                                      FROM evidence.route_readiness AS readiness
                                      WHERE readiness.tenant_id = route_outbox.tenant_id
                                        AND readiness.route_event_id = route_outbox.event_id
                                        AND readiness.readiness_policy =
                                            route_outbox.route_readiness_policy
                                        AND readiness.current_decision = 'READY_FOR_THINK'
                                  )
                                  AND EXISTS (
                                      SELECT 1
                                      FROM evidence.route_authorization_heads AS auth_head
                                      WHERE auth_head.tenant_id = route_outbox.tenant_id
                                        AND auth_head.route_event_id = route_outbox.event_id
                                        AND auth_head.authorized
                                  )
                              )
                          )
                          AND (
                              status = 'pending'
                              OR (status = 'processing' AND lease_until <= %s)
                          )
                        ORDER BY created_at, event_id
                        FOR UPDATE SKIP LOCKED
                        LIMIT %s
                    ), claimable AS (
                        SELECT tenant_id, event_id
                        FROM selected
                        WHERE (SELECT count(*) FROM selected) >= %s
                    )
                    UPDATE evidence.route_outbox AS outbox
                    SET status = 'processing',
                        attempts = outbox.attempts + 1,
                        lease_until = %s,
                        claimed_by = %s
                    FROM claimable
                    WHERE outbox.tenant_id = claimable.tenant_id
                      AND outbox.event_id = claimable.event_id
                    RETURNING outbox.*
                    """,
                (
                    str(tenant_id),
                    None if semantic_route is None else semantic_route.value,
                    None if semantic_route is None else semantic_route.value,
                    source_instance_id,
                    source_instance_id,
                    source_groups,
                    source_principal.principal_id if source_principal is not None else None,
                    source_groups,
                    now,
                    limit,
                    minimum,
                    lease_until,
                    worker_id,
                ),
            )
            rows = sorted(
                cursor.fetchall(),
                key=lambda row: (row["created_at"], row["event_id"]),
            )
            return tuple(_row_to_route_event(row) for row in rows)

    def claim_identity_sources(
        self,
        tenant_id: TenantId,
        evidence_ids: tuple[EvidenceId, ...],
        worker_id: str,
        lease_until: datetime,
    ) -> tuple[EvidenceRouteEvent, ...]:
        """Exclusively claim held fresh routes; ordinary workers still cannot see them."""
        if not evidence_ids or len(evidence_ids) > 8 or len(set(evidence_ids)) != len(evidence_ids):
            raise ValueError("shared identity requires one to eight unique sources")
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            rows = cursor.execute(
                "SELECT event_id,evidence_id FROM evidence.route_outbox WHERE tenant_id=%s "
                "AND evidence_id=ANY(%s) AND NOT identity_ready AND semantic_route='assimilate' "
                "AND reassessment_of_event_id IS NULL",
                (str(tenant_id), list(evidence_ids)),
            ).fetchall()
        by_source = {r["evidence_id"]: r["event_id"] for r in rows}
        if len(rows) != len(evidence_ids):
            raise OutboxClaimConflict(
                "shared batch requires held ASSIMILATE routes for every source"
            )
        return self.claim_outbox_events(
            tenant_id,
            tuple(by_source[str(e)] for e in evidence_ids),
            worker_id,
            lease_until,
            _identity_ready=False,
        )

    def outbox_batch_published(self, tenant_id: TenantId, event_ids: tuple[str, ...]) -> bool:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT count(*) FROM evidence.route_outbox WHERE tenant_id=%s "
                "AND event_id=ANY(%s) AND status='published'",
                (str(tenant_id), list(event_ids)),
            ).fetchone()
        return bool(event_ids) and row is not None and row[0] == len(event_ids)

    def release_outbox_batch(
        self,
        tenant_id: TenantId,
        event_ids: tuple[str, ...],
        worker_id: str,
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                "UPDATE evidence.route_outbox SET "
                "status='pending',claimed_by=NULL,lease_until=NULL "
                "WHERE tenant_id=%s AND event_id=ANY(%s) AND claimed_by=%s AND status='processing'",
                (str(tenant_id), list(event_ids), worker_id),
            )

    def claim_outbox_events(
        self,
        tenant_id: TenantId,
        event_ids: tuple[str, ...],
        worker_id: str,
        lease_until: datetime,
        *,
        _identity_ready: bool | None = True,
    ) -> tuple[EvidenceRouteEvent, ...]:
        now = self._clock.now()
        if not event_ids or len(event_ids) > 100 or len(event_ids) != len(set(event_ids)):
            raise ValueError("exact outbox claim requires one to 100 unique event IDs")
        if not worker_id.strip():
            raise ValueError("worker_id cannot be blank")
        if lease_until.tzinfo is None or lease_until <= now:
            raise ValueError("lease_until must be a future timezone-aware instant")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                    WITH selected AS (
                        SELECT tenant_id, event_id
                        FROM evidence.route_outbox
                        WHERE (%s::boolean IS NULL OR identity_ready = %s) AND tenant_id = %s
                          AND evidence.current_native_source_authority_valid(
                              route_outbox.tenant_id, route_outbox.evidence_id)
                          AND event_id = ANY(%s::text[])
                          AND (
                              route_readiness_policy IS NULL
                              OR (
                                  route_readiness_policy = 'source_ingestion_v1'
                                  AND EXISTS (
                                      SELECT 1
                                      FROM evidence.route_readiness AS readiness
                                      WHERE readiness.tenant_id = route_outbox.tenant_id
                                        AND readiness.route_event_id = route_outbox.event_id
                                        AND readiness.readiness_policy =
                                            route_outbox.route_readiness_policy
                                        AND readiness.current_decision = 'READY_FOR_THINK'
                                  )
                                  AND EXISTS (
                                      SELECT 1
                                      FROM evidence.route_authorization_heads AS auth_head
                                      WHERE auth_head.tenant_id = route_outbox.tenant_id
                                        AND auth_head.route_event_id = route_outbox.event_id
                                        AND auth_head.authorized
                                  )
                              )
                          )
                          AND (
                              status = 'pending'
                              OR (status = 'processing' AND lease_until <= %s)
                          )
                        FOR UPDATE SKIP LOCKED
                    ), claimable AS (
                        SELECT tenant_id, event_id
                        FROM selected
                        WHERE (SELECT count(*) FROM selected) = %s
                    )
                    UPDATE evidence.route_outbox AS outbox
                    SET status = 'processing',
                        attempts = outbox.attempts + 1,
                        lease_until = %s,
                        claimed_by = %s
                    FROM claimable
                    WHERE outbox.tenant_id = claimable.tenant_id
                      AND outbox.event_id = claimable.event_id
                    RETURNING outbox.*
                    """,
                (
                    _identity_ready,
                    _identity_ready,
                    str(tenant_id),
                    list(event_ids),
                    now,
                    len(event_ids),
                    lease_until,
                    worker_id,
                ),
            )
            rows = cursor.fetchall()
            if not rows:
                return ()
            by_event_id = {row["event_id"]: row for row in rows}
            if len(rows) != len(event_ids):
                raise OutboxClaimConflict("exact outbox claim was not atomic")
            return tuple(_row_to_route_event(by_event_id[event_id]) for event_id in event_ids)

    def acknowledge_outbox(self, tenant_id: TenantId, event_id: str, worker_id: str) -> None:
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor() as cursor,
        ):
            now = self._clock.now()
            cursor.execute(
                """
                    UPDATE evidence.route_outbox
                    SET status = 'published',
                        published_at = %s,
                        lease_until = NULL,
                        claimed_by = NULL
                    WHERE tenant_id = %s
                      AND event_id = %s
                      AND status = 'processing'
                      AND claimed_by = %s
                      AND (
                          EXISTS (
                              SELECT 1 FROM evidence.items item
                              JOIN evidence.source_descriptors descriptor
                                ON descriptor.tenant_id=item.tenant_id
                               AND descriptor.source_instance_id=item.source_instance_id
                               AND descriptor.descriptor_version=item.source_descriptor_version
                              WHERE item.tenant_id=route_outbox.tenant_id
                                AND item.evidence_id=route_outbox.evidence_id
                                AND (descriptor.source_type NOT IN ('erp_synthetic','sap_b1')
                                     OR evidence.current_native_source_authority_valid(
                                         route_outbox.tenant_id,route_outbox.evidence_id))
                          )
                      )
                      AND lease_until > %s
                    """,
                (now, str(tenant_id), event_id, worker_id, now),
            )
            if cursor.rowcount != 1:
                raise OutboxClaimConflict("outbox event is not held by the acknowledging worker")

    def acknowledge_outbox_batch(
        self,
        tenant_id: TenantId,
        event_ids: tuple[str, ...],
        worker_id: str,
    ) -> None:
        if not event_ids or len(event_ids) != len(set(event_ids)):
            raise ValueError("outbox batch acknowledgement requires unique event IDs")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor() as cursor,
        ):
            now = self._clock.now()
            cursor.execute(
                """
                    UPDATE evidence.route_outbox
                    SET status = 'published',
                        published_at = %s,
                        lease_until = NULL,
                        claimed_by = NULL
                    WHERE tenant_id = %s
                      AND event_id = ANY(%s::text[])
                      AND status = 'processing'
                      AND claimed_by = %s
                      AND (
                          EXISTS (
                              SELECT 1 FROM evidence.items item
                              JOIN evidence.source_descriptors descriptor
                                ON descriptor.tenant_id=item.tenant_id
                               AND descriptor.source_instance_id=item.source_instance_id
                               AND descriptor.descriptor_version=item.source_descriptor_version
                              WHERE item.tenant_id=route_outbox.tenant_id
                                AND item.evidence_id=route_outbox.evidence_id
                                AND (descriptor.source_type NOT IN ('erp_synthetic','sap_b1')
                                     OR evidence.current_native_source_authority_valid(
                                         route_outbox.tenant_id,route_outbox.evidence_id))
                          )
                      )
                      AND lease_until > %s
                    """,
                (now, str(tenant_id), list(event_ids), worker_id, now),
            )
            if cursor.rowcount != len(event_ids):
                raise OutboxClaimConflict(
                    "not every outbox batch event is held by the acknowledging worker"
                )

    def _hit(self, point: str) -> None:
        if self._fault_injector is not None:
            self._fault_injector.hit(point)


def _advisory_lock(cursor: Any, key: str) -> None:
    cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (key,))


def _latest_descriptor(
    cursor: Any, tenant_id: TenantId, source_instance_id: SourceInstanceId
) -> SourceDescriptor:
    cursor.execute(
        """
        SELECT * FROM evidence.source_descriptors
        WHERE tenant_id = %s AND source_instance_id = %s
        ORDER BY descriptor_version DESC
        LIMIT 1
        """,
        (str(tenant_id), str(source_instance_id)),
    )
    row = cursor.fetchone()
    if row is None:
        raise SourceDescriptorNotFound(f"no registered SourceDescriptor for {source_instance_id}")
    return _row_to_descriptor(row)


def _load_receipt(cursor: Any, tenant_id: TenantId, command_id: str) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM evidence.append_receipts
        WHERE tenant_id = %s AND command_id = %s
        """,
        (str(tenant_id), command_id),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _result_from_receipt(cursor: Any, receipt: dict[str, Any]) -> AppendResult:
    cursor.execute(
        "SELECT * FROM evidence.items WHERE tenant_id = %s AND evidence_id = %s",
        (receipt["tenant_id"], receipt["evidence_id"]),
    )
    row = cursor.fetchone()
    if row is None:
        raise RuntimeError("append receipt references missing Evidence")
    return AppendResult(
        evidence=_row_to_evidence(row),
        disposition=AppendDisposition(receipt["disposition"]),
        semantic_route=SemanticRoute(receipt["semantic_route"]),
        old_head_evidence_id=_optional_evidence_id(receipt["old_head_evidence_id"]),
        new_head_evidence_id=_optional_evidence_id(receipt["new_head_evidence_id"]),
    )


def _revision_exists(cursor: Any, candidate: EvidenceCandidate, revision_key: str | None) -> bool:
    if revision_key is None:
        return False
    cursor.execute(
        """
        SELECT 1 FROM evidence.items
        WHERE tenant_id = %s
          AND source_instance_id = %s
          AND source_item_key = %s
          AND revision_key = %s
        """,
        (
            str(candidate.tenant_id),
            str(candidate.source_instance_id),
            candidate.source_item_key,
            revision_key,
        ),
    )
    return cursor.fetchone() is not None


def _next_sequence(cursor: Any, tenant_id: TenantId) -> int:
    cursor.execute(
        """
        INSERT INTO evidence.tenant_sequences (tenant_id, last_evidence_sequence)
        VALUES (%s, 0)
        ON CONFLICT (tenant_id) DO NOTHING
        """,
        (str(tenant_id),),
    )
    cursor.execute(
        """
        UPDATE evidence.tenant_sequences
        SET last_evidence_sequence = last_evidence_sequence + 1
        WHERE tenant_id = %s
        RETURNING last_evidence_sequence
        """,
        (str(tenant_id),),
    )
    row = cursor.fetchone()
    if row is None:
        raise RuntimeError("tenant Evidence sequence update returned no row")
    return int(row["last_evidence_sequence"])


def _insert_outbox(
    cursor: Any,
    result: AppendResult,
    now: datetime,
    readiness_policy: RouteReadinessPolicy | None,
) -> None:
    if result.semantic_route == SemanticRoute.NONE or result.new_head_evidence_id is None:
        raise ValueError("outbox only accepts routed Evidence")
    event_id = route_event_id(
        str(result.evidence.candidate.tenant_id),
        str(result.evidence.evidence_id),
        result.semantic_route.value,
    )
    cursor.execute(
        """
        INSERT INTO evidence.route_outbox (
            tenant_id,
            event_id,
            evidence_id,
            semantic_route,
            old_head_evidence_id,
            new_head_evidence_id,
            status,
            route_readiness_policy,
            created_at
        ) VALUES (%s, %s, %s, %s, %s, %s, 'pending', %s, %s)
        """,
        (
            str(result.evidence.candidate.tenant_id),
            event_id,
            str(result.evidence.evidence_id),
            result.semantic_route.value,
            None if result.old_head_evidence_id is None else str(result.old_head_evidence_id),
            str(result.new_head_evidence_id),
            None if readiness_policy is None else readiness_policy.value,
            now,
        ),
    )
    if readiness_policy == RouteReadinessPolicy.SOURCE_INGESTION_V1:
        cursor.execute(
            """
            INSERT INTO evidence.evidence_authorization_heads (
                tenant_id, evidence_id, authorized, required_compartments,
                authority_snapshot, updated_at
            ) VALUES (%s, %s, false, ARRAY[]::text[], %s, %s)
            ON CONFLICT (tenant_id, evidence_id) DO NOTHING
            """,
            (
                str(result.evidence.candidate.tenant_id),
                str(result.evidence.evidence_id),
                Jsonb({"reason": "pending_current_authorization"}),
                now,
            ),
        )


def _insert_receipt(
    cursor: Any,
    tenant_id: TenantId,
    command_id: str,
    request_digest: str,
    result: AppendResult,
    now: datetime,
) -> None:
    cursor.execute(
        """
        INSERT INTO evidence.append_receipts (
            tenant_id,
            command_id,
            request_digest,
            evidence_id,
            disposition,
            semantic_route,
            old_head_evidence_id,
            new_head_evidence_id,
            committed_at
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            str(tenant_id),
            command_id,
            request_digest,
            str(result.evidence.evidence_id),
            result.disposition.value,
            result.semantic_route.value,
            None if result.old_head_evidence_id is None else str(result.old_head_evidence_id),
            None if result.new_head_evidence_id is None else str(result.new_head_evidence_id),
            now,
        ),
    )


def _source_head_from_row(row: dict[str, Any]) -> SourceHead | None:
    if row["current_head_evidence_id"] is None:
        return None
    return SourceHead(
        tenant_id=TenantId(row["tenant_id"]),
        source_instance_id=SourceInstanceId(row["source_instance_id"]),
        source_item_key=row["source_item_key"],
        evidence_id=EvidenceId(row["current_head_evidence_id"]),
        revision_key=row["current_head_revision_key"],
        revision_order=row["current_head_revision_order"],
        revision_capability=RevisionCapability(row["revision_capability"]),
    )


def _row_to_descriptor(row: dict[str, Any]) -> SourceDescriptor:
    return SourceDescriptor(
        source_instance_id=SourceInstanceId(row["source_instance_id"]),
        tenant_id=TenantId(row["tenant_id"]),
        descriptor_version=row["descriptor_version"],
        source_type=row["source_type"],
        semantic_role=row["semantic_role"],
        authority_notes=row["authority_notes"],
        freshness_notes=row["freshness_notes"],
        revision_capability=RevisionCapability(row["revision_capability"]),
    )


def _row_to_evidence(row: dict[str, Any]) -> Evidence:
    tenant_id = TenantId(row["tenant_id"])
    attributes = tuple((str(item[0]), str(item[1])) for item in row["attributes"])
    candidate = EvidenceCandidate(
        tenant_id=tenant_id,
        source_instance_id=SourceInstanceId(row["source_instance_id"]),
        source_item_key=row["source_item_key"],
        revision_key=row["revision_key"],
        predecessor_revision_key=row["predecessor_revision_key"],
        revision_order=row["revision_order"],
        kind=EvidenceKind(row["evidence_kind"]),
        content=row["content"],
        source_created_at=row["source_created_at"],
        source_updated_at=row["source_updated_at"],
        author_locator=row["author_locator"],
        source_locator=row["source_locator"],
        access=AccessLabel(
            tenant_id=tenant_id,
            required_compartments=frozenset(row["access_compartments"]),
        ),
        attributes=attributes,
    )
    return Evidence(
        evidence_id=EvidenceId(row["evidence_id"]),
        evidence_sequence=row["evidence_sequence"],
        source_descriptor_version=row["source_descriptor_version"],
        candidate=candidate,
        stable_payload_digest=row["stable_payload_digest"],
        recorded_at=row["recorded_at"],
        historical_no_semantic_route=row["historical_no_semantic_route"],
    )


def _row_to_route_event(row: dict[str, Any]) -> EvidenceRouteEvent:
    return EvidenceRouteEvent(
        event_id=row["event_id"],
        tenant_id=TenantId(row["tenant_id"]),
        evidence_id=EvidenceId(row["evidence_id"]),
        semantic_route=SemanticRoute(row["semantic_route"]),
        old_head_evidence_id=_optional_evidence_id(row["old_head_evidence_id"]),
        new_head_evidence_id=EvidenceId(row["new_head_evidence_id"]),
        status=OutboxStatus(row["status"]),
        attempts=row["attempts"],
        created_at=row["created_at"],
        lease_until=row["lease_until"],
        claimed_by=row["claimed_by"],
        route_readiness_policy=(
            None
            if row["route_readiness_policy"] is None
            else RouteReadinessPolicy(row["route_readiness_policy"])
        ),
    )


def _optional_evidence_id(value: str | None) -> EvidenceId | None:
    return None if value is None else EvidenceId(value)


def _custody_fenced(candidate: EvidenceCandidate) -> bool:
    return _custody_fenced_access(candidate.attributes, candidate.access.required_compartments)


def _custody_fenced_access(
    attributes: tuple[tuple[str, str], ...], required: frozenset[str]
) -> bool:
    return (
        dict(attributes).get("ingestion_access_mode") == "grafana_pending_authorization_custody_v1"
        and bool(required)
        and all(value.startswith("grafana-pending-authorization:") for value in required)
    )
