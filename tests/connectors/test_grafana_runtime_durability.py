from __future__ import annotations

import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest

from fyralis.connectors.grafana import (
    PostgresGrafanaTelemetryCustody,
    PostgresGrafanaWebhookReplayGuard,
    grafana_acquisition_installation_v1,
)
from fyralis.connectors.grafana.errors import GrafanaAcquisitionError
from fyralis.connectors.runtime import PostgresAcquisitionState
from fyralis.connectors.runtime.custody import RawCustodyError
from fyralis.connectors.runtime.fakes import InMemoryRawObjectStore
from fyralis.connectors.runtime.types import RawObjectReceiptV1, RawObjectReceiptV2
from tests.ingestion.test_grafana_adapter import _configuration

NOW = datetime(2026, 11, 3, 12, 0, tzinfo=UTC)


def _register(connection_factory, configuration=None) -> None:
    current = configuration or _configuration()
    PostgresAcquisitionState(connection_factory).register_installation(
        grafana_acquisition_installation_v1(current), now=NOW
    )


def test_shared_webhook_replay_claim_survives_restart_and_rejects_alternate_delivery(
    connection_factory,
) -> None:
    configuration = _configuration()
    _register(connection_factory, configuration)
    first = PostgresGrafanaWebhookReplayGuard(connection_factory, configuration, clock=lambda: NOW)

    assert first.claim("a" * 64, "b" * 64)
    restarted = PostgresGrafanaWebhookReplayGuard(
        connection_factory, configuration, clock=lambda: NOW
    )
    assert restarted.claim("a" * 64, "b" * 64)
    assert not restarted.claim("a" * 64, "c" * 64)

    with connection_factory() as connection:
        row = connection.execute(
            """
            SELECT delivery_identity_digest
            FROM connector_runtime.grafana_webhook_replay_claims
            """
        ).fetchone()
    assert row == ("b" * 64,)


def test_webhook_replay_claim_rejects_generation_or_authority_drift(connection_factory) -> None:
    configuration = _configuration()
    _register(connection_factory, configuration)
    changed = configuration.model_copy(update={"installation_generation": 4})

    with pytest.raises(GrafanaAcquisitionError, match="authority"):
        PostgresGrafanaWebhookReplayGuard(connection_factory, changed, clock=lambda: NOW).claim(
            "a" * 64, "b" * 64
        )


def test_webhook_replay_claim_is_atomic_across_workers(connection_factory) -> None:
    configuration = _configuration()
    _register(connection_factory, configuration)

    def claim(identity: str) -> tuple[str, bool]:
        guard = PostgresGrafanaWebhookReplayGuard(
            connection_factory, configuration, clock=lambda: NOW
        )
        return identity, guard.claim("a" * 64, identity)

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = dict(executor.map(claim, ("b" * 64, "c" * 64)))

    assert sorted(results.values()) == [False, True]
    accepted = next(identity for identity, result in results.items() if result)
    assert PostgresGrafanaWebhookReplayGuard(
        connection_factory, configuration, clock=lambda: NOW
    ).claim("a" * 64, accepted)


def test_telemetry_exact_bytes_and_receipt_survive_restart(connection_factory) -> None:
    configuration = _configuration()
    _register(connection_factory, configuration)
    objects = InMemoryRawObjectStore()
    request = b'{"from":"1","queries":[],"to":"2"}'
    response = b'{"results":{}}'
    first = PostgresGrafanaTelemetryCustody(
        connection_factory, configuration, objects=objects, clock=lambda: NOW
    ).store(request_bytes=request, response_bytes=response)

    restarted = PostgresGrafanaTelemetryCustody(
        connection_factory, configuration, objects=objects, clock=lambda: NOW
    ).store(request_bytes=request, response_bytes=response)

    assert restarted == first
    assert objects.read(first.request_custody_reference) == request
    assert objects.read(first.response_custody_reference) == response
    assert first.request_digest == hashlib.sha256(request).hexdigest()
    assert first.response_digest == hashlib.sha256(response).hexdigest()
    assert objects.write_count == 2
    with connection_factory() as connection:
        count = connection.execute(
            "SELECT count(*) FROM connector_runtime.grafana_telemetry_custody"
        ).fetchone()[0]
    assert count == 1


def test_changed_telemetry_response_is_a_distinct_durable_snapshot(connection_factory) -> None:
    configuration = _configuration()
    _register(connection_factory, configuration)
    objects = InMemoryRawObjectStore()
    custody = PostgresGrafanaTelemetryCustody(
        connection_factory, configuration, objects=objects, clock=lambda: NOW
    )

    first = custody.store(request_bytes=b"request", response_bytes=b"response-one")
    second = custody.store(request_bytes=b"request", response_bytes=b"response-two")

    assert first.request_custody_reference == second.request_custody_reference
    assert first.response_custody_reference != second.response_custody_reference
    assert first.response_digest != second.response_digest
    with connection_factory() as connection:
        count = connection.execute(
            "SELECT count(*) FROM connector_runtime.grafana_telemetry_custody"
        ).fetchone()[0]
    assert count == 2


def test_telemetry_custody_rejects_generation_or_authority_drift(connection_factory) -> None:
    configuration = _configuration()
    _register(connection_factory, configuration)
    changed = configuration.model_copy(update={"installation_generation": 4})
    objects = InMemoryRawObjectStore()

    with pytest.raises(GrafanaAcquisitionError, match="authority"):
        PostgresGrafanaTelemetryCustody(
            connection_factory, changed, objects=objects, clock=lambda: NOW
        ).store(request_bytes=b"request", response_bytes=b"response")

    assert objects.write_count == 0


def test_partial_telemetry_object_failure_writes_no_receipt_and_retry_recovers(
    connection_factory,
) -> None:
    class FailSecondObjectStore(InMemoryRawObjectStore):
        fail_second = True

        def put_if_absent(
            self, key: str, content: bytes, content_digest: str
        ) -> RawObjectReceiptV1 | RawObjectReceiptV2:
            if self.fail_second and self.write_count == 1:
                raise RawCustodyError("synthetic second-object failure")
            return super().put_if_absent(key, content, content_digest)

    configuration = _configuration()
    _register(connection_factory, configuration)
    objects = FailSecondObjectStore()
    custody = PostgresGrafanaTelemetryCustody(
        connection_factory, configuration, objects=objects, clock=lambda: NOW
    )
    with pytest.raises(RawCustodyError, match="second-object"):
        custody.store(request_bytes=b"request", response_bytes=b"response")
    with connection_factory() as connection:
        count = connection.execute(
            "SELECT count(*) FROM connector_runtime.grafana_telemetry_custody"
        ).fetchone()[0]
    assert count == 0

    objects.fail_second = False
    receipt = PostgresGrafanaTelemetryCustody(
        connection_factory, configuration, objects=objects, clock=lambda: NOW
    ).store(request_bytes=b"request", response_bytes=b"response")
    assert objects.read(receipt.request_custody_reference) == b"request"
    assert objects.read(receipt.response_custody_reference) == b"response"
