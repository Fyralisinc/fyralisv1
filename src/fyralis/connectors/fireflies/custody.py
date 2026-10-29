from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import Callable

from fyralis.connectors.runtime import (
    RawBroker,
    RawCaptureCommandV2,
    RawObjectStore,
    capture_raw_page_v2,
)

from .client import FirefliesGraphQLClientV1
from .errors import FirefliesAcquisitionError
from .types import (
    FirefliesInstallationConfigV1,
    FirefliesTranscriptCaptureResultV1,
    FirefliesTranscriptHydrationV1,
    FirefliesTranscriptReferenceV1,
)


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def _authority_digest(configuration: FirefliesInstallationConfigV1) -> str:
    basis = {
        "connector_installation_id": configuration.connector_installation_id,
        "coverage_mode": configuration.coverage_mode,
        "expected_user_id": configuration.expected_user_id,
        "installation_generation": configuration.installation_generation,
        "source_instance_id": configuration.source_instance_id,
        "tenant_id": configuration.tenant_id,
    }
    return hashlib.sha256(_canonical_bytes(basis)).hexdigest()


class _FirefliesCustodyPage:
    def __init__(
        self,
        hydration: FirefliesTranscriptHydrationV1,
        configuration: FirefliesInstallationConfigV1,
    ) -> None:
        self.installation_generation = hydration.installation_generation
        self.raw_response = _canonical_bytes(
            {
                "authority_sha256": _authority_digest(configuration),
                "discovered_created_at_milliseconds": (
                    hydration.discovered_created_at_milliseconds
                ),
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
        self.raw_digest = hashlib.sha256(self.raw_response).hexdigest()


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
        "authority_sha256": _authority_digest(configuration),
        "provider_response_sha256": hydration.provider_response_digest,
        "transcript_id": hydration.transcript_id,
    }
    command = RawCaptureCommandV2(
        tenant_id=configuration.tenant_id,
        source_instance_id=configuration.source_instance_id,
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        capture_id=hashlib.sha256(_canonical_bytes(capture_basis)).hexdigest()[:32],
        ingress_kind="fireflies_poll",
        resource_kind="fireflies_transcript",
        resource_id=hydration.transcript_id,
        stream_name="fyralis.v1.raw.fireflies",
    )
    receipt = capture_raw_page_v2(command, page, objects=objects, broker=broker)
    return FirefliesTranscriptCaptureResultV1(hydration=hydration, receipt=receipt)
