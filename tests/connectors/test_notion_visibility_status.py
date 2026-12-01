"""Only approved resource requests can attest an UNKNOWN access observation."""

import pytest

from fyralis.connectors.notion.client import NotionAcquisitionError
from fyralis.connectors.notion.governed import (
    NotionDataSourceResourceClientV1,
    NotionResourceClientV1,
    notion_selected_data_source_resources_v1,
    notion_selected_page_resources_v1,
)
from fyralis.connectors.notion.visibility import NotionResourceAccessUnknown
from tests.connectors.test_notion_data_source_acquisition import (
    _config as table_config,
)
from tests.connectors.test_notion_data_source_acquisition import (
    _credential,
)
from tests.connectors.test_notion_data_source_acquisition import (
    _installation as table_installation,
)
from tests.connectors.test_notion_governed_acquisition import (
    _config as page_config,
)
from tests.connectors.test_notion_governed_acquisition import (
    _fixture,
)
from tests.connectors.test_notion_governed_acquisition import (
    _installation as page_installation,
)
from tests.connectors.test_source_http import mock_source


@pytest.mark.parametrize("family", ["page", "data_source", "data_source_schema"])
@pytest.mark.parametrize("status", [403, 404])
def test_resource_only_unknown_has_exact_scope_while_identity_failures_are_hard(family, status):
    for identity_failure in (True, False):
        responses = [(status, {}, b'{"private":"never use provider error body"}')]
        if not identity_failure:
            responses.insert(0, (200, {}, _fixture("me.json")))
        with mock_source(responses) as (origin, requests):
            config = (page_config if family == "page" else table_config)(origin)
            authority = config.authority
            if family == "page":
                client = NotionResourceClientV1(
                    config, _credential(), current_authority=lambda authority=authority: authority
                )
                resource = next(
                    item
                    for item in notion_selected_page_resources_v1(
                        page_installation(authority), authority=authority
                    )
                    if item.resource_id.endswith("/metadata")
                )
            else:
                client = NotionDataSourceResourceClientV1(
                    config, _credential(), current_authority=lambda authority=authority: authority
                )
                resource = next(
                    item
                    for item in notion_selected_data_source_resources_v1(
                        table_installation(authority), authority=authority
                    )
                    if item.resource_id.endswith(
                        "/schema" if family == "data_source_schema" else "/query"
                    )
                )
            with pytest.raises(NotionAcquisitionError) as caught:
                client.fetch(resource, cursor=None)
            if identity_failure:
                assert not isinstance(caught.value, NotionResourceAccessUnknown)
                assert len(requests) == 1
            else:
                assert isinstance(caught.value, NotionResourceAccessUnknown)
                assert caught.value.resource_id == resource.resource_id
                assert caught.value.status_code == status
                assert len(requests) == 2
            assert "private" not in str(caught.value)


def test_exact_requested_row_parent_move_is_typed_200_custody_but_malformed_ids_still_fail():
    import json

    from fyralis.connectors.runtime import AcquisitionLaneV1, AcquisitionResourceV1
    from tests.connectors.test_notion_v3_data_source_replay import _row

    for mutation, valid_point in (
        ({"parent": {"type": "data_source_id", "data_source_id": "foreign-table"}}, True),
        ({"id": "different-row"}, False),
        ({"parent": {"type": "unrecognized"}}, False),
    ):
        body = json.dumps(dict(_row(), **mutation)).encode()
        with mock_source([(200, {}, _fixture("me.json")), (200, {}, body)]) as (origin, requests):
            config = table_config(origin)
            authority = config.authority
            resource = AcquisitionResourceV1(
                tenant_id=authority.tenant_id,
                source_instance_id=authority.source_instance_id,
                connector_installation_id=authority.connector_installation_id,
                installation_generation=authority.installation_generation,
                resource_id="data_source/data-source-atlas/page/row-one/metadata",
                lane=AcquisitionLaneV1.LIVE,
            )
            client = NotionDataSourceResourceClientV1(
                config, _credential(), current_authority=lambda authority=authority: authority
            )
            if valid_point:
                point = client.fetch(resource, cursor=None)
                assert point.resource_kind == "notion_data_source_parent_observation"
                assert point.raw_response == body
            else:
                with pytest.raises(NotionAcquisitionError):
                    client.fetch(resource, cursor=None)
            assert len(requests) == 2
