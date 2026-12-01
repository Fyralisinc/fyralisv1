"""Original query membership survives selective UNKNOWN row handling."""

import json

import pytest

from fyralis.connectors.notion.inventory import NotionCaptureWindowChanged
from fyralis.connectors.notion.managed_replay import (
    prepare_managed_notion_data_source_capture_from_v3_v2,
)
from fyralis.connectors.notion.managed_types import ManagedNotionAuthorityV2
from fyralis.connectors.notion.replay import prepare_notion_data_source_capture_from_v3
from fyralis.connectors.notion.visibility import NotionAccessObservationV1
from tests.connectors.test_notion_v3_data_source_replay import (
    AUTHORITY,
    _capture,
    _list,
    _property_list,
    _row,
)


def parent():
    return ManagedNotionAuthorityV2(
        **{
            key: getattr(AUTHORITY, key)
            for key in (
                "enabled",
                "tenant_id",
                "source_instance_id",
                "connector_installation_id",
                "installation_generation",
                "workspace_id",
                "selected_data_sources",
            )
        },
        maximum_rows_per_data_source=20,
    )


def captures():
    metadata = "data_source/data-source-atlas/page/row-one/metadata"
    fact = NotionAccessObservationV1(
        status_code=404,
        resource_id=metadata,
        requested_resource_kind="notion_data_source_page_metadata",
    )
    return (
        _capture(
            "data_source/data-source-atlas/query",
            "notion_data_source_query",
            _list([_row(), _row("row-two")]),
            offset=10,
        ),
        _capture(
            metadata,
            "notion_resource_access_observation",
            fact.model_dump_json().encode(),
            offset=11,
        ),
        _capture(
            "data_source/data-source-atlas/page/row-two/depth/1/block/row-two",
            "notion_data_source_block_children",
            _list([]),
            offset=12,
        ),
        _capture(
            "data_source/data-source-atlas/page/row-two/item/title/title",
            "notion_data_source_property_items",
            _property_list(text="Ship Atlas"),
            offset=13,
        ),
        _capture(
            "data_source/data-source-atlas/page/row-two/metadata",
            "notion_data_source_page_metadata",
            json.dumps(_row("row-two")).encode(),
            offset=14,
        ),
    )


def test_managed_partial_coverage_keeps_original_query_and_only_verified_positive_row():
    prepared = prepare_managed_notion_data_source_capture_from_v3_v2(
        captures(), authority=parent(), data_source_id="data-source-atlas"
    )
    assert prepared.inventory.row_page_ids == ("row-one", "row-two")
    assert prepared.available_row_ids == ("row-two",)
    assert [point.row_id for point in prepared.unavailable_points] == ["row-one"]
    with pytest.raises(ValueError, match="lacks complete positive"):
        prepared.row_capture("row-one")
    assert prepared.row_capture("row-two").property_capture is not None
    with pytest.raises(ValueError, match="unsupported resource"):
        prepare_notion_data_source_capture_from_v3(
            captures(), authority=AUTHORITY, data_source_id="data-source-atlas"
        )


def test_absent_old_child_is_validated_before_exclusion_and_unknown_scope_is_not_ready():
    body = _row("row-old")
    old = _capture(
        "data_source/data-source-atlas/page/row-old/metadata",
        "notion_data_source_page_metadata",
        json.dumps(body).encode(),
        offset=15,
    )
    prepared = prepare_managed_notion_data_source_capture_from_v3_v2(
        (*captures(), old), authority=parent(), data_source_id="data-source-atlas"
    )
    assert prepared.inventory.row_page_ids == (
        "row-one",
        "row-two",
    ) and prepared.available_row_ids == ("row-two",)
    body["parent"] = {"type": "data_source_id", "data_source_id": "foreign-table"}
    malformed = _capture(
        "data_source/data-source-atlas/page/row-old/metadata",
        "notion_data_source_page_metadata",
        json.dumps(body).encode(),
        offset=15,
    )
    with pytest.raises(ValueError, match="identity or parent"):
        prepare_managed_notion_data_source_capture_from_v3_v2(
            (*captures(), malformed), authority=parent(), data_source_id="data-source-atlas"
        )
    query = "data_source/data-source-atlas/query"
    fact = NotionAccessObservationV1(
        status_code=403, resource_id=query, requested_resource_kind="notion_data_source_query"
    )
    scope = _capture(
        query, "notion_resource_access_observation", fact.model_dump_json().encode(), offset=15
    )
    with pytest.raises(NotionCaptureWindowChanged):
        prepare_managed_notion_data_source_capture_from_v3_v2(
            (*captures(), scope), authority=parent(), data_source_id="data-source-atlas"
        )


def test_managed_query_cannot_exceed_reviewed_bound_or_claim_incomplete_inventory():
    with pytest.raises(ValueError, match="reviewed row bound"):
        prepare_managed_notion_data_source_capture_from_v3_v2(
            captures(),
            authority=parent().model_copy(update={"maximum_rows_per_data_source": 1}),
            data_source_id="data-source-atlas",
        )
    incomplete = (
        _capture(
            "data_source/data-source-atlas/query",
            "notion_data_source_query",
            _list([_row()], next_cursor="more"),
            offset=10,
        ),
        *captures()[1:],
    )
    with pytest.raises(ValueError):
        prepare_managed_notion_data_source_capture_from_v3_v2(
            incomplete, authority=parent(), data_source_id="data-source-atlas"
        )
