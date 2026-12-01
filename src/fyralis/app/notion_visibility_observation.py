"""Source-owned visibility observations; immutable content remains the document owner's job."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from psycopg.rows import dict_row

from fyralis.app.notion_installation_authority import (
    ConnectionFactory,
    PostgresNotionInstallationAuthorityStore,
)
from fyralis.app.notion_single_operator_authorization import (
    PostgresNotionSingleOperatorAuthorizationStore,
)
from fyralis.connectors.notion.governed import notion_resource_kind_v1, notion_row_parent_changed_v1
from fyralis.connectors.notion.managed_documents import managed_notion_row_document_key_v2
from fyralis.connectors.notion.managed_types import ManagedNotionAuthorityV2
from fyralis.connectors.notion.replay import load_notion_v3_capture_receipts
from fyralis.connectors.notion.types import (
    NotionDataSourceAuthorityV1,
    NotionInstallationAuthorityV1,
    canonical_notion_object_id,
)
from fyralis.connectors.notion.visibility import NotionAccessObservationV1
from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    RawCaptureCommandV3,
    RawCaptureMessageV3,
    RawCustodyReceiptV3,
    RawDeliveryV1,
    RawObjectReader,
    RawObjectReceiptV3,
    raw_broker_message_bytes_v3,
    raw_object_key_v3,
)
from fyralis.connectors.runtime.types import raw_broker_message_for_capture_v3
from fyralis.evidence import (
    DocumentEntitlement,
    DocumentEvidenceWriter,
    EntitlementCapability,
    EvidenceLedger,
)
from fyralis.ingestion import AuthorityAssertionV1

VisibilityDecision = Literal["withdrawn", "stale", "not_ready"]
NEGATIVE_PREFIX = "notion-visibility-v1:"
COVERAGE_NEGATIVE_PREFIX = "notion-coverage-v1:"
_NEGATIVE_PREFIXES = (NEGATIVE_PREFIX, COVERAGE_NEGATIVE_PREFIX)


class NotionCustodyPending(Exception):
    """The exact known producer attempt has not reached the required durable boundary."""


@dataclass(frozen=True, slots=True)
class NotionDeliveryCustodyV1:
    receipt: RawCustodyReceiptV3
    complete: bool


def load_notion_delivery_custody_v1(
    connect: ConnectionFactory,
    delivery: RawDeliveryV1,
    message: RawCaptureMessageV3,
    *,
    require_complete: bool = False,
) -> NotionDeliveryCustodyV1:
    with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            "SELECT command_payload,command_digest,page_digest,status,"
            "receipt_payload,receipt_digest "
            "FROM connector_runtime.raw_capture_attempts "
            "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s "
            "AND installation_generation=%s AND capture_id=%s",
            (
                message.tenant_id,
                message.source_instance_id,
                message.connector_installation_id,
                message.installation_generation,
                message.capture_id,
            ),
        )
        row = cursor.fetchone()
    if row is None:
        raise ValueError("Notion delivery lacks durable V3 custody for its capture attempt")

    def canonical(value: object) -> bytes:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()

    if hashlib.sha256(canonical(row["command_payload"])).hexdigest() != row["command_digest"]:
        raise ValueError("Notion delivery prepared command failed integrity verification")
    command = RawCaptureCommandV3.model_validate_json(
        json.dumps(row["command_payload"]), strict=True
    )
    fields = (
        "tenant_id",
        "source_instance_id",
        "connector_installation_id",
        "installation_generation",
        "capture_id",
        "captured_at",
        "ingress_kind",
        "resource_kind",
        "resource_id",
        "stream_name",
    )
    if (
        any(getattr(command, key) != getattr(message, key) for key in fields)
        or row["page_digest"] != message.object_content_digest
        or raw_object_key_v3(command) != message.object_key
        or delivery.stream_name != message.stream_name
    ):
        raise ValueError("Notion delivery does not match its durable V3 custody attempt")
    if row["status"] == "prepared":
        if row["receipt_payload"] is not None or row["receipt_digest"] is not None:
            raise ValueError("Notion prepared capture has conflicting receipt state")
        raise NotionCustodyPending("Notion producer custody receipt is pending")
    if row["status"] not in {"custody_recorded", "complete"} or row["receipt_payload"] is None:
        raise ValueError("Notion delivery has malformed durable custody state")
    if hashlib.sha256(canonical(row["receipt_payload"])).hexdigest() != row["receipt_digest"]:
        raise ValueError("Notion durable custody receipt failed integrity verification")
    receipt = RawCustodyReceiptV3.model_validate_json(
        json.dumps(row["receipt_payload"]), strict=True
    )
    broker = receipt.broker_receipt
    if (
        broker.stream_name != delivery.stream_name
        or broker.partition != delivery.partition
        or delivery.offset > broker.offset
        or raw_broker_message_bytes_v3(receipt) != delivery.message
    ):
        raise ValueError("Notion delivery differs from durable V3 custody")
    if require_complete and row["status"] != "complete":
        raise NotionCustodyPending("Notion positive trigger cursor completion is pending")
    return NotionDeliveryCustodyV1(receipt, row["status"] == "complete")


def validate_notion_fenced_delivery_v1(
    connect: ConnectionFactory,
    delivery: RawDeliveryV1,
    message: RawCaptureMessageV3,
    *,
    objects: RawObjectReader | None = None,
) -> None:
    """Validate an old fenced signal, without promoting it to a custody receipt.

    A producer can lose its broker confirmation before saving custody, then become
    fenced. Its atomically accepted original bytes prove the exact wire signal;
    they authorize only terminal acknowledgement, never canonical publication.
    """
    try:
        load_notion_delivery_custody_v1(connect, delivery, message)
        return
    except NotionCustodyPending:
        pass
    with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            "SELECT attempt.command_payload,attempt.page_digest,staged.response_body "
            "FROM connector_runtime.raw_capture_attempts attempt "
            "LEFT JOIN connector_runtime.notion_capture_staging staged "
            "USING (tenant_id,source_instance_id,connector_installation_id,"
            "installation_generation,capture_id) "
            "WHERE attempt.tenant_id=%s AND attempt.source_instance_id=%s "
            "AND attempt.connector_installation_id=%s AND attempt.installation_generation=%s "
            "AND attempt.capture_id=%s AND attempt.status='prepared'",
            (
                message.tenant_id,
                message.source_instance_id,
                message.connector_installation_id,
                message.installation_generation,
                message.capture_id,
            ),
        )
        row = cursor.fetchone()
    if row is None:
        raise ValueError("fenced Notion prepared signal lacks accepted original bytes")
    command = RawCaptureCommandV3.model_validate_json(
        json.dumps(row["command_payload"]), strict=True
    )
    if row["response_body"] is not None:
        raw = bytes(row["response_body"])
    elif objects is not None:
        try:
            raw = objects.read(raw_object_key_v3(command))
        except KeyError as error:
            raise ValueError("legacy fenced Notion original raw is missing") from error
    else:
        raise ValueError("fenced Notion prepared signal lacks accepted original bytes")
    if hashlib.sha256(raw).hexdigest() != row["page_digest"]:
        raise ValueError("fenced Notion prepared original bytes failed integrity")
    expected = raw_broker_message_for_capture_v3(
        command,
        RawObjectReceiptV3(
            object_key=raw_object_key_v3(command),
            content_digest=row["page_digest"],
            content_length=len(raw),
        ),
    )
    if expected != delivery.message:
        raise ValueError("fenced Notion prepared signal differs from accepted original bytes")


def record_notion_unavailable_v1(
    evidence: DocumentEvidenceWriter,
    installation: AcquisitionInstallationV1,
    *,
    document_key: str,
    grant: DocumentEntitlement,
    capture_id: str,
    captured_at: datetime,
    coverage_unavailable: bool = False,
) -> None:
    if (
        grant.capability is not EntitlementCapability.FINE_GRAINED
        or grant.allowed_principal_ids != ("notion-ingestion",)
        or not (grant.source_acl_version or "").startswith("notion-ingestion-service-v1:")
    ):
        raise ValueError("Notion visibility observation requires its exact current service grant")
    if (
        evidence.current_document_lineage(
            installation.tenant_id, installation.source_instance_id, document_key
        )
        is None
    ):
        return
    reason_prefix = COVERAGE_NEGATIVE_PREFIX if coverage_unavailable else NEGATIVE_PREFIX
    evidence.append_document_entitlement(
        installation.tenant_id,
        installation.source_instance_id,
        document_key,
        DocumentEntitlement(
            capability=EntitlementCapability.UNAVAILABLE,
            source_acl_version=f"{reason_prefix}{grant.source_acl_version}:unavailable",
            observed_at=captured_at,
        ),
        hashlib.sha256(f"notion-visibility:{capture_id}:{document_key}".encode()).hexdigest(),
    )


class NotionVisibilityObserverV1:
    def __init__(
        self, connect: ConnectionFactory, *, objects: RawObjectReader, evidence: EvidenceLedger
    ):
        self._connect = connect
        self._objects = objects
        self._evidence = evidence
        self._authorities = PostgresNotionInstallationAuthorityStore(connect)
        self._policy = PostgresNotionSingleOperatorAuthorizationStore(connect)

    def __call__(
        self,
        *,
        installation: AcquisitionInstallationV1,
        assertion: AuthorityAssertionV1,
        delivery: RawDeliveryV1,
        message: RawCaptureMessageV3,
    ) -> VisibilityDecision | None:
        if message.resource_kind not in {
            "notion_page_metadata",
            "notion_data_source_page_metadata",
            "notion_data_source_parent_observation",
            "notion_resource_access_observation",
        }:
            return None
        parts = message.resource_id.split("/")
        expected_kind = notion_resource_kind_v1(message.resource_id)
        custody = load_notion_delivery_custody_v1(self._connect, delivery, message)
        receipt = custody.receipt
        fact = None
        if message.resource_kind == "notion_resource_access_observation":
            raw = load_notion_v3_capture_receipts((receipt,), objects=self._objects)[0][1]
            fact = NotionAccessObservationV1.model_validate_json(raw, strict=True)
            if (
                fact.resource_id != message.resource_id
                or fact.requested_resource_kind != expected_kind
            ):
                raise ValueError("Notion access fact does not match its exact requested resource")
        elif message.resource_kind == "notion_data_source_parent_observation":
            if expected_kind != "notion_data_source_page_metadata":
                raise ValueError("Notion parent observation has a different requested resource")
        elif message.resource_kind != expected_kind:
            raise ValueError("Notion visibility metadata kind does not match its exact resource")
        authority = self._authorities.load(assertion)
        if parts[0] == "page":
            if not isinstance(authority, (NotionInstallationAuthorityV1, ManagedNotionAuthorityV2)):
                raise ValueError("Notion visibility page has no current selected authority")
            page_id = canonical_notion_object_id(parts[1])
            _entitlement, principal = self._policy.load_page(authority, page_id)
            key = f"notion:page:{page_id}"
        elif parts[0] == "data_source":
            if not isinstance(authority, (NotionDataSourceAuthorityV1, ManagedNotionAuthorityV2)):
                raise ValueError("Notion visibility data source has no current selected authority")
            data_source_id = canonical_notion_object_id(parts[1])
            principal, _entitlement = self._policy.load_data_source(authority, data_source_id)
            if len(parts) == 3:
                if fact is None or not isinstance(authority, ManagedNotionAuthorityV2):
                    raise ValueError(
                        "Notion whole-data-source observation requires managed status custody"
                    )
                for document_key in self.known_data_source_keys(
                    installation, data_source_id, authority, _entitlement
                ):
                    record_notion_unavailable_v1(
                        self._evidence,
                        installation,
                        document_key=document_key,
                        grant=_entitlement,
                        capture_id=receipt.capture_id,
                        captured_at=receipt.captured_at,
                    )
                return "withdrawn"
            page_id = canonical_notion_object_id(parts[3])
            key = (
                managed_notion_row_document_key_v2(data_source_id, page_id)
                if isinstance(authority, ManagedNotionAuthorityV2)
                else f"notion:page:{page_id}"
            )
        else:
            raise ValueError("Notion visibility resource is outside approved resource families")
        if str(principal.principal_id) != "notion-ingestion":
            return None
        metadata = None if fact is not None else self._metadata(receipt, page_id)
        parent_changed = False
        if metadata is not None and parts[0] == "data_source":
            parent_changed = notion_row_parent_changed_v1(metadata, data_source_id)
            if parent_changed != (message.resource_kind == "notion_data_source_parent_observation"):
                raise ValueError(
                    "Notion row parent observation does not match its exact typed control"
                )
        is_negative = (
            fact is not None
            or parent_changed
            or (metadata is not None and (metadata["archived"] or metadata["in_trash"]))
        )
        if (
            message.resource_kind == "notion_page_metadata"
            and not is_negative
            and not custody.complete
        ):
            raise NotionCustodyPending("Notion positive page cursor completion is pending")
        head = self._head(installation, key)
        if head is not None and receipt.captured_at < head["last_observed_at"]:
            return "stale"
        unavailable = (
            fact is not None
            or parent_changed
            or (metadata is not None and (metadata["archived"] or metadata["in_trash"]))
        )
        if unavailable:
            record_notion_unavailable_v1(
                self._evidence,
                installation,
                document_key=key,
                grant=_entitlement,
                capture_id=receipt.capture_id,
                captured_at=receipt.captured_at,
            )
            return "withdrawn"
        if message.resource_kind == "notion_data_source_page_metadata":
            return None  # A row metadata point alone never restores a complete query/body family.
        after = None
        if (
            head is not None
            and head["capability"] == "unavailable"
            and (head["source_acl_version"] or "").startswith(_NEGATIVE_PREFIXES)
        ):
            if receipt.captured_at == head["last_observed_at"]:
                if (head["source_acl_version"] or "").startswith(COVERAGE_NEGATIVE_PREFIX):
                    return "stale"  # Visibility alone cannot clear same-capture content coverage.
                raise ValueError("Notion visibility truth conflicts at the same observation time")
            after = head["last_observed_at"]
        latest_unknown = self._latest_page_unknown(installation, page_id)
        if latest_unknown is not None and (after is None or latest_unknown > after):
            after = latest_unknown
        if not self._fresh_positive_fences(installation, message.resource_id, page_id, after):
            return "not_ready"
        return None

    def known_data_source_keys(
        self,
        installation: AcquisitionInstallationV1,
        data_source_id: str,
        authority: ManagedNotionAuthorityV2,
        grant: DocumentEntitlement,
    ) -> tuple[str, ...]:
        acl = grant.source_acl_version
        if not acl:
            raise ValueError("Notion known rows require their current policy witness")
        negative_prefix = f"{NEGATIVE_PREFIX}{acl}:"
        coverage_prefix = f"{COVERAGE_NEGATIVE_PREFIX}{acl}:"
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                "SELECT head.document_key FROM evidence.document_heads head "
                "JOIN evidence.document_revision_attributes attribute ON "
                "attribute.tenant_id=head.tenant_id "
                "AND attribute.source_instance_id=head.source_instance_id AND "
                "attribute.document_key=head.document_key "
                "AND attribute.revision_key=head.current_revision_key AND "
                "attribute.attribute_key='notion_data_source_id' "
                "JOIN evidence.document_entitlement_heads current ON "
                "current.tenant_id=head.tenant_id "
                "AND current.source_instance_id=head.source_instance_id AND "
                "current.document_key=head.document_key "
                "JOIN evidence.document_entitlement_transitions transition ON "
                "transition.tenant_id=current.tenant_id "
                "AND transition.source_instance_id=current.source_instance_id AND "
                "transition.document_key=current.document_key "
                "AND transition.entitlement_version=current.entitlement_version "
                "WHERE head.tenant_id=%s AND head.source_instance_id=%s AND head.is_active "
                "AND attribute.attribute_value=%s AND LEFT(head.document_key,LENGTH(%s))=%s "
                "AND (transition.source_acl_version=%s "
                "OR LEFT(transition.source_acl_version,LENGTH(%s))=%s "
                "OR LEFT(transition.source_acl_version,LENGTH(%s))=%s) "
                "ORDER BY head.document_key LIMIT %s",
                (
                    installation.tenant_id,
                    installation.source_instance_id,
                    data_source_id,
                    f"notion:data_source:{data_source_id}:page:",
                    f"notion:data_source:{data_source_id}:page:",
                    acl,
                    negative_prefix,
                    negative_prefix,
                    coverage_prefix,
                    coverage_prefix,
                    authority.maximum_rows_per_data_source + 1,
                ),
            )
            rows = cursor.fetchall()
        if len(rows) > authority.maximum_rows_per_data_source:
            raise ValueError("Notion known row cohort exceeds its reviewed row bound")
        return tuple(row["document_key"] for row in rows)

    def permits_fresh_row_family(
        self,
        installation: AcquisitionInstallationV1,
        document_key: str,
        receipts: tuple[RawCustodyReceiptV3, ...],
    ) -> bool:
        head = self._head(installation, document_key)
        if (
            head is not None
            and head["capability"] == "unavailable"
            and (head["source_acl_version"] or "").startswith(_NEGATIVE_PREFIXES)
        ):
            return all(receipt.captured_at > head["last_observed_at"] for receipt in receipts)
        return True

    def _latest_page_unknown(
        self,
        installation: AcquisitionInstallationV1,
        page_id: str,
    ) -> datetime | None:
        prefix = f"page/{page_id}/"
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                "SELECT receipt_payload FROM connector_runtime.raw_capture_attempts "
                "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s "
                "AND installation_generation=%s AND LEFT(resource_id,LENGTH(%s))=%s "
                "AND status='complete' "
                "AND receipt_payload->>'resource_kind'='notion_resource_access_observation' "
                "ORDER BY (receipt_payload->>'captured_at')::timestamptz DESC LIMIT 1",
                (
                    installation.tenant_id,
                    installation.source_instance_id,
                    installation.connector_installation_id,
                    installation.installation_generation,
                    prefix,
                    prefix,
                ),
            )
            row = cursor.fetchone()
        if row is None:
            return None
        receipt = RawCustodyReceiptV3.model_validate_json(
            json.dumps(row["receipt_payload"]), strict=True
        )
        if (
            receipt.tenant_id != installation.tenant_id
            or receipt.source_instance_id != installation.source_instance_id
            or receipt.connector_installation_id != installation.connector_installation_id
            or receipt.installation_generation != installation.installation_generation
            or not receipt.resource_id.startswith(prefix)
            or receipt.resource_kind != "notion_resource_access_observation"
        ):
            raise ValueError("Notion page UNKNOWN point differs from its durable source identity")
        raw = load_notion_v3_capture_receipts((receipt,), objects=self._objects)[0][1]
        fact = NotionAccessObservationV1.model_validate_json(raw, strict=True)
        if (
            fact.resource_id != receipt.resource_id
            or fact.requested_resource_kind != notion_resource_kind_v1(receipt.resource_id)
        ):
            raise ValueError("Notion page UNKNOWN point differs from its requested resource")
        return receipt.captured_at

    def validate_delivery(
        self,
        delivery: RawDeliveryV1,
        message: RawCaptureMessageV3,
        *,
        require_complete: bool = False,
    ) -> None:
        load_notion_delivery_custody_v1(
            self._connect, delivery, message, require_complete=require_complete
        )

    def _metadata(self, receipt: RawCustodyReceiptV3, page_id: str) -> dict[str, Any]:
        captures = load_notion_v3_capture_receipts((receipt,), objects=self._objects)

        def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
            result: dict[str, object] = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError("Notion visibility metadata has duplicate fields")
                result[key] = value
            return result

        metadata = json.loads(captures[0][1], object_pairs_hook=unique)
        if (
            type(metadata) is not dict
            or metadata.get("object") != "page"
            or type(metadata.get("id")) is not str
            or canonical_notion_object_id(metadata["id"]) != page_id
            or type(metadata.get("archived")) is not bool
            or type(metadata.get("in_trash")) is not bool
        ):
            raise ValueError("Notion visibility metadata identity or lifecycle is malformed")
        return metadata

    def _head(self, installation: AcquisitionInstallationV1, key: str) -> dict[str, Any] | None:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                "SELECT head.last_observed_at,transition.capability,transition.source_acl_version "
                "FROM evidence.document_entitlement_heads head "
                "JOIN evidence.document_entitlement_transitions transition "
                "ON transition.tenant_id=head.tenant_id "
                "AND transition.source_instance_id=head.source_instance_id "
                "AND transition.document_key=head.document_key "
                "AND transition.entitlement_version=head.entitlement_version "
                "WHERE head.tenant_id=%s AND head.source_instance_id=%s AND head.document_key=%s",
                (installation.tenant_id, installation.source_instance_id, key),
            )
            return cursor.fetchone()

    def _fresh_positive_fences(
        self,
        installation: AcquisitionInstallationV1,
        resource_id: str,
        page_id: str,
        after: datetime | None,
    ) -> bool:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                "SELECT receipt_payload FROM connector_runtime.raw_capture_attempts "
                "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s "
                "AND installation_generation=%s AND resource_id=%s AND status='complete' "
                "AND receipt_payload->>'resource_kind'='notion_page_metadata' "
                "AND (%s::timestamptz IS NULL "
                "OR (receipt_payload->>'captured_at')::timestamptz>%s) "
                "ORDER BY (receipt_payload->'broker_receipt'->>'offset')::bigint DESC LIMIT 2",
                (
                    installation.tenant_id,
                    installation.source_instance_id,
                    installation.connector_installation_id,
                    installation.installation_generation,
                    resource_id,
                    after,
                    after,
                ),
            )
            rows = cursor.fetchall()
        if len(rows) != 2:
            return False
        for row in rows:
            receipt = RawCustodyReceiptV3.model_validate_json(
                json.dumps(row["receipt_payload"]), strict=True
            )
            if (
                receipt.tenant_id != installation.tenant_id
                or receipt.source_instance_id != installation.source_instance_id
                or receipt.connector_installation_id != installation.connector_installation_id
                or receipt.installation_generation != installation.installation_generation
                or receipt.resource_id != resource_id
                or receipt.resource_kind != "notion_page_metadata"
                or receipt.ingress_kind != "notion_poll"
            ):
                raise ValueError("Notion visibility fence differs from its durable source identity")
            metadata = self._metadata(receipt, page_id)
            if metadata["archived"] or metadata["in_trash"]:
                return False
        return True
