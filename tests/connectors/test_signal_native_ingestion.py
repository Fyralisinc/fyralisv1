from __future__ import annotations

import ast
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore, RawCustodyError
from fyralis.connectors.signal import (
    SIGNAL_RAW_STREAM_V1,
    SignalNativeAuthorityV1,
    SignalNativeError,
    SignalNativeEventKindV1,
    SignalNativeMalformedEvent,
    custody_and_parse_signal_event_v1,
    parse_signal_cli_event_v1,
    signal_coverage_receipt_v1,
)
from fyralis.foundation import PrincipalId, SourceInstanceId, TenantId

FIXTURES = Path(__file__).parent / "fixtures" / "signal" / "native_v1"
ACCOUNT_ACI = "11111111-1111-4111-8111-111111111111"


def authority(**changes: object) -> SignalNativeAuthorityV1:
    values: dict[str, object] = {
        "enabled": True,
        "tenant_id": TenantId("tenant-signal"),
        "source_instance_id": SourceInstanceId("signal:linked-owner"),
        "connector_installation_id": "signal-linked-owner",
        "installation_generation": 3,
        "account_aci": ACCOUNT_ACI,
        "account_owner_principal_id": PrincipalId("principal-owner"),
        "account_wide_collection_approved": True,
        "bridge_version": "0.14.9",
        "bridge_executable_sha256": "a" * 64,
        "unix_socket_path": "/run/fyralis/signal-cli.sock",
        "local_state_directory_reference": EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_SIGNAL_STATE_DIRECTORY"
        ),
    }
    values.update(changes)
    return SignalNativeAuthorityV1.model_validate(values)


def raw(name: str) -> bytes:
    return (FIXTURES / name).read_bytes().rstrip(b"\n")


def test_authority_is_unofficial_local_account_wide_metadata_only_and_secret_free() -> None:
    value = authority()
    assert value.bridge_kind == "unofficial_signal_cli_json_rpc"
    assert value.receive_mode == "manual_subscription"
    assert value.attachment_policy == "metadata_only"
    assert value.bridge_attachment_downloads_disabled is True
    assert value.automatic_read_receipts_disabled is True
    assert value.protocol_delivery_receipts_may_be_emitted is True
    assert value.include_view_once_content is value.include_story_content is False
    assert value.local_state_directory_reference.variable_name == ("FYRALIS_SIGNAL_STATE_DIRECTORY")
    assert "secret" not in value.model_dump_json()

    for change in (
        {"account_wide_collection_approved": False},
        {"bridge_kind": "official_signal_api"},
        {"bridge_version": "0.15.0"},
        {"unix_socket_path": "http://127.0.0.1:7583"},
        {"include_view_once_content": True},
        {"attachment_policy": "content"},
        {"bridge_attachment_downloads_disabled": False},
        {"automatic_read_receipts_disabled": False},
    ):
        with pytest.raises(ValidationError):
            authority(**change)


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("incoming_message.json", SignalNativeEventKindV1.MESSAGE),
        ("sent_edit.json", SignalNativeEventKindV1.SENT_EDIT),
        ("reaction.json", SignalNativeEventKindV1.REACTION),
        ("remote_delete.json", SignalNativeEventKindV1.REMOTE_DELETE),
        ("receipt.json", SignalNativeEventKindV1.RECEIPT),
        ("typing.json", SignalNativeEventKindV1.TYPING),
        ("group_update.json", SignalNativeEventKindV1.GROUP_CHANGE),
    ],
)
def test_current_signal_cli_receive_fixtures_parse_to_closed_event_kinds(
    name: str, kind: SignalNativeEventKindV1
) -> None:
    event = raw(name)
    observation = parse_signal_cli_event_v1(authority(), event)
    assert observation.event_kind is kind
    assert observation.account_aci == ACCOUNT_ACI
    assert observation.bridge_event_digest == hashlib.sha256(event).hexdigest()


def test_message_keeps_text_and_attachment_metadata_but_never_media_content() -> None:
    observation = parse_signal_cli_event_v1(authority(), raw("incoming_message.json"))
    assert observation.conversation_id == "group:Z3JvdXAtMQ=="
    assert observation.text == "provider-free Signal fixture"
    assert observation.group_name == "Architecture"
    assert observation.group_revision == 7
    assert observation.quote is not None
    assert observation.quote.target_sent_timestamp == 1793807000000
    assert observation.quote.author_aci == "33333333-3333-4333-8333-333333333333"
    assert len(observation.attachments) == 1
    attachment = observation.attachments[0]
    assert attachment.filename == "diagram.png"
    assert attachment.size_bytes == 12345
    assert attachment.content_captured is False
    assert attachment.attachment_locator_digest == hashlib.sha256(b"attachment-1").hexdigest()


def test_view_once_payload_is_redacted_even_when_bridge_supplies_text() -> None:
    payload = json.loads(raw("incoming_message.json"))
    message = payload["params"]["result"]["envelope"]["dataMessage"]
    message["viewOnce"] = True
    observation = parse_signal_cli_event_v1(
        authority(), json.dumps(payload, separators=(",", ":")).encode()
    )
    assert observation.view_once is True
    assert observation.text is None


def test_edit_delete_reaction_receipt_and_typing_targets_are_explicit() -> None:
    edit = parse_signal_cli_event_v1(authority(), raw("sent_edit.json"))
    reaction = parse_signal_cli_event_v1(authority(), raw("reaction.json"))
    deletion = parse_signal_cli_event_v1(authority(), raw("remote_delete.json"))
    receipt = parse_signal_cli_event_v1(authority(), raw("receipt.json"))
    typing = parse_signal_cli_event_v1(authority(), raw("typing.json"))

    assert edit.target_message_timestamp == 1793807000000
    assert edit.conversation_id == "recipient:22222222-2222-4222-8222-222222222222"
    assert reaction.reaction is not None and reaction.reaction.emoji == "👍"
    assert reaction.target_message_timestamp == deletion.target_message_timestamp
    assert receipt.receipt is not None and receipt.receipt.receipt_kind == "read"
    assert typing.typing_action == "STARTED"


def test_exact_bytes_enter_v3_custody_before_parsing_and_replay_is_idempotent() -> None:
    installation = authority()
    event = raw("incoming_message.json")
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    captured_at = datetime(2026, 11, 4, 10, 0, tzinfo=UTC)

    first = custody_and_parse_signal_event_v1(
        installation,
        event,
        captured_at=captured_at,
        objects=objects,
        broker=broker,
        current_authority=lambda: installation,
    )
    replay = custody_and_parse_signal_event_v1(
        installation,
        event,
        captured_at=captured_at,
        objects=objects,
        broker=broker,
        current_authority=lambda: installation,
    )

    assert first == replay
    assert first.custody_receipt.stream_name == SIGNAL_RAW_STREAM_V1
    assert first.custody_receipt.page_digest == hashlib.sha256(event).hexdigest()
    assert objects.write_count == broker.publish_count == 1


def test_malformed_event_is_still_custodied_before_strict_parser_rejects_it() -> None:
    installation = authority()
    event = raw("incoming_message.json").replace(b'"method":"receive"', b'"method":"send"')
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    with pytest.raises(SignalNativeMalformedEvent, match="non-receive"):
        custody_and_parse_signal_event_v1(
            installation,
            event,
            captured_at=datetime(2026, 11, 4, 10, 1, tzinfo=UTC),
            objects=objects,
            broker=broker,
            current_authority=lambda: installation,
        )
    assert objects.write_count == broker.publish_count == 1


def test_cross_account_unknown_field_and_duplicate_json_fail_closed() -> None:
    event = raw("incoming_message.json")
    cross_account = event.replace(ACCOUNT_ACI.encode(), b"33333333-3333-4333-8333-333333333333", 1)
    with pytest.raises(SignalNativeMalformedEvent, match="outside account"):
        parse_signal_cli_event_v1(authority(), cross_account)

    payload = json.loads(event)
    payload["params"]["result"]["envelope"]["dataMessage"]["futureField"] = True
    with pytest.raises(SignalNativeMalformedEvent, match="fields changed"):
        parse_signal_cli_event_v1(authority(), json.dumps(payload, separators=(",", ":")).encode())

    duplicate = event.replace(b'{"jsonrpc":"2.0"', b'{"jsonrpc":"2.0","jsonrpc":"2.0"')
    with pytest.raises(SignalNativeMalformedEvent, match="malformed JSON"):
        parse_signal_cli_event_v1(authority(), duplicate)


def test_disabled_or_changed_authority_rejects_without_custody() -> None:
    disabled = authority(enabled=False)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    with pytest.raises(SignalNativeError, match="disabled"):
        custody_and_parse_signal_event_v1(
            disabled,
            raw("incoming_message.json"),
            captured_at=datetime(2026, 11, 4, 10, 2, tzinfo=UTC),
            objects=objects,
            broker=broker,
            current_authority=lambda: disabled,
        )
    assert objects.write_count == broker.publish_count == 0

    enabled = authority()
    changed = enabled.model_copy(update={"installation_generation": 4})
    with pytest.raises(SignalNativeError, match="changed before capture"):
        custody_and_parse_signal_event_v1(
            enabled,
            raw("incoming_message.json"),
            captured_at=datetime(2026, 11, 4, 10, 2, tzinfo=UTC),
            objects=objects,
            broker=broker,
            current_authority=lambda: changed,
        )
    assert objects.write_count == broker.publish_count == 0


def test_coverage_receipt_is_honest_about_history_deletion_restart_and_official_support() -> None:
    installation = authority()
    observations = tuple(
        parse_signal_cli_event_v1(installation, raw(name))
        for name in ("incoming_message.json", "reaction.json", "remote_delete.json")
    )
    receipt = signal_coverage_receipt_v1(
        installation,
        (*observations, observations[0]),
        observed_at=datetime(2026, 11, 4, 10, 3, tzinfo=UTC),
    )
    assert receipt.event_count == 4
    assert receipt.unique_event_count == 3
    assert receipt.replayed_event_count == 1
    assert receipt.exact_event_digests[0] == receipt.exact_event_digests[-1]
    assert receipt.acquisition_scope == "linked_device_live_and_sync_events"
    assert receipt.history_backfill_complete is False
    assert receipt.provider_inventory_complete is False
    assert receipt.deletion_complete is False
    assert receipt.attachment_content_captured is False
    assert receipt.contact_profile_inventory_complete is False
    assert receipt.group_membership_inventory_complete is False
    assert receipt.bridge_officially_supported_by_signal is False
    assert receipt.protocol_delivery_receipts_may_be_emitted is True
    assert receipt.restart_boundary == "daemon_memory_window_not_durable_checkpoint"

    foreign = observations[0].model_copy(
        update={"account_aci": "33333333-3333-4333-8333-333333333333"}
    )
    with pytest.raises(SignalNativeError, match="outside account authority"):
        signal_coverage_receipt_v1(
            installation,
            (foreign,),
            observed_at=datetime(2026, 11, 4, 10, 3, tzinfo=UTC),
        )


def test_broker_failure_preserves_exact_bytes_for_provider_off_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    installation = authority()
    event = raw("incoming_message.json")
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker(fail_publishes=True)
    monkeypatch.delenv("FYRALIS_SIGNAL_STATE_DIRECTORY", raising=False)

    def capture() -> object:
        return custody_and_parse_signal_event_v1(
            installation,
            event,
            captured_at=datetime(2026, 11, 4, 10, 0, tzinfo=UTC),
            objects=objects,
            broker=broker,
            current_authority=lambda: installation,
        )

    with pytest.raises(RawCustodyError, match="broker publish failed"):
        capture()
    assert objects.write_count == 1 and broker.publish_count == 0
    broker.fail_publishes = False
    recovered = capture()
    assert capture() == recovered
    assert objects.write_count == broker.publish_count == 1


def test_revocation_after_handoff_withholds_observation() -> None:
    installation = authority()
    revoked = authority(enabled=False, installation_generation=4)
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    with pytest.raises(SignalNativeError, match="changed during capture"):
        custody_and_parse_signal_event_v1(
            installation,
            raw("incoming_message.json"),
            captured_at=datetime(2026, 11, 4, 10, 0, tzinfo=UTC),
            objects=objects,
            broker=broker,
            current_authority=lambda: revoked if broker.publish_count else installation,
        )
    assert objects.write_count == broker.publish_count == 1


def test_oversized_event_stops_before_custody() -> None:
    installation = authority(maximum_event_bytes=1024)
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    with pytest.raises(SignalNativeError, match="exceeded configured limit"):
        custody_and_parse_signal_event_v1(
            installation,
            b"x" * 1025,
            captured_at=datetime(2026, 11, 4, 10, 0, tzinfo=UTC),
            objects=objects,
            broker=broker,
            current_authority=lambda: installation,
        )
    assert objects.write_count == broker.publish_count == 0


def test_signal_source_has_no_source_mcp_import() -> None:
    package = Path(__file__).parents[2] / "src/fyralis/connectors/signal"
    for path in package.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.ImportFrom):
                assert not (node.module or "").startswith("fyralis.connectors.mcp"), path
            elif isinstance(node, ast.Import):
                assert all(
                    not alias.name.startswith("fyralis.connectors.mcp") for alias in node.names
                ), path
