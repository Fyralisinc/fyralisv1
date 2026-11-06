from __future__ import annotations

import hashlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Literal, Protocol

from psycopg import Connection
from psycopg.rows import dict_row

from fyralis.app.commands import RuntimeRole
from fyralis.app.evidence_coordinator import DurableDeliveryConsumer
from fyralis.app.worker import RoleProcess, compose_ingestion_role_process
from fyralis.connectors import (
    AcquisitionInstallationV1,
    AcquisitionWindowUnavailable,
    DurableDeliveryReceiptV1,
    RawCaptureMessageV3,
    RawDeliveryV1,
    deserialize_raw_capture_message,
)
from fyralis.connectors.notion_documents import NotionDocumentNoContent
from fyralis.ingestion import AuthorityAssertionV1

InstallationLoader = Callable[[AuthorityAssertionV1], AcquisitionInstallationV1]
ConnectionFactory = Callable[[], Connection[Any]]
NotionBrokerOutcome = Literal[
    "EVIDENCE_STORED_PENDING_GROUNDING",
    "NO_ROUTE_COMPLETE",
]


class NotionInstallationUnavailable(Exception):
    pass


def _no_cleanup() -> None:
    return None


class PostgresNotionAcquisitionInstallationLoader:
    """Reload one exact active acquisition installation without resolving its secret."""

    def __init__(self, connect: ConnectionFactory) -> None:
        self._connect = connect

    def __call__(self, assertion: AuthorityAssertionV1) -> AcquisitionInstallationV1:
        asserted = AuthorityAssertionV1.model_validate(
            assertion.model_dump(mode="python"), strict=True
        )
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


@dataclass(frozen=True, slots=True)
class NotionAggregateDeliveryOutcomeV1:
    status: NotionAggregateDeliveryStatusV1
    projection_count: int


@dataclass(frozen=True, slots=True)
class NotionAggregateWorker:
    """Project complete V3 Notion families before acknowledging their raw trigger."""

    consumer: DurableDeliveryConsumer
    installation_loader: InstallationLoader
    capability: NotionAggregateCapability

    def process_one(self) -> NotionAggregateDeliveryOutcomeV1 | None:
        delivery = self.consumer.poll()
        if delivery is None:
            return None
        message = deserialize_raw_capture_message(delivery.message)
        if not isinstance(message, RawCaptureMessageV3):
            raise ValueError("Notion aggregate worker requires raw-capture-message-v3")
        if (
            delivery.stream_name != "fyralis.v1.raw.notion"
            or message.stream_name != delivery.stream_name
        ):
            raise ValueError("Notion aggregate delivery is outside the raw Notion stream")

        trigger = _aggregate_trigger(message)
        if trigger is None:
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
        installation = self.installation_loader(assertion)
        kind, resource_id = trigger
        try:
            if kind == "page":
                self.capability.project_page(
                    installation=installation,
                    assertion=assertion,
                    page_id=resource_id,
                )
                projection_count = 1
            else:
                receipts = self.capability.project_data_source(
                    installation=installation,
                    assertion=assertion,
                    data_source_id=resource_id,
                )
                projection_count = len(receipts)
        except AcquisitionWindowUnavailable:
            outcome = NotionAggregateDeliveryOutcomeV1(
                status=NotionAggregateDeliveryStatusV1.NOT_READY,
                projection_count=0,
            )
            self._commit(delivery, "NO_ROUTE_COMPLETE")
            return outcome
        except NotionDocumentNoContent:
            projection_count = 0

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
) -> RoleProcess:
    worker = NotionAggregateWorker(
        consumer=consumer,
        installation_loader=installation_loader,
        capability=capability,
    )
    return compose_ingestion_role_process(
        RuntimeRole.EVIDENCE_COORDINATOR,
        environment,
        process_one=worker.process_one,
        shutdown_requested=shutdown_requested,
        idle_wait=idle_wait,
        readiness=readiness,
        close=close,
    )


__all__ = [
    "NotionAggregateDeliveryOutcomeV1",
    "NotionAggregateDeliveryStatusV1",
    "NotionAggregateWorker",
    "NotionInstallationUnavailable",
    "PostgresNotionAcquisitionInstallationLoader",
    "compose_notion_aggregate_role_process",
]
