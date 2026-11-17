"""Historical child registrations never substitute for current captured parents."""

import json
from datetime import timedelta
from hashlib import sha256
from types import SimpleNamespace

import pytest

from fyralis.connectors.notion.client import NotionAcquisitionError
from fyralis.connectors.notion.governed import NotionGovernedAcquisitionWorker, _page
from fyralis.connectors.runtime import (
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawCaptureCommandV3,
    capture_raw_page_v3,
)
from tests.connectors.test_notion_governed_acquisition import NOW, _config, _installation


def test_current_nested_block_and_hosted_attachment_removal_preserve_parent_raw():
    installation = _installation(_config("http://127.0.0.1:1234").authority)
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    resources, cycles = {}, {}

    def resource(identity):
        result = AcquisitionResourceV1(
            tenant_id=installation.tenant_id,
            source_instance_id=installation.source_instance_id,
            connector_installation_id=installation.connector_installation_id,
            installation_generation=installation.installation_generation,
            resource_id=identity,
            lane=AcquisitionLaneV1.LIVE,
        )
        resources[identity] = result
        return result

    def capture(parent, payload, *, when=NOW):
        raw = json.dumps(payload, sort_keys=True).encode()
        command = RawCaptureCommandV3(
            tenant_id=installation.tenant_id,
            source_instance_id=installation.source_instance_id,
            connector_installation_id=installation.connector_installation_id,
            installation_generation=installation.installation_generation,
            capture_id=sha256(
                parent.resource_id.encode() + raw + when.isoformat().encode()
            ).hexdigest()[:32],
            captured_at=when,
            ingress_kind="notion_poll",
            resource_kind="notion_block_children",
            resource_id=parent.resource_id,
            stream_name="fyralis.v1.raw.notion",
        )
        receipt = capture_raw_page_v3(
            command,
            _page(
                installation.installation_generation,
                command.resource_kind,
                parent.resource_id,
                None,
                None,
                True,
                raw,
            ),
            objects=objects,
            broker=broker,
        )
        cycles[parent.resource_id] = (
            SimpleNamespace(receipt=receipt, page_digest=receipt.page_digest),
        )

    state = SimpleNamespace(
        registered_resource=lambda _installation, resource_id, lane: resources.get(resource_id),
        completed_cycle_attempts=lambda _installation, parent: cycles[parent.resource_id],
        registered_resources=lambda _installation: tuple(resources.values()),
    )
    worker = NotionGovernedAcquisitionWorker(
        state=state,
        installation=installation,
        client=SimpleNamespace(max_pages=10),
        objects=objects,
        broker=broker,
        owner_id="inventory",
    )
    parent = resource("page/page-root/depth/1/block/page-root")
    nested = resource("page/page-root/depth/2/block/nested")
    attachment = resource("page/page-root/attachment/attachment")
    hosted = {"id": "attachment", "type": "file", "has_children": False, "file": {"type": "file"}}
    nested_block = {"id": "nested", "type": "toggle", "has_children": True}
    capture(parent, {"results": [hosted, nested_block]})
    assert worker._current_child(nested)
    assert worker._current_child(attachment)
    original_keys = set(objects._objects)
    capture(parent, {"results": [dict(hosted, file={"type": "external"})]})
    assert not worker._current_child(nested)
    assert not worker._current_child(attachment)
    assert original_keys <= set(objects._objects)
    capture(parent, {"results": [dict(hosted, file={"type": "file_upload"})]})
    assert not worker._current_child(attachment)
    capture(parent, {"results": [dict(hosted, file={"type": "unknown"})]})
    with pytest.raises(NotionAcquisitionError):
        worker._current_child(attachment)

    query = resource("data_source/ds/query")
    metadata = resource("data_source/ds/page/row/metadata")
    property_child = resource("data_source/ds/page/row/item/relation/rel")
    capture(metadata, {"id": "row", "properties": {}}, when=NOW)
    capture(
        query,
        {
            "results": [
                {
                    "id": "row",
                    "properties": {"Relation": {"type": "relation", "id": "rel", "relation": []}},
                }
            ]
        },
        when=NOW + timedelta(minutes=5),
    )
    assert worker._current_child(property_child)
    capture(query, {"results": [{"id": "row", "properties": {}}]}, when=NOW + timedelta(minutes=10))
    assert not worker._current_child(property_child)

    changed_type = resource("data_source/ds/page/row/item/people/rel")
    capture(
        query,
        {
            "results": [
                {
                    "id": "row",
                    "properties": {"People": {"type": "people", "id": "rel", "people": []}},
                }
            ]
        },
        when=NOW + timedelta(minutes=15),
    )
    assert not worker._current_child(property_child)
    assert worker._current_child(changed_type)
