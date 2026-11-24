from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Literal, Protocol

from psycopg import Connection
from psycopg.rows import dict_row

from fyralis.app.commands import RuntimeRole
from fyralis.app.evidence_coordinator import DurableDeliveryConsumer
from fyralis.app.notion_installation_authority import notion_authority_digest_v1
from fyralis.app.notion_visibility_observation import (
    NotionCustodyPending,
    NotionVisibilityObserverV1,
    validate_notion_fenced_delivery_v1,
)
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionSnapshotV1,
    SourceConnectionStateV1,
)
from fyralis.app.worker import RoleProcess, compose_ingestion_role_process
from fyralis.connectors import (
    AcquisitionInstallationV1,
    AcquisitionWindowUnavailable,
    DurableDeliveryReceiptV1,
    RawCaptureMessageV3,
    RawDeliveryV1,
    RawObjectReader,
    deserialize_raw_capture_message,
)
from fyralis.connectors.notion.coverage import NotionCoverageIssueV1, NotionCoverageLimited
from fyralis.connectors.notion.inventory import NotionCaptureWindowChanged
from fyralis.connectors.notion.managed_types import ManagedNotionAuthorityV2
from fyralis.connectors.notion.types import (
    NotionDataSourceAuthorityV1,
    NotionInstallationAuthorityV1,
)
from fyralis.foundation import TenantId
from fyralis.ingestion import AuthorityAssertionV1

InstallationLoader = Callable[[AuthorityAssertionV1], AcquisitionInstallationV1]
ConnectionFactory = Callable[[], Connection[Any]]
NotionBrokerOutcome = Literal[
    "EVIDENCE_STORED_PENDING_GROUNDING",
    "NO_ROUTE_COMPLETE",
]


class NotionInstallationUnavailable(Exception):
    pass


class NotionInstallationFenced(NotionInstallationUnavailable):
    """Known managed generation is superseded or inactive; content must not be projected."""


def _no_cleanup() -> None:
    return None


class PostgresNotionAcquisitionInstallationLoader:
    """Reload one exact active acquisition installation without resolving its secret."""

    def __init__(
        self,
        connect: ConnectionFactory,
        *,
        expected_tenant_id: TenantId | None = None,
        objects: RawObjectReader | None = None,
    ) -> None:
        self._connect = connect
        self.expected_tenant_id = expected_tenant_id
        self._objects = objects

    def __call__(self, assertion: AuthorityAssertionV1) -> AcquisitionInstallationV1:
        asserted = AuthorityAssertionV1.model_validate(
            assertion.model_dump(mode="python"), strict=True
        )
        if self.expected_tenant_id is not None:
            if asserted.tenant_id != self.expected_tenant_id:
                raise NotionInstallationUnavailable(
                    "Notion delivery tenant differs from configured tenant"
                )
            return self._managed(asserted)
        if asserted.source_type != "notion":
            raise NotionInstallationUnavailable("Notion installation assertion is unavailable")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                "SELECT set_config('fyralis.tenant_id', %s, true)",
                (asserted.tenant_id,),
            )
            cursor.execute(
                """
                SELECT authority_digest, credential_reference, enabled, paused,
                       max_concurrent_leases, source_type
                FROM connector_runtime.ingestion_installations
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                """,
                (
                    asserted.tenant_id,
                    asserted.source_instance_id,
                    asserted.connector_installation_id,
                    asserted.installation_generation,
                ),
            )
            row = cursor.fetchone()
        if row is None or row["source_type"] != "notion":
            raise NotionInstallationUnavailable("Notion installation assertion is unavailable")
        if not bool(row["enabled"]) or bool(row["paused"]):
            raise NotionInstallationUnavailable("Notion installation is inactive")
        return AcquisitionInstallationV1(
            tenant_id=asserted.tenant_id,
            source_instance_id=asserted.source_instance_id,
            connector_installation_id=asserted.connector_installation_id,
            installation_generation=asserted.installation_generation,
            source_type="notion",
            authority_digest=str(row["authority_digest"]),
            credential_reference=str(row["credential_reference"]),
            enabled=True,
            max_concurrent_leases=int(row["max_concurrent_leases"]),
        )

    def _managed(self, asserted: AuthorityAssertionV1) -> AcquisitionInstallationV1:
        if asserted.source_type != "notion":
            raise NotionInstallationUnavailable("Notion installation assertion is unavailable")
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                "SELECT * FROM connector_runtime.ingestion_installations "
                "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s",
                (
                    asserted.tenant_id,
                    asserted.source_instance_id,
                    asserted.connector_installation_id,
                ),
            )
            native = cursor.fetchone()
            if native is None or native["source_type"] != "notion":
                raise NotionInstallationUnavailable("Notion installation assertion is unavailable")
            cursor.execute(
                "SELECT authority_kind,authority_digest,authority_payload "
                "FROM connector_runtime.notion_installation_authorities WHERE tenant_id=%s "
                "AND source_instance_id=%s AND connector_installation_id=%s "
                "AND installation_generation=%s",
                (
                    asserted.tenant_id,
                    asserted.source_instance_id,
                    asserted.connector_installation_id,
                    asserted.installation_generation,
                ),
            )
            authority_row = cursor.fetchone()
            cursor.execute(
                "SELECT installation_generation,snapshot "
                "FROM connector_runtime.source_connection_snapshots "
                "WHERE tenant_id=%s AND connector_installation_id=%s "
                "ORDER BY installation_generation DESC LIMIT 1",
                (asserted.tenant_id, asserted.connector_installation_id),
            )
            lifecycle_row = cursor.fetchone()
        if authority_row is None:
            raise NotionInstallationUnavailable("Notion typed authority is unavailable")
        models: dict[
            str,
            type[NotionInstallationAuthorityV1]
            | type[NotionDataSourceAuthorityV1]
            | type[ManagedNotionAuthorityV2],
        ] = {
            "pages": NotionInstallationAuthorityV1,
            "data_sources": NotionDataSourceAuthorityV1,
            "resources": ManagedNotionAuthorityV2,
        }
        model = models.get(authority_row["authority_kind"])
        if model is None:
            raise NotionInstallationUnavailable("Notion typed authority is malformed")
        authority = model.model_validate_json(
            json.dumps(authority_row["authority_payload"]), strict=True
        )
        if (
            authority.tenant_id != asserted.tenant_id
            or authority.source_instance_id != asserted.source_instance_id
            or authority.connector_installation_id != asserted.connector_installation_id
            or authority.installation_generation != asserted.installation_generation
            or notion_authority_digest_v1(authority) != authority_row["authority_digest"]
        ):
            raise NotionInstallationUnavailable("Notion typed authority is malformed")
        if lifecycle_row is None:
            raise NotionInstallationUnavailable("Notion managed lifecycle is unavailable")
        snapshot = SourceConnectionSnapshotV1.model_validate_json(
            json.dumps(lifecycle_row["snapshot"]), strict=True
        )
        if (
            snapshot.connector_installation_id != asserted.connector_installation_id
            or snapshot.installation_generation != lifecycle_row["installation_generation"]
        ):
            raise NotionInstallationUnavailable("Notion managed lifecycle is malformed")
        generation = max(int(native["installation_generation"]), snapshot.installation_generation)
        if asserted.installation_generation > generation:
            raise NotionInstallationUnavailable("Notion installation generation is unknown")
        if asserted.installation_generation < generation:
            raise NotionInstallationFenced("Notion installation generation is superseded")
        if (
            int(native["installation_generation"]) != asserted.installation_generation
            or authority_row["authority_digest"] != native["authority_digest"]
        ):
            raise NotionInstallationUnavailable(
                "Notion current installation authority is unavailable"
            )
        if (
            not native["enabled"]
            or native["paused"]
            or not authority.enabled
            or snapshot.state
            not in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
        ):
            raise NotionInstallationFenced("Notion installation is inactive")
        return AcquisitionInstallationV1(
            tenant_id=asserted.tenant_id,
            source_instance_id=asserted.source_instance_id,
            connector_installation_id=asserted.connector_installation_id,
            installation_generation=asserted.installation_generation,
            source_type="notion",
            authority_digest=native["authority_digest"],
            credential_reference=native["credential_reference"],
            enabled=True,
            max_concurrent_leases=native["max_concurrent_leases"],
        )

    def validate_fenced_delivery(
        self, delivery: RawDeliveryV1, message: RawCaptureMessageV3
    ) -> None:
        if self.expected_tenant_id is None or message.tenant_id != self.expected_tenant_id:
            raise NotionInstallationUnavailable(
                "Notion delivery tenant differs from configured tenant"
            )
        validate_notion_fenced_delivery_v1(self._connect, delivery, message, objects=self._objects)


class NotionAggregateCapability(Protocol):
    def project_page(
        self,
        *,
        installation: AcquisitionInstallationV1,
        assertion: AuthorityAssertionV1,
        page_id: str,
    ) -> object: ...

    def project_data_source(
        self,
        *,
        installation: AcquisitionInstallationV1,
        assertion: AuthorityAssertionV1,
        data_source_id: str,
    ) -> tuple[object, ...]: ...


class NotionAggregateDeliveryStatusV1(StrEnum):
    IGNORED = "ignored"
    NOT_READY = "not_ready"
    PROJECTED = "projected"
    FENCED = "fenced"
    WITHDRAWN = "withdrawn"
    PENDING = "pending"
    COVERAGE_LIMITED = "coverage_limited"


@dataclass(frozen=True, slots=True)
class NotionAggregateDeliveryOutcomeV1:
    status: NotionAggregateDeliveryStatusV1
    projection_count: int
    coverage_issues: tuple[NotionCoverageIssueV1, ...] = ()


@dataclass(frozen=True, slots=True)
class NotionAggregateWorker:
    """Project complete V3 Notion families before acknowledging their raw trigger."""

    consumer: DurableDeliveryConsumer
    installation_loader: InstallationLoader
    capability: NotionAggregateCapability
    expected_tenant_id: TenantId | None = None
    visibility_observer: NotionVisibilityObserverV1 | None = None
    validate_fenced_delivery: Callable[[RawDeliveryV1, RawCaptureMessageV3], None] | None = None
    _held_delivery: list[RawDeliveryV1] = field(
        default_factory=list, init=False, repr=False, compare=False
    )

    def process_one(self) -> NotionAggregateDeliveryOutcomeV1 | None:
        delivery = self._held_delivery[0] if self._held_delivery else self.consumer.poll()
        if delivery is None:
            return None
        if not self._held_delivery:
            self._held_delivery.append(delivery)
        try:
            return self._process_delivery(delivery)
        except NotionCustodyPending:
            return NotionAggregateDeliveryOutcomeV1(
                status=NotionAggregateDeliveryStatusV1.PENDING, projection_count=0
            )

    def _process_delivery(self, delivery: RawDeliveryV1) -> NotionAggregateDeliveryOutcomeV1:
        message = deserialize_raw_capture_message(delivery.message)
        if not isinstance(message, RawCaptureMessageV3):
            raise ValueError("Notion aggregate worker requires raw-capture-message-v3")
        if (
            delivery.stream_name != "fyralis.v1.raw.notion"
            or message.stream_name != delivery.stream_name
        ):
            raise ValueError("Notion aggregate delivery is outside the raw Notion stream")

        if self.expected_tenant_id is not None and message.tenant_id != self.expected_tenant_id:
            raise NotionInstallationUnavailable(
                "Notion delivery tenant differs from configured tenant"
            )

        trigger = _aggregate_trigger(message)
        row_trigger = _row_aggregate_trigger(message)
        row_projector = getattr(self.capability, "project_data_source_row", None)
        observes_visibility = self.visibility_observer is not None and message.resource_kind in {
            "notion_page_metadata",
            "notion_data_source_page_metadata",
            "notion_data_source_parent_observation",
            "notion_resource_access_observation",
        }
        if trigger is None and not observes_visibility and self.visibility_observer is None:
            outcome = NotionAggregateDeliveryOutcomeV1(
                status=NotionAggregateDeliveryStatusV1.IGNORED,
                projection_count=0,
            )
            self._commit(delivery, "NO_ROUTE_COMPLETE")
            return outcome

        assertion = AuthorityAssertionV1(
            tenant_id=message.tenant_id,
            source_instance_id=message.source_instance_id,
            connector_installation_id=message.connector_installation_id,
            installation_generation=message.installation_generation,
            source_type="notion",
        )
        try:
            installation = self.installation_loader(assertion)
        except NotionInstallationFenced:
            if self.validate_fenced_delivery is None:
                raise
            self.validate_fenced_delivery(delivery, message)
            self._commit(delivery, "NO_ROUTE_COMPLETE")
            return NotionAggregateDeliveryOutcomeV1(
                status=NotionAggregateDeliveryStatusV1.FENCED, projection_count=0
            )
        if self.visibility_observer is not None:
            self.visibility_observer.validate_delivery(
                delivery,
                message,
                require_complete=(trigger is not None and trigger[0] == "data_source"),
            )
            decision = self.visibility_observer(
                installation=installation, assertion=assertion, delivery=delivery, message=message
            )
            if decision is not None:
                statuses = {
                    "withdrawn": NotionAggregateDeliveryStatusV1.WITHDRAWN,
                    "stale": NotionAggregateDeliveryStatusV1.FENCED,
                    "not_ready": NotionAggregateDeliveryStatusV1.NOT_READY,
                }
                self._commit(delivery, "NO_ROUTE_COMPLETE")
                return NotionAggregateDeliveryOutcomeV1(
                    status=statuses[decision], projection_count=0
                )
        if row_trigger is not None and callable(row_projector):
            if self.visibility_observer is None:
                raise ValueError(
                    "Notion managed row publication requires native visibility custody"
                )
            # Negative point observations were already applied above from durable custody.
            # Positive publication also requires native cursor completion, never just RECORDED.
            self.visibility_observer.validate_delivery(delivery, message, require_complete=True)
            trigger = ("data_source_row", row_trigger[0])
        if trigger is None:
            self._commit(delivery, "NO_ROUTE_COMPLETE")
            return NotionAggregateDeliveryOutcomeV1(
                status=NotionAggregateDeliveryStatusV1.IGNORED, projection_count=0
            )
        kind, resource_id = trigger
        try:
            if kind == "page":
                self.capability.project_page(
                    installation=installation,
                    assertion=assertion,
                    page_id=resource_id,
                )
                projection_count = 1
            elif kind == "data_source_row":
                assert row_trigger is not None and callable(row_projector)
                receipts = row_projector(
                    installation=installation,
                    assertion=assertion,
                    data_source_id=resource_id,
                    row_id=row_trigger[1],
                    closing_capture_id=message.capture_id,
                )
                if receipts is None:
                    self._commit(delivery, "NO_ROUTE_COMPLETE")
                    return NotionAggregateDeliveryOutcomeV1(
                        status=NotionAggregateDeliveryStatusV1.IGNORED, projection_count=0
                    )
                projection_count = len(receipts)
            else:
                receipts = self.capability.project_data_source(
                    installation=installation,
                    assertion=assertion,
                    data_source_id=resource_id,
                )
                projection_count = len(receipts)
        except NotionCoverageLimited as error:
            self._commit(
                delivery,
                "EVIDENCE_STORED_PENDING_GROUNDING"
                if error.projection_count
                else "NO_ROUTE_COMPLETE",
            )
            return NotionAggregateDeliveryOutcomeV1(
                status=NotionAggregateDeliveryStatusV1.COVERAGE_LIMITED,
                projection_count=error.projection_count,
                coverage_issues=error.issues,
            )
        except (AcquisitionWindowUnavailable, NotionCaptureWindowChanged):
            outcome = NotionAggregateDeliveryOutcomeV1(
                status=NotionAggregateDeliveryStatusV1.NOT_READY,
                projection_count=0,
            )
            self._commit(delivery, "NO_ROUTE_COMPLETE")
            return outcome

        outcome = NotionAggregateDeliveryOutcomeV1(
            status=NotionAggregateDeliveryStatusV1.PROJECTED,
            projection_count=projection_count,
        )
        broker_outcome: NotionBrokerOutcome = (
            "EVIDENCE_STORED_PENDING_GROUNDING" if projection_count > 0 else "NO_ROUTE_COMPLETE"
        )
        self._commit(delivery, broker_outcome)
        return outcome

    def _commit(self, delivery: RawDeliveryV1, outcome: NotionBrokerOutcome) -> None:
        self.consumer.commit_durable(
            DurableDeliveryReceiptV1(
                stream_name=delivery.stream_name,
                partition=delivery.partition,
                offset=delivery.offset,
                message_digest=hashlib.sha256(delivery.message).hexdigest(),
                outcome=outcome,
            )
        )
        self._held_delivery.clear()


def _row_aggregate_trigger(message: RawCaptureMessageV3) -> tuple[str, str] | None:
    if message.resource_kind != "notion_data_source_page_metadata":
        return None
    parts = message.resource_id.split("/")
    if (
        len(parts) != 5
        or parts[0] != "data_source"
        or parts[2] != "page"
        or parts[4] != "metadata"
        or not parts[1]
        or not parts[3]
    ):
        raise ValueError("Notion row aggregate resource identity is malformed")
    return parts[1], parts[3]


def _aggregate_trigger(message: RawCaptureMessageV3) -> tuple[str, str] | None:
    parts = message.resource_id.split("/")
    if message.resource_kind == "notion_page_metadata":
        if len(parts) != 3 or parts[0] != "page" or parts[2] != "metadata" or not parts[1]:
            raise ValueError("Notion page aggregate resource identity is malformed")
        return "page", parts[1]
    if message.resource_kind == "notion_data_source_query":
        if len(parts) != 3 or parts[0] != "data_source" or parts[2] != "query" or not parts[1]:
            raise ValueError("Notion data-source aggregate resource identity is malformed")
        return "data_source", parts[1]
    return None


def compose_notion_aggregate_role_process(
    environment: Mapping[str, str],
    *,
    consumer: DurableDeliveryConsumer,
    installation_loader: InstallationLoader,
    capability: NotionAggregateCapability,
    shutdown_requested: Callable[[], bool],
    idle_wait: Callable[[], None],
    readiness: Callable[[], bool],
    close: Callable[[], None] = _no_cleanup,
    expected_tenant_id: TenantId | None = None,
    visibility_observer: NotionVisibilityObserverV1 | None = None,
    validate_fenced_delivery: Callable[[RawDeliveryV1, RawCaptureMessageV3], None] | None = None,
) -> RoleProcess:
    worker = NotionAggregateWorker(
        consumer=consumer,
        installation_loader=installation_loader,
        capability=capability,
        expected_tenant_id=expected_tenant_id,
        visibility_observer=visibility_observer,
        validate_fenced_delivery=validate_fenced_delivery,
    )

    def process_one() -> NotionAggregateDeliveryOutcomeV1 | None:
        outcome = worker.process_one()
        if outcome is not None and outcome.status is NotionAggregateDeliveryStatusV1.PENDING:
            return None
        return outcome

    return compose_ingestion_role_process(
        RuntimeRole.EVIDENCE_COORDINATOR,
        environment,
        process_one=process_one,
        shutdown_requested=shutdown_requested,
        idle_wait=idle_wait,
        readiness=readiness,
        close=close,
    )


__all__ = [
    "NotionAggregateDeliveryOutcomeV1",
    "NotionAggregateDeliveryStatusV1",
    "NotionAggregateWorker",
    "NotionInstallationFenced",
    "NotionInstallationUnavailable",
    "PostgresNotionAcquisitionInstallationLoader",
    "compose_notion_aggregate_role_process",
]
