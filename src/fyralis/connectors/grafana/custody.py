from __future__ import annotations

import base64
import binascii
import hashlib
import json
from collections.abc import Callable

from fyralis.connectors.runtime import (
    RawBroker,
    RawCaptureCommandV2,
    RawCustodyReceiptV2,
    RawObjectStore,
    capture_raw_page_v2,
)

from .errors import GrafanaAcquisitionError
from .types import (
    GrafanaInstallationConfigV1,
    GrafanaRawPageKindV1,
    GrafanaRawPageV1,
    GrafanaVerifiedWebhookV1,
    grafana_annotation_scope_resource_id_v1,
    grafana_authority_digest_v1,
)


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


class _CustodyBytes:
    def __init__(self, generation: int, raw_response: bytes) -> None:
        self.installation_generation = generation
        self.raw_response = raw_response
        self.raw_digest = hashlib.sha256(raw_response).hexdigest()


def capture_grafana_webhook_v1(
    configuration: GrafanaInstallationConfigV1,
    delivery: GrafanaVerifiedWebhookV1,
    *,
    current_configuration: Callable[[], GrafanaInstallationConfigV1],
    objects: RawObjectStore,
    broker: RawBroker,
) -> RawCustodyReceiptV2:
    if type(delivery) is not GrafanaVerifiedWebhookV1:
        raise TypeError("Grafana webhook custody requires an exact verified delivery")
    _assert_enabled_and_current(configuration, current_configuration)
    authority_digest = grafana_authority_digest_v1(configuration)
    if (
        delivery.installation_generation != configuration.installation_generation
        or delivery.authority_digest != authority_digest
    ):
        raise GrafanaAcquisitionError("Grafana webhook authority does not match installation")
    bundle = _canonical_bytes(
        {
            "authority_digest": authority_digest,
            "body_base64": base64.b64encode(delivery.raw_body).decode(),
            "body_sha256": delivery.raw_digest,
            "delivery_identity_digest": delivery.delivery_identity_digest,
            "ingress_request_id": delivery.ingress_request_id,
            "installation_generation": delivery.installation_generation,
            "received_at_seconds": delivery.received_at_seconds,
            "schema_version": "grafana-webhook-delivery-v1",
            "signature_timestamp": delivery.signature_timestamp,
            "signed_payload_digest": delivery.signed_payload_digest,
        }
    )
    page = _CustodyBytes(configuration.installation_generation, bundle)
    _assert_enabled_and_current(configuration, current_configuration)
    receipt = capture_raw_page_v2(
        RawCaptureCommandV2(
            tenant_id=configuration.tenant_id,
            source_instance_id=configuration.source_instance_id,
            connector_installation_id=configuration.connector_installation_id,
            installation_generation=configuration.installation_generation,
            capture_id=delivery.signed_payload_digest[:32],
            ingress_kind="grafana_webhook",
            resource_kind="grafana_webhook_delivery",
            resource_id=f"signed-payload:{delivery.signed_payload_digest[:32]}",
            stream_name="fyralis.v1.raw.grafana",
        ),
        page,
        objects=objects,
        broker=broker,
    )
    _assert_enabled_and_current(configuration, current_configuration)
    return receipt


def capture_grafana_raw_page_v1(
    configuration: GrafanaInstallationConfigV1,
    page: GrafanaRawPageV1,
    *,
    current_configuration: Callable[[], GrafanaInstallationConfigV1],
    objects: RawObjectStore,
    broker: RawBroker,
) -> RawCustodyReceiptV2:
    if type(page) is not GrafanaRawPageV1:
        raise TypeError("Grafana raw custody requires an exact raw page")
    _assert_enabled_and_current(configuration, current_configuration)
    _validate_raw_page(configuration, page)

    bundle = grafana_raw_page_custody_bytes_v1(configuration, page)
    identity = {
        "kind": page.kind,
        "request_cursor": page.request_cursor,
        "resource_id": page.resource_id,
        "window_from_milliseconds": page.window_from_milliseconds,
        "window_to_milliseconds": page.window_to_milliseconds,
    }
    capture_id = hashlib.sha256(_canonical_bytes(identity)).hexdigest()[:32]
    custody_page = _CustodyBytes(configuration.installation_generation, bundle)
    resource_kind = {
        GrafanaRawPageKindV1.FOLDERS: "grafana_folder_page",
        GrafanaRawPageKindV1.DASHBOARDS: "grafana_dashboard_page",
        GrafanaRawPageKindV1.ALERT_RULES: "grafana_alert_rule_page",
        GrafanaRawPageKindV1.ANNOTATIONS: "grafana_annotation_page",
    }[page.kind]
    _assert_enabled_and_current(configuration, current_configuration)
    receipt = capture_raw_page_v2(
        RawCaptureCommandV2(
            tenant_id=configuration.tenant_id,
            source_instance_id=configuration.source_instance_id,
            connector_installation_id=configuration.connector_installation_id,
            installation_generation=configuration.installation_generation,
            capture_id=capture_id,
            ingress_kind="grafana_poll",
            resource_kind=resource_kind,
            resource_id=page.resource_id,
            stream_name="fyralis.v1.raw.grafana",
        ),
        custody_page,
        objects=objects,
        broker=broker,
    )
    _assert_enabled_and_current(configuration, current_configuration)
    return receipt


def grafana_raw_page_custody_bytes_v1(
    configuration: GrafanaInstallationConfigV1,
    page: GrafanaRawPageV1,
) -> bytes:
    """Encode one exact raw page with its installation authority for durable replay."""
    _validate_raw_page(configuration, page)
    authority_digest = grafana_authority_digest_v1(configuration)
    return _canonical_bytes(
        {
            "authority_digest": authority_digest,
            "installation_generation": page.installation_generation,
            "item_count": page.item_count,
            "kind": page.kind,
            "next_cursor": page.next_cursor,
            "provider_response_base64": base64.b64encode(page.raw_response).decode(),
            "provider_response_sha256": page.raw_digest,
            "request_cursor": page.request_cursor,
            "resource_id": page.resource_id,
            "saturated": page.saturated,
            "schema_version": "grafana-raw-page-v1",
            "window_from_milliseconds": page.window_from_milliseconds,
            "window_to_milliseconds": page.window_to_milliseconds,
        }
    )


def replay_grafana_raw_page_custody_v1(
    raw: bytes,
    configuration: GrafanaInstallationConfigV1,
) -> GrafanaRawPageV1:
    """Strictly replay one exact raw-page custody bundle."""

    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        value: dict[str, object] = {}
        for key, item in pairs:
            if key in value:
                raise ValueError("duplicate field")
            value[key] = item
        return value

    try:
        value = json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise GrafanaAcquisitionError("Grafana custody bundle is malformed JSON") from error
    expected = {
        "authority_digest",
        "installation_generation",
        "item_count",
        "kind",
        "next_cursor",
        "provider_response_base64",
        "provider_response_sha256",
        "request_cursor",
        "resource_id",
        "saturated",
        "schema_version",
        "window_from_milliseconds",
        "window_to_milliseconds",
    }
    if type(value) is not dict or set(value) != expected:
        raise GrafanaAcquisitionError("Grafana custody bundle is malformed")
    if value.get("schema_version") != "grafana-raw-page-v1":
        raise GrafanaAcquisitionError("Grafana custody bundle version is unsupported")
    encoded = value.get("provider_response_base64")
    if type(encoded) is not str:
        raise GrafanaAcquisitionError("Grafana custody response encoding is malformed")
    try:
        provider = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as error:
        raise GrafanaAcquisitionError("Grafana custody response encoding is malformed") from error
    if hashlib.sha256(provider).hexdigest() != value.get("provider_response_sha256"):
        raise GrafanaAcquisitionError("Grafana custody response digest differs")
    try:
        page = GrafanaRawPageV1.model_validate(
            {
                "installation_generation": value["installation_generation"],
                "authority_digest": value["authority_digest"],
                "kind": GrafanaRawPageKindV1(value["kind"]),
                "resource_id": value["resource_id"],
                "request_cursor": value["request_cursor"],
                "next_cursor": value["next_cursor"],
                "window_from_milliseconds": value["window_from_milliseconds"],
                "window_to_milliseconds": value["window_to_milliseconds"],
                "item_count": value["item_count"],
                "saturated": value["saturated"],
                "raw_response": provider,
                "raw_digest": value["provider_response_sha256"],
            },
            strict=True,
        )
    except Exception as error:
        raise GrafanaAcquisitionError("Grafana custody page contract is malformed") from error
    if (
        page.installation_generation != configuration.installation_generation
        or page.authority_digest != grafana_authority_digest_v1(configuration)
    ):
        raise GrafanaAcquisitionError("Grafana custody authority differs")
    _validate_raw_page(configuration, page)
    return page


def _validate_raw_page(
    configuration: GrafanaInstallationConfigV1,
    page: GrafanaRawPageV1,
) -> None:
    authority_digest = grafana_authority_digest_v1(configuration)
    if (
        page.installation_generation != configuration.installation_generation
        or page.authority_digest != authority_digest
    ):
        raise GrafanaAcquisitionError("Grafana raw page authority does not match installation")
    if len(page.raw_response) > configuration.http_limits.max_response_bytes:
        raise GrafanaAcquisitionError("Grafana raw page exceeds the configured byte bound")
    configuration_resources = {
        GrafanaRawPageKindV1.FOLDERS: (
            "folders",
            {f"folders:{uid}" for uid in configuration.selected_folder_uids},
        ),
        GrafanaRawPageKindV1.DASHBOARDS: (
            "dashboards",
            {f"dashboards:{uid}" for uid in configuration.selected_dashboard_uids},
        ),
        GrafanaRawPageKindV1.ALERT_RULES: (
            "alert-rules",
            {f"alert_rules:{uid}" for uid in configuration.selected_alert_rule_uids},
        ),
    }
    expected = configuration_resources.get(page.kind)
    if (
        expected is not None
        and page.resource_id != expected[0]
        and page.resource_id not in expected[1]
    ):
        raise GrafanaAcquisitionError("Grafana configuration page resource is malformed")
    if page.kind is GrafanaRawPageKindV1.ANNOTATIONS:
        allowed = {
            grafana_annotation_scope_resource_id_v1(scope)
            for scope in configuration.annotation_scopes
        }
        if page.resource_id not in allowed:
            raise GrafanaAcquisitionError("Grafana annotation page scope is not selected")


def _assert_enabled_and_current(
    configuration: GrafanaInstallationConfigV1,
    current_configuration: Callable[[], GrafanaInstallationConfigV1],
) -> None:
    if not configuration.enabled:
        raise GrafanaAcquisitionError("Grafana connector is disabled")
    if current_configuration() != configuration:
        raise GrafanaAcquisitionError("Grafana installation authority changed during capture")
