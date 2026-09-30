from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import SecretStr

from fyralis.connectors.http import SourceHttpLimitsV1
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawCaptureMessageV2,
    RawDeliveryV1,
)
from fyralis.connectors.slack import (
    SlackAcquisitionError,
    SlackGovernedAcquisitionWorker,
    SlackInstallationAuthorityV1,
    SlackProviderFreeAcquisitionConfigV1,
    SlackResourceClientV1,
    SlackRuntimeCredentialV1,
    SlackTrustedChannelV1,
    normalize_slack_resource_page_v1,
    slack_acquisition_installation_v1,
    slack_incremental_public_resources_v1,
    slack_initial_public_resources_v1,
)
from fyralis.foundation import AccessLabel
from fyralis.ingestion import (
    ProducerVersionsV1,
    deserialize_normalized_envelope,
)
from tests.connectors.test_source_http import mock_source

NOW = datetime(2026, 10, 1, 16, 0, tzinfo=UTC)
FIXTURES = Path(__file__).parent / "fixtures" / "slack" / "trial_v1"


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _authority(*, channels: tuple[str, ...] = ("C-ALLOWED",)) -> SlackInstallationAuthorityV1:
    return SlackInstallationAuthorityV1(
        enabled=True,
        tenant_id="tenant-synthetic",
        source_instance_id="slack:synthetic",
        connector_installation_id="slack-installation-synthetic",
        installation_generation=3,
        workspace_id="T-SYNTHETIC",
        approved_history_start=datetime(2024, 1, 1, tzinfo=UTC),
        public_channels=tuple(
            SlackTrustedChannelV1(
                channel_id=channel,
                display_name=f"channel-{channel.casefold()}",
                access=AccessLabel(tenant_id="tenant-synthetic"),
            )
            for channel in channels
        ),
    )


def _config(base_url: str) -> SlackProviderFreeAcquisitionConfigV1:
    return SlackProviderFreeAcquisitionConfigV1(
        authority=_authority(),
        base_url=base_url,
        http_limits=SourceHttpLimitsV1(),
        page_size=2,
        max_pages=10,
        max_messages_per_page=2,
    )


def _credential() -> SlackRuntimeCredentialV1:
    return SlackRuntimeCredentialV1(secret=SecretStr("synthetic-slack-token"))


def test_public_resources_are_deterministic_and_authority_bound() -> None:
    authority = _authority(channels=("C-TWO", "C-ONE"))
    installation = slack_acquisition_installation_v1(
        authority,
        authority_digest="1" * 64,
        credential_reference="secret://synthetic/slack/bot-token",
    )

    resources = slack_initial_public_resources_v1(installation, authority=authority, as_of=NOW)

    assert tuple(resource.resource_id for resource in resources) == (
        "channel/C-ONE/history",
        "channel/C-TWO/history",
    )
    assert all(resource.lane.value == "backfill" for resource in resources)


def test_incremental_windows_have_stable_distinct_resource_identity() -> None:
    authority = _authority(channels=("C-TWO", "C-ONE"))
    installation = slack_acquisition_installation_v1(
        authority,
        authority_digest="a" * 64,
        credential_reference="secret://synthetic/slack/bot-token",
    )
    start = datetime(2026, 10, 1, 15, 50, tzinfo=UTC)
    end = datetime(2026, 10, 1, 16, 5, tzinfo=UTC)

    resources = slack_incremental_public_resources_v1(
        installation,
        authority=authority,
        range_start=start,
        range_end=end,
    )

    assert tuple(resource.resource_id for resource in resources) == (
        "channel/C-ONE/window/1790869800000000/1790870700000000",
        "channel/C-TWO/window/1790869800000000/1790870700000000",
    )
    assert all(
        resource.range_start == start and resource.range_end == end for resource in resources
    )


def test_incremental_window_identity_must_match_bound_range() -> None:
    with mock_source([]) as (base_url, requests):
        configuration = _config(base_url)
        installation = slack_acquisition_installation_v1(
            configuration.authority,
            authority_digest="a" * 64,
            credential_reference="secret://synthetic/slack/bot-token",
        )
        resource = slack_incremental_public_resources_v1(
            installation,
            authority=configuration.authority,
            range_start=NOW - timedelta(minutes=10),
            range_end=NOW,
        )[0]
        mismatched = resource.model_copy(update={"range_end": NOW + timedelta(seconds=1)})

        with pytest.raises(SlackAcquisitionError, match="window does not match"):
            SlackResourceClientV1(
                configuration,
                _credential(),
                current_authority=lambda: configuration.authority,
            ).fetch(mismatched, cursor=None)

    assert requests == []


def test_current_authority_change_fails_before_provider_read() -> None:
    with mock_source([]) as (base_url, requests):
        configuration = _config(base_url)
        installation = slack_acquisition_installation_v1(
            configuration.authority,
            authority_digest="8" * 64,
            credential_reference="secret://synthetic/slack/bot-token",
        )
        resource = slack_initial_public_resources_v1(
            installation, authority=configuration.authority, as_of=NOW
        )[0]
        changed = configuration.authority.model_copy(update={"installation_generation": 4})
        client = SlackResourceClientV1(
            configuration,
            _credential(),
            current_authority=lambda: changed,
        )

        with pytest.raises(SlackAcquisitionError, match="authority changed"):
            client.fetch(resource, cursor=None)

    assert requests == []


def test_workspace_mismatch_fails_before_channel_history() -> None:
    wrong = json.dumps({"ok": True, "team_id": "T-OTHER", "user_id": "U1"}).encode()
    with mock_source([(200, {}, wrong)]) as (base_url, requests):
        configuration = _config(base_url)
        installation = slack_acquisition_installation_v1(
            configuration.authority,
            authority_digest="9" * 64,
            credential_reference="secret://synthetic/slack/bot-token",
        )
        resource = slack_initial_public_resources_v1(
            installation, authority=configuration.authority, as_of=NOW
        )[0]
        client = SlackResourceClientV1(
            configuration,
            _credential(),
            current_authority=lambda: configuration.authority,
        )

        with pytest.raises(SlackAcquisitionError, match="workspace identity"):
            client.fetch(resource, cursor=None)

    assert [path for path, _ in requests] == ["/api/auth.test"]


def test_public_history_is_custodied_and_registers_thread_before_cursor(
    connection_factory,
) -> None:
    with mock_source(
        [
            (200, {}, _fixture("auth.json")),
            (200, {}, _fixture("history_page_1.json")),
            (200, {}, _fixture("history_page_2.json")),
        ]
    ) as (base_url, requests):
        configuration = _config(base_url)
        installation = slack_acquisition_installation_v1(
            configuration.authority,
            authority_digest="2" * 64,
            credential_reference="secret://synthetic/slack/bot-token",
        )
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        for resource in slack_initial_public_resources_v1(
            installation, authority=configuration.authority, as_of=NOW
        ):
            state.register_resource(resource, now=NOW)
        broker = InMemoryRawBroker()
        worker = SlackGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=SlackResourceClientV1(
                configuration,
                _credential(),
                current_authority=lambda: configuration.authority,
            ),
            objects=InMemoryRawObjectStore(),
            broker=broker,
            owner_id="slack-public",
        )

        first = worker.process_one(now=NOW)
        second = worker.process_one(now=NOW + timedelta(seconds=1))

    assert first is not None and second is not None
    assert first.cursor.cursor_version == 1
    assert second.cursor.cursor_version == 2
    assert len(requests) == 3
    assert requests[0][0] == "/api/auth.test"
    assert "oldest=1704067200.000000" in requests[1][0]
    assert "latest=" in requests[1][0]
    assert len(broker.messages) == 2
    with connection_factory() as connection:
        resources = connection.execute(
            """SELECT resource_id FROM connector_runtime.ingestion_resources
               WHERE tenant_id=%s AND source_instance_id=%s ORDER BY resource_id""",
            ("tenant-synthetic", "slack:synthetic"),
        ).fetchall()
    assert ("channel/C-ALLOWED/thread/1704067201.000000",) in resources


def test_incremental_window_registers_window_bound_thread(connection_factory) -> None:
    with mock_source(
        [(200, {}, _fixture("auth.json")), (200, {}, _fixture("history_page_1.json"))]
    ) as (base_url, _):
        configuration = _config(base_url)
        installation = slack_acquisition_installation_v1(
            configuration.authority,
            authority_digest="a" * 64,
            credential_reference="secret://synthetic/slack/bot-token",
        )
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        resource = slack_incremental_public_resources_v1(
            installation,
            authority=configuration.authority,
            range_start=NOW - timedelta(minutes=10),
            range_end=NOW,
        )[0]
        state.register_resource(resource, now=NOW)
        worker = SlackGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=SlackResourceClientV1(
                configuration,
                _credential(),
                current_authority=lambda: configuration.authority,
            ),
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
            owner_id="slack-incremental",
        )

        assert worker.process_one(now=NOW) is not None

    with connection_factory() as connection:
        children = connection.execute(
            """SELECT resource_id FROM connector_runtime.ingestion_resources
               WHERE tenant_id=%s AND source_instance_id=%s AND resource_id LIKE %s""",
            ("tenant-synthetic", "slack:synthetic", "%/thread/%"),
        ).fetchall()
    assert children == [
        ("channel/C-ALLOWED/thread/1704067201.000000/window/1790869800000000/1790870400000000",)
    ]


def test_history_page_normalizes_message_snapshots() -> None:
    raw = _fixture("history_page_1.json")
    message = RawCaptureMessageV2(
        schema_version="raw-capture-message-v2",
        tenant_id="tenant-synthetic",
        source_instance_id="slack:synthetic",
        connector_installation_id="slack-installation-synthetic",
        installation_generation=3,
        capture_id="3" * 32,
        ingress_kind="slack_poll",
        resource_kind="slack_channel_history",
        resource_id="channel/C-ALLOWED/history",
        stream_name="fyralis.v1.raw.slack",
        object_key=f"raw/v2/{'4' * 64}",
        object_content_digest=hashlib.sha256(raw).hexdigest(),
        object_content_length=len(raw),
    )

    outputs = normalize_slack_resource_page_v1(
        message,
        raw,
        RawDeliveryV1(
            stream_name="fyralis.v1.raw.slack", partition=2, offset=7, message=b"message"
        ),
        authority=_authority(),
        producer_versions=ProducerVersionsV1(
            connector_version="slack-governed-v1",
            parser_version="slack-json-v1",
            normalizer_version="slack-resource-v1",
        ),
        normalized_at=NOW,
    )

    assert len(outputs) == 2
    envelopes = tuple(deserialize_normalized_envelope(item.payload).root for item in outputs)
    assert {item.payload.source_item_key for item in envelopes} == {
        "C-ALLOWED:1704067201.000000",
        "C-ALLOWED:1704067202.000000",
    }
    assert {item.stream_name for item in outputs} == {"fyralis.v1.normalized.slack"}
    assert all(item.raw_lineage.raw_topic == "fyralis.v1.raw.slack" for item in envelopes)


def test_restart_after_raw_custody_does_not_refetch(connection_factory) -> None:
    with mock_source(
        [
            (200, {}, _fixture("auth.json")),
            (200, {}, _fixture("history_page_2.json")),
            (200, {}, _fixture("auth.json")),
        ]
    ) as (base_url, requests):
        configuration = _config(base_url)
        installation = slack_acquisition_installation_v1(
            configuration.authority,
            authority_digest="5" * 64,
            credential_reference="secret://synthetic/slack/bot-token",
        )
        state = PostgresAcquisitionState(connection_factory)
        resource = slack_initial_public_resources_v1(
            installation, authority=configuration.authority, as_of=NOW
        )[0]
        state.register_installation(installation, now=NOW)
        state.register_resource(resource, now=NOW)
        objects = InMemoryRawObjectStore()
        broker = InMemoryRawBroker()

        def stop(stage: str) -> None:
            if stage == "custody_recorded":
                raise RuntimeError("injected after Slack custody")

        first = SlackGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=SlackResourceClientV1(
                configuration,
                _credential(),
                current_authority=lambda: configuration.authority,
            ),
            objects=objects,
            broker=broker,
            owner_id="slack-crash-a",
            after_stage=stop,
        )
        with pytest.raises(RuntimeError, match="injected after Slack custody"):
            first.process_one(now=NOW)

        restarted = SlackGovernedAcquisitionWorker(
            state=PostgresAcquisitionState(connection_factory),
            installation=installation,
            client=SlackResourceClientV1(
                configuration,
                _credential(),
                current_authority=lambda: configuration.authority,
            ),
            objects=objects,
            broker=broker,
            owner_id="slack-crash-b",
        )
        result = restarted.process_one(now=NOW + timedelta(seconds=1))

    assert result is not None and result.cursor.cursor_version == 1
    assert sum(path.startswith("/api/conversations.history?") for path, _ in requests) == 1
    assert objects.write_count == broker.publish_count == 1


def test_thread_page_skips_parent_and_preserves_edited_revision() -> None:
    values = json.loads(_fixture("replies.json"))
    values["messages"][1]["edited"] = {"ts": "1704067201.000200"}
    values["messages"][1]["user"] = "U-EDITOR"
    raw = json.dumps(values, ensure_ascii=False, sort_keys=True).encode()
    message = RawCaptureMessageV2(
        schema_version="raw-capture-message-v2",
        tenant_id="tenant-synthetic",
        source_instance_id="slack:synthetic",
        connector_installation_id="slack-installation-synthetic",
        installation_generation=3,
        capture_id="6" * 32,
        ingress_kind="slack_poll",
        resource_kind="slack_thread_replies",
        resource_id="channel/C-ALLOWED/thread/1704067201.000000",
        stream_name="fyralis.v1.raw.slack",
        object_key=f"raw/v2/{'7' * 64}",
        object_content_digest=hashlib.sha256(raw).hexdigest(),
        object_content_length=len(raw),
    )

    outputs = normalize_slack_resource_page_v1(
        message,
        raw,
        RawDeliveryV1(
            stream_name="fyralis.v1.raw.slack", partition=2, offset=8, message=b"message"
        ),
        authority=_authority(),
        producer_versions=ProducerVersionsV1(
            connector_version="slack-governed-v1",
            parser_version="slack-json-v1",
            normalizer_version="slack-resource-v1",
        ),
        normalized_at=NOW,
    )

    assert len(outputs) == 1
    envelope = deserialize_normalized_envelope(outputs[0].payload).root
    assert envelope.payload.source_item_key == "C-ALLOWED:1704067201.000100"
    assert envelope.payload.revision_key == "1704067201.000200"
    assert envelope.payload.author_locator == "slack:user:U-EDITOR"
    assert envelope.payload.primary_object_claim.reference_namespace == "slack.channel.id"
