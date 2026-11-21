import hashlib
import hmac
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import SecretStr

from fyralis.app.github_ingestion_capability import github_v3_raw_normalizer_registration
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_github_webhook import GitHubWebhookWakeHandlerV1
from fyralis.app.webhook_ingress import WebhookIngressRequestV1
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from fyralis.ingestion import ProducerVersionsV1
from tests.connectors.test_github_acquisition_runtime import authority

NOW = datetime(2026, 11, 14, tzinfo=UTC)
FIXTURE = (
    Path(__file__).parents[1]
    / "connectors/fixtures/github/acquisition_v1/webhook_issue.json"
)


def test_github_normalizer_registration_owns_poll_and_webhook_control_ingress() -> None:
    registration = github_v3_raw_normalizer_registration(
        authority_store=object(),  # type: ignore[arg-type]
        producer_versions=ProducerVersionsV1(
            connector_version="github-governed-v3",
            parser_version="github-work-v1",
            normalizer_version="github-normalizer-v1",
        ),
    )
    assert registration.ingress_kinds == frozenset(
        {"github_poll", "github_webhook_wakeup"}
    )


def _active_lifecycle() -> SourceConnectionLifecycleV1:
    lifecycle = SourceConnectionLifecycleV1(
        connector_installation_id="installation-synthetic",
        installation_generation=7,
        canary_item_limit=3,
    )
    lifecycle.record_authorization_ready(
        installation_generation=7,
        secret_reference=SourceSecretReferenceV1(
            secret_id="vault://synthetic/github/key"
        ),
    )
    lifecycle.record_authority_verified(
        installation_generation=7, authority_reference="github:test"
    )
    lifecycle.record_scope_selected(
        installation_generation=7, scope_ids=("501", "902")
    )
    lifecycle.record_bounded_canary_passed(
        installation_generation=7, item_count=1
    )
    lifecycle.record_ready(installation_generation=7)
    lifecycle.activate(installation_generation=7)
    return lifecycle


def _request(secret: SecretStr) -> WebhookIngressRequestV1:
    body = FIXTURE.read_bytes()
    signature = "sha256=" + hmac.new(
        secret.get_secret_value().encode(), body, hashlib.sha256
    ).hexdigest()
    return WebhookIngressRequestV1(
        path="/webhooks/github",
        headers={
            "X-GitHub-Delivery": "8c5c9d52-73f9-4d41-aab3-2af2a7c93d20",
            "X-GitHub-Event": "issues",
            "X-Hub-Signature-256": signature,
        },
        body=body,
    )


def test_github_webhook_rejects_disconnected_and_concurrently_fenced_generations() -> None:
    secret = SecretStr("synthetic-webhook-secret")
    active = _active_lifecycle()
    disconnected = SourceConnectionLifecycleV1.restore(
        snapshot=active.snapshot, receipts=active.receipts
    )
    disconnected.disconnect(installation_generation=7)

    class NoWakeState:
        def wake_resource(self, *args: object, **kwargs: object) -> bool:
            raise AssertionError("fenced GitHub webhook must not wake acquisition")

    handler = GitHubWebhookWakeHandlerV1(
        state=NoWakeState(),  # type: ignore[arg-type]
        load_authority=authority,
        load_lifecycle=lambda _authority: disconnected,
        resolve_webhook_secret=lambda _authority: secret,
        credential_reference="secret://synthetic/github/token",
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        now=lambda: NOW,
    )
    with pytest.raises(ValueError, match="lifecycle authority"):
        handler(_request(secret))

    lifecycles = iter((active, disconnected))
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    handler = GitHubWebhookWakeHandlerV1(
        state=NoWakeState(),  # type: ignore[arg-type]
        load_authority=authority,
        load_lifecycle=lambda _authority: next(lifecycles),
        resolve_webhook_secret=lambda _authority: secret,
        credential_reference="secret://synthetic/github/token",
        objects=objects,
        broker=broker,
        now=lambda: NOW,
    )
    with pytest.raises(ValueError, match="changed before wake"):
        handler(_request(secret))
    assert objects.write_count == broker.publish_count == 1
