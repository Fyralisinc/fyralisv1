"""Official bot response without workspace_id binds only to verified OAuth metadata."""

import json
from dataclasses import replace
from functools import partial

import pytest
from pydantic import SecretStr

from fyralis.connectors.http import SourceHttpLimitsV1, SourceRuntimeCredentialV1
from fyralis.connectors.notion import (
    NotionAcquisitionError,
    NotionClientV1,
    NotionDataSourceResourceClientV1,
    NotionDiscoveryClientV1,
    NotionDiscoveryConfigV1,
    NotionResourceClientV1,
    notion_selected_data_source_resources_v1,
    notion_selected_page_resources_v1,
)
from tests.app.test_source_onboarding_slack_notion_native import _notion
from tests.connectors.test_notion_data_source_acquisition import _config as data_config
from tests.connectors.test_notion_data_source_acquisition import _installation as data_installation
from tests.connectors.test_notion_governed_acquisition import _config as page_config
from tests.connectors.test_notion_governed_acquisition import _installation as page_installation
from tests.connectors.test_source_http import mock_source


@pytest.mark.parametrize("producer", ["discovery", "legacy", "page", "data-source"])
@pytest.mark.parametrize("fault", [None, "bot", "workspace", "legacy-name-only"])
def test_every_notion_identity_producer_binds_oauth_bot_before_content(producer, fault):
    identity = {
        "object": "user",
        "type": "bot",
        "id": "bot-reviewed",
        "bot": {"owner": {"type": "user"}, "workspace_name": "notion-workspace-synthetic"},
    }
    if fault == "bot":
        identity["id"] = "bot-foreign"
    elif fault == "workspace":
        identity["bot"]["workspace_id"] = "workspace-foreign"
    responses = [(200, {}, json.dumps(identity).encode())]
    if fault is None:
        if producer in {"discovery", "data-source"}:
            responses.append((200, {}, b'{"results":[],"has_more":false,"next_cursor":null}'))
        else:
            responses.append((200, {}, b'{"id":"page-root","object":"page"}'))
            if producer == "legacy":
                responses.append((200, {}, b'{"results":[],"has_more":false,"next_cursor":null}'))
    bot_id = None if fault == "legacy-name-only" else "bot-reviewed"
    credential = SourceRuntimeCredentialV1(secret=SecretStr("synthetic-access"))
    with mock_source(responses) as (origin, requests):
        if producer == "discovery":
            client = NotionDiscoveryClientV1(
                NotionDiscoveryConfigV1(
                    base_url=origin,
                    notion_version="2022-06-28",
                    http_limits=SourceHttpLimitsV1(),
                    expected_workspace_id="notion-workspace-synthetic",
                    authorized_bot_id=bot_id,
                ),
                credential,
            )
            run = client.discover
        elif producer == "legacy":
            client = NotionClientV1(
                _notion(origin).model_copy(update={"authorized_bot_id": bot_id}), credential
            )
            run = partial(client.probe_disabled_selection, item_limit=1)
        elif producer == "page":
            config = replace(page_config(origin), expected_bot_id=bot_id)
            client = NotionResourceClientV1(
                config, credential, current_authority=lambda: config.authority
            )
            resource = notion_selected_page_resources_v1(
                page_installation(config.authority), authority=config.authority
            )[0]
            run = partial(client.fetch, resource, cursor=None)
        else:
            config = replace(data_config(origin), expected_bot_id=bot_id)
            client = NotionDataSourceResourceClientV1(
                config, credential, current_authority=lambda: config.authority
            )
            resources = notion_selected_data_source_resources_v1(
                data_installation(config.authority), authority=config.authority
            )
            resource = next(item for item in resources if item.resource_id.endswith("/query"))
            run = partial(client.fetch, resource, cursor=None)
        if fault is None:
            result = run()
            if producer == "discovery":
                assert result.workspace_identity == "notion-workspace-synthetic"
                assert result.authorized_bot_id == "bot-reviewed"
        else:
            with pytest.raises(NotionAcquisitionError):
                run()
    assert (
        len(requests) == (3 if producer == "legacy" else 2) if fault is None else len(requests) == 1
    )
