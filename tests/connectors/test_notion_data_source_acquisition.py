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
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawBrokerReceiptV1,
    RawCaptureMessageV3,
)
from fyralis.foundation import AccessLabel
from tests.connectors.test_source_http import mock_source

NOW = datetime(2026, 10, 1, 18, 0, tzinfo=UTC)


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


def test_governed_data_source_config_accepts_official_https_origin() -> None:
    assert _config("https://api.notion.com").base_url == "https://api.notion.com"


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


def _query_page(
    *,
    page_id: str,
    next_cursor: str | None,
    properties: dict[str, object] | None = None,
) -> bytes:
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
                    "properties": properties or {},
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


def _property_items_page(
    *,
    property_id: str,
    property_type: str,
    next_cursor: str | None,
) -> bytes:
    return json.dumps(
        {
            "object": "list",
            "results": [
                {
                    "object": "property_item",
                    "id": property_id,
                    "type": property_type,
                    property_type: {"id": "related-page"} if property_type == "relation" else {},
                }
            ],
            "has_more": next_cursor is not None,
            "next_cursor": next_cursor,
            "property_item": {
                "id": property_id,
                "type": property_type,
                property_type: {},
                "next_url": (
                    "https://untrusted-next-url.invalid/property-page"
                    if next_cursor is not None
                    else None
                ),
            },
        },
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
        "data_source/data-source-alpha/schema",
        "data_source/data-source-zeta/query",
        "data_source/data-source-zeta/schema",
    )
    with pytest.raises(ValueError, match="authority does not match"):
        notion_selected_data_source_resources_v1(
            installation,
            authority=authority.model_copy(update={"installation_generation": 5}),
        )


def test_data_source_schema_is_fetched_as_bounded_nonpaginated_raw_custody() -> None:
    schema = json.dumps(
        {
            "object": "data_source",
            "id": "data-source-atlas",
            "properties": {
                "Related": {"id": "relation-property", "type": "relation", "relation": {}},
                "Status": {"id": "status-property", "type": "status", "status": {}},
            },
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    with mock_source([(200, {}, _me()), (200, {}, schema)]) as (base_url, requests):
        authority = _authority()
        client = NotionDataSourceResourceClientV1(
            _config(base_url),
            _credential(),
            current_authority=lambda: authority,
            sleep=lambda _: None,
        )
        page = client.fetch(
            AcquisitionResourceV1(
                tenant_id=authority.tenant_id,
                source_instance_id=authority.source_instance_id,
                connector_installation_id=authority.connector_installation_id,
                installation_generation=authority.installation_generation,
                resource_id="data_source/data-source-atlas/schema",
                lane=AcquisitionLaneV1.LIVE,
            ),
            cursor=None,
        )

    assert [path for path, _authorization in requests] == [
        "/v1/users/me",
        "/v1/data_sources/data-source-atlas",
    ]
    assert page.resource_kind == "notion_data_source_schema"
    assert page.complete
    assert page.next_cursor is None
    assert page.raw_response == schema


@pytest.mark.parametrize(
    ("payload", "message"),
    (
        (
            {"object": "page", "id": "data-source-atlas", "properties": {}},
            "different data-source schema",
        ),
        (
            {"object": "data_source", "id": "data-source-other", "properties": {}},
            "different data-source schema",
        ),
        (
            {"object": "data_source", "id": "data-source-atlas", "properties": []},
            "malformed data-source properties",
        ),
    ),
)
def test_data_source_schema_fails_closed_on_malformed_identity_or_properties(
    payload: dict[str, object], message: str
) -> None:
    raw = json.dumps(payload, separators=(",", ":")).encode()
    with mock_source([(200, {}, _me()), (200, {}, raw)]) as (base_url, requests):
        authority = _authority()
        client = NotionDataSourceResourceClientV1(
            _config(base_url),
            _credential(),
            current_authority=lambda: authority,
            sleep=lambda _: None,
        )
        resource = notion_selected_data_source_resources_v1(
            _installation(authority), authority=authority
        )[1]
        with pytest.raises(NotionAcquisitionError, match=message):
            client.fetch(resource, cursor=None)
    assert len(requests) == 2


def test_data_source_schema_rejects_a_pagination_cursor() -> None:
    with mock_source([(200, {}, _me())]) as (base_url, requests):
        authority = _authority()
        client = NotionDataSourceResourceClientV1(
            _config(base_url),
            _credential(),
            current_authority=lambda: authority,
            sleep=lambda _: None,
        )
        resource = notion_selected_data_source_resources_v1(
            _installation(authority), authority=authority
        )[1]
        with pytest.raises(NotionAcquisitionError, match="schema cannot be paginated"):
            client.fetch(resource, cursor="unexpected")
    assert len(requests) == 1


def test_governed_worker_custodies_exact_data_source_schema_bytes(
    connection_factory,
) -> None:
    schema = json.dumps(
        {
            "object": "data_source",
            "id": "data-source-atlas",
            "properties": {"Status": {"id": "status-property", "type": "status"}},
        },
        separators=(",", ":"),
    ).encode()
    with mock_source([(200, {}, _me()), (200, {}, schema)]) as (base_url, requests):
        configuration = _config(base_url)
        authority = configuration.authority
        installation = _installation(authority)
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        resource = notion_selected_data_source_resources_v1(installation, authority=authority)[1]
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
            owner_id="notion-data-source-schema",
        )

        assert worker.process_one(now=NOW) is not None
        assert worker.process_one(now=NOW + timedelta(microseconds=1)) is None

    assert [path for path, _authorization in requests] == [
        "/v1/users/me",
        "/v1/data_sources/data-source-atlas",
    ]
    message = RawCaptureMessageV3.model_validate_json(broker.messages[0], strict=True)
    assert message.captured_at == NOW
    assert message.resource_kind == "notion_data_source_schema"
    assert objects.read(message.object_key) == schema


def test_governed_worker_resumes_schema_after_durable_custody_without_refetch(
    connection_factory,
) -> None:
    schema = json.dumps(
        {"object": "data_source", "id": "data-source-atlas", "properties": {}},
        separators=(",", ":"),
    ).encode()
    with mock_source([(200, {}, _me()), (200, {}, schema)]) as (base_url, requests):
        configuration = _config(base_url)
        authority = configuration.authority
        installation = _installation(authority)
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        resource = notion_selected_data_source_resources_v1(installation, authority=authority)[1]
        state.register_resource(resource, now=NOW)
        objects = InMemoryRawObjectStore()
        broker = InMemoryRawBroker()

        def stop_after_custody(stage: str) -> None:
            if stage == "custody_recorded":
                raise RuntimeError("synthetic worker stop")

        stopped = NotionGovernedAcquisitionWorker(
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
            owner_id="notion-schema-stopped",
            after_stage=stop_after_custody,
        )
        with pytest.raises(RuntimeError, match="synthetic worker stop"):
            stopped.process_one(now=NOW)

        resumed = NotionGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=stopped.client,
            objects=objects,
            broker=broker,
            owner_id="notion-schema-resumed",
        )
        assert resumed.process_one(now=NOW + timedelta(microseconds=1)) is not None

    assert len(requests) == 2
    assert len(broker.messages) == 1
    message = RawCaptureMessageV3.model_validate_json(broker.messages[0], strict=True)
    assert message.captured_at == NOW
    assert message.resource_kind == "notion_data_source_schema"
    assert objects.read(message.object_key) == schema


def test_data_source_property_items_follow_opaque_cursor_and_preserve_encoded_id() -> None:
    first = _property_items_page(
        property_id="proj%3Aid", property_type="relation", next_cursor="opaque-next"
    )
    second = _property_items_page(
        property_id="proj%3Aid", property_type="relation", next_cursor=None
    )
    with mock_source([(200, {}, _me()), (200, {}, first), (200, {}, second)]) as (
        base_url,
        requests,
    ):
        authority = _authority()
        client = NotionDataSourceResourceClientV1(
            _config(base_url),
            _credential(),
            current_authority=lambda: authority,
            sleep=lambda _: None,
        )
        resource = AcquisitionResourceV1(
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            resource_id=("data_source/data-source-atlas/page/row-one/item/relation/proj%3Aid"),
            lane=AcquisitionLaneV1.LIVE,
        )

        page_one = client.fetch(resource, cursor=None)
        page_two = client.fetch(resource, cursor=page_one.next_cursor)

    assert [path for path, _authorization in requests] == [
        "/v1/users/me",
        "/v1/pages/row-one/properties/proj%3Aid?page_size=2",
        "/v1/pages/row-one/properties/proj%3Aid?page_size=2&start_cursor=opaque-next",
    ]
    assert page_one.resource_kind == "notion_data_source_property_items"
    assert page_one.next_cursor == "opaque-next"
    assert not page_one.complete
    assert page_one.raw_response == first
    assert page_two.next_cursor is None
    assert page_two.complete
    assert page_two.raw_response == second


def test_query_registers_only_paginated_property_item_resources(
    connection_factory,
) -> None:
    query = _query_page(
        page_id="row-one",
        next_cursor=None,
        properties={
            "Relation": {"id": "proj%3Aid", "type": "relation", "relation": []},
            "Notes": {"id": "notes", "type": "rich_text", "rich_text": []},
            "Status": {"id": "status", "type": "status", "status": {"name": "Open"}},
        },
    )
    with mock_source([(200, {}, _me()), (200, {}, query)]) as (base_url, _requests):
        configuration = _config(base_url)
        authority = configuration.authority
        installation = _installation(authority)
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        query_resource = notion_selected_data_source_resources_v1(
            installation, authority=authority
        )[0]
        state.register_resource(query_resource, now=NOW)
        worker = NotionGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=NotionDataSourceResourceClientV1(
                configuration,
                _credential(),
                current_authority=lambda: authority,
                sleep=lambda _: None,
            ),
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
            owner_id="notion-property-discovery",
        )

        assert worker.process_one(now=NOW) is not None

    for property_type, property_id in (("relation", "proj%3Aid"), ("rich_text", "notes")):
        resource = query_resource.model_copy(
            update={
                "resource_id": (
                    f"data_source/data-source-atlas/page/row-one/item/{property_type}/{property_id}"
                )
            }
        )
        assert state.cursor(installation, resource).cursor_version == 0
    status = query_resource.model_copy(
        update={"resource_id": "data_source/data-source-atlas/page/row-one/item/status/status"}
    )
    with pytest.raises(AcquisitionStateConflict, match="not registered"):
        state.cursor(installation, status)


def test_governed_worker_custodies_complete_property_item_chain(
    connection_factory,
) -> None:
    first = _property_items_page(
        property_id="proj%3Aid", property_type="relation", next_cursor="opaque-next"
    )
    second = _property_items_page(
        property_id="proj%3Aid", property_type="relation", next_cursor=None
    )
    with mock_source([(200, {}, _me()), (200, {}, first), (200, {}, second)]) as (
        base_url,
        requests,
    ):
        configuration = _config(base_url)
        authority = configuration.authority
        installation = _installation(authority)
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        resource = AcquisitionResourceV1(
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            resource_id=("data_source/data-source-atlas/page/row-one/item/relation/proj%3Aid"),
            lane=AcquisitionLaneV1.LIVE,
        )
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
            owner_id="notion-property-items",
        )

        assert worker.process_one(now=NOW) is not None
        assert worker.process_one(now=NOW + timedelta(microseconds=1)) is not None
        assert worker.process_one(now=NOW + timedelta(microseconds=2)) is None

    assert [path for path, _authorization in requests] == [
        "/v1/users/me",
        "/v1/pages/row-one/properties/proj%3Aid?page_size=2",
        "/v1/pages/row-one/properties/proj%3Aid?page_size=2&start_cursor=opaque-next",
    ]
    messages = tuple(
        RawCaptureMessageV3.model_validate_json(value, strict=True) for value in broker.messages
    )
    assert tuple(message.resource_kind for message in messages) == (
        "notion_data_source_property_items",
        "notion_data_source_property_items",
    )
    assert tuple(objects.read(message.object_key) for message in messages) == (first, second)
    cursor = state.cursor(installation, resource)
    assert cursor.cursor_version == 2
    assert cursor.cursor_value is None
    assert cursor.cycle_complete


@pytest.mark.parametrize(
    "resource_id",
    (
        "data_source/data-source-atlas/page/row-one/item/status/status",
        "data_source/data-source-atlas/page/row-one/item/relation/unencoded/property",
        "data_source/data-source-atlas/page/row-one/item/relation/bad%ZZ",
    ),
)
def test_property_item_resource_identity_fails_closed_before_http(resource_id: str) -> None:
    with mock_source([]) as (base_url, requests):
        authority = _authority()
        client = NotionDataSourceResourceClientV1(
            _config(base_url),
            _credential(),
            current_authority=lambda: authority,
            sleep=lambda _: None,
        )
        resource = AcquisitionResourceV1(
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            resource_id=resource_id,
            lane=AcquisitionLaneV1.LIVE,
        )
        with pytest.raises(NotionAcquisitionError, match="malformed"):
            client.fetch(resource, cursor=None)
    assert requests == []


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
            if not resource.resource_id.endswith("/query"):
                continue
            state.register_resource(resource, now=NOW)
        objects = InMemoryRawObjectStore()
        broker = RecordingRawBroker()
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
        RawCaptureMessageV3.model_validate_json(value, strict=True) for value in broker.messages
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
    assert len(set(broker.partition_keys)) == 1
    assert broker.partition_keys[0] is not None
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
