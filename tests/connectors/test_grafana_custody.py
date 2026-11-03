from __future__ import annotations

import base64
import hashlib
import hmac
import json
from pathlib import Path

import pytest
from pydantic import SecretStr

from fyralis.connectors.grafana import (
    GrafanaAcquisitionError,
    GrafanaAnnotationScopeV1,
    GrafanaApiProfileV1,
    GrafanaInstallationConfigV1,
    GrafanaRawPageKindV1,
    GrafanaRawPageV1,
    GrafanaWebhookConfigV1,
    InMemoryGrafanaWebhookReplayGuard,
    capture_grafana_raw_page_v1,
    capture_grafana_webhook_v1,
    grafana_annotation_scope_resource_id_v1,
    grafana_authority_digest_v1,
    grafana_raw_page_custody_bytes_v1,
    replay_grafana_raw_page_custody_v1,
    verify_grafana_webhook_v1,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawCustodyConflict,
    RawCustodyError,
)

FIXTURES = Path(__file__).parent / "fixtures" / "grafana" / "custody_v1"


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _configuration(*, generation: int = 3) -> GrafanaInstallationConfigV1:
    return GrafanaInstallationConfigV1(
        tenant_id="tenant-synthetic",
        source_instance_id="grafana:synthetic",
        connector_installation_id="grafana-installation-synthetic",
        installation_generation=generation,
        enabled=True,
        base_url="https://grafana.example.invalid",
        credential_reference=EnvironmentSecretReferenceV1(variable_name="FYRALIS_GRAFANA_TOKEN"),
        expected_organization_id=42,
        expected_organization_name="Synthetic Operations",
        api_profile=GrafanaApiProfileV1.APP_PLATFORM_V1,
        expected_major_version=12,
        selected_dashboard_uids=("dashboard-checkout",),
        annotation_scopes=(GrafanaAnnotationScopeV1(dashboard_uid="dashboard-checkout"),),
        webhook=GrafanaWebhookConfigV1(
            enabled=True,
            signing_secret_reference=EnvironmentSecretReferenceV1(
                variable_name="FYRALIS_GRAFANA_WEBHOOK_SECRET"
            ),
            signature_header="X-Grafana-Alerting-Signature",
            timestamp_header="X-Fyralis-Timestamp",
            replay_window_seconds=300,
        ),
    )


def _signed(body: bytes, timestamp: int, secret: str = "synthetic-secret") -> str:
    return hmac.new(
        secret.encode(), str(timestamp).encode() + b":" + body, hashlib.sha256
    ).hexdigest()


def _verify(
    configuration: GrafanaInstallationConfigV1,
    body: bytes,
    *,
    timestamp: int = 1_800_000_000,
    request_id: str = "request-01",
    guard: InMemoryGrafanaWebhookReplayGuard | None = None,
):
    return verify_grafana_webhook_v1(
        configuration,
        headers={
            "x-grafana-alerting-signature": _signed(body, timestamp),
            "x-fyralis-timestamp": str(timestamp),
            "authorization": "must-not-be-retained",
        },
        raw_body=body,
        received_at_seconds=timestamp + 1,
        ingress_request_id=request_id,
        signing_secret=SecretStr("synthetic-secret"),
        replay_guard=guard or InMemoryGrafanaWebhookReplayGuard(),
    )


def test_webhook_verification_uses_exact_bytes_timestamp_and_replay_binding() -> None:
    configuration = _configuration()
    body = _fixture("grouped_webhook.json")
    guard = InMemoryGrafanaWebhookReplayGuard()

    verified = _verify(configuration, body, guard=guard)
    duplicate = _verify(configuration, body, guard=guard)

    assert duplicate == verified
    assert verified.raw_body == body
    assert verified.raw_digest == hashlib.sha256(body).hexdigest()
    assert verified.signature_timestamp == 1_800_000_000
    assert not hasattr(verified, "signature")
    assert "authorization" not in verified.model_dump_json().lower()

    with pytest.raises(GrafanaAcquisitionError, match="signature"):
        verify_grafana_webhook_v1(
            configuration,
            headers={
                "X-Grafana-Alerting-Signature": _signed(body, 1_800_000_000),
                "X-Fyralis-Timestamp": "1800000000",
            },
            raw_body=body + b" ",
            received_at_seconds=1_800_000_001,
            ingress_request_id="request-tampered",
            signing_secret=SecretStr("synthetic-secret"),
            replay_guard=guard,
        )
    with pytest.raises(GrafanaAcquisitionError, match="replay window"):
        verify_grafana_webhook_v1(
            configuration,
            headers={
                "X-Grafana-Alerting-Signature": _signed(body, 1_800_000_000),
                "X-Fyralis-Timestamp": "1800000000",
            },
            raw_body=body,
            received_at_seconds=1_800_000_301,
            ingress_request_id="request-stale",
            signing_secret=SecretStr("synthetic-secret"),
            replay_guard=guard,
        )
    with pytest.raises(GrafanaAcquisitionError, match="replay window"):
        verify_grafana_webhook_v1(
            configuration,
            headers={
                "X-Grafana-Alerting-Signature": _signed(body, 1_800_000_301),
                "X-Fyralis-Timestamp": "1800000301",
            },
            raw_body=body,
            received_at_seconds=1_800_000_000,
            ingress_request_id="request-future",
            signing_secret=SecretStr("synthetic-secret"),
            replay_guard=guard,
        )
    with pytest.raises(GrafanaAcquisitionError, match="replayed"):
        _verify(configuration, body, request_id="request-02", guard=guard)


def test_grouped_webhook_enters_exact_raw_custody_and_resumes_partial_publish() -> None:
    configuration = _configuration()
    body = _fixture("grouped_webhook.json")
    verified = _verify(configuration, body)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker(fail_publishes=True)

    with pytest.raises(RawCustodyError, match="broker publish"):
        capture_grafana_webhook_v1(
            configuration,
            verified,
            current_configuration=lambda: configuration,
            objects=objects,
            broker=broker,
        )
    broker.fail_publishes = False
    first = capture_grafana_webhook_v1(
        configuration,
        verified,
        current_configuration=lambda: configuration,
        objects=objects,
        broker=broker,
    )
    duplicate = capture_grafana_webhook_v1(
        configuration,
        verified,
        current_configuration=lambda: configuration,
        objects=objects,
        broker=broker,
    )

    bundle = json.loads(objects.read(first.object_receipt.object_key))
    assert first == duplicate
    assert first.resource_kind == "grafana_webhook_delivery"
    assert first.stream_name == "fyralis.v1.raw.grafana"
    assert base64.b64decode(bundle["body_base64"]) == body
    assert bundle["ingress_request_id"] == "request-01"
    assert "signature" not in bundle
    assert objects.write_count == 1
    assert broker.publish_count == 1


def test_raw_custody_rejects_same_signed_payload_with_a_new_ingress_identity() -> None:
    configuration = _configuration()
    body = b'{"alerts":[{"status":"firing"}],"status":"firing"}'
    first = _verify(configuration, body, request_id="request-01")
    replay_after_guard_restart = _verify(configuration, body, request_id="request-02")
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    capture_grafana_webhook_v1(
        configuration,
        first,
        current_configuration=lambda: configuration,
        objects=objects,
        broker=broker,
    )
    with pytest.raises(RawCustodyConflict, match="different bytes"):
        capture_grafana_webhook_v1(
            configuration,
            replay_after_guard_restart,
            current_configuration=lambda: configuration,
            objects=objects,
            broker=broker,
        )


def test_raw_annotation_and_configuration_pages_are_authority_bound() -> None:
    configuration = _configuration()
    raw = b'[{"id":1,"dashboardUID":"dashboard-checkout","time":1800000000000}]'
    scope = configuration.annotation_scopes[0]
    page = GrafanaRawPageV1(
        installation_generation=3,
        authority_digest=grafana_authority_digest_v1(configuration),
        kind=GrafanaRawPageKindV1.ANNOTATIONS,
        resource_id=grafana_annotation_scope_resource_id_v1(scope),
        request_cursor=None,
        next_cursor=None,
        window_from_milliseconds=1_799_999_000_000,
        window_to_milliseconds=1_800_000_000_000,
        item_count=1,
        saturated=False,
        raw_response=raw,
        raw_digest=hashlib.sha256(raw).hexdigest(),
    )
    objects = InMemoryRawObjectStore()
    receipt = capture_grafana_raw_page_v1(
        configuration,
        page,
        current_configuration=lambda: configuration,
        objects=objects,
        broker=InMemoryRawBroker(),
    )

    bundle = json.loads(objects.read(receipt.object_receipt.object_key))
    assert receipt.resource_kind == "grafana_annotation_page"
    assert base64.b64decode(bundle["provider_response_base64"]) == raw
    assert bundle["window_from_milliseconds"] == 1_799_999_000_000
    custody_bytes = grafana_raw_page_custody_bytes_v1(configuration, page)
    assert replay_grafana_raw_page_custody_v1(custody_bytes, configuration) == page

    unknown = custody_bytes[:-1] + b',"unknown":true}'
    with pytest.raises(GrafanaAcquisitionError, match="malformed"):
        replay_grafana_raw_page_custody_v1(unknown, configuration)
    duplicate = custody_bytes.replace(
        b'"schema_version":', b'"schema_version":"grafana-raw-page-v1","schema_version":'
    )
    with pytest.raises(GrafanaAcquisitionError, match="malformed"):
        replay_grafana_raw_page_custody_v1(duplicate, configuration)

    changed = configuration.model_copy(update={"installation_generation": 4})
    with pytest.raises(GrafanaAcquisitionError, match="authority changed"):
        capture_grafana_raw_page_v1(
            configuration,
            page,
            current_configuration=lambda: changed,
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
        )


def test_same_raw_page_identity_with_different_bytes_conflicts() -> None:
    configuration = _configuration()
    first_raw = b'{"items":[]}'
    first = GrafanaRawPageV1(
        installation_generation=3,
        authority_digest=grafana_authority_digest_v1(configuration),
        kind=GrafanaRawPageKindV1.DASHBOARDS,
        resource_id="dashboards",
        item_count=0,
        raw_response=first_raw,
        raw_digest=hashlib.sha256(first_raw).hexdigest(),
    )
    second_raw = b'{"items":[{}]}'
    second = first.model_copy(
        update={
            "raw_response": second_raw,
            "raw_digest": hashlib.sha256(second_raw).hexdigest(),
            "item_count": 1,
        }
    )
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    capture_grafana_raw_page_v1(
        configuration,
        first,
        current_configuration=lambda: configuration,
        objects=objects,
        broker=broker,
    )
    with pytest.raises(RawCustodyConflict, match="different bytes"):
        capture_grafana_raw_page_v1(
            configuration,
            second,
            current_configuration=lambda: configuration,
            objects=objects,
            broker=broker,
        )
