from __future__ import annotations

import base64
import binascii
import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime

from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.runtime import (
    RawBroker,
    RawCaptureCommandV3,
    RawObjectStore,
    capture_raw_page_v3,
)

from .client import (
    FirefliesGraphQLClientV1,
    fireflies_transcript_query_digest_v1,
    fireflies_transcripts_query_digest_v1,
    parse_fireflies_transcript_page_v1,
)
from .errors import FirefliesAcquisitionError
from .types import (
    FirefliesInstallationConfigV1,
    FirefliesTranscriptCaptureResultV1,
    FirefliesTranscriptHydrationV1,
    FirefliesTranscriptPageV1,
    FirefliesTranscriptReferenceV1,
    FirefliesWebhookCaptureResultV1,
    fireflies_authority_digest_v1,
)
from .webhooks import (
    FirefliesWebhookEventV2,
    fireflies_webhook_authority_digest_v1,
    verify_fireflies_webhook_v2,
)


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


class _FirefliesCustodyPage:
    def __init__(
        self,
        hydration: FirefliesTranscriptHydrationV1,
        configuration: FirefliesInstallationConfigV1,
    ) -> None:
        self.installation_generation = hydration.installation_generation
        self.raw_response = fireflies_transcript_capture_bytes_v1(hydration, configuration)
        self.raw_digest = hashlib.sha256(self.raw_response).hexdigest()


def fireflies_transcript_capture_bytes_v1(
    hydration: FirefliesTranscriptHydrationV1,
    configuration: FirefliesInstallationConfigV1,
) -> bytes:
    if hydration.installation_generation != configuration.installation_generation:
        raise FirefliesAcquisitionError("Fireflies transcript generation does not match authority")
    if hydration.query_digest != fireflies_transcript_query_digest_v1():
        raise FirefliesAcquisitionError("Fireflies transcript query digest does not match")
    return _canonical_bytes(
        {
            "authority_sha256": fireflies_authority_digest_v1(configuration),
            "discovered_created_at_milliseconds": hydration.discovered_created_at_milliseconds,
            "installation_generation": hydration.installation_generation,
            "operation_name": hydration.operation_name,
            "provider_response_base64": base64.b64encode(hydration.provider_response).decode(
                "ascii"
            ),
            "provider_response_sha256": hydration.provider_response_digest,
            "query_sha256": hydration.query_digest,
            "schema_version": "fireflies-raw-transcript-capture-v1",
            "transcript_id": hydration.transcript_id,
            "variables": hydration.variables,
        }
    )


def fireflies_discovery_capture_bytes_v1(
    page: FirefliesTranscriptPageV1,
    configuration: FirefliesInstallationConfigV1,
) -> bytes:
    if page.installation_generation != configuration.installation_generation:
        raise FirefliesAcquisitionError("Fireflies discovery generation does not match authority")
    variables: dict[str, object] = {
        "channelId": None,
        "fromDate": _milliseconds_iso(page.from_date),
        "limit": configuration.limits.page_size,
        "organizers": [],
        "participants": [],
        "skip": page.request_skip,
        "toDate": _milliseconds_iso(page.to_date),
    }
    return _canonical_bytes(
        {
            "authority_sha256": fireflies_authority_digest_v1(configuration),
            "installation_generation": page.installation_generation,
            "operation_name": "FyralisFirefliesTranscriptsV1",
            "provider_response_base64": base64.b64encode(page.raw_response).decode("ascii"),
            "provider_response_sha256": page.raw_digest,
            "query_sha256": fireflies_transcripts_query_digest_v1(),
            "schema_version": "fireflies-raw-transcript-index-capture-v1",
            "variables": variables,
        }
    )


def replay_fireflies_discovery_capture_v1(
    raw: bytes,
    configuration: FirefliesInstallationConfigV1,
) -> FirefliesTranscriptPageV1:
    def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
        value: dict[str, object] = {}
        for key, item in pairs:
            if key in value:
                raise ValueError("duplicate field")
            value[key] = item
        return value

    try:
        value = json.loads(raw, object_pairs_hook=unique)
        expected = {
            "authority_sha256",
            "installation_generation",
            "operation_name",
            "provider_response_base64",
            "provider_response_sha256",
            "query_sha256",
            "schema_version",
            "variables",
        }
        if type(value) is not dict or set(value) != expected:
            raise ValueError
        variables = value["variables"]
        if type(variables) is not dict or set(variables) != {
            "channelId",
            "fromDate",
            "limit",
            "organizers",
            "participants",
            "skip",
            "toDate",
        }:
            raise ValueError
        if (
            value["schema_version"] != "fireflies-raw-transcript-index-capture-v1"
            or value["operation_name"] != "FyralisFirefliesTranscriptsV1"
            or value["query_sha256"] != fireflies_transcripts_query_digest_v1()
            or value["authority_sha256"] != fireflies_authority_digest_v1(configuration)
            or value["installation_generation"] != configuration.installation_generation
            or variables["limit"] != configuration.limits.page_size
            or variables["organizers"] != []
            or variables["participants"] != []
            or variables["channelId"] is not None
            or type(variables["skip"]) is not int
            or variables["skip"] < 0
            or type(value["provider_response_base64"]) is not str
            or type(value["provider_response_sha256"]) is not str
        ):
            raise ValueError
        provider_raw = base64.b64decode(value["provider_response_base64"], validate=True)
        if hashlib.sha256(provider_raw).hexdigest() != value["provider_response_sha256"]:
            raise ValueError
        from_date = datetime.fromisoformat(str(variables["fromDate"]).replace("Z", "+00:00"))
        to_date = datetime.fromisoformat(str(variables["toDate"]).replace("Z", "+00:00"))
        if from_date.tzinfo is None or to_date.tzinfo is None or from_date >= to_date:
            raise ValueError
    except (binascii.Error, ValueError, TypeError, json.JSONDecodeError) as error:
        raise FirefliesAcquisitionError("invalid Fireflies discovery custody") from error
    return parse_fireflies_transcript_page_v1(
        provider_raw,
        configuration,
        from_date=from_date,
        to_date=to_date,
        skip=variables["skip"],
    )


def _milliseconds_iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class _FirefliesWebhookPage:
    def __init__(self, event: FirefliesWebhookEventV2) -> None:
        self.installation_generation = event.installation_generation
        self.raw_response = event.raw_body
        self.raw_digest = event.body_digest


def _assert_current_authority(
    expected: FirefliesInstallationConfigV1,
    current_configuration: Callable[[], FirefliesInstallationConfigV1],
) -> None:
    if current_configuration() != expected:
        raise FirefliesAcquisitionError("Fireflies installation authority changed during capture")


def capture_fireflies_transcript_v1(
    configuration: FirefliesInstallationConfigV1,
    reference: FirefliesTranscriptReferenceV1,
    client: FirefliesGraphQLClientV1,
    *,
    current_configuration: Callable[[], FirefliesInstallationConfigV1],
    objects: RawObjectStore,
    broker: RawBroker,
    captured_at: datetime,
) -> FirefliesTranscriptCaptureResultV1:
    """Hydrate and commit one transcript through the shared exact raw-custody contract."""

    if client.configuration != configuration:
        raise FirefliesAcquisitionError(
            "Fireflies client authority does not match capture authority"
        )
    _assert_current_authority(configuration, current_configuration)
    hydration = client.hydrate_transcript(reference)
    _assert_current_authority(configuration, current_configuration)
    page = _FirefliesCustodyPage(hydration, configuration)
    capture_basis = {
        "captured_at": captured_at.astimezone(UTC).isoformat(),
        "authority_sha256": fireflies_authority_digest_v1(configuration),
        "provider_response_sha256": hydration.provider_response_digest,
        "transcript_id": hydration.transcript_id,
    }
    command = RawCaptureCommandV3(
        tenant_id=configuration.tenant_id,
        source_instance_id=configuration.source_instance_id,
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        capture_id=hashlib.sha256(_canonical_bytes(capture_basis)).hexdigest()[:32],
        captured_at=captured_at,
        ingress_kind="fireflies_poll",
        resource_kind="fireflies_transcript",
        resource_id=hydration.transcript_id,
        stream_name="fyralis.v1.raw.fireflies",
    )
    receipt = capture_raw_page_v3(
        command,
        page,
        objects=objects,
        broker=broker,
        partition_key=fireflies_raw_partition_key_v1(configuration),
    )
    return FirefliesTranscriptCaptureResultV1(hydration=hydration, receipt=receipt)


def accept_fireflies_webhook_v2(
    configuration: FirefliesInstallationConfigV1,
    raw_body: bytes,
    signature: str,
    signing_secret: SourceRuntimeCredentialV1,
    *,
    current_configuration: Callable[[], FirefliesInstallationConfigV1],
    objects: RawObjectStore,
    broker: RawBroker,
    captured_at: datetime,
) -> FirefliesWebhookCaptureResultV1:
    """Verify exact bytes and acknowledge only after shared durable custody."""

    _assert_current_authority(configuration, current_configuration)
    event = verify_fireflies_webhook_v2(
        configuration,
        raw_body,
        signature,
        signing_secret,
    )
    if event.authority_digest != fireflies_webhook_authority_digest_v1(configuration):
        raise FirefliesAcquisitionError("Fireflies webhook authority does not match capture")
    _assert_current_authority(configuration, current_configuration)
    command = RawCaptureCommandV3(
        tenant_id=configuration.tenant_id,
        source_instance_id=configuration.source_instance_id,
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        capture_id=event.body_digest[:32],
        captured_at=captured_at,
        ingress_kind="fireflies_webhook",
        resource_kind="fireflies_webhook_v2",
        resource_id=event.event_identity_digest,
        stream_name="fyralis.v1.raw.fireflies",
    )
    receipt = capture_raw_page_v3(
        command,
        _FirefliesWebhookPage(event),
        objects=objects,
        broker=broker,
        partition_key=fireflies_raw_partition_key_v1(configuration),
    )
    _assert_current_authority(configuration, current_configuration)
    return FirefliesWebhookCaptureResultV1(
        event_identity_digest=event.event_identity_digest,
        body_digest=event.body_digest,
        receipt=receipt,
    )


def fireflies_raw_partition_key_v1(configuration: FirefliesInstallationConfigV1) -> str:
    """Keep one installation generation on one ordered raw Kafka partition."""

    return hashlib.sha256(
        _canonical_bytes(
            {
                "connector_installation_id": configuration.connector_installation_id,
                "installation_generation": configuration.installation_generation,
                "source_instance_id": configuration.source_instance_id,
                "tenant_id": configuration.tenant_id,
            }
        )
    ).hexdigest()
