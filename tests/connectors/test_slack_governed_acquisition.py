from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.request import Request

import pytest
from pydantic import SecretStr

from fyralis.app.authorization import AuthorizationCoordinator
from fyralis.app.grounding import ExactGroundingWorker
from fyralis.app.slack_authority import SlackAuthorizationProjector
from fyralis.connectors.http import SourceHttpClient, SourceHttpLimitsV1, SourceRuntimeCredentialV1
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawCaptureMessageV2,
    RawCaptureMessageV3,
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
    normalize_slack_raw_v1,
    normalize_slack_raw_v3,
    normalize_slack_resource_page_v1,
    slack_acquisition_installation_v1,
    slack_incremental_public_resources_v1,
    slack_initial_public_resources_v1,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import AccessLabel, FrozenClock, PrincipalContext
from fyralis.ingestion import (
    AdaptedEvidenceCommandV1,
    IngestionCoordinator,
    NormalizedDeliveryV1,
    ProducerVersionsV1,
    adapt_slack_snapshot_v1,
    deserialize_normalized_envelope,
)
from fyralis.objects import (
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
    SourceReferenceInput,
)
from tests.connectors.test_source_http import mock_source
from tests.ingestion.test_slack_adapter import _authority as _ingestion_authority
from tests.ingestion.test_slack_adapter import _descriptor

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


def test_production_slack_authority_accepts_only_the_exact_api_origin() -> None:
    assert _config("https://slack.com").base_url == "https://slack.com"
    for base_url in (
        "https://api.slack.com",
        "https://slack.com.evil.invalid",
        "https://slack.com/api",
        "http://slack.com",
    ):
        with pytest.raises(ValueError, match="Slack base URL"):
            _config(base_url)


def test_slack_client_refreshes_once_after_oauth_authentication_failure() -> None:
    responses = [
        (401, {}, b'{"ok":false,"error":"invalid_auth"}'),
        (200, {}, _fixture("auth.json")),
        (200, {}, _fixture("history_page_2.json")),
    ]
    with mock_source(responses) as (base_url, requests):
        configuration = _config(base_url)
        installation = slack_acquisition_installation_v1(
            configuration.authority,
            authority_digest="0" * 64,
            credential_reference="secret://synthetic/slack/user-token",
        )
        resource = slack_initial_public_resources_v1(
            installation, authority=configuration.authority, as_of=NOW
        )[0]
        refreshes = 0

        def refresh() -> SourceRuntimeCredentialV1:
            nonlocal refreshes
            refreshes += 1
            return SourceRuntimeCredentialV1(secret=SecretStr("rotated-slack-token"))

        page = SlackResourceClientV1(
            configuration,
            _credential(),
            current_authority=lambda: configuration.authority,
            credential_refresh=refresh,
        ).fetch(resource, cursor=None)

    assert page.complete
    assert refreshes == 1
    assert [authorization for _, authorization in requests] == [
        "Bearer synthetic-slack-token",
        "Bearer rotated-slack-token",
        "Bearer rotated-slack-token",
    ]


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


def test_public_message_file_is_a_durable_resource_and_normalizes_text(
    connection_factory,
) -> None:
    file_bytes = b"Synthetic architecture decision.\n"
    history = json.dumps(
        {
            "ok": True,
            "messages": [
                {
                    "type": "message",
                    "ts": "1790869700.000000",
                    "text": "Attached decision.",
                    "user": "U-AUTHOR",
                    "files": [{"id": "F-SYNTHETIC"}],
                }
            ],
            "has_more": False,
            "response_metadata": {"next_cursor": ""},
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    responses = [
        (200, {}, _fixture("auth.json")),
        (200, {}, history),
        (200, {}, b"placeholder"),
        (200, {"Content-Type": "text/plain; charset=utf-8"}, file_bytes),
    ]
    with mock_source(responses) as (base_url, requests):
        responses[2] = (
            200,
            {},
            json.dumps(
                {
                    "ok": True,
                    "file": {
                        "id": "F-SYNTHETIC",
                        "size": len(file_bytes),
                        "url_private_download": f"{base_url}/files/F-SYNTHETIC/download",
                    },
                },
                sort_keys=True,
                separators=(",", ":"),
            ).encode(),
        )
        configuration = _config(base_url)
        installation = slack_acquisition_installation_v1(
            configuration.authority,
            authority_digest="f" * 64,
            credential_reference="secret://synthetic/slack/bot-token",
        )
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        state.register_resource(
            slack_incremental_public_resources_v1(
                installation,
                authority=configuration.authority,
                range_start=NOW - timedelta(minutes=10),
                range_end=NOW,
            )[0],
            now=NOW,
        )
        objects = InMemoryRawObjectStore()
        broker = InMemoryRawBroker()
        worker = SlackGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=SlackResourceClientV1(
                configuration,
                _credential(),
                current_authority=lambda: configuration.authority,
            ),
            objects=objects,
            broker=broker,
            owner_id="slack-files",
        )

        assert worker.process_one(now=NOW) is not None
        assert worker.process_one(now=NOW + timedelta(seconds=1)) is not None

    assert [path.split("?", 1)[0] for path, _ in requests] == [
        "/api/auth.test",
        "/api/conversations.history",
        "/api/files.info",
        "/files/F-SYNTHETIC/download",
    ]
    file_message = RawCaptureMessageV3.model_validate_json(broker.messages[1], strict=True)
    assert file_message.captured_at == NOW + timedelta(seconds=1)
    assert file_message.resource_kind == "slack_message_file"
    assert file_message.resource_id == (
        "file/C-ALLOWED/1790869700.000000/F-SYNTHETIC/window/1790869800000000/1790870400000000"
    )
    output = normalize_slack_raw_v3(
        file_message,
        objects.read(file_message.object_key),
        RawDeliveryV1(
            stream_name="fyralis.v1.raw.slack",
            partition=0,
            offset=2,
            message=broker.messages[1],
        ),
        authority=configuration.authority,
    )[0]
    normalized = deserialize_normalized_envelope(output.payload)
    envelope = normalized.root
    assert envelope.payload.source_item_key == ("C-ALLOWED:1790869700.000000:file:F-SYNTHETIC")
    assert envelope.payload.kind.value == "document"
    assert envelope.payload.content.endswith("Synthetic architecture decision.")
    assert envelope.payload.primary_object_claim.reference_value == "C-ALLOWED"
    trusted = _ingestion_authority()
    accepted = trusted.accepted_channel_access[0].model_copy(
        update={"access": AccessLabel(tenant_id="tenant-synthetic")}
    )
    adapted = adapt_slack_snapshot_v1(
        normalized,
        authority=trusted.model_copy(update={"accepted_channel_access": (accepted,)}),
        active_descriptor=_descriptor(),
    )
    assert isinstance(adapted, AdaptedEvidenceCommandV1)
    assert adapted.candidate.kind.value == "document"
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    ledger.register_source(_descriptor())
    outcome = IngestionCoordinator(
        connection_factory,
        ledger,
        clock=lambda: NOW,
        source_grounding_policy_version="slack-channel-v1",
        accepted_normalizer_version="slack-governed-v1",
    ).coordinate_slack_v1(
        NormalizedDeliveryV1(
            cluster_id="synthetic-cluster",
            stream_name=output.stream_name,
            partition=0,
            offset=2,
            envelope_bytes=output.payload,
        ),
        authority=trusted.model_copy(update={"accepted_channel_access": (accepted,)}),
        active_descriptor=_descriptor(),
    )
    ObjectRegistry(connection_factory, ledger, clock=FrozenClock(NOW)).register(
        RegisterObjectRequest(
            tenant_id="tenant-synthetic",
            kind=ObjectKind.OTHER,
            canonical_name="Synthetic release",
            source_reference=SourceReferenceInput(
                source_instance_id="slack:synthetic",
                namespace="slack.channel.id",
                value="C-ALLOWED",
            ),
        ),
        "slack-file-channel",
    )
    grounded = ExactGroundingWorker(connection_factory, ledger, clock=FrozenClock(NOW)).run_batch(
        worker_id="slack-file-grounder", limit=1, lease_until=NOW + timedelta(minutes=1)
    )
    assert grounded.completed_pending_authorization == 1
    current_authority = trusted.model_copy(update={"accepted_channel_access": (accepted,)})
    file_projector = SlackAuthorizationProjector(connection_factory)
    file_projector.reconcile_authority(current_authority, authority_version=1790870500000000)
    file_projector.observe(normalized, current_authority)
    decision = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW)).evaluate(
        tenant_id="tenant-synthetic",
        grounding_work_id=outcome.grounding_work_id,
        principal=PrincipalContext(
            tenant_id="tenant-synthetic",
            principal_id="semantic-worker",
            compartments=frozenset(),
            policy_version=1,
        ),
    )
    assert decision.decision == "READY_FOR_THINK"


def test_file_download_rejects_an_untrusted_origin_before_content_read() -> None:
    metadata = json.dumps(
        {
            "ok": True,
            "file": {
                "id": "F-SYNTHETIC",
                "size": 10,
                "url_private_download": "https://attacker.invalid/private",
            },
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    with mock_source([(200, {}, _fixture("auth.json")), (200, {}, metadata)]) as (
        base_url,
        requests,
    ):
        configuration = _config(base_url)
        installation = slack_acquisition_installation_v1(
            configuration.authority,
            authority_digest="e" * 64,
            credential_reference="secret://synthetic/slack/bot-token",
        )
        resource = slack_incremental_public_resources_v1(
            installation,
            authority=configuration.authority,
            range_start=NOW - timedelta(minutes=10),
            range_end=NOW,
        )[0].model_copy(
            update={
                "resource_id": (
                    "file/C-ALLOWED/1790869700.000000/F-SYNTHETIC/"
                    "window/1790869800000000/1790870400000000"
                )
            }
        )

        with pytest.raises(SlackAcquisitionError, match="origin is not trusted"):
            SlackResourceClientV1(
                configuration,
                _credential(),
                current_authority=lambda: configuration.authority,
            ).fetch(resource, cursor=None)

    assert [path.split("?", 1)[0] for path, _ in requests] == [
        "/api/auth.test",
        "/api/files.info",
    ]


@pytest.mark.parametrize("download_status", [200, 302])
@pytest.mark.parametrize(
    "rejected_url",
    [
        "https://attacker.invalid/private",
        "https://files.slack.com.attacker.invalid/private",
        "http://files.slack.com/private",
        "https://files.slack.com:444/private",
        "https://user@files.slack.com/private",
        "https://files.slack.com/private?token=unsafe",
    ],
)
def test_production_file_origin_rejection_then_corrected_native_download(
    rejected_url: str, download_status: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    body = b"bounded selected-channel file\n"

    def metadata(url: str) -> bytes:
        return json.dumps(
            {
                "ok": True,
                "file": {"id": "F-SYNTHETIC", "size": len(body), "url_private_download": url},
            }
        ).encode()

    configuration = _config("https://slack.com")
    installation = slack_acquisition_installation_v1(
        configuration.authority,
        authority_digest="e" * 64,
        credential_reference="secret://synthetic/slack/bot-token",
    )
    resource = slack_incremental_public_resources_v1(
        installation,
        authority=configuration.authority,
        range_start=NOW - timedelta(minutes=10),
        range_end=NOW,
    )[0].model_copy(
        update={
            "resource_id": (
                "file/C-ALLOWED/1790869700.000000/F-SYNTHETIC/"
                "window/1790869800000000/1790870400000000"
            )
        }
    )
    official_url = "https://files.slack.com/files-pri/T-SYNTHETIC-F-SYNTHETIC/download/file.txt"
    with mock_source(
        [
            (200, {}, _fixture("auth.json")),
            (200, {}, metadata(rejected_url)),
            (200, {}, metadata(official_url)),
            (download_status, {"Location": "https://attacker.invalid/private"}, body),
        ]
    ) as (base_url, requests):
        client = SlackResourceClientV1(
            configuration,
            _credential(),
            current_authority=lambda: configuration.authority,
        )
        requested_urls: list[str] = []

        def redirect_transport(http_client: SourceHttpClient) -> None:
            opener = http_client._opener
            original_open = opener.open

            def open_local(request: Request, *, timeout: float) -> object:
                requested_urls.append(request.full_url)
                origin = (
                    "https://files.slack.com"
                    if "/files-pri/" in request.full_url
                    else "https://slack.com"
                )
                local = Request(
                    base_url + request.full_url.removeprefix(origin),
                    headers=dict(request.header_items()),
                    method=request.get_method(),
                )
                return original_open(local, timeout=timeout)

            monkeypatch.setattr(opener, "open", open_local)

        redirect_transport(client._http)
        redirect_transport(client._file_http)
        with pytest.raises(SlackAcquisitionError, match="origin is not trusted"):
            client.fetch(resource, cursor=None)
        assert len(requests) == 2
        if download_status == 302:
            with pytest.raises(SlackAcquisitionError, match="HTTP 302"):
                client.fetch(resource, cursor=None)
        else:
            page = client.fetch(resource, cursor=None)
            assert page.raw_response == body
            assert page.raw_digest == hashlib.sha256(body).hexdigest()
            assert page.complete

    assert requested_urls[-1] == official_url
    assert all(token == "Bearer synthetic-slack-token" for _, token in requests)
    assert len(requests) == 4


def test_binary_file_is_preserved_as_a_control_not_guessed_text() -> None:
    raw = b"\xff\x00synthetic"
    message = RawCaptureMessageV2(
        schema_version="raw-capture-message-v2",
        tenant_id="tenant-synthetic",
        source_instance_id="slack:synthetic",
        connector_installation_id="slack-installation-synthetic",
        installation_generation=3,
        capture_id="b" * 32,
        ingress_kind="slack_file",
        resource_kind="slack_message_file",
        resource_id="file/C-ALLOWED/1790869700.000000/F-BINARY",
        stream_name="fyralis.v1.raw.slack",
        object_key=f"raw/v2/{'b' * 64}",
        object_content_digest=hashlib.sha256(raw).hexdigest(),
        object_content_length=len(raw),
    )

    output = normalize_slack_raw_v1(
        message,
        raw,
        RawDeliveryV1(stream_name="fyralis.v1.raw.slack", partition=0, offset=3, message=b"binary"),
        authority=_authority(),
        normalized_at=NOW,
    )[0]

    assert output.kind.value == "control"
    assert json.loads(output.payload)["reason"] == "unsupported_binary_file"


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
    message = RawCaptureMessageV3.model_validate_json(broker.messages[0], strict=True)
    assert message.captured_at == NOW


def test_restart_after_prepare_reuses_capture_time_and_retry_intent(connection_factory) -> None:
    with mock_source(
        [
            (200, {}, _fixture("auth.json")),
            (200, {}, _fixture("history_page_2.json")),
            (200, {}, _fixture("auth.json")),
            (200, {}, _fixture("history_page_2.json")),
        ]
    ) as (base_url, requests):
        configuration = _config(base_url)
        installation = slack_acquisition_installation_v1(
            configuration.authority,
            authority_digest="6" * 64,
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
            if stage == "capture_prepared":
                raise RuntimeError("injected after Slack prepare")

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
            owner_id="slack-prepare-a",
            after_stage=stop,
        )
        with pytest.raises(RuntimeError, match="injected after Slack prepare"):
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
            owner_id="slack-prepare-b",
        )
        result = restarted.process_one(now=NOW + timedelta(minutes=10))

    assert result is not None
    message = RawCaptureMessageV3.model_validate_json(broker.messages[0], strict=True)
    assert message.captured_at == NOW
    assert result.attempt.next_eligible_at == NOW + timedelta(minutes=5)
    assert sum(path.startswith("/api/conversations.history?") for path, _ in requests) == 2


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
