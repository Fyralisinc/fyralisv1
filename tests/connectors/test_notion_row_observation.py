"""A complete managed row never pretends its uncaptured peers were observed."""

import hashlib
import json

import pytest

from fyralis.connectors.notion.inventory import NotionCaptureWindowChanged
from fyralis.connectors.notion.managed_replay import (
    prepare_managed_notion_row_observation_from_v3_v1,
)
from fyralis.connectors.runtime import deserialize_raw_capture_message
from tests.connectors.test_notion_managed_partial_replay import parent
from tests.connectors.test_notion_v3_data_source_replay import (
    _capture,
    _complete_capture,
    _list,
    _row,
)


def captures():
    original = _complete_capture()
    query = _capture(
        "data_source/data-source-atlas/query",
        "notion_data_source_query",
        _list([_row(), _row("row-two")], next_cursor="query-next"),
        offset=10,
    )
    schema = _capture(
        "data_source/data-source-atlas/schema",
        "notion_data_source_schema",
        json.dumps(
            {
                "object": "data_source",
                "id": "data-source-atlas",
                "properties": {"Name": {"id": "title", "type": "title", "title": {}}},
            }
        ).encode(),
        offset=12,
    )
    return query, original[1], schema, *original[2:]


def prepare(values):
    return prepare_managed_notion_row_observation_from_v3_v1(
        values, authority=parent(), data_source_id="data-source-atlas", row_id="row-one"
    )


def replace(values, offset, transform):
    result = []
    for delivery, raw in values:
        if delivery.offset == offset:
            message = deserialize_raw_capture_message(delivery.message)
            payload = json.loads(raw)
            transform(payload)
            result.append(
                _capture(
                    message.resource_id,
                    message.resource_kind,
                    json.dumps(payload).encode(),
                    offset=offset,
                )
            )
        else:
            result.append((delivery, raw))
    return tuple(result)


def test_complete_row_preserves_actual_complete_membership_without_peer_claims():
    actual = captures()
    prepared = prepare(actual)
    assert prepared.inventory.row_page_ids == ("row-one", "row-two")
    assert prepared.available_row_ids == ("row-one",)
    assert not prepared.unavailable_points and not prepared.unsupported_points
    assert prepared.inventory.query_page_digests[0][2] == hashlib.sha256(actual[0][1]).hexdigest()
    assert prepared.query.opening_row("row-two")[0] == _row("row-two")
    with pytest.raises(ValueError, match="unrelated row"):
        prepared.row_capture("row-two")


@pytest.mark.parametrize("missing_offset", [11, 12, 21, 25, 30])
def test_missing_query_schema_body_property_or_closing_cannot_be_complete(missing_offset):
    with pytest.raises(ValueError):
        prepare(tuple(value for value in captures() if value[0].offset != missing_offset))


def test_foreign_schema_and_property_declarations_remain_hard_failures():
    with pytest.raises(ValueError):
        prepare(replace(captures(), 12, lambda value: value.update(id="foreign-table")))

    def foreign_property(value):
        value["results"][0]["id"] = "foreign-property"

    with pytest.raises(ValueError):
        prepare(replace(captures(), 25, foreign_property))


def test_unfinished_paginated_property_does_not_become_partial_positive():
    def first_page(value):
        value.update(has_more=True, next_cursor="property-next")
        value["property_item"]["next_url"] = "opaque-next"

    with pytest.raises(ValueError):
        prepare(replace(captures(), 25, first_page))


def test_nonmember_or_changed_provider_revision_remains_not_ready():
    with pytest.raises(NotionCaptureWindowChanged):
        prepare(replace(captures(), 10, lambda value: value.update(results=[_row("row-two")])))
    with pytest.raises(NotionCaptureWindowChanged):
        prepare(
            replace(
                captures(),
                30,
                lambda value: value.update(last_edited_time="2026-09-03T00:00:00.000Z"),
            )
        )


def test_raw_digest_and_foreign_authority_remain_hard_failures():
    actual = captures()
    with pytest.raises(ValueError, match="digest"):
        prepare((*actual[:-1], (actual[-1][0], actual[-1][1] + b" ")))
    with pytest.raises(ValueError):
        prepare_managed_notion_row_observation_from_v3_v1(
            actual,
            authority=parent().model_copy(update={"tenant_id": "foreign-tenant"}),
            data_source_id="data-source-atlas",
            row_id="row-one",
        )


def test_unobserved_peer_cannot_hide_malformed_or_foreign_membership_metadata():
    def foreign_parent(value):
        value["results"][1]["parent"]["data_source_id"] = "foreign-table"

    with pytest.raises(ValueError):
        prepare(replace(captures(), 10, foreign_parent))

    def malformed_peer(value):
        value["results"][1]["archived"] = "false"

    with pytest.raises(ValueError):
        prepare(replace(captures(), 10, malformed_peer))
