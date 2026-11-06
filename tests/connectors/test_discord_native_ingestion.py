from __future__ import annotations

import ast
import json
from collections.abc import Mapping
from datetime import UTC, datetime
from functools import partial
from pathlib import Path

import pytest

from fyralis.connectors.discord import (
    DISCORD_NATIVE_INTENTS,
    DiscordGatewayCursorV1,
    DiscordLifecycleRecordV1,
    DiscordMessageRecordV1,
    DiscordNativeAuthorityV1,
    DiscordNativeExchangeV1,
    DiscordNativeIngestionError,
    DiscordNativeRateLimitError,
    DiscordNativeRequestV1,
    build_discord_native_connector_v1,
    capture_discord_gateway_dispatch_v1,
    discord_evidence_candidate_v1,
)
from fyralis.connectors.discord.parsing import parse_json_array_v1
from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawCustodyConflict,
    RawCustodyError,
)
from fyralis.foundation import AccessLabel

FIXTURES = Path(__file__).parents[1] / "ingestion" / "fixtures" / "discord"
OBSERVED = datetime(2026, 11, 4, 4, tzinfo=UTC)


def authority(*, enabled: bool = True, generation: int = 7) -> DiscordNativeAuthorityV1:
    return DiscordNativeAuthorityV1(
        enabled=enabled,
        tenant_id="tenant-discord",
        source_instance_id="discord:guild:200000000000000002",
        connector_installation_id="discord-installation",
        installation_generation=generation,
        application_id="100000000000000001",
        bot_user_id="110000000000000001",
        guild_id="200000000000000002",
        bot_token_reference=EnvironmentSecretReferenceV1(variable_name="FYRALIS_DISCORD_BOT_TOKEN"),
        granted_intents=DISCORD_NATIVE_INTENTS,
    )


def _json(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def _exchange(value: object, *, status: int = 200) -> DiscordNativeExchangeV1:
    body = _json(value)
    return DiscordNativeExchangeV1(
        status_code=status,
        body=body,
    )


class FixtureClient:
    def __init__(
        self, script: list[tuple[str, Mapping[str, str | int | bool], DiscordNativeExchangeV1]]
    ) -> None:
        self.script = list(script)
        self.requests: list[DiscordNativeRequestV1] = []

    def execute(self, request: DiscordNativeRequestV1) -> DiscordNativeExchangeV1:
        self.requests.append(request)
        operation, arguments, response = self.script.pop(0)
        assert request.operation == operation
        assert dict(request.arguments) == dict(arguments)
        return response


def script() -> list[tuple[str, Mapping[str, str | int | bool], DiscordNativeExchangeV1]]:
    guild = "200000000000000002"
    text = "300000000000000003"
    forum = "400000000000000004"
    thread = "500000000000000005"
    message = json.loads((FIXTURES / "native_message.json").read_bytes())
    thread_message = {
        **message,
        "id": "700000000000000006",
        "channel_id": thread,
        "attachments": [],
        "reactions": [],
    }
    return [
        ("get_current_application", {}, _exchange({"id": "100000000000000001"})),
        ("get_current_user", {}, _exchange({"id": "110000000000000001", "bot": True})),
        ("get_guild", {"guild_id": guild}, _exchange({"id": guild, "name": "Fyralis"})),
        (
            "get_guild_channels",
            {"guild_id": guild},
            _exchange(
                [
                    {"id": text, "guild_id": guild, "type": 0, "parent_id": None},
                    {"id": forum, "guild_id": guild, "type": 15, "parent_id": None},
                ]
            ),
        ),
        (
            "get_guild_roles",
            {"guild_id": guild},
            _exchange([{"id": "600000000000000006", "name": "member"}]),
        ),
        (
            "list_guild_members",
            {"guild_id": guild, "limit": 1000},
            _exchange([{"user": {"id": "800000000000000008"}, "roles": ["600000000000000006"]}]),
        ),
        (
            "get_guild_scheduled_events",
            {"guild_id": guild, "with_user_count": True},
            _exchange([{"id": "610000000000000006", "guild_id": guild, "name": "Review"}]),
        ),
        (
            "list_active_guild_threads",
            {"guild_id": guild},
            _exchange(
                {
                    "threads": [
                        {
                            "id": thread,
                            "guild_id": guild,
                            "parent_id": forum,
                            "type": 11,
                            "thread_metadata": {"archive_timestamp": "2026-11-03T00:00:00Z"},
                        }
                    ],
                    "members": [],
                }
            ),
        ),
        (
            "list_public_archived_threads",
            {"channel_id": text, "limit": 100},
            _exchange({"threads": [], "members": [], "has_more": False}),
        ),
        (
            "list_private_archived_threads",
            {"channel_id": text, "limit": 100},
            _exchange({"threads": [], "members": [], "has_more": False}),
        ),
        (
            "list_joined_private_archived_threads",
            {"channel_id": text, "limit": 100},
            _exchange({"threads": [], "members": [], "has_more": False}),
        ),
        (
            "list_public_archived_threads",
            {"channel_id": forum, "limit": 100},
            _exchange({"threads": [], "members": [], "has_more": False}),
        ),
        ("get_channel_messages", {"channel_id": text, "limit": 100}, _exchange([message])),
        (
            "list_thread_members",
            {"channel_id": thread, "limit": 100, "with_member": True},
            _exchange(
                [
                    {
                        "id": "800000000000000008",
                        "user_id": "800000000000000008",
                        "join_timestamp": "2026-11-04T02:00:00Z",
                        "flags": 0,
                    }
                ]
            ),
        ),
        ("get_channel_messages", {"channel_id": thread, "limit": 100}, _exchange([thread_message])),
    ]


def test_broad_native_snapshot_custodies_every_exchange_before_normalization() -> None:
    auth = authority()
    client = FixtureClient(script())
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    connector = build_discord_native_connector_v1(
        auth, lambda: client, current_authority=lambda: auth, objects=objects, broker=broker
    )

    run = connector.snapshot_guild(observed_at=OBSERVED)

    assert len(run.custody) == objects.write_count == broker.publish_count == 15
    assert [record.record_kind for record in run.records] == ["message", "message"]
    first = run.records[0]
    assert isinstance(first, DiscordMessageRecordV1)
    assert first.attachments[0].provider_url_present is True
    assert first.reaction_count == 2
    assert run.coverage.accessible_inventory_complete is False
    assert run.coverage.history_complete is run.coverage.lifecycle_complete is False
    assert run.coverage.deletion_claims == ()
    assert any(item.category == "member" for item in run.coverage.items)
    assert any(item.category == "scheduled_event" for item in run.coverage.items)
    assert any(item.category == "thread_members" for item in run.coverage.items)
    assert not client.script
    assert objects.read(run.custody[0].object_receipt.object_key) == b'{"id":"100000000000000001"}'

    candidate = discord_evidence_candidate_v1(
        auth,
        first,
        AccessLabel(
            tenant_id=auth.tenant_id,
            required_compartments=frozenset(
                {f"discord:guild:{auth.guild_id}:channel:{first.channel_id}"}
            ),
        ),
    )
    assert candidate.source_item_key.endswith(first.message_id)
    assert "Attachment: plan.pdf" in candidate.content
    assert candidate.revision_order == int(
        (first.edited_at or first.created_at).timestamp() * 1_000_000
    )
    excluded = auth.model_copy(update={"excluded_channel_ids": (first.channel_id,)})
    with pytest.raises(ValueError, match="excluded channel"):
        discord_evidence_candidate_v1(
            excluded,
            first,
            AccessLabel(
                tenant_id=auth.tenant_id,
                required_compartments=frozenset(
                    {f"discord:guild:{auth.guild_id}:channel:{first.channel_id}"}
                ),
            ),
        )


def test_gateway_delete_is_exactly_custodied_and_advances_resume_sequence() -> None:
    auth = authority()
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    prior = DiscordGatewayCursorV1(
        session_id="session-1", sequence=42, resume_gateway_url="wss://gateway.discord.gg"
    )
    raw = (FIXTURES / "gateway_delete.json").read_bytes()

    result = capture_discord_gateway_dispatch_v1(
        auth,
        raw,
        observed_at=OBSERVED,
        prior_cursor=prior,
        current_authority=lambda: auth,
        objects=objects,
        broker=broker,
    )

    assert result.event_type == "MESSAGE_DELETE" and result.sequence == 43
    assert isinstance(result.record, DiscordLifecycleRecordV1)
    assert result.record.deletion is True
    assert result.next_cursor is not None and result.next_cursor.sequence == 43
    assert objects.read(result.custody.object_receipt.object_key) == raw


def test_gateway_ready_creates_resume_cursor_after_custody() -> None:
    auth = authority()
    objects = InMemoryRawObjectStore()
    raw = _json(
        {
            "op": 0,
            "s": 1,
            "t": "READY",
            "d": {
                "session_id": "session-ready",
                "resume_gateway_url": "wss://resume.discord.gg",
                "user": {"id": "110000000000000001", "bot": True},
                "guilds": [{"id": "200000000000000002", "unavailable": False}],
            },
        }
    )
    result = capture_discord_gateway_dispatch_v1(
        auth,
        raw,
        observed_at=OBSERVED,
        prior_cursor=None,
        current_authority=lambda: auth,
        objects=objects,
        broker=InMemoryRawBroker(),
    )
    assert result.record is None
    assert result.next_cursor == DiscordGatewayCursorV1(
        session_id="session-ready", sequence=1, resume_gateway_url="wss://resume.discord.gg"
    )
    assert objects.read(result.custody.object_receipt.object_key) == raw


def test_partial_message_update_is_lifecycle_not_fabricated_message() -> None:
    auth = authority()
    prior = DiscordGatewayCursorV1(
        session_id="session-1", sequence=43, resume_gateway_url="wss://gateway.discord.gg"
    )
    raw = _json(
        {
            "op": 0,
            "s": 44,
            "t": "MESSAGE_UPDATE",
            "d": {
                "id": "700000000000000007",
                "channel_id": "300000000000000003",
                "guild_id": "200000000000000002",
                "edited_timestamp": "2026-11-04T04:00:00Z",
            },
        }
    )
    result = capture_discord_gateway_dispatch_v1(
        auth,
        raw,
        observed_at=OBSERVED,
        prior_cursor=prior,
        current_authority=lambda: auth,
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
    )
    assert isinstance(result.record, DiscordLifecycleRecordV1)
    assert result.record.event_type == "MESSAGE_UPDATE"


@pytest.mark.parametrize(
    ("event_type", "data", "resource_id"),
    [
        (
            "GUILD_CREATE",
            {"id": "200000000000000002", "name": "Fyralis"},
            "200000000000000002",
        ),
        (
            "GUILD_MEMBER_ADD",
            {
                "guild_id": "200000000000000002",
                "user": {"id": "800000000000000008"},
                "roles": [],
            },
            "800000000000000008",
        ),
        (
            "GUILD_MEMBER_UPDATE",
            {
                "guild_id": "200000000000000002",
                "user": {"id": "800000000000000008"},
                "roles": ["600000000000000006"],
            },
            "800000000000000008",
        ),
        (
            "GUILD_MEMBER_REMOVE",
            {
                "guild_id": "200000000000000002",
                "user": {"id": "800000000000000008"},
            },
            "800000000000000008",
        ),
        (
            "GUILD_ROLE_CREATE",
            {
                "guild_id": "200000000000000002",
                "role": {"id": "600000000000000006", "name": "member"},
            },
            "600000000000000006",
        ),
        (
            "GUILD_ROLE_UPDATE",
            {
                "guild_id": "200000000000000002",
                "role": {"id": "600000000000000006", "name": "reviewer"},
            },
            "600000000000000006",
        ),
        (
            "GUILD_ROLE_DELETE",
            {"guild_id": "200000000000000002", "role_id": "600000000000000006"},
            "600000000000000006",
        ),
        (
            "TYPING_START",
            {
                "guild_id": "200000000000000002",
                "channel_id": "300000000000000003",
                "user_id": "800000000000000008",
                "timestamp": 1,
            },
            "800000000000000008",
        ),
        (
            "VOICE_STATE_UPDATE",
            {
                "guild_id": "200000000000000002",
                "channel_id": "300000000000000003",
                "user_id": "800000000000000008",
            },
            "800000000000000008",
        ),
        (
            "GUILD_EMOJIS_UPDATE",
            {"guild_id": "200000000000000002", "emojis": []},
            "200000000000000002",
        ),
    ],
)
def test_granted_gateway_intent_families_have_executable_lifecycle_records(
    event_type: str,
    data: dict[str, object],
    resource_id: str,
) -> None:
    auth = authority()
    result = capture_discord_gateway_dispatch_v1(
        auth,
        _json({"op": 0, "s": 42, "t": event_type, "d": data}),
        observed_at=OBSERVED,
        prior_cursor=DiscordGatewayCursorV1(
            session_id="session-1",
            sequence=41,
            resume_gateway_url="wss://gateway.discord.gg",
        ),
        current_authority=lambda: auth,
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
    )
    assert isinstance(result.record, DiscordLifecycleRecordV1)
    assert result.record.event_type == event_type
    assert result.record.resource_id == resource_id


def test_gateway_event_cannot_exceed_granted_intent_authority() -> None:
    auth = authority().model_copy(
        update={
            "granted_intents": frozenset({"GUILDS", "GUILD_MESSAGES", "GUILD_MESSAGE_REACTIONS"})
        }
    )
    raw = _json(
        {
            "op": 0,
            "s": 42,
            "t": "GUILD_MEMBER_ADD",
            "d": {
                "guild_id": "200000000000000002",
                "user": {"id": "800000000000000008"},
                "roles": [],
            },
        }
    )
    objects = InMemoryRawObjectStore()
    with pytest.raises(DiscordNativeIngestionError, match="granted intent"):
        capture_discord_gateway_dispatch_v1(
            auth,
            raw,
            observed_at=OBSERVED,
            prior_cursor=DiscordGatewayCursorV1(
                session_id="session-1",
                sequence=41,
                resume_gateway_url="wss://gateway.discord.gg",
            ),
            current_authority=lambda: auth,
            objects=objects,
            broker=InMemoryRawBroker(),
        )
    assert objects.write_count == 1


def test_array_parser_rejects_duplicate_keys() -> None:
    with pytest.raises(DiscordNativeIngestionError, match="malformed"):
        parse_json_array_v1(b'[{"id":"1","id":"2"}]')


def test_malformed_gateway_frame_is_custodied_before_parse_rejection() -> None:
    auth = authority()
    objects = InMemoryRawObjectStore()
    with pytest.raises(DiscordNativeIngestionError, match="malformed"):
        capture_discord_gateway_dispatch_v1(
            auth,
            b'{"op":0,',
            observed_at=OBSERVED,
            prior_cursor=None,
            current_authority=lambda: auth,
            objects=objects,
            broker=InMemoryRawBroker(),
        )
    assert objects.write_count == 1


def test_exact_replay_is_idempotent_and_different_native_bytes_conflict() -> None:
    auth = authority()
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    raw = (FIXTURES / "gateway_delete.json").read_bytes()
    kwargs = dict(
        observed_at=OBSERVED,
        prior_cursor=DiscordGatewayCursorV1(
            session_id="session-1", sequence=42, resume_gateway_url="wss://gateway.discord.gg"
        ),
        current_authority=lambda: auth,
        objects=objects,
        broker=broker,
    )
    first = capture_discord_gateway_dispatch_v1(auth, raw, **kwargs)
    replay = capture_discord_gateway_dispatch_v1(auth, raw, **kwargs)
    assert first.custody == replay.custody

    changed = raw.replace(b"700000000000000007", b"700000000000000008")
    with pytest.raises(RawCustodyConflict, match="different bytes"):
        capture_discord_gateway_dispatch_v1(auth, changed, **kwargs)


def test_unsuccessful_provider_response_is_custodied_without_secret_leak() -> None:
    auth = authority()
    scripted = script()
    scripted[0] = (
        "get_current_application",
        {},
        DiscordNativeExchangeV1(
            status_code=403,
            body=b'{"message":"Missing Access"}',
        ),
    )
    objects = InMemoryRawObjectStore()
    connector = build_discord_native_connector_v1(
        auth,
        lambda: FixtureClient(scripted),
        current_authority=lambda: auth,
        objects=objects,
        broker=InMemoryRawBroker(),
    )
    with pytest.raises(DiscordNativeIngestionError, match="inaccessible") as captured:
        connector.snapshot_guild(observed_at=OBSERVED)
    assert "FYRALIS_DISCORD_BOT_TOKEN" not in str(captured.value)
    assert objects.write_count == 1


def test_optional_private_thread_permission_narrowing_is_an_explicit_disposition() -> None:
    auth = authority()
    scripted = script()
    scripted[9] = (
        "list_private_archived_threads",
        {"channel_id": "300000000000000003", "limit": 100},
        _exchange({"message": "Missing Access"}, status=403),
    )
    connector = build_discord_native_connector_v1(
        auth,
        lambda: FixtureClient(scripted),
        current_authority=lambda: auth,
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
    )
    run = connector.snapshot_guild(observed_at=OBSERVED)
    assert any(
        item.category == "private_archived_threads" and item.disposition.value == "inaccessible"
        for item in run.coverage.items
    )


def test_message_thread_member_and_audit_permission_narrowing_are_explicit() -> None:
    auth = authority().model_copy(update={"include_audit_log": True})
    scripted = script()
    scripted[12] = (
        "get_channel_messages",
        {"channel_id": "300000000000000003", "limit": 100},
        _exchange({"message": "Missing Access"}, status=403),
    )
    scripted[13] = (
        "list_thread_members",
        {"channel_id": "500000000000000005", "limit": 100, "with_member": True},
        _exchange({"message": "Missing Access"}, status=403),
    )
    scripted.append(
        (
            "get_guild_audit_log",
            {"guild_id": auth.guild_id, "limit": 100},
            _exchange({"message": "Missing Access"}, status=403),
        )
    )
    connector = build_discord_native_connector_v1(
        auth,
        lambda: FixtureClient(scripted),
        current_authority=lambda: auth,
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
    )
    run = connector.snapshot_guild(observed_at=OBSERVED)
    inaccessible = {
        (item.category, item.resource_id)
        for item in run.coverage.items
        if item.disposition.value == "inaccessible"
    }
    assert inaccessible == {
        ("message_history", "300000000000000003"),
        ("thread_members", "500000000000000005"),
        ("audit_log", auth.guild_id),
    }


def test_thread_member_requires_user_id_and_never_uses_thread_id_as_member() -> None:
    auth = authority()
    scripted = script()
    scripted[13] = (
        "list_thread_members",
        {"channel_id": "500000000000000005", "limit": 100, "with_member": True},
        _exchange([{"id": "500000000000000005", "flags": 0}]),
    )
    connector = build_discord_native_connector_v1(
        auth,
        lambda: FixtureClient(scripted),
        current_authority=lambda: auth,
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
    )
    with pytest.raises(DiscordNativeIngestionError, match="thread member user"):
        connector.snapshot_guild(observed_at=OBSERVED)


def test_rate_limit_exposes_only_typed_retry_delay_after_custody() -> None:
    auth = authority()
    scripted = script()
    body = b'{"message":"rate limited","retry_after":1.25}'
    scripted[0] = (
        "get_current_application",
        {},
        DiscordNativeExchangeV1(status_code=429, body=body, retry_after_seconds=1.25),
    )
    objects = InMemoryRawObjectStore()
    connector = build_discord_native_connector_v1(
        auth,
        lambda: FixtureClient(scripted),
        current_authority=lambda: auth,
        objects=objects,
        broker=InMemoryRawBroker(),
    )
    with pytest.raises(DiscordNativeRateLimitError) as captured:
        connector.snapshot_guild(observed_at=OBSERVED)
    assert captured.value.retry_after_seconds == 1.25
    assert str(captured.value) == "Discord native rate limit requires bounded reschedule"
    assert objects.write_count == 1


def test_gateway_resume_host_and_resumed_session_fail_closed() -> None:
    with pytest.raises(ValueError, match="provider controlled"):
        DiscordGatewayCursorV1(
            session_id="session-1",
            sequence=1,
            resume_gateway_url="wss://attacker.example",
        )
    auth = authority()
    with pytest.raises(DiscordNativeIngestionError, match="no resumable session"):
        capture_discord_gateway_dispatch_v1(
            auth,
            _json({"op": 0, "s": 2, "t": "RESUMED", "d": {}}),
            observed_at=OBSERVED,
            prior_cursor=None,
            current_authority=lambda: auth,
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
        )


def test_history_pages_use_oldest_snowflake_and_reject_repeated_items() -> None:
    auth = authority().model_copy(
        update={"limits": authority().limits.model_copy(update={"page_size": 2})}
    )
    for repeat in (False, True):
        scripted = script()
        scripted = [
            (
                operation,
                {
                    **arguments,
                    **({"limit": 2} if operation == "get_channel_messages" else {}),
                },
                exchange,
            )
            for operation, arguments, exchange in scripted
        ]
        message = json.loads((FIXTURES / "native_message.json").read_bytes())
        older = {**message, "id": "700000000000000005"}
        oldest = {**message, "id": "700000000000000004"}
        operation, arguments, _ = scripted[12]
        scripted[12] = operation, arguments, _exchange([message, older])
        scripted.insert(
            13,
            (
                operation,
                {**arguments, "before": older["id"]},
                _exchange([older if repeat else oldest]),
            ),
        )
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
        connector = build_discord_native_connector_v1(
            auth,
            partial(FixtureClient, scripted),
            current_authority=lambda: auth,
            objects=objects,
            broker=broker,
        )
        if repeat:
            with pytest.raises(DiscordNativeIngestionError, match="pagination repeated"):
                connector.snapshot_guild(observed_at=OBSERVED)
            assert objects.write_count == broker.publish_count == 14
        else:
            run = connector.snapshot_guild(observed_at=OBSERVED)
            assert [
                record.message_id
                for record in run.records
                if isinstance(record, DiscordMessageRecordV1)
            ][:3] == [message["id"], older["id"], oldest["id"]]
            assert run.coverage.history_complete is False
            assert len(run.custody) == 16


@pytest.mark.parametrize("surface", ["rest", "gateway"])
def test_failed_broker_handoff_retries_exact_custody_before_returning_progress(
    surface: str,
) -> None:
    auth = authority()
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker(fail_publishes=True)
    prior = DiscordGatewayCursorV1(
        session_id="session-1", sequence=42, resume_gateway_url="wss://gateway.discord.gg"
    )
    event = (FIXTURES / "gateway_delete.json").read_bytes()

    def capture() -> object:
        if surface == "gateway":
            return capture_discord_gateway_dispatch_v1(
                auth,
                event,
                observed_at=OBSERVED,
                prior_cursor=prior,
                current_authority=lambda: auth,
                objects=objects,
                broker=broker,
            )
        return build_discord_native_connector_v1(
            auth,
            lambda: FixtureClient(script()),
            current_authority=lambda: auth,
            objects=objects,
            broker=broker,
        ).snapshot_guild(observed_at=OBSERVED)

    with pytest.raises(RawCustodyError, match="broker publish failed"):
        capture()
    assert objects.write_count == 1 and broker.publish_count == 0
    assert prior.sequence == 42
    broker.fail_publishes = False
    result = capture()
    assert broker.publish_count == objects.write_count == (1 if surface == "gateway" else 15)
    if surface == "gateway":
        from fyralis.connectors.discord import DiscordGatewayIngestionV1

        assert isinstance(result, DiscordGatewayIngestionV1)
        assert result.next_cursor is not None and result.next_cursor.sequence == 43
        assert objects.read(result.custody.object_receipt.object_key) == event


def test_gateway_revocation_during_custody_withholds_next_cursor() -> None:
    auth = authority()
    revoked = auth.model_copy(update={"enabled": False, "installation_generation": 8})
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    with pytest.raises(DiscordNativeIngestionError, match="changed during custody"):
        capture_discord_gateway_dispatch_v1(
            auth,
            (FIXTURES / "gateway_delete.json").read_bytes(),
            observed_at=OBSERVED,
            prior_cursor=DiscordGatewayCursorV1(
                session_id="session-1", sequence=42, resume_gateway_url="wss://gateway.discord.gg"
            ),
            current_authority=lambda: revoked if broker.publish_count else auth,
            objects=objects,
            broker=broker,
        )
    assert broker.publish_count == objects.write_count == 1


def test_discord_source_has_no_source_mcp_import() -> None:
    package = Path(__file__).parents[2] / "src/fyralis/connectors/discord"
    for path in package.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.ImportFrom):
                assert not (node.module or "").startswith("fyralis.connectors.mcp"), path
            elif isinstance(node, ast.Import):
                assert all(
                    not alias.name.startswith("fyralis.connectors.mcp") for alias in node.names
                ), path
