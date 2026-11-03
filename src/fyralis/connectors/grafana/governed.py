from __future__ import annotations

import base64
import binascii
import hashlib
import json
from datetime import datetime

from fyralis.connectors.runtime import (
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    RawCaptureMessage,
    RawCaptureMessageV2,
    RawDeliveryV1,
    deserialize_raw_capture_message,
)
from fyralis.ingestion import (
    NormalizedEnvelopeV1,
    ProducerVersionsV1,
    RawLineageV1,
    serialize_normalized_envelope_v1,
)

from .evidence import (
    normalize_grafana_alert_evidence_v1,
    normalize_grafana_annotation_evidence_v1,
)
from .normalization import normalize_grafana_annotation_page_v1, normalize_grafana_webhook_v1
from .types import (
    GrafanaInstallationConfigV1,
    GrafanaRawPageKindV1,
    GrafanaRawPageV1,
    GrafanaVerifiedWebhookV1,
    grafana_authority_digest_v1,
)


def normalize_grafana_raw_capture_v1(
    message: RawCaptureMessage,
    raw_page: bytes,
    delivery: RawDeliveryV1,
    *,
    configuration: GrafanaInstallationConfigV1,
    producer_versions: ProducerVersionsV1,
    normalized_at: datetime,
) -> tuple[NormalizationOutputV1, ...]:
    """Replay one exact GF2 custody bundle into normalized Evidence or a no-Evidence control."""
    config = GrafanaInstallationConfigV1.model_validate(
        configuration.model_dump(mode="python"), strict=True
    )
    versions = ProducerVersionsV1.model_validate(
        producer_versions.model_dump(mode="python"), strict=True
    )
    if not isinstance(message, RawCaptureMessageV2):
        raise ValueError("Grafana governed normalization requires raw capture V2")
    if deserialize_raw_capture_message(delivery.message) != message:
        raise ValueError("Grafana raw delivery does not match its capture message")
    if (
        delivery.stream_name != "fyralis.v1.raw.grafana"
        or message.stream_name != delivery.stream_name
        or message.tenant_id != config.tenant_id
        or message.source_instance_id != config.source_instance_id
        or message.connector_installation_id != config.connector_installation_id
        or message.installation_generation != config.installation_generation
        or not config.enabled
    ):
        raise ValueError("Grafana raw capture authority is not current")
    if (
        type(raw_page) is not bytes
        or len(raw_page) != message.object_content_length
        or hashlib.sha256(raw_page).hexdigest() != message.object_content_digest
    ):
        raise ValueError("Grafana raw custody bytes do not match the capture message")
    lineage = RawLineageV1(
        raw_object_key=message.object_key,
        raw_content_digest_algorithm="sha256",
        raw_content_digest=message.object_content_digest,
        raw_topic=delivery.stream_name,
        partition=delivery.partition,
        offset=delivery.offset,
        ingress_kind=message.ingress_kind,
        delivery_id=f"{delivery.stream_name}:{delivery.partition}:{delivery.offset}",
    )
    if message.resource_kind == "grafana_webhook_delivery":
        verified = _webhook(raw_page, config)
        occurrences = normalize_grafana_webhook_v1(
            config, verified, delivery_revision=verified.signature_timestamp
        )
        return tuple(
            _output(
                normalize_grafana_alert_evidence_v1(
                    config,
                    occurrence,
                    raw_lineage=lineage,
                    producer_versions=versions,
                    normalized_at=normalized_at,
                )
            )
            for occurrence in occurrences
        )
    page = _page(raw_page, config)
    expected_kind = {
        "grafana_folder_page": GrafanaRawPageKindV1.FOLDERS,
        "grafana_dashboard_page": GrafanaRawPageKindV1.DASHBOARDS,
        "grafana_alert_rule_page": GrafanaRawPageKindV1.ALERT_RULES,
        "grafana_annotation_page": GrafanaRawPageKindV1.ANNOTATIONS,
    }.get(message.resource_kind)
    if (
        expected_kind is None
        or page.kind is not expected_kind
        or page.resource_id != message.resource_id
    ):
        raise ValueError("Grafana raw resource kind differs from its custody bundle")
    if page.kind is GrafanaRawPageKindV1.ANNOTATIONS:
        revision = page.window_to_milliseconds
        if revision is None:
            raise ValueError("Grafana annotation custody lacks an ordered window")
        return tuple(
            _output(
                normalize_grafana_annotation_evidence_v1(
                    config,
                    occurrence,
                    raw_lineage=lineage,
                    producer_versions=versions,
                    normalized_at=normalized_at,
                )
            )
            for occurrence in normalize_grafana_annotation_page_v1(
                config, page, poll_revision=revision
            )
        )
    control = _json_bytes(
        {
            "capture_id": message.capture_id,
            "object_content_digest": message.object_content_digest,
            "raw_object_key": message.object_key,
            "resource_id": message.resource_id,
            "resource_kind": message.resource_kind,
            "schema_version": "grafana-configuration-custodied-v1",
        }
    )
    return (
        NormalizationOutputV1(
            stream_name="fyralis.v1.control.grafana",
            kind=NormalizationOutputKindV1.CONTROL,
            message_key=hashlib.sha256(control).hexdigest(),
            payload=control,
        ),
    )


def _output(envelope: NormalizedEnvelopeV1) -> NormalizationOutputV1:
    payload = serialize_normalized_envelope_v1(envelope)
    return NormalizationOutputV1(
        stream_name="fyralis.v1.normalized.grafana",
        kind=NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
        message_key=hashlib.sha256(payload).hexdigest(),
        payload=payload,
    )


def _webhook(raw: bytes, configuration: GrafanaInstallationConfigV1) -> GrafanaVerifiedWebhookV1:
    value = _object(raw)
    expected = {
        "authority_digest",
        "body_base64",
        "body_sha256",
        "delivery_identity_digest",
        "ingress_request_id",
        "installation_generation",
        "received_at_seconds",
        "schema_version",
        "signature_timestamp",
        "signed_payload_digest",
    }
    if set(value) != expected or value.get("schema_version") != "grafana-webhook-delivery-v1":
        raise ValueError("Grafana webhook custody bundle is malformed")
    body = _base64(value.get("body_base64"))
    if hashlib.sha256(body).hexdigest() != value.get("body_sha256"):
        raise ValueError("Grafana webhook custody body digest differs")
    verified = GrafanaVerifiedWebhookV1.model_validate(
        {
            "installation_generation": value["installation_generation"],
            "authority_digest": value["authority_digest"],
            "ingress_request_id": value["ingress_request_id"],
            "signature_timestamp": value["signature_timestamp"],
            "received_at_seconds": value["received_at_seconds"],
            "signed_payload_digest": value["signed_payload_digest"],
            "delivery_identity_digest": value["delivery_identity_digest"],
            "raw_body": body,
            "raw_digest": value["body_sha256"],
        },
        strict=True,
    )
    if (
        verified.installation_generation != configuration.installation_generation
        or verified.authority_digest != grafana_authority_digest_v1(configuration)
    ):
        raise ValueError("Grafana webhook custody authority differs")
    return verified


def _page(raw: bytes, configuration: GrafanaInstallationConfigV1) -> GrafanaRawPageV1:
    value = _object(raw)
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
    if set(value) != expected or value.get("schema_version") != "grafana-raw-page-v1":
        raise ValueError("Grafana page custody bundle is malformed")
    provider = _base64(value.get("provider_response_base64"))
    if hashlib.sha256(provider).hexdigest() != value.get("provider_response_sha256"):
        raise ValueError("Grafana page provider digest differs")
    raw_kind = value["kind"]
    if type(raw_kind) is not str:
        raise ValueError("Grafana page custody kind is malformed")
    page = GrafanaRawPageV1.model_validate(
        {
            "installation_generation": value["installation_generation"],
            "authority_digest": value["authority_digest"],
            "kind": GrafanaRawPageKindV1(raw_kind),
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
    if (
        page.installation_generation != configuration.installation_generation
        or page.authority_digest != grafana_authority_digest_v1(configuration)
    ):
        raise ValueError("Grafana page custody authority differs")
    return page


def _object(raw: bytes) -> dict[str, object]:
    def pairs(values: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in values:
            if key in result:
                raise ValueError("Grafana custody bundle repeats a field")
            result[key] = value
        return result

    try:
        value = json.loads(raw, object_pairs_hook=pairs)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("Grafana custody bundle is malformed JSON") from error
    if type(value) is not dict:
        raise ValueError("Grafana custody bundle is not an object")
    return value


def _base64(value: object) -> bytes:
    if type(value) is not str:
        raise ValueError("Grafana custody bundle base64 is malformed")
    try:
        return base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError) as error:
        raise ValueError("Grafana custody bundle base64 is malformed") from error


def _json_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
