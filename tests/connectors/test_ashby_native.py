from __future__ import annotations

import hashlib
import hmac
import io
import json
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.error import HTTPError, URLError

import pytest
from pydantic import SecretStr, ValidationError

from fyralis.connectors.ashby.native import (
    AshbyAuthenticationError,
    AshbyAuthorityV1,
    AshbyClientV1,
    AshbyError,
    AshbyFullSyncRequired,
    AshbyPositionV1,
    AshbyRawNormalizerV1,
    AshbyRetryLater,
    AshbySchemaError,
    activate_ashby_v1,
    capture_and_advance_ashby_page_v1,
    capture_command,
    custody_ashby_canary_v1,
    custody_ashby_webhook_wakeup_v1,
    decode_jobs_page,
    next_position,
    normalize_ashby_page_v1,
    read_ashby_canary_v1,
    trusted_ashby_authority_v1,
)
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from fyralis.connectors.runtime.custody import RawCustodyError, capture_raw_page_v3
from fyralis.connectors.runtime.fakes import (
    InMemoryNormalizationBroker,
    InMemoryRawOffsetStore,
)
from fyralis.connectors.runtime.normalization import deliver_raw_message_v1
from fyralis.connectors.runtime.types import RawDeliveryV1
from fyralis.ingestion import ProducerVersionsV1, deserialize_normalized_envelope

NOW = datetime(2026, 11, 6, tzinfo=UTC)
RAW = (Path(__file__).parent / "fixtures/ashby/native_v1/jobs_terminal.json").read_bytes()
VERSIONS = ProducerVersionsV1(
    connector_version="ashby-native-v1",
    parser_version="ashby-job-v1",
    normalizer_version="ashby-envelope-v1",
)


def authority(*, enabled: bool = False, **changes: object) -> AshbyAuthorityV1:
    return AshbyAuthorityV1.model_validate(
        {
            "tenant_id": "tenant-synthetic",
            "source_instance_id": "ashby:synthetic",
            "connector_installation_id": "ashby-installation",
            "installation_generation": 1,
            "organization_id": "organization-synthetic",
            "organization_attestation_reference": "attestation://admin-approved-key-organization",
            "credential_reference": "secret://ashby/synthetic",
            "required_compartments": frozenset({"recruiting-private"}),
            "enabled": enabled,
            **changes,
        }
    )


def test_trusted_ashby_authority_preserves_organization_and_access_scope() -> None:
    trusted = trusted_ashby_authority_v1(authority(enabled=True))
    assert trusted.installation.active
    assert dict(trusted.scope_attributes)["ashby_organization_id"] == "organization-synthetic"
    assert trusted.required_compartments == frozenset({"recruiting-private"})


def position(**changes: object) -> AshbyPositionV1:
    return AshbyPositionV1.model_validate({"cycle_id": "a" * 32, **changes})


def encoded(**changes: object) -> bytes:
    return json.dumps({**json.loads(RAW), **changes}).encode()


def test_disabled_authority_loads_no_secret_and_closed_read_scope() -> None:
    loader = Mock()
    with pytest.raises(AshbyError, match="disabled"):
        AshbyClientV1(authority(), loader)
    loader.assert_not_called()
    for changes in (
        {"selected_scopes": []},
        {"selected_scopes": ["jobs:write"]},
        {"selected_surface": "candidates"},
        {"api_version": "latest"},
        {"required_compartments": frozenset()},
    ):
        with pytest.raises(ValidationError):
            authority(**changes)


def test_official_fixture_canary_activation_custody_and_credential_off_replay() -> None:
    auth = authority()
    page = decode_jobs_page(auth, position(), RAW)
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    receipt = custody_ashby_canary_v1(auth, page, captured_at=NOW, objects=objects, broker=broker)
    assert objects.read(receipt.custody.object_receipt.object_key) == RAW
    assert not receipt.provider_organization_identity_verified
    assert not receipt.canonical_eligible and not receipt.inventory_complete
    active = activate_ashby_v1(auth, receipt, operator_id="operator-synthetic")
    assert active.enabled and not auth.enabled
    restored = decode_jobs_page(
        auth, position(), objects.read(receipt.custody.object_receipt.object_key)
    )
    command = capture_command(auth, restored, captured_at=NOW)
    assert normalize_ashby_page_v1(auth, page, command) == normalize_ashby_page_v1(
        auth, restored, command
    )
    control = json.loads(normalize_ashby_page_v1(auth, restored, command)[0].payload)
    assert control["status"] == "Open" and not control["absence_proves_deletion"]
    repeated = custody_ashby_canary_v1(auth, page, captured_at=NOW, objects=objects, broker=broker)
    assert repeated == receipt and objects.write_count == broker.publish_count == 1
    with pytest.raises(AshbyError):
        activate_ashby_v1(authority(organization_id="another-org"), receipt, operator_id="operator")


def test_active_raw_replay_emits_strict_job_snapshot_with_exact_access_and_lineage() -> None:
    auth = authority(enabled=True)
    page = decode_jobs_page(auth, position(), RAW)
    command = capture_command(auth, page, captured_at=NOW)
    objects, raw_broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    capture_raw_page_v3(command, page, objects=objects, broker=raw_broker)
    delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.ashby",
        partition=0,
        offset=0,
        message=raw_broker.messages[0],
    )
    broker = InMemoryNormalizationBroker()
    receipt = deliver_raw_message_v1(
        delivery,
        objects=objects,
        broker=broker,
        offsets=InMemoryRawOffsetStore(),
        normalizer=AshbyRawNormalizerV1(auth, position(), producer_versions=VERSIONS),
    )
    assert receipt.outcome == "normalized"
    envelope = deserialize_normalized_envelope(broker.messages[0].payload).root
    assert envelope.payload.access_assertion.required_compartments == frozenset(
        {"recruiting-private"}
    )
    assert envelope.payload.primary_object_claim.reference_namespace == "ashby.job.id"
    assert envelope.raw_lineage.raw_content_digest == hashlib.sha256(RAW).hexdigest()
    assert envelope.normalized_at == NOW
    assert dict(envelope.payload.attributes)["ashby_organization_id"] == auth.organization_id


def test_disabled_or_scope_changed_ashby_raw_replay_fails_closed() -> None:
    active = authority(enabled=True)
    page = decode_jobs_page(active, position(), RAW)
    command = capture_command(active, page, captured_at=NOW)
    objects, raw_broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    capture_raw_page_v3(command, page, objects=objects, broker=raw_broker)
    delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.ashby",
        partition=0,
        offset=0,
        message=raw_broker.messages[0],
    )
    for changed in (
        active.model_copy(update={"enabled": False}),
        active.model_copy(update={"required_compartments": frozenset({"other"})}),
    ):
        receipt = deliver_raw_message_v1(
            delivery,
            objects=objects,
            broker=InMemoryNormalizationBroker(),
            offsets=InMemoryRawOffsetStore(),
            normalizer=AshbyRawNormalizerV1(changed, position(), producer_versions=VERSIONS),
        )
        assert receipt.outcome == "dlq"


def test_empty_ashby_raw_replay_remains_a_noncanonical_control() -> None:
    auth = authority(enabled=True)
    raw = encoded(results=[])
    page = decode_jobs_page(auth, position(), raw)
    command = capture_command(auth, page, captured_at=NOW)
    objects, raw_broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    capture_raw_page_v3(command, page, objects=objects, broker=raw_broker)
    broker = InMemoryNormalizationBroker()
    receipt = deliver_raw_message_v1(
        RawDeliveryV1(
            stream_name="fyralis.v1.raw.ashby",
            partition=0,
            offset=0,
            message=raw_broker.messages[0],
        ),
        objects=objects,
        broker=broker,
        offsets=InMemoryRawOffsetStore(),
        normalizer=AshbyRawNormalizerV1(auth, position(), producer_versions=VERSIONS),
    )
    assert receipt.outcome == "control"
    assert json.loads(broker.messages[0].payload)["disposition"] == "empty_page"


def test_empty_nonterminal_pages_and_incremental_tokens_restart() -> None:
    auth = authority()
    initial = position(sync_token="old-sync")
    raw = encoded(results=[], moreDataAvailable=True, nextCursor="page-two", syncToken="old-sync")
    page = decode_jobs_page(auth, initial, raw)
    following = next_position(page)
    assert following is not None and following.sync_token == "old-sync"
    restored = AshbyPositionV1.model_validate_json(following.model_dump_json(), strict=True)
    terminal = decode_jobs_page(auth, restored, RAW)
    assert next_position(terminal) is None
    assert terminal.response.syncToken == "sync-token-example"
    with pytest.raises(AshbySchemaError, match="repeated"):
        decode_jobs_page(auth, restored, raw)
    with pytest.raises(AshbyError, match="bound"):
        decode_jobs_page(authority(max_pages=1), restored, RAW)
    empty = decode_jobs_page(auth, initial, encoded(results=[]))
    output = normalize_ashby_page_v1(auth, empty, capture_command(auth, empty, captured_at=NOW))
    assert json.loads(output[0].payload)["disposition"] == "empty_page"


@pytest.mark.parametrize(
    "changes",
    [
        {"moreDataAvailable": True, "syncToken": None},
        {"moreDataAvailable": False, "syncToken": None},
        {"nextCursor": "unexpected-terminal-cursor"},
        {"moreDataAvailable": "false"},
        {"success": 1},
        {"warnings": ["partial"]},
        {"unknown": True},
        {"results": [json.loads(RAW)["results"][0]] * 2},
    ],
)
def test_partial_unknown_and_ambiguous_pages_fail_closed(changes: dict[str, object]) -> None:
    with pytest.raises(AshbySchemaError):
        decode_jobs_page(authority(), position(), encoded(**changes))


@pytest.mark.parametrize(
    "field,value",
    [
        ("unknown", "drift"),
        ("customFields", [{"id": "unsupported"}]),
        ("updatedAt", "2026-11-06"),
        ("status", "Deleted"),
        ("confidential", 1),
    ],
)
def test_unknown_job_shape_and_lifecycle_are_not_invented(field: str, value: object) -> None:
    job = {**json.loads(RAW)["results"][0], field: value}
    with pytest.raises(AshbySchemaError):
        decode_jobs_page(authority(), position(), encoded(results=[job]))


@pytest.mark.parametrize("raw", [b"{}", b'{"success":true,"success":false}', b'{"x":NaN}'])
def test_malformed_duplicate_and_non_json(raw: bytes) -> None:
    with pytest.raises(AshbySchemaError):
        decode_jobs_page(authority(), position(), raw)


def test_oversize_and_tampered_exact_page_rejected() -> None:
    with pytest.raises(AshbySchemaError, match="byte bound"):
        decode_jobs_page(authority(max_response_bytes=1024), position(), b" " * 1025)
    auth = authority()
    page = decode_jobs_page(auth, position(), RAW)
    with pytest.raises(AshbySchemaError, match="exact bytes"):
        capture_command(auth, page.model_copy(update={"raw_digest": "0" * 64}), captured_at=NOW)


@pytest.mark.parametrize(
    "code",
    [
        "next_cursor_expired",
        "cursor_invalid",
        "invalid_next_cursor",
        "sync_token_expired",
        "sync_token_invalid",
        "incremental_sync_too_large",
    ],
)
def test_cursor_errors_require_both_tokens_reset(code: str) -> None:
    raw = json.dumps({"success": False, "errorInfo": {"code": code, "message": "private"}}).encode()
    with pytest.raises(AshbyFullSyncRequired) as error:
        decode_jobs_page(authority(), position(), raw)
    assert "private" not in str(error.value)


class Response(io.BytesIO):
    status = 200

    def __init__(self, raw: bytes):
        super().__init__(raw)
        self.headers = {"Ashby-Version": "2026-01-01"}


def test_native_request_is_fixed_readonly_basic_auth_and_version() -> None:
    loader = Mock(return_value=SecretStr("synthetic-api-key"))
    client = AshbyClientV1(authority(enabled=True), loader)
    client._opener = Mock()
    client._opener.open.return_value = Response(RAW)
    client.jobs_page(position())
    request = client._opener.open.call_args.args[0]
    assert request.full_url == "https://api.ashbyhq.com/job.list"
    assert request.method == "POST" and json.loads(request.data) == {"limit": 100}
    assert request.get_header("Authorization").startswith("Basic ")
    assert request.get_header("Accept") == "application/json"
    assert request.get_header("Ashby-version") == "2026-01-01"
    loader.assert_called_once_with("secret://ashby/synthetic")


@pytest.mark.parametrize("headers", [{}, {"Ashby-Version": "2026-09-01"}])
def test_response_requires_the_requested_official_version(headers: dict[str, str]) -> None:
    client = AshbyClientV1(authority(enabled=True), lambda _: SecretStr("synthetic-key"))
    response = Response(RAW)
    response.headers = headers
    client._opener = Mock()
    client._opener.open.return_value = response
    with pytest.raises(AshbySchemaError, match="version"):
        client.jobs_page(position())


@pytest.mark.parametrize(
    "value",
    [
        None,
        True,
        False,
        42,
        1.25,
        "text",
        ["one", "two"],
        {"value": 42.5, "currencyCode": "USD"},
        {"type": "range", "minValue": 1, "maxValue": 3},
        {"type": "range", "minValue": 1, "maxValue": 3, "currencyCode": "USD", "interval": "Year"},
        {"country": "US", "region": "CA", "city": "SF", "providerExtra": {"opaque": [1, True]}},
    ],
)
def test_nonempty_custom_fields_are_preserved_as_opaque_validated_metadata(value: object) -> None:
    field = {
        "id": "1be42b8e-cafd-4beb-8121-f4981eb20f42",
        "isPrivate": True,
        "title": "Provider field",
        "value": value,
        "referenceIdentifier": None,
        "valueLabel": ["one", None],
    }
    raw = encoded(results=[{**json.loads(RAW)["results"][0], "customFields": [field]}])
    auth = authority()
    page = decode_jobs_page(auth, position(), raw)
    assert page.raw_response == raw
    assert page.response.results[0].customFields[0].model_dump(mode="json") == field
    command = capture_command(auth, page, captured_at=NOW)
    control = normalize_ashby_page_v1(auth, page, command)[0]
    assert "customFields" not in json.loads(control.payload)
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    receipt = capture_raw_page_v3(command, page, objects=objects, broker=broker)
    assert objects.read(receipt.object_receipt.object_key) == raw
    replay = decode_jobs_page(auth, position(), objects.read(receipt.object_receipt.object_key))
    assert replay == page


@pytest.mark.parametrize(
    "changes",
    [
        {"unknown": "field"},
        {"id": "not-a-uuid"},
        {"isPrivate": 1},
        {"title": 1},
        {"value": ["valid", None]},
        {"value": {"country": False}},
        {"valueLabel": [1]},
    ],
)
def test_custom_field_unknown_and_malformed_shapes_fail_closed(changes: dict[str, object]) -> None:
    field = {
        "id": "1be42b8e-cafd-4beb-8121-f4981eb20f42",
        "isPrivate": False,
        "title": "Provider field",
        "value": "original",
        **changes,
    }
    with pytest.raises(AshbySchemaError):
        decode_jobs_page(
            authority(),
            position(),
            encoded(results=[{**json.loads(RAW)["results"][0], "customFields": [field]}]),
        )


def test_ordinary_job_author_is_preserved_without_becoming_control_content() -> None:
    author = {
        "id": "1be42b8e-cafd-4beb-8121-f4981eb20f42",
        "firstName": "Synthetic",
        "lastName": "User",
        "email": None,
        "globalRole": "Organization Admin",
        "isEnabled": True,
        "updatedAt": "2026-11-06T00:00:00Z",
    }
    raw = encoded(results=[{**json.loads(RAW)["results"][0], "author": author}])
    page = decode_jobs_page(authority(), position(), raw)
    assert page.response.results[0].author is not None
    assert page.response.results[0].author.firstName == "Synthetic"


def test_onboarding_canary_is_one_read_and_does_not_activate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    auth = authority()
    reads: list[AshbyPositionV1] = []

    def jobs(client: AshbyClientV1, value: AshbyPositionV1):
        reads.append(value)
        return decode_jobs_page(client.authority, value, RAW)

    monkeypatch.setattr(AshbyClientV1, "jobs_page", jobs)
    receipt = read_ashby_canary_v1(
        auth,
        lambda _: SecretStr("synthetic-key"),
        cycle_id="b" * 32,
        captured_at=NOW,
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
    )
    assert len(reads) == 1 and reads[0].page_number == 0
    assert receipt.job_count == 1 and not auth.enabled


def test_job_status_change_and_absence_do_not_emit_lifecycle_or_evidence() -> None:
    auth = authority()
    job = {**json.loads(RAW)["results"][0], "status": "Closed", "updatedAt": "2026-11-06T00:00:00Z"}
    page = decode_jobs_page(auth, position(), encoded(results=[job]))
    output = normalize_ashby_page_v1(auth, page, capture_command(auth, page, captured_at=NOW))
    assert len(output) == 1 and output[0].kind.value == "control"
    assert json.loads(output[0].payload)["status"] == "Closed"
    denied = b'{"success":false,"errorInfo":{"code":"missing_endpoint_permission"}}'
    with pytest.raises(AshbyError, match="absence remains unknown"):
        decode_jobs_page(auth, position(), denied)


def test_native_continuation_sends_unchanged_cursor_and_sync_token() -> None:
    raw = encoded(results=[], moreDataAvailable=True, nextCursor="page2", syncToken="sync")
    auth = authority(enabled=True)
    first = decode_jobs_page(auth, position(sync_token="sync"), raw)
    following = next_position(first)
    assert following is not None
    client = AshbyClientV1(auth, lambda _: SecretStr("key"))
    client._opener = Mock()
    client._opener.open.return_value = Response(RAW)
    client.jobs_page(following)
    request = client._opener.open.call_args.args[0]
    assert json.loads(request.data) == {"limit": 100, "cursor": "page2", "syncToken": "sync"}


@pytest.mark.parametrize(
    "status,expected",
    [
        (401, AshbyAuthenticationError),
        (403, AshbyAuthenticationError),
        (404, AshbyError),
        (302, AshbyError),
        (429, AshbyRetryLater),
        (503, AshbyRetryLater),
    ],
)
def test_http_errors_are_bounded_and_secret_safe(status: int, expected: type[Exception]) -> None:
    sleep = Mock()
    client = AshbyClientV1(authority(enabled=True), lambda _: SecretStr("private-key"), sleep=sleep)
    client._opener = Mock()
    client._opener.open.side_effect = lambda *_a, **_k: (_ for _ in ()).throw(
        HTTPError("https://api.ashbyhq.com/job.list", status, "private-provider-text", {}, None)
    )
    with pytest.raises(expected) as error:
        client.jobs_page(position())
    assert "private" not in str(error.value)
    assert client._opener.open.call_count == (3 if status in {429, 503} else 1)


def test_retry_after_defers_without_blocking_and_transport_preserves_position() -> None:
    client = AshbyClientV1(authority(enabled=True), lambda _: SecretStr("key"), sleep=Mock())
    client._opener = Mock()
    client._opener.open.side_effect = HTTPError(
        "fixed", 429, "private", {"Retry-After": "120"}, None
    )
    with pytest.raises(AshbyRetryLater, match="later scheduling"):
        client.jobs_page(position())
    client._opener.open.side_effect = URLError("private")
    with pytest.raises(AshbyRetryLater, match="unchanged position"):
        client.jobs_page(position())


def test_custody_failure_then_restart_preserves_exact_pending_page() -> None:
    auth = authority()
    page = decode_jobs_page(auth, position(), RAW)
    command = capture_command(auth, page, captured_at=NOW)
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker(fail_publishes=True)
    with pytest.raises(RawCustodyError):
        capture_raw_page_v3(command, page, objects=objects, broker=broker)
    assert objects.write_count == 1 and broker.publish_count == 0
    broker.fail_publishes = False
    receipt = capture_raw_page_v3(command, page, objects=objects, broker=broker)
    replay = decode_jobs_page(auth, position(), objects.read(receipt.object_receipt.object_key))
    assert replay == page and objects.write_count == broker.publish_count == 1


def test_shared_capture_orders_object_broker_receipt_and_checkpoint() -> None:
    auth = authority(enabled=True)
    page = decode_jobs_page(auth, position(), RAW)
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker(fail_publishes=True)
    state = Mock()
    state.cursor.return_value = SimpleNamespace(cursor_value=None)
    state.prepare_capture.return_value = SimpleNamespace(status="prepared", receipt=None)
    kwargs = dict(captured_at=NOW, now=NOW, next_eligible_at=NOW, objects=objects, broker=broker)
    with pytest.raises(RawCustodyError):
        capture_and_advance_ashby_page_v1(state, auth, Mock(), page, **kwargs)
    state.record_custody.assert_not_called()
    state.advance_cursor.assert_not_called()
    broker.fail_publishes = False
    capture_and_advance_ashby_page_v1(state, auth, Mock(), page, **kwargs)
    state.record_custody.assert_called_once()
    state.advance_cursor.assert_called_once()
    intent = state.prepare_capture.call_args.kwargs
    checkpoint = AshbyPositionV1.model_validate_json(intent["cursor_after"], strict=True)
    assert checkpoint.sync_token == page.response.syncToken and intent["cycle_complete"]


def test_signed_webhooks_custody_only_wake_up_reconciliation() -> None:
    auth = authority(enabled=True)
    body = (
        b'{"webhookActionId":"75395d87-4044-4dc4-bc29-0cec185e5f06",'
        b'"action":"jobUpdate","data":{"job":{"id":"provider-overlay"}}}'
    )
    signature = "sha256=" + hmac.new(b"secret", body, hashlib.sha256).hexdigest()
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    kwargs = dict(secret=SecretStr("secret"), captured_at=NOW, objects=objects, broker=broker)
    receipt = custody_ashby_webhook_wakeup_v1(auth, body, signature=signature, **kwargs)
    assert objects.read(receipt.object_receipt.object_key) == body
    with pytest.raises(AshbyAuthenticationError):
        custody_ashby_webhook_wakeup_v1(auth, body + b" ", signature=signature, **kwargs)
    with pytest.raises(AshbyAuthenticationError):
        custody_ashby_webhook_wakeup_v1(auth, body, signature="non-ascii-签名", **kwargs)
    malformed = b'{"action":[],"data":{}}'
    malformed_signature = "sha256=" + hmac.new(b"secret", malformed, hashlib.sha256).hexdigest()
    with pytest.raises(AshbySchemaError):
        custody_ashby_webhook_wakeup_v1(auth, malformed, signature=malformed_signature, **kwargs)
    assert broker.publish_count == 1


@pytest.mark.parametrize("retry_after", ["bad", "61"])
def test_retry_after_outside_existing_bound_is_explicitly_terminal(retry_after):
    client = AshbyClientV1(authority(enabled=True), lambda _: SecretStr("key"), sleep=Mock())
    client._opener = Mock()
    client._opener.open.side_effect = HTTPError(
        "fixed", 429, "private", {"Retry-After": retry_after}, None
    )
    with pytest.raises(AshbyRetryLater) as error:
        client.jobs_page(position())
    assert error.value.retryable is False
    assert error.value.retry_after_seconds == 0
    assert "private" not in str(error.value)
    assert client._opener.open.call_count == 1


def test_retry_after_valid_exhaustion_and_transport_keep_typed_dispositions():
    client = AshbyClientV1(authority(enabled=True), lambda _: SecretStr("key"), sleep=Mock())
    client._opener = Mock()
    client._opener.open.side_effect = HTTPError(
        "fixed", 429, "private", {"Retry-After": "45"}, None
    )
    with pytest.raises(AshbyRetryLater) as error:
        client.jobs_page(position())
    assert error.value.retryable and error.value.retry_after_seconds == 45
    assert client._opener.open.call_count == 3
    client._opener.open.side_effect = URLError("private")
    with pytest.raises(AshbyRetryLater) as error:
        client.jobs_page(position())
    assert error.value.retryable and error.value.retry_after_seconds == 0
