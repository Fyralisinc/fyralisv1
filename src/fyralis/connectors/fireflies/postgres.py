"""Prepared original wire and sealed receipt for Fireflies transcript recovery."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import datetime
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

from psycopg import Connection
from psycopg.types.json import Jsonb

from fyralis.connectors.fireflies.types import FirefliesInstallationConfigV1
from fyralis.connectors.runtime import (
    RawBroker,
    RawBrokerReceiptV1,
    RawCaptureCommandV3,
    RawCaptureMessageV3,
    RawCustodyReceiptV3,
    capture_raw_page_v3,
)

if TYPE_CHECKING:
    from .governed import FirefliesRawCustody


class FirefliesTranscriptCustodyStoreV1:
    def __init__(self, connect: Callable[[], AbstractContextManager[Connection[Any]]]) -> None:
        self._connect = connect

    def preparing_broker(self, broker: RawBroker) -> RawBroker:
        journal = self

        class Broker:
            def publish_confirmed(
                self,
                *,
                stream_name: str,
                message_key: str,
                message: bytes,
                partition_key: str | None = None,
            ) -> RawBrokerReceiptV1:
                journal.prepare(message)
                return broker.publish_confirmed(
                    stream_name=stream_name,
                    message_key=message_key,
                    message=message,
                    partition_key=partition_key,
                )

        return Broker()

    def prepare(self, wire: bytes) -> None:
        value = RawCaptureMessageV3.model_validate_json(wire, strict=True)
        if (
            value.ingress_kind != "fireflies_poll"
            or value.resource_kind != "fireflies_transcript"
            or value.stream_name != "fyralis.v1.raw.fireflies"
        ):
            raise ValueError("Fireflies journal requires transcript poll custody")
        digest = hashlib.sha256(wire).hexdigest()
        with self._connect() as connection, connection.transaction():
            connection.execute(
                "INSERT INTO connector_runtime.fireflies_transcript_custody "
                "(tenant_id,source_instance_id,connector_installation_id,installation_generation,"
                "capture_id,transcript_id,raw_content_digest,captured_at,"
                "raw_message_digest,raw_message,status) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'prepared') ON CONFLICT DO NOTHING",
                (
                    value.tenant_id,
                    value.source_instance_id,
                    value.connector_installation_id,
                    value.installation_generation,
                    value.capture_id,
                    value.resource_id,
                    value.object_content_digest,
                    value.captured_at,
                    digest,
                    wire.decode(),
                ),
            )
            row = connection.execute(
                "SELECT raw_message_digest,raw_message FROM "
                "connector_runtime.fireflies_transcript_custody "
                "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s "
                "AND installation_generation=%s AND capture_id=%s",
                self._key(value),
            ).fetchone()
            if row != (digest, wire.decode()):
                raise ValueError("Fireflies prepared custody changed immutable original wire")

    @staticmethod
    def _key(value: RawCaptureMessageV3 | RawCustodyReceiptV3) -> tuple[str, str, str, int, str]:
        return (
            value.tenant_id,
            value.source_instance_id,
            value.connector_installation_id,
            value.installation_generation,
            value.capture_id,
        )

    def record(self, receipt: RawCustodyReceiptV3) -> None:
        value = RawCustodyReceiptV3.model_validate(receipt.model_dump(mode="python"), strict=True)
        digest = hashlib.sha256(value.model_dump_json().encode()).hexdigest()
        with self._connect() as connection, connection.transaction():
            row = connection.execute(
                "SELECT raw_message_digest,status,receipt_digest FROM "
                "connector_runtime.fireflies_transcript_custody "
                "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s "
                "AND installation_generation=%s AND capture_id=%s FOR UPDATE",
                self._key(value),
            ).fetchone()
            if row is None or row[0] != value.raw_message_digest:
                raise ValueError("Fireflies completion differs from immutable prepared wire")
            if row[1] == "complete":
                if row[2] != digest:
                    raise ValueError("Fireflies complete custody changed immutable receipt")
                return
            connection.execute(
                "UPDATE connector_runtime.fireflies_transcript_custody SET status='complete',"
                "receipt_digest=%s,receipt_payload=%s WHERE tenant_id=%s AND source_instance_id=%s "
                "AND connector_installation_id=%s AND installation_generation=%s AND capture_id=%s",
                (digest, Jsonb(value.model_dump(mode="json")), *self._key(value)),
            )

    def recover(
        self,
        configuration: FirefliesInstallationConfigV1,
        transcript_id: str,
        captured_at: datetime,
        *,
        objects: FirefliesRawCustody,
        broker: RawBroker,
    ) -> RawCustodyReceiptV3 | None:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT raw_message,raw_message_digest,status,receipt_payload,receipt_digest "
                "FROM connector_runtime.fireflies_transcript_custody WHERE tenant_id=%s "
                "AND source_instance_id=%s AND connector_installation_id=%s AND "
                "installation_generation=%s "
                "AND transcript_id=%s AND captured_at=%s",
                (
                    configuration.tenant_id,
                    configuration.source_instance_id,
                    configuration.connector_installation_id,
                    configuration.installation_generation,
                    transcript_id,
                    captured_at,
                ),
            ).fetchall()
        if not rows:
            return None
        if len(rows) != 1:
            raise ValueError("Fireflies prepared observation has ambiguous original custody")
        wire, digest, status, payload, receipt_digest = rows[0]
        if hashlib.sha256(wire.encode()).hexdigest() != digest:
            raise ValueError("Fireflies prepared original wire is corrupted")
        message = RawCaptureMessageV3.model_validate_json(wire, strict=True)
        if status == "complete":
            receipt = RawCustodyReceiptV3.model_validate_json(json.dumps(payload), strict=True)
            if (
                hashlib.sha256(receipt.model_dump_json().encode()).hexdigest() != receipt_digest
                or receipt.raw_message_digest != digest
            ):
                raise ValueError("Fireflies complete original custody is corrupted")
            return receipt
        raw = objects.read(message.object_key)
        if (
            hashlib.sha256(raw).hexdigest() != message.object_content_digest
            or len(raw) != message.object_content_length
        ):
            raise ValueError("Fireflies prepared original object is corrupted")
        command = RawCaptureCommandV3(
            **{
                key: getattr(message, key)
                for key in (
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
            }
        )
        from .custody import fireflies_raw_partition_key_v1

        # The preparing wrapper compares the newly generated wire byte-for-byte before publication.
        receipt = capture_raw_page_v3(
            command,
            SimpleNamespace(
                installation_generation=message.installation_generation,
                raw_response=raw,
                raw_digest=message.object_content_digest,
            ),
            objects=objects,
            broker=self.preparing_broker(broker),
            partition_key=fireflies_raw_partition_key_v1(configuration),
        )
        self.record(receipt)
        return receipt
