from __future__ import annotations

import base64
import json
from hashlib import sha256
from pathlib import Path

import pytest
from pydantic import SecretStr

from fyralis.connectors.gmail import (
    GmailAcquisitionError,
    GmailAcquisitionLimitsV1,
    GmailAuthorizationModeV1,
    GmailInstallationConfigV1,
    GmailMailboxV1,
    GmailReadOnlyClientV1,
    capture_gmail_message_v1,
)
from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore, RawCustodyError
from tests.connectors.test_source_http import mock_source

FIXTURES = Path(__file__).parent / "fixtures" / "gmail" / "contracts_v1"
SCOPE = "https://www.googleapis.com/auth/gmail.readonly"


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _configuration(base_url: str, generation: int = 3) -> GmailInstallationConfigV1:
    return GmailInstallationConfigV1(
        tenant_id="tenant-synthetic",
        source_instance_id="gmail:synthetic",
        connector_installation_id="gmail-installation-synthetic",
        installation_generation=generation,
        enabled=True,
        api_url=base_url,
        credential_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_GMAIL_ACCESS_TOKEN"
        ),
        authorization_mode=GmailAuthorizationModeV1.USER_OAUTH,
        granted_scopes=(SCOPE,),
        selected_mailboxes=(
            GmailMailboxV1(
                email_address="operator@example.invalid",
                owner_principal_id="principal:operator@example.invalid",
            ),
        ),
        limits=GmailAcquisitionLimitsV1(page_size=10),
        http_limits=SourceHttpLimitsV1(max_attempts=1),
    )


def _client(configuration: GmailInstallationConfigV1) -> GmailReadOnlyClientV1:
    return GmailReadOnlyClientV1(
        configuration,
        SourceRuntimeCredentialV1(secret=SecretStr("synthetic-never-log")),
        credential_mailbox_address="operator@example.invalid",
    )


def test_message_and_attachments_are_one_exact_atomic_raw_capture() -> None:
    responses = [(200, {}, _fixture("message_full.json")), (200, {}, _fixture("attachment.json"))]
    with mock_source(responses) as (base_url, requests):
        configuration = _configuration(base_url)
        objects = InMemoryRawObjectStore()
        broker = InMemoryRawBroker()
        result = capture_gmail_message_v1(
            configuration,
            "operator@example.invalid",
            "message-003",
            _client(configuration),
            current_configuration=lambda: configuration,
            objects=objects,
            broker=broker,
        )

    assert result.receipt.resource_kind == "gmail_message_bundle"
    assert result.receipt.resource_id == "operator@example.invalid:message-003"
    assert result.receipt.stream_name == "fyralis.v1.raw.gmail"
    assert result.hydration.message_id == "message-003"
    assert result.hydration.history_id == "987654340"
    assert len(result.hydration.attachments) == 1
    assert requests[0][0].endswith(
        "/messages/message-003?format=full&fields=id%2CthreadId%2ClabelIds%2Csnippet%2ChistoryId%2CinternalDate%2CsizeEstimate%2Cpayload"
    )
    assert "/attachments/attachment-001?fields=size%2Cdata" in requests[1][0]

    custody = json.loads(objects.read(result.receipt.object_receipt.object_key))
    assert custody["schema_version"] == "gmail-raw-message-bundle-v1"
    assert custody["mailbox_address"] == "operator@example.invalid"
    assert custody["message_id"] == "message-003"
    assert base64.b64decode(custody["message_response_base64"]) == _fixture("message_full.json")
    attachment = custody["attachments"][0]
    assert attachment["attachment_id"] == "attachment-001"
    assert base64.b64decode(attachment["provider_response_base64"]) == _fixture("attachment.json")
    assert "synthetic-never-log" not in json.dumps(custody)


def test_duplicate_and_partial_broker_failure_resume_idempotently() -> None:
    responses = [
        (200, {}, _fixture("message_full.json")),
        (200, {}, _fixture("attachment.json")),
    ] * 2
    with mock_source(responses) as (base_url, _):
        configuration = _configuration(base_url)
        objects = InMemoryRawObjectStore()
        broker = InMemoryRawBroker(fail_publishes=True)
        with pytest.raises(RawCustodyError, match="broker publish"):
            capture_gmail_message_v1(
                configuration,
                "operator@example.invalid",
                "message-003",
                _client(configuration),
                current_configuration=lambda: configuration,
                objects=objects,
                broker=broker,
            )
        broker.fail_publishes = False
        resumed = capture_gmail_message_v1(
            configuration,
            "operator@example.invalid",
            "message-003",
            _client(configuration),
            current_configuration=lambda: configuration,
            objects=objects,
            broker=broker,
        )
    assert objects.write_count == 1
    assert broker.publish_count == 1
    assert (
        resumed.receipt.object_receipt.content_digest
        == sha256(objects.read(resumed.receipt.object_receipt.object_key)).hexdigest()
    )


def test_generation_change_fails_closed_after_provider_reads() -> None:
    with mock_source(
        [(200, {}, _fixture("message_full.json")), (200, {}, _fixture("attachment.json"))]
    ) as (base_url, _):
        configured = _configuration(base_url)
        changed = _configuration(base_url, generation=4)
        calls = iter((configured, configured, changed))
        with pytest.raises(GmailAcquisitionError, match="authority changed"):
            capture_gmail_message_v1(
                configured,
                "operator@example.invalid",
                "message-003",
                _client(configured),
                current_configuration=lambda: next(calls),
                objects=InMemoryRawObjectStore(),
                broker=InMemoryRawBroker(),
            )


def test_gmail_topic_catalog_activates_only_raw() -> None:
    from fyralis.connectors.runtime import ingestion_topic_v1

    assert ingestion_topic_v1("raw", "gmail") == "fyralis.v1.raw.gmail"
    for stage in ("normalized", "control", "dlq"):
        with pytest.raises(ValueError, match="not active"):
            ingestion_topic_v1(stage, "gmail")
