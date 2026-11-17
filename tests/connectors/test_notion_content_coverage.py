"""Coverage exclusions are finite, actionable and never mask malformed enclosing content."""

import pytest

from fyralis.connectors.notion.coverage import (
    NotionUnsupportedCoverage,
    validate_notion_property_declarations_v1,
    validate_notion_row_property_coverage_v1,
)
from fyralis.connectors.notion_documents import _render_block, _stable_row_properties


@pytest.mark.parametrize("kind", ["button", "place"])
def test_known_schema_coverage_is_typed_and_correctable(kind):
    with pytest.raises(NotionUnsupportedCoverage) as error:
        validate_notion_property_declarations_v1({"Column": {"id": "col", "type": kind, kind: {}}})
    assert error.value.surface == "property" and error.value.provider_type == kind
    assert error.value.remediation
    validate_notion_property_declarations_v1(
        {"Column": {"id": "col", "type": "title", "title": {}}}
    )


@pytest.mark.parametrize(
    "properties",
    [
        {"Column": {"id": "x", "type": "relation", "relation": 123}},
        {"Column": {"id": "x", "type": "future", "future": {}}},
        {"A": {"id": "x", "type": "relation", "relation": {}}, "B": {"type": "title", "title": {}}},
    ],
)
def test_malformed_or_unknown_schema_remains_hard(properties):
    with pytest.raises(ValueError) as error:
        validate_notion_property_declarations_v1(properties)
    assert not isinstance(error.value, NotionUnsupportedCoverage)


@pytest.mark.parametrize(
    "block",
    [
        {"id": "b", "type": "equation", "equation": {"expression": 123}},
        {"id": "b", "type": "image", "image": {"type": "external", "external": {}}},
        {"id": "b", "type": "future", "future": {}},
    ],
)
def test_malformed_or_unknown_block_remains_hard(block):
    with pytest.raises(ValueError) as error:
        _render_block(block, parent_id=None, locator="notion://synthetic")
    assert not isinstance(error.value, NotionUnsupportedCoverage)


def test_known_block_coverage_is_typed_and_supported_correction_renders():
    with pytest.raises(NotionUnsupportedCoverage):
        _render_block(
            {"id": "b", "type": "unsupported", "unsupported": {}},
            parent_id=None,
            locator="notion://synthetic",
        )
    assert (
        _render_block(
            {"id": "b", "type": "paragraph", "paragraph": {"rich_text": [{"plain_text": "x=1"}]}},
            parent_id=None,
            locator="notion://synthetic",
        ).text
        == "x=1"
    )


def test_unsupported_property_does_not_mask_malformed_supported_property_after_it():
    class MalformedCapture:
        def property_value(self, property_id, kind):
            return [{"plain_text": 123}]

    row = {
        "properties": {
            "A": {
                "id": "calc",
                "type": "formula",
                "formula": {"type": "unsupported", "unsupported": {}},
            },
            "Z": {"id": "title", "type": "title", "title": []},
        }
    }
    with pytest.raises(ValueError) as error:
        _stable_row_properties(row, property_capture=MalformedCapture())
    assert not isinstance(error.value, NotionUnsupportedCoverage)


def test_malformed_row_unsupported_envelope_is_not_coverage():
    with pytest.raises(ValueError) as error:
        validate_notion_row_property_coverage_v1(
            {"Column": {"id": "x", "type": "formula", "formula": 123}}
        )
    assert not isinstance(error.value, NotionUnsupportedCoverage)


def test_empty_managed_table_reports_unsupported_schema_without_claiming_row_capture():
    import json

    from fyralis.connectors.notion.managed_replay import (
        prepare_managed_notion_data_source_capture_from_v3_v2,
    )
    from tests.connectors.test_notion_managed_partial_replay import parent
    from tests.connectors.test_notion_v3_data_source_replay import _capture, _list

    prepared = prepare_managed_notion_data_source_capture_from_v3_v2(
        (
            _capture(
                "data_source/data-source-atlas/schema",
                "notion_data_source_schema",
                json.dumps(
                    {
                        "object": "data_source",
                        "id": "data-source-atlas",
                        "properties": {"Button": {"id": "button", "type": "button", "button": {}}},
                    }
                ).encode(),
                offset=9,
            ),
            _capture(
                "data_source/data-source-atlas/query",
                "notion_data_source_query",
                _list([]),
                offset=10,
            ),
        ),
        authority=parent(),
        data_source_id="data-source-atlas",
    )
    assert prepared.inventory.row_page_ids == prepared.available_row_ids == ()
    assert [error.provider_type for error in prepared.schema_coverage] == ["button"]


def test_unsupported_block_does_not_mask_later_malformed_supported_block():
    import hashlib
    import json

    from fyralis.connectors.notion.governed import NotionResourcePageV1
    from fyralis.connectors.notion_documents import _document_blocks

    raw = json.dumps(
        {
            "object": "list",
            "results": [
                {
                    "id": "a",
                    "type": "equation",
                    "equation": {"expression": "x=1"},
                    "has_children": False,
                },
                {
                    "id": "b",
                    "type": "paragraph",
                    "paragraph": {"rich_text": 123},
                    "has_children": False,
                },
            ],
        }
    ).encode()
    page = NotionResourcePageV1(
        installation_generation=1,
        resource_kind="notion_block_children",
        resource_id="page/page-one/depth/1/block/page-one",
        request_cursor=None,
        next_cursor=None,
        complete=True,
        raw_response=raw,
        raw_digest=hashlib.sha256(raw).hexdigest(),
    )
    with pytest.raises(ValueError) as error:
        _document_blocks(
            "page-one",
            (page,),
            locator="notion://synthetic",
            attachment_inventory=None,
            attachment_pages=(),
        )
    assert not isinstance(error.value, NotionUnsupportedCoverage)
