from __future__ import annotations

import hashlib
import hmac
import json
import re
import threading
from collections.abc import Mapping
from typing import Protocol

from pydantic import SecretStr

from .errors import GrafanaAcquisitionError
from .types import (
    GrafanaInstallationConfigV1,
    GrafanaVerifiedWebhookV1,
    grafana_authority_digest_v1,
)

_HEX_SHA256 = re.compile(r"^[a-fA-F0-9]{64}$")
_UNIX_SECONDS = re.compile(r"^[1-9][0-9]{0,19}$")


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


class GrafanaWebhookReplayGuard(Protocol):
    def claim(self, signed_payload_digest: str, delivery_identity_digest: str) -> bool:
        """Atomically accept a new signed payload or its exact original delivery retry."""


class InMemoryGrafanaWebhookReplayGuard:
    """Provider-free replay guard; deployed composition must supply durable shared state."""

    def __init__(self) -> None:
        self._claims: dict[str, str] = {}
        self._lock = threading.Lock()

    def claim(self, signed_payload_digest: str, delivery_identity_digest: str) -> bool:
        with self._lock:
            existing = self._claims.get(signed_payload_digest)
            if existing is None:
                self._claims[signed_payload_digest] = delivery_identity_digest
                return True
            return existing == delivery_identity_digest


def verify_grafana_webhook_v1(
    configuration: GrafanaInstallationConfigV1,
    *,
    headers: Mapping[str, str],
    raw_body: bytes,
    received_at_seconds: int,
    ingress_request_id: str,
    signing_secret: SecretStr,
    replay_guard: GrafanaWebhookReplayGuard,
) -> GrafanaVerifiedWebhookV1:
    if type(configuration) is not GrafanaInstallationConfigV1:
        raise TypeError("Grafana webhook verification requires an exact installation")
    if not configuration.enabled or not configuration.webhook.enabled:
        raise GrafanaAcquisitionError("Grafana webhook acquisition is disabled")
    if type(raw_body) is not bytes or len(raw_body) > configuration.http_limits.max_response_bytes:
        raise GrafanaAcquisitionError("Grafana webhook body exceeds the configured bound")
    if type(received_at_seconds) is not int or received_at_seconds < 1:
        raise GrafanaAcquisitionError("Grafana webhook receipt time is malformed")
    if (
        type(ingress_request_id) is not str
        or not ingress_request_id.strip()
        or len(ingress_request_id) > 128
        or any(ord(character) < 32 for character in ingress_request_id)
    ):
        raise GrafanaAcquisitionError("Grafana ingress request identity is malformed")

    normalized_headers: dict[str, str] = {}
    for name, value in headers.items():
        folded = name.casefold()
        if folded in normalized_headers:
            raise GrafanaAcquisitionError("Grafana webhook contains duplicate security headers")
        normalized_headers[folded] = value
    signature = normalized_headers.get(configuration.webhook.signature_header.casefold())
    timestamp_text = normalized_headers.get(configuration.webhook.timestamp_header.casefold())
    if signature is None or timestamp_text is None:
        raise GrafanaAcquisitionError("Grafana webhook security headers are missing")
    if _HEX_SHA256.fullmatch(signature) is None:
        raise GrafanaAcquisitionError("Grafana webhook signature is malformed")
    if _UNIX_SECONDS.fullmatch(timestamp_text) is None:
        raise GrafanaAcquisitionError("Grafana webhook timestamp is malformed")
    timestamp = int(timestamp_text)
    if abs(received_at_seconds - timestamp) > configuration.webhook.replay_window_seconds:
        raise GrafanaAcquisitionError("Grafana webhook is outside the replay window")

    secret = signing_secret.get_secret_value().encode()
    if not secret:
        raise GrafanaAcquisitionError("Grafana webhook signing secret is empty")
    signed_bytes = timestamp_text.encode("ascii") + b":" + raw_body
    expected = hmac.new(secret, signed_bytes, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature.casefold()):
        raise GrafanaAcquisitionError("Grafana webhook signature does not match")

    authority_digest = grafana_authority_digest_v1(configuration)
    signed_payload_digest = hashlib.sha256(signed_bytes).hexdigest()
    delivery_identity_digest = hashlib.sha256(
        _canonical_bytes(
            {
                "authority_digest": authority_digest,
                "ingress_request_id": ingress_request_id,
                "installation_generation": configuration.installation_generation,
                "signed_payload_digest": signed_payload_digest,
            }
        )
    ).hexdigest()
    if not replay_guard.claim(signed_payload_digest, delivery_identity_digest):
        raise GrafanaAcquisitionError("Grafana webhook signed payload was replayed")
    return GrafanaVerifiedWebhookV1(
        installation_generation=configuration.installation_generation,
        authority_digest=authority_digest,
        ingress_request_id=ingress_request_id,
        signature_timestamp=timestamp,
        received_at_seconds=received_at_seconds,
        signed_payload_digest=signed_payload_digest,
        delivery_identity_digest=delivery_identity_digest,
        raw_body=raw_body,
        raw_digest=hashlib.sha256(raw_body).hexdigest(),
    )
