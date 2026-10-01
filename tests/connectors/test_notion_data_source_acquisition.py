from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import SecretStr

from fyralis.connectors.http import SourceHttpClient, SourceHttpLimitsV1
from fyralis.connectors.notion import (
    NotionAcquisitionError,
    NotionDataSourceAuthorityV1,
    NotionDataSourceResourceClientV1,
    NotionGovernedAcquisitionWorker,
    NotionProviderFreeDataSourceConfigV1,
    NotionRuntimeCredentialV1,
    NotionTrustedDataSourceV1,
    notion_data_source_acquisition_installation_v1,
    notion_selected_data_source_resources_v1,
)
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawCaptureMessageV2,
)
from fyralis.foundation import AccessLabel
from tests.connectors.test_source_http import mock_source

NOW = datetime(2026, 10, 1, 18, 0, tzinfo=UTC)


def _authority(*, generation: int = 4) -> NotionDataSourceAuthorityV1:
    return NotionDataSourceAuthorityV1(
        enabled=True,
        tenant_id="tenant-synthetic",
        source_instance_id="notion:synthetic",
        connector_installation_id="notion-installation-synthetic",
        installation_generation=generation,
        workspace_id="notion-workspace-synthetic",
        selected_data_sources=(
            NotionTrustedDataSourceV1(
                data_source_id="data-source-atlas",
                display_name="Atlas tracker",
                access=AccessLabel(tenant_id="tenant-synthetic"),
            ),
        ),
    )


def _config(base_url: str) -> NotionProviderFreeDataSourceConfigV1:
    return NotionProviderFreeDataSourceConfigV1(
        authority=_authority(),
        base_url=base_url,
        notion_version="2025-09-03",
        http_limits=SourceHttpLimitsV1(),
        page_size=2,
        max_pages_per_resource=10,
        max_blocks_per_page=2,
        max_depth=4,
    )


def _credential() -> NotionRuntimeCredentialV1:
    return NotionRuntimeCredentialV1(secret=SecretStr("synthetic-notion-token"))


def _installation(authority: NotionDataSourceAuthorityV1):
    return notion_data_source_acquisition_installation_v1(
        authority,
        authority_digest="d" * 64,
        credential_reference="secret://synthetic/notion/token",
    )


def _me() -> bytes:
    return json.dumps(
        {
            "object": "user",
            "type": "bot",
            "bot": {"workspace_id": "notion-workspace-synthetic"},
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def _query_page(*, page_id: str, next_cursor: str | None) -> bytes:
    return json.dumps(
        {
            "object": "list",
            "has_more": next_cursor is not None,
            "next_cursor": next_cursor,
            "results": [
                {
                    "object": "page",
                    "id": page_id,
                    "parent": {
                        "type": "data_source_id",
                        "data_source_id": "data-source-atlas",
                    },
                    "properties": {},
                }
            ],
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def _row_metadata(page_id: str) -> bytes:
    return json.dumps(
        {
            "object": "page",
            "id": page_id,
            "parent": {
                "type": "data_source_id",
                "data_source_id": "data-source-atlas",
            },
            "properties": {},
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def _blocks(*, child: str | None = None) -> bytes:
    results: list[dict[str, object]] = []
    if child is not None:
        results.append(
            {
                "object": "block",
                "id": child,
                "type": "paragraph",
                "has_children": True,
                "paragraph": {"rich_text": []},
            }
        )
    return json.dumps(
        {"object": "list", "has_more": False, "next_cursor": None, "results": results},
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def test_selected_data_source_resources_are_deterministic_and_authority_bound() -> None:
    authority = NotionDataSourceAuthorityV1(
        **{
            **_authority().model_dump(mode="python"),
            "selected_data_sources": (
                NotionTrustedDataSourceV1(
                    data_source_id="data-source-zeta",
                    display_name="Zeta",
                    access=AccessLabel(tenant_id="tenant-synthetic"),
                ),
                NotionTrustedDataSourceV1(
                    data_source_id="data-source-alpha",
                    display_name="Alpha",
                    access=AccessLabel(tenant_id="tenant-synthetic"),
                ),
            ),
        }
    )
    installation = _installation(authority)

    resources = notion_selected_data_source_resources_v1(installation, authority=authority)

    assert tuple(item.resource_id for item in resources) == (
        "data_source/data-source-alpha/query",
        "data_source/data-source-zeta/query",
    )
    with pytest.raises(ValueError, match="authority does not match"):
        notion_selected_data_source_resources_v1(
            installation,
            authority=authority.model_copy(update={"installation_generation": 5}),
        )


def test_governed_data_source_custodies_query_rows_and_nested_blocks(
    connection_factory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    query_payloads: list[dict[str, object]] = []
    original_post_json = SourceHttpClient.post_json

    def record_post_json(client: SourceHttpClient, path: str, payload: dict[str, object]):
        query_payloads.append(dict(payload))
        return original_post_json(client, path, payload)

    monkeypatch.setattr(SourceHttpClient, "post_json", record_post_json)
    responses = [
        (200, {}, _me()),
        (200, {}, _query_page(page_id="row-one", next_cursor="next-row")),
        (200, {}, _blocks(child="nested-one")),
        (200, {}, _row_metadata("row-one")),
        (200, {}, _query_page(page_id="row-two", next_cursor=None)),
        (200, {}, _blocks()),
        (200, {}, _blocks()),
        (200, {}, _row_metadata("row-two")),
    ]
    with mock_source(responses) as (base_url, requests):
        configuration = _config(base_url)
        authority = configuration.authority
        installation = _installation(authority)
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        for resource in notion_selected_data_source_resources_v1(installation, authority=authority):
            state.register_resource(resource, now=NOW)
        objects = InMemoryRawObjectStore()
        broker = InMemoryRawBroker()
        worker = NotionGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=NotionDataSourceResourceClientV1(
                configuration,
                _credential(),
                current_authority=lambda: authority,
                sleep=lambda _: None,
            ),
            objects=objects,
            broker=broker,
            owner_id="notion-data-source",
        )

        for step in range(7):
            assert worker.process_one(now=NOW + timedelta(microseconds=step)) is not None
        assert worker.process_one(now=NOW + timedelta(microseconds=7)) is None

    paths = [path for path, _authorization in requests]
    assert paths[0] == "/v1/users/me"
    assert paths[1] == "/v1/data_sources/data-source-atlas/query"
    assert paths[2].startswith("/v1/blocks/row-one/children?")
    assert paths[3] == "/v1/pages/row-one"
    assert paths[4] == "/v1/data_sources/data-source-atlas/query"
    assert paths[5].startswith("/v1/blocks/nested-one/children?")
    assert paths[6].startswith("/v1/blocks/row-two/children?")
    assert paths[7] == "/v1/pages/row-two"
    assert query_payloads == [
        {"page_size": 2},
        {"page_size": 2, "start_cursor": "next-row"},
    ]
    messages = tuple(
        RawCaptureMessageV2.model_validate_json(value, strict=True) for value in broker.messages
    )
    assert tuple(item.resource_kind for item in messages) == (
        "notion_data_source_query",
        "notion_data_source_block_children",
        "notion_data_source_page_metadata",
        "notion_data_source_query",
        "notion_data_source_block_children",
        "notion_data_source_block_children",
        "notion_data_source_page_metadata",
    )
    assert all(objects.read(item.object_key) for item in messages)


def test_data_source_client_fails_closed_on_version_authority_and_parent() -> None:
    authority = _authority()
    with (
        mock_source([]) as (base_url, requests),
        pytest.raises(ValueError, match="requires version 2025-09-03"),
    ):
        NotionProviderFreeDataSourceConfigV1(
            authority=authority,
            base_url=base_url,
            notion_version="2022-06-28",
            http_limits=SourceHttpLimitsV1(),
        )
    assert requests == []

    with mock_source([]) as (base_url, requests):
        configuration = _config(base_url)
        resource = notion_selected_data_source_resources_v1(
            _installation(authority), authority=authority
        )[0]
        with pytest.raises(NotionAcquisitionError, match="authority changed"):
            NotionDataSourceResourceClientV1(
                configuration,
                _credential(),
                current_authority=lambda: authority.model_copy(
                    update={"installation_generation": 5}
                ),
            ).fetch(resource, cursor=None)
    assert requests == []

    wrong_parent = json.dumps(
        {
            "object": "list",
            "has_more": False,
            "next_cursor": None,
            "results": [
                {
                    "object": "page",
                    "id": "row-one",
                    "parent": {
                        "type": "data_source_id",
                        "data_source_id": "data-source-other",
                    },
                    "properties": {},
                }
            ],
        },
        separators=(",", ":"),
    ).encode()
    with mock_source([(200, {}, _me()), (200, {}, wrong_parent)]) as (base_url, requests):
        configuration = _config(base_url)
        resource = notion_selected_data_source_resources_v1(
            _installation(authority), authority=authority
        )[0]
        with pytest.raises(NotionAcquisitionError, match="different data source"):
            NotionDataSourceResourceClientV1(
                configuration,
                _credential(),
                current_authority=lambda: authority,
            ).fetch(resource, cursor=None)
    assert len(requests) == 2
