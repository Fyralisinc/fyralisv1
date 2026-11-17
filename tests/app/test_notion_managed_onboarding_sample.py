"""Mixed sample uses actual raw requests and renderers; complete capture is never fabricated."""

import json
from pathlib import Path

import pytest
from pydantic import SecretStr

from fyralis.app.notion_configuration import read_notion_configuration_v1
from fyralis.app.source_onboarding import (
    NotionSelectionValidationError,
    TrialOnboardingError,
    build_managed_notion_configuration_v2,
    write_private_contract,
)
from fyralis.app.source_onboarding_notion_canary import (
    capture_notion_onboarding_canary_v2,
    validate_notion_canary_review_v2,
)
from fyralis.app.source_onboarding_slack_notion_native import (
    SlackNotionNativeOnboardingOperationsV1,
)
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.notion.types import (
    NotionDiscoveredDataSourceV1,
    NotionDiscoveredPageV1,
    NotionDiscoveryResultV1,
)
from fyralis.connectors.runtime import TrialFileCustody
from tests.connectors.test_source_http import mock_source

ME = {"object": "user", "type": "bot", "id": "bot-a", "bot": {"workspace_id": "workspace-a"}}


def inventory(tables=6):
    return NotionDiscoveryResultV1(
        workspace_identity="workspace-a",
        workspace_name="Company",
        authorized_bot_id="bot-a",
        pages=(
            NotionDiscoveredPageV1(
                page_id="page-a", display_name="Work page", url="https://notion.so/page-a"
            ),
            NotionDiscoveredPageV1(
                page_id="row-a",
                display_name="Row work",
                url="https://notion.so/row-a",
                parent_data_source_id="ds-0",
                database_id="database-a",
            ),
        ),
        data_sources=tuple(
            NotionDiscoveredDataSourceV1(
                data_source_id=f"ds-{index}",
                database_id="database-a",
                database_display_name="Projects",
                display_name=f"Table {index}",
            )
            for index in range(tables)
        ),
    )


def config(origin, *, scopes=None, labels=None):
    scopes = frozenset(
        scopes
        if scopes is not None
        else ["page:page-a", *[f"data_source:ds-{i}" for i in range(6)]]
    )
    return build_managed_notion_configuration_v2(
        inventory(),
        selected_resource_ids=scopes,
        resource_compartments={key: frozenset() for key in scopes} if labels is None else labels,
        tenant_id="tenant-sample",
        source_instance_id="trial-notion-workspace-a",
        connector_installation_id="trial-notion-workspace-a",
        installation_generation=5,
        credential_variable_name="NOTION_TOKEN",
        base_url=origin,
    )


def metadata(identifier="page-a", parent=None):
    return {
        "object": "page",
        "id": identifier,
        "created_time": "2026-01-01T00:00:00Z",
        "last_edited_time": "2026-11-15T01:02:03Z",
        "archived": False,
        "in_trash": False,
        "parent": parent or {"type": "workspace", "workspace": True},
        "properties": {
            "Name": {
                "id": "title",
                "type": "title",
                "title": [{"plain_text": "Actual properties-only task"}],
            }
        },
    }


def blocks(values=None):
    return {"object": "list", "results": values or [], "has_more": False, "next_cursor": None}


def values(*, bad=False):
    paragraph = {
        "id": "body-a",
        "type": "paragraph",
        "has_children": False,
        "paragraph": {"rich_text": "invalid" if bad else [{"plain_text": "Real page work"}]},
    }
    row = metadata("row-a", {"type": "data_source_id", "data_source_id": "ds-0"})
    return [
        ME,
        metadata(),
        blocks([paragraph]),
        {
            "object": "data_source",
            "id": "ds-0",
            "properties": {"Name": {"id": "title", "type": "title", "title": {}}},
        },
        blocks([row]),
        blocks(),
    ]


def responses(values):
    return [(200, {}, json.dumps(value).encode()) for value in values]


def test_managed_selection_has_no_new_limit_and_rejects_missing_labels_and_overlap():
    value = config("https://api.notion.com")
    assert len(value.scope_ids) == 7 and value.notion_version == "2025-09-03"
    with pytest.raises(NotionSelectionValidationError) as failure:
        config("https://api.notion.com", scopes={"page:page-a"}, labels={})
    assert set(failure.value.resource_errors) == {"page:page-a"}
    with pytest.raises(NotionSelectionValidationError) as failure:
        config("https://api.notion.com", scopes={"page:row-a", "data_source:ds-0"})
    assert "included" in failure.value.resource_errors["page:row-a"]
    assert config("https://api.notion.com", scopes={"data_source:ds-0"}).scope_ids == (
        "data_source:ds-0",
    )


def test_mixed_sample_reports_two_of_seven_properties_only_row_and_sealed_restart(tmp_path):
    with mock_source(responses(values())) as (origin, requests):
        configuration = config(origin)
        disabled = tmp_path / "disabled" / "notion-installation.json"
        write_private_contract(disabled, configuration)
        operations = SlackNotionNativeOnboardingOperationsV1(
            resolve_secret=lambda _: SecretStr("fake-token"),
            activation_directory=tmp_path / "active",
        )
        assert operations.run_bounded_canary("notion", disabled, 2) == 2
        review = validate_notion_canary_review_v2(disabled, configuration, expected_count=2)
        assert len(review.sampled_scope_ids) == 2 and review.selected_count == 7
        assert review.sampled_row_count == 1 and review.sampled_page_block_count == 1
        assert review.rendered_body_block_count == review.captured_body_block_count == 1
        assert review.full_capture is False and review.partial_properties is True
        assert review.metadata_only_row_count == 0
        assert len(requests) == 6
        assert not any("ds-1" in path for path, _ in requests)
        replay = capture_notion_onboarding_canary_v2(
            configuration=configuration,
            credential=SourceRuntimeCredentialV1(secret=SecretStr("unused")),
            root=Path(review.capture_root),
            current_configuration=lambda: configuration,
            item_limit=2,
        )
        assert replay == review and len(requests) == 6
        operations.validate_canary_review("notion", disabled, 5, "workspace-a", 2)
        operations.activate_installation("notion", disabled, 5, "workspace-a")
        assert read_notion_configuration_v1(
            tmp_path / "active" / "notion-installation.json"
        ).enabled
        restarted = SlackNotionNativeOnboardingOperationsV1(
            resolve_secret=lambda _: SecretStr("unused"), activation_directory=tmp_path / "active"
        )
        restarted.validate_active_installation("notion", disabled, 5, "workspace-a")
        assert len(requests) == 6


def test_empty_table_returns_zero_work_without_row_or_fake_inventory(tmp_path):
    with mock_source(
        responses([ME, {"object": "data_source", "id": "ds-0", "properties": {}}, blocks()])
    ) as (origin, requests):
        configuration = config(origin, scopes={"data_source:ds-0", "data_source:ds-1"})
        root = tmp_path / "notion-canary-g5-empty"
        review = capture_notion_onboarding_canary_v2(
            configuration=configuration,
            credential=SourceRuntimeCredentialV1(secret=SecretStr("fake-token")),
            root=root,
            current_configuration=lambda: configuration,
            item_limit=1,
        )
    assert review.sampled_work_count == review.sampled_row_count == 0
    assert review.empty_data_source_ids == ("ds-0",) and len(review.sampled_scope_ids) == 1
    assert review.selected_count == 2 and len(requests) == 3
    assert TrialFileCustody(root).verify_sealed().source_type == "notion"


@pytest.mark.parametrize("fault", ("pointer", "review", "raw", "config", "authority"))
def test_stale_or_tampered_review_cannot_approve_or_activate_then_fresh_sample_corrects(
    tmp_path, fault
):
    with mock_source(responses([*values(), *values()])) as (origin, requests):
        configuration = config(origin)
        disabled = tmp_path / "disabled" / "notion-installation.json"
        write_private_contract(disabled, configuration)
        original_disabled = disabled.read_bytes()
        operations = SlackNotionNativeOnboardingOperationsV1(
            resolve_secret=lambda _: SecretStr("fake-token"),
            activation_directory=tmp_path / "active",
        )
        assert operations.run_bounded_canary("notion", disabled, 2) == 2
        review = validate_notion_canary_review_v2(disabled, configuration)
        root = Path(review.capture_root)
        if fault == "pointer":
            (disabled.parent / "notion-canary-review-v2.json").write_text(
                '{"schema_version":"notion-canary-review-pointer-v2","capture_directory":"../outside","review_digest":"'
                + "a" * 64
                + '"}'
            )
        elif fault == "review":
            (root / "review-v2.json").write_text(
                (root / "review-v2.json")
                .read_text()
                .replace('"sampled_work_count":2', '"sampled_work_count":1')
            )
        elif fault == "raw":
            raw = next(root.glob("raw/*.json"))
            raw.write_bytes(b"{}")
        elif fault == "authority":
            (root / "authority.json").unlink()
        else:
            changed = configuration.model_copy(
                update={"selected_data_sources": configuration.selected_data_sources[:1]}
            )
            disabled.write_text(changed.model_dump_json())
        with pytest.raises(TrialOnboardingError):
            operations.validate_canary_review("notion", disabled, 5, "workspace-a", 2)
        with pytest.raises(TrialOnboardingError):
            operations.activate_installation("notion", disabled, 5, "workspace-a")
        assert not (tmp_path / "active" / "notion-installation.json").exists()
        if fault == "authority":
            assert not (root / "authority.json").exists()
        disabled.write_bytes(original_disabled)
        assert operations.run_bounded_canary("notion", disabled, 2) == 2
        assert len(tuple(disabled.parent.glob("notion-canary-g5-*"))) == 2
        operations.activate_installation("notion", disabled, 5, "workspace-a")
        assert len(requests) == 12


@pytest.mark.parametrize("incomplete", [False, True])
def test_discovery_failure_is_actionable_and_retained_grant_refresh_corrects(incomplete):
    from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
    from fyralis.app.source_onboarding_slack_notion_http import SlackNotionSourceOnboardingHttpApp
    from fyralis.connectors.notion.client import NotionAcquisitionError
    from fyralis.connectors.notion.discovery import NotionDiscoveryIncompleteError
    from tests.app.test_source_onboarding_slack_notion_http import StubService, _bridge

    service = StubService()
    bridge = _bridge(service)
    bridge.complete_oauth("notion", installation_generation=7, state="state", code="code")
    bridge.verify_authority("notion", installation_generation=7)
    original = service.verify_authority

    def fail(*args):
        error = NotionDiscoveryIncompleteError if incomplete else NotionAcquisitionError
        raise error("DO-NOT-RENDER-provider-bytes")

    service.verify_authority = fail
    app = SlackNotionSourceOnboardingHttpApp(
        bridge, provider="notion", installation_generation=7, origin="https://fyralis.example"
    )

    def refresh():
        return app.handle(
            "POST",
            "/refresh-discovery",
            {
                "origin": "https://fyralis.example",
                "content-type": "application/x-www-form-urlencoded",
            },
            b"csrf_token=csrf&generation=7",
            csrf_token="csrf",
        )

    denied = refresh()
    assert denied.status == 400 and b"retained grant" in denied.body
    assert b"DO-NOT-RENDER" not in denied.body
    assert bridge.lifecycle("notion").snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED
    if incomplete:
        assert b"No partial inventory was adopted" in denied.body
    service.verify_authority = original
    assert refresh().status == 303
    assert service.calls.count(("complete", "notion", "state", "code")) == 1
