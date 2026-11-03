from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from psycopg import Connection

from fyralis.connectors.runtime.custody import RawCustodyConflict, RawObjectStore
from fyralis.connectors.runtime.types import RawObjectReceiptV2

from .errors import GrafanaAcquisitionError
from .telemetry import GrafanaTelemetryCustodyReceiptV1
from .types import GrafanaInstallationConfigV1, grafana_authority_digest_v1

ConnectionFactory = Callable[[], Connection[Any]]
Clock = Callable[[], datetime]
_SHA256 = re.compile(r"^[a-f0-9]{64}$")


class PostgresGrafanaWebhookReplayGuard:
    """Shared exact-delivery replay claims bound to one current Grafana authority."""

    def __init__(
        self,
        connect: ConnectionFactory,
        configuration: GrafanaInstallationConfigV1,
        *,
        clock: Clock = lambda: datetime.now(UTC),
    ) -> None:
        self._connect = connect
        self._configuration = _configuration(configuration)
        self._clock = clock

    def claim(self, signed_payload_digest: str, delivery_identity_digest: str) -> bool:
        if (
            _SHA256.fullmatch(signed_payload_digest) is None
            or _SHA256.fullmatch(delivery_identity_digest) is None
        ):
            raise GrafanaAcquisitionError("Grafana webhook replay identity is malformed")
        claimed_at = self._clock()
        _aware(claimed_at, "Grafana webhook replay clock")
        config = self._configuration
        key = _authority_key(config)
        with self._connect() as connection, connection.transaction(), connection.cursor() as cursor:
            _assert_current_authority(cursor, config)
            cursor.execute(
                """
                INSERT INTO connector_runtime.grafana_webhook_replay_claims (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, signed_payload_digest,
                    delivery_identity_digest, claimed_at
                ) VALUES (%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT DO NOTHING
                """,
                (*key, signed_payload_digest, delivery_identity_digest, claimed_at),
            )
            row = cursor.execute(
                """
                SELECT delivery_identity_digest
                FROM connector_runtime.grafana_webhook_replay_claims
                WHERE tenant_id=%s AND source_instance_id=%s
                  AND connector_installation_id=%s AND installation_generation=%s
                  AND signed_payload_digest=%s
                """,
                (*key, signed_payload_digest),
            ).fetchone()
        if row is None:
            raise GrafanaAcquisitionError("Grafana webhook replay claim was not durable")
        return bool(row[0] == delivery_identity_digest)


class PostgresGrafanaTelemetryCustody:
    """Exact immutable telemetry objects plus a tenant-bound durable pair receipt."""

    def __init__(
        self,
        connect: ConnectionFactory,
        configuration: GrafanaInstallationConfigV1,
        *,
        objects: RawObjectStore,
        clock: Clock = lambda: datetime.now(UTC),
    ) -> None:
        self._connect = connect
        self._configuration = _configuration(configuration)
        self._objects = objects
        self._clock = clock

    def store(
        self, *, request_bytes: bytes, response_bytes: bytes
    ) -> GrafanaTelemetryCustodyReceiptV1:
        if type(request_bytes) is not bytes or type(response_bytes) is not bytes:
            raise TypeError("Grafana telemetry custody requires exact bytes")
        config = self._configuration
        # Reject stale authority before creating immutable objects, then fence it again at commit.
        with self._connect() as connection, connection.cursor() as cursor:
            _assert_current_authority(cursor, config, for_update=False)
        request_digest = hashlib.sha256(request_bytes).hexdigest()
        response_digest = hashlib.sha256(response_bytes).hexdigest()
        request_key = _object_key(config, "request", request_digest)
        response_key = _object_key(config, "response", request_digest, response_digest)
        _put_exact(self._objects, request_key, request_bytes, request_digest)
        _put_exact(self._objects, response_key, response_bytes, response_digest)
        stored_at = self._clock()
        _aware(stored_at, "Grafana telemetry custody clock")
        key = _authority_key(config)
        with self._connect() as connection, connection.transaction(), connection.cursor() as cursor:
            _assert_current_authority(cursor, config)
            cursor.execute(
                """
                INSERT INTO connector_runtime.grafana_telemetry_custody (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, request_digest, response_digest,
                    request_object_key, response_object_key, stored_at
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT DO NOTHING
                """,
                (
                    *key,
                    request_digest,
                    response_digest,
                    request_key,
                    response_key,
                    stored_at,
                ),
            )
            row = cursor.execute(
                """
                SELECT request_object_key, response_object_key
                FROM connector_runtime.grafana_telemetry_custody
                WHERE tenant_id=%s AND source_instance_id=%s
                  AND connector_installation_id=%s AND installation_generation=%s
                  AND request_digest=%s AND response_digest=%s
                """,
                (*key, request_digest, response_digest),
            ).fetchone()
        if row != (request_key, response_key):
            raise RawCustodyConflict("Grafana telemetry custody receipt conflicts with exact bytes")
        return GrafanaTelemetryCustodyReceiptV1(
            request_custody_reference=request_key,
            response_custody_reference=response_key,
            request_digest=request_digest,
            response_digest=response_digest,
        )


def _configuration(configuration: GrafanaInstallationConfigV1) -> GrafanaInstallationConfigV1:
    if type(configuration) is not GrafanaInstallationConfigV1:
        raise TypeError("Grafana durability requires an exact installation")
    return GrafanaInstallationConfigV1.model_validate(
        configuration.model_dump(mode="python"), strict=True
    )


def _authority_key(configuration: GrafanaInstallationConfigV1) -> tuple[str, str, str, int]:
    return (
        str(configuration.tenant_id),
        str(configuration.source_instance_id),
        configuration.connector_installation_id,
        configuration.installation_generation,
    )


def _assert_current_authority(
    cursor: Any, configuration: GrafanaInstallationConfigV1, *, for_update: bool = True
) -> None:
    query = """
        SELECT installation_generation, source_type, authority_digest, enabled
        FROM connector_runtime.ingestion_installations
        WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s
    """
    if for_update:
        query += " FOR UPDATE"
    row = cursor.execute(query, _authority_key(configuration)[:3]).fetchone()
    if row is None or (
        int(row[0]) != configuration.installation_generation
        or row[1] != "grafana"
        or row[2] != grafana_authority_digest_v1(configuration)
        or row[3] is not True
    ):
        raise GrafanaAcquisitionError("Grafana durability authority is not current")


def _object_key(
    configuration: GrafanaInstallationConfigV1, kind: str, *content_digests: str
) -> str:
    identity = json.dumps(
        {
            "authority_digest": grafana_authority_digest_v1(configuration),
            "connector_installation_id": configuration.connector_installation_id,
            "content_digests": content_digests,
            "installation_generation": configuration.installation_generation,
            "kind": f"grafana_telemetry_{kind}_v1",
            "source_instance_id": str(configuration.source_instance_id),
            "tenant_id": str(configuration.tenant_id),
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return f"raw/v2/{hashlib.sha256(identity).hexdigest()}"


def _put_exact(objects: RawObjectStore, key: str, content: bytes, digest: str) -> None:
    receipt = objects.put_if_absent(key, content, digest)
    try:
        exact = RawObjectReceiptV2.model_validate(receipt.model_dump(mode="python"), strict=True)
    except ValueError as error:
        raise RawCustodyConflict("Grafana telemetry object receipt is malformed") from error
    if (
        exact.object_key != key
        or exact.content_digest != digest
        or exact.content_length != len(content)
    ):
        raise RawCustodyConflict("Grafana telemetry object receipt does not match exact bytes")


def _aware(value: datetime, label: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{label} must be timezone-aware")
