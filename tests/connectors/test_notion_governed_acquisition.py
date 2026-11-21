from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import SecretStr

from fyralis.connectors.http import SourceHttpLimitsV1, SourceRuntimeCredentialV1
from fyralis.connectors.notion import (
    NotionAcquisitionError,
    NotionGovernedAcquisitionWorker,
    NotionInstallationAuthorityV1,
    NotionProviderFreeAcquisitionConfigV1,
    NotionResourceClientV1,
    NotionRuntimeCredentialV1,
    NotionTrustedPageV1,
    notion_acquisition_installation_v1,
    notion_selected_page_resources_v1,
)
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawBrokerReceiptV1,
    RawCaptureMessageV3,
)
from fyralis.foundation import AccessLabel
from tests.connectors.test_source_http import mock_source

NOW = datetime(2026, 10, 1, 16, 0, tzinfo=UTC)
FIXTURES = Path(__file__).parent / "fixtures" / "notion" / "trial_v1"


class RecordingRawBroker(InMemoryRawBroker):
    def __init__(self) -> None:
        super().__init__(partition_count=7)
        self.partition_keys: list[str | None] = []

    def publish_confirmed(
        self,
        *,
        stream_name: str,
        message_key: str,
        message: bytes,
        partition_key: str | None = None,
    ) -> RawBrokerReceiptV1:
        self.partition_keys.append(partition_key)
        return super().publish_confirmed(
            stream_name=stream_name,
            message_key=message_key,
            message=message,
            partition_key=partition_key,
        )


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _authority(*, generation: int = 2) -> NotionInstallationAuthorityV1:
    return NotionInstallationAuthorityV1(
        enabled=True,
        tenant_id="tenant-synthetic",
        source_instance_id="notion:synthetic",
        connector_installation_id="notion-installation-synthetic",
        installation_generation=generation,
        workspace_id="notion-workspace-synthetic",
        selected_pages=(
            NotionTrustedPageV1(
                page_id="page-root",
                display_name="Synthetic root",
                access=AccessLabel(tenant_id="tenant-synthetic"),
            ),
        ),
    )


def _config(base_url: str, *, max_depth: int = 32) -> NotionProviderFreeAcquisitionConfigV1:
    return NotionProviderFreeAcquisitionConfigV1(
        authority=_authority(),
        base_url=base_url,
        notion_version="2022-06-28",
        http_limits=SourceHttpLimitsV1(),
        page_size=2,
        max_pages_per_resource=10,
        max_blocks_per_page=2,
        max_depth=max_depth,
    )


def _credential() -> NotionRuntimeCredentialV1:
    return NotionRuntimeCredentialV1(secret=SecretStr("synthetic-notion-token"))


def _installation(authority: NotionInstallationAuthorityV1):
    return notion_acquisition_installation_v1(
        authority,
        authority_digest="a" * 64,
        credential_reference="secret://synthetic/notion/token",
    )


def test_selected_page_resources_are_deterministic_and_authority_bound() -> None:
    authority = NotionInstallationAuthorityV1(
        **{
            **_authority().model_dump(mode="python"),
            "selected_pages": (
                NotionTrustedPageV1(
                    page_id="page-two",
                    display_name="Two",
                    access=AccessLabel(tenant_id="tenant-synthetic"),
                ),
                NotionTrustedPageV1(
                    page_id="page-one",
                    display_name="One",
                    access=AccessLabel(tenant_id="tenant-synthetic"),
                ),
            ),
        }
    )
    installation = _installation(authority)

    resources = notion_selected_page_resources_v1(installation, authority=authority)

    assert tuple(item.resource_id for item in resources) == (
        "page/page-one/metadata",
        "page/page-two/metadata",
    )
    assert all(item.lane.value == "live" for item in resources)
    changed = authority.model_copy(update={"installation_generation": 3})
    with pytest.raises(ValueError, match="authority does not match"):
        notion_selected_page_resources_v1(installation, authority=changed)


def test_production_api_origin_is_exact() -> None:
    assert _config("https://api.notion.com").base_url == "https://api.notion.com"
    for value in (
        "https://api.notion.com.attacker.invalid",
        "https://api.notion.com:443",
        "https://api.notion.com/v1",
    ):
        with pytest.raises(ValueError, match="literal loopback HTTP origin"):
            _config(value)


def test_governed_notion_refreshes_oauth_credential_once_after_401() -> None:
    with mock_source(
        [
            (401, {}, b'{"object":"error"}'),
            (200, {}, _fixture("me.json")),
            (200, {}, _fixture("page.json")),
        ]
    ) as (base_url, requests):
        configuration = _config(base_url)
        authority = configuration.authority
        resource = notion_selected_page_resources_v1(
            _installation(authority), authority=authority
        )[0]
        refreshes: list[bool] = []

        page = NotionResourceClientV1(
            configuration,
            _credential(),
            current_authority=lambda: authority,
            credential_refresh=lambda: (
                refreshes.append(True)
                or SourceRuntimeCredentialV1(secret=SecretStr("rotated-notion-token"))
            ),
        ).fetch(resource, cursor=None)

    assert page.resource_kind == "notion_page_metadata"
    assert refreshes == [True]
    assert requests == [
        ("/v1/users/me", "Bearer synthetic-notion-token"),
        ("/v1/users/me", "Bearer rotated-notion-token"),
        ("/v1/pages/page-root", "Bearer rotated-notion-token"),
    ]


def test_governed_notion_custodies_complete_nested_block_pagination(connection_factory) -> None:
    responses = [
        (200, {}, _fixture("me.json")),
        (200, {}, _fixture("page.json")),
        (200, {}, _fixture("blocks_page_1.json")),
        (200, {}, _fixture("blocks_page_2.json")),
        (200, {}, _fixture("nested_blocks.json")),
    ]
    with mock_source(responses) as (base_url, requests):
        configuration = _config(base_url)
        authority = configuration.authority
        installation = _installation(authority)
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        for resource in notion_selected_page_resources_v1(installation, authority=authority):
            state.register_resource(resource, now=NOW)
        objects = InMemoryRawObjectStore()
        broker = RecordingRawBroker()
        worker = NotionGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=NotionResourceClientV1(
                configuration,
                _credential(),
                current_authority=lambda: authority,
                sleep=lambda _: None,
            ),
            objects=objects,
            broker=broker,
            owner_id="notion-governed",
        )

        for step in range(4):
            assert worker.process_one(now=NOW + timedelta(microseconds=step)) is not None
        assert worker.process_one(now=NOW + timedelta(microseconds=4)) is None

    paths = [item[0] for item in requests]
    assert paths[:2] == ["/v1/users/me", "/v1/pages/page-root"]
    assert paths[2].startswith("/v1/blocks/page-root/children?")
    assert "start_cursor=blocks-next" in paths[3]
    assert paths[4].startswith("/v1/blocks/block-child/children?")
    messages = tuple(
        RawCaptureMessageV3.model_validate_json(value, strict=True) for value in broker.messages
    )
    assert tuple(item.resource_kind for item in messages) == (
        "notion_page_metadata",
        "notion_block_children",
        "notion_block_children",
        "notion_block_children",
    )
    assert tuple(item.resource_id for item in messages) == (
        "page/page-root/metadata",
        "page/page-root/depth/1/block/page-root",
        "page/page-root/depth/1/block/page-root",
        "page/page-root/depth/2/block/block-child",
    )
    assert tuple(item.captured_at for item in messages) == tuple(
        NOW + timedelta(microseconds=step) for step in range(4)
    )
    assert len(set(broker.partition_keys)) == 1
    assert broker.partition_keys[0] is not None
    assert all(objects.read(item.object_key) for item in messages)


def test_governed_notion_restart_after_prepare_preserves_capture_time_and_schedule(
    connection_factory,
) -> None:
    with mock_source(
        [
            (200, {}, _fixture("me.json")),
            (200, {}, _fixture("page.json")),
            (200, {}, _fixture("page.json")),
        ]
    ) as (base_url, requests):
        configuration = _config(base_url)
        authority = configuration.authority
        installation = _installation(authority)
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        state.register_resource(
            notion_selected_page_resources_v1(installation, authority=authority)[0],
            now=NOW,
        )
        objects = InMemoryRawObjectStore()
        broker = InMemoryRawBroker()

        def fail_after_prepare(stage: str) -> None:
            assert stage == "capture_prepared"
            raise RuntimeError("synthetic crash before custody")

        client = NotionResourceClientV1(
            configuration,
            _credential(),
            current_authority=lambda: authority,
            sleep=lambda _: None,
        )
        with pytest.raises(RuntimeError, match="synthetic crash before custody"):
            NotionGovernedAcquisitionWorker(
                state=state,
                installation=installation,
                client=client,
                objects=objects,
                broker=broker,
                owner_id="notion-prepare-crash",
                after_stage=fail_after_prepare,
            ).process_one(now=NOW)

        later = NOW + timedelta(seconds=30)
        result = NotionGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=client,
            objects=objects,
            broker=broker,
            owner_id="notion-prepare-resume",
        ).process_one(now=later)

    assert result is not None
    message = RawCaptureMessageV3.model_validate_json(broker.messages[0], strict=True)
    assert message.captured_at == NOW
    assert result.cursor.next_eligible_at == NOW + timedelta(minutes=5)
    assert [item[0] for item in requests] == [
        "/v1/users/me",
        "/v1/pages/page-root",
        "/v1/pages/page-root",
    ]


def test_governed_notion_restart_after_custody_does_not_refetch(connection_factory) -> None:
    with mock_source([(200, {}, _fixture("me.json")), (200, {}, _fixture("page.json"))]) as (
        base_url,
        requests,
    ):
        configuration = _config(base_url)
        authority = configuration.authority
        installation = _installation(authority)
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        state.register_resource(
            notion_selected_page_resources_v1(installation, authority=authority)[0],
            now=NOW,
        )
        objects = InMemoryRawObjectStore()
        broker = InMemoryRawBroker()

        def fail_after_custody(stage: str) -> None:
            if stage == "custody_recorded":
                raise RuntimeError("synthetic crash")

        client = NotionResourceClientV1(
            configuration,
            _credential(),
            current_authority=lambda: authority,
            sleep=lambda _: None,
        )
        with pytest.raises(RuntimeError, match="synthetic crash"):
            NotionGovernedAcquisitionWorker(
                state=state,
                installation=installation,
                client=client,
                objects=objects,
                broker=broker,
                owner_id="notion-crash",
                after_stage=fail_after_custody,
            ).process_one(now=NOW)
        result = NotionGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=client,
            objects=objects,
            broker=broker,
            owner_id="notion-resume",
        ).process_one(now=NOW + timedelta(seconds=1))

    assert result is not None
    assert result.cursor.cycle_complete is True
    assert len(broker.messages) == 1
    assert [item[0] for item in requests] == ["/v1/users/me", "/v1/pages/page-root"]


def test_governed_notion_fails_closed_on_authority_workspace_and_depth(
    connection_factory,
) -> None:
    authority = _authority()
    changed = authority.model_copy(update={"installation_generation": 3})
    with mock_source([]) as (base_url, requests):
        configuration = _config(base_url)
        resource = notion_selected_page_resources_v1(_installation(authority), authority=authority)[
            0
        ]
        with pytest.raises(NotionAcquisitionError, match="authority changed"):
            NotionResourceClientV1(
                configuration,
                _credential(),
                current_authority=lambda: changed,
            ).fetch(resource, cursor=None)
    assert requests == []

    with mock_source([(200, {}, _fixture("me_wrong_workspace.json"))]) as (
        base_url,
        requests,
    ):
        configuration = _config(base_url)
        resource = notion_selected_page_resources_v1(_installation(authority), authority=authority)[
            0
        ]
        with pytest.raises(NotionAcquisitionError, match="workspace identity"):
            NotionResourceClientV1(
                configuration,
                _credential(),
                current_authority=lambda: authority,
            ).fetch(resource, cursor=None)
    assert [item[0] for item in requests] == ["/v1/users/me"]

    with mock_source([(200, {}, _fixture("me.json")), (404, {}, b'{"object":"error"}')]) as (
        base_url,
        requests,
    ):
        configuration = _config(base_url)
        resource = notion_selected_page_resources_v1(_installation(authority), authority=authority)[
            0
        ]
        with pytest.raises(NotionAcquisitionError, match="access or existence is unknown"):
            NotionResourceClientV1(
                configuration,
                _credential(),
                current_authority=lambda: authority,
            ).fetch(resource, cursor=None)
    assert len(requests) == 2

    responses = [
        (200, {}, _fixture("me.json")),
        (200, {}, _fixture("page.json")),
        (200, {}, _fixture("blocks_page_2.json")),
    ]
    with mock_source(responses) as (base_url, _):
        configuration = _config(base_url, max_depth=1)
        installation = _installation(authority)
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        state.register_resource(
            notion_selected_page_resources_v1(installation, authority=authority)[0],
            now=NOW,
        )
        worker = NotionGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=NotionResourceClientV1(
                configuration,
                _credential(),
                current_authority=lambda: authority,
                sleep=lambda _: None,
            ),
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
            owner_id="notion-depth",
        )
        assert worker.process_one(now=NOW) is not None
        with pytest.raises(NotionAcquisitionError, match="depth bound"):
            worker.process_one(now=NOW + timedelta(microseconds=1))


def test_governed_notion_rejects_over_depth_resource_and_stalled_pagination() -> None:
    authority = _authority()
    installation = _installation(authority)
    with mock_source([]) as (base_url, requests):
        configuration = _config(base_url, max_depth=2)
        resource = notion_selected_page_resources_v1(installation, authority=authority)[
            0
        ].model_copy(update={"resource_id": "page/page-root/depth/3/block/block-child"})
        with pytest.raises(NotionAcquisitionError, match="depth bound"):
            NotionResourceClientV1(
                configuration,
                _credential(),
                current_authority=lambda: authority,
            ).fetch(resource, cursor=None)
    assert requests == []

    stalled = b'{"has_more":true,"next_cursor":"same","object":"list","results":[]}'
    with mock_source([(200, {}, _fixture("me.json")), (200, {}, stalled)]) as (
        base_url,
        requests,
    ):
        configuration = _config(base_url)
        resource = notion_selected_page_resources_v1(installation, authority=authority)[
            0
        ].model_copy(update={"resource_id": "page/page-root/depth/1/block/page-root"})
        with pytest.raises(NotionAcquisitionError, match="made no progress"):
            NotionResourceClientV1(
                configuration,
                _credential(),
                current_authority=lambda: authority,
            ).fetch(resource, cursor="same")
    assert len(requests) == 2


def test_governed_notion_custodies_discovered_attachment_bytes(connection_factory) -> None:
    attachment = b"Synthetic attachment notes.\n"
    responses: list[tuple[int, dict[str, str], bytes]] = []
    with mock_source(responses) as (base_url, requests):
        block_page = json.dumps(
            {
                "has_more": False,
                "next_cursor": None,
                "object": "list",
                "results": [
                    {
                        "has_children": False,
                        "id": "block-file",
                        "object": "block",
                        "type": "file",
                        "file": {
                            "caption": [],
                            "name": "notes.txt",
                            "type": "file",
                            "file": {
                                "expiry_time": "2026-10-01T17:00:00Z",
                                "url": f"{base_url}/download/block-file",
                            },
                        },
                    }
                ],
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        block_metadata = json.dumps(
            {
                "has_children": False,
                "id": "block-file",
                "object": "block",
                "type": "file",
                "file": {
                    "caption": [],
                    "name": "notes.txt",
                    "type": "file",
                    "file": {
                        "expiry_time": "2026-10-01T17:00:00Z",
                        "url": f"{base_url}/download/block-file",
                    },
                },
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        responses.extend(
            [
                (200, {}, _fixture("me.json")),
                (200, {}, _fixture("page.json")),
                (200, {}, block_page),
                (200, {}, block_metadata),
                (200, {"Content-Type": "text/plain; charset=utf-8"}, attachment),
            ]
        )

        configuration = _config(base_url)
        authority = configuration.authority
        installation = _installation(authority)
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        state.register_resource(
            notion_selected_page_resources_v1(installation, authority=authority)[0], now=NOW
        )
        objects = InMemoryRawObjectStore()
        broker = InMemoryRawBroker()
        worker = NotionGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=NotionResourceClientV1(
                configuration,
                _credential(),
                current_authority=lambda: authority,
                sleep=lambda _: None,
            ),
            objects=objects,
            broker=broker,
            owner_id="notion-attachment",
        )

        for step in range(3):
            assert worker.process_one(now=NOW + timedelta(microseconds=step)) is not None

    messages = tuple(
        RawCaptureMessageV3.model_validate_json(value, strict=True) for value in broker.messages
    )
    assert messages[-1].resource_kind == "notion_block_attachment"
    assert messages[-1].resource_id == "page/page-root/attachment/block-file"
    assert messages[-1].object_content_digest == hashlib.sha256(attachment).hexdigest()
    assert objects.read(messages[-1].object_key) == attachment
    assert [path.split("?", 1)[0] for path, _ in requests] == [
        "/v1/users/me",
        "/v1/pages/page-root",
        "/v1/blocks/page-root/children",
        "/v1/blocks/block-file",
        "/download/block-file",
    ]
    assert requests[-1][1] is None


def test_governed_notion_rejects_untrusted_attachment_origin_before_download() -> None:
    authority = _authority()
    metadata = json.dumps(
        {
            "has_children": False,
            "id": "block-file",
            "object": "block",
            "type": "file",
            "file": {
                "name": "notes.txt",
                "type": "file",
                "file": {"url": "https://attacker.invalid/private"},
            },
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    with mock_source([(200, {}, _fixture("me.json")), (200, {}, metadata)]) as (
        base_url,
        requests,
    ):
        resource = notion_selected_page_resources_v1(_installation(authority), authority=authority)[
            0
        ].model_copy(update={"resource_id": "page/page-root/attachment/block-file"})
        with pytest.raises(NotionAcquisitionError, match="origin is not trusted"):
            NotionResourceClientV1(
                _config(base_url),
                _credential(),
                current_authority=lambda: authority,
            ).fetch(resource, cursor=None)

    assert [path.split("?", 1)[0] for path, _ in requests] == [
        "/v1/users/me",
        "/v1/blocks/block-file",
    ]
