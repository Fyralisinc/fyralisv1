"""Three-operation Notion work preview is sealed, bounded and never published."""

import json

import pytest
from pydantic import SecretStr

from fyralis.app.source_onboarding import TrialOnboardingError, write_private_contract
from fyralis.app.source_onboarding_notion_canary import capture_notion_onboarding_canary_v1
from fyralis.app.source_onboarding_slack_notion_native import (
    SlackNotionNativeOnboardingOperationsV1,
)
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.notion import NotionAcquisitionError, NotionTrustedPageV1
from fyralis.connectors.runtime import TrialCustodyError, TrialFileCustody
from fyralis.foundation import AccessLabel
from tests.app.test_source_onboarding_slack_notion_native import _notion
from tests.connectors.test_source_http import mock_source


def config(origin):
    value = _notion(origin)
    return value.model_copy(
        update={
            "selected_pages": (
                NotionTrustedPageV1(
                    page_id="page-root",
                    display_name="Reviewed page",
                    access=AccessLabel(
                        tenant_id=value.tenant_id,
                        required_compartments=frozenset({"team:engineering"}),
                    ),
                ),
            )
        }
    )


def payloads(*, bad=False):
    return [
        {"bot": {"workspace_id": "notion-workspace-synthetic"}},
        {
            "id": "page-root",
            "created_time": "2026-01-01T00:00:00Z",
            "last_edited_time": "2026-01-02T00:00:00Z",
            "properties": {},
        },
        {
            "results": [
                {
                    "id": "block-one",
                    "type": "paragraph",
                    "has_children": False,
                    "paragraph": {
                        "rich_text": "malformed" if bad else [{"plain_text": "Real bounded work"}]
                    },
                }
            ],
            "has_more": False,
            "next_cursor": None,
        },
    ]


def responses(values):
    return [(200, {}, json.dumps(value).encode()) for value in values]


def test_native_bad_sample_feedback_then_fresh_same_scope_correction_and_activation(tmp_path):
    with mock_source(responses([*payloads(bad=True), *payloads()])) as (origin, requests):
        configuration = config(origin)
        disabled = tmp_path / "disabled" / "notion-installation.json"
        write_private_contract(disabled, configuration)
        operations = SlackNotionNativeOnboardingOperationsV1(
            resolve_secret=lambda _: SecretStr("synthetic-token"),
            activation_directory=tmp_path / "active",
        )
        with pytest.raises(TrialOnboardingError, match="safely"):
            operations.run_bounded_canary("notion", disabled, 1)
        assert operations._read(disabled, type(configuration)).enabled is False
        failed = tuple(disabled.parent.glob("notion-canary-g7-*"))
        assert len(failed) == 1 and not TrialFileCustody(failed[0]).is_sealed()
        assert operations.run_bounded_canary("notion", disabled, 1) == 1
        roots = tuple(disabled.parent.glob("notion-canary-g7-*"))
        assert len(roots) == 2
        sealed = next(root for root in roots if TrialFileCustody(root).is_sealed())
        assert TrialFileCustody(sealed).verify_sealed().source_type == "notion"
        operations.activate_installation(
            "notion", disabled, 7, configuration.expected_workspace_identity
        )
        assert operations._read(
            tmp_path / "active" / "notion-installation.json", type(configuration)
        ).enabled
        assert len(requests) == 6


@pytest.mark.parametrize("fault", ["realm", "page", "oversize", "child-marker"])
def test_sample_scope_and_bounds_reject_without_sealing(tmp_path, fault):
    values = payloads()
    if fault == "realm":
        values[0]["bot"]["workspace_id"] = "foreign"
    elif fault == "page":
        values[1]["id"] = "foreign"
    elif fault == "oversize":
        values[2]["results"] *= 2
    else:
        values[2]["results"][0]["has_children"] = "false"
    with mock_source(responses(values)) as (origin, requests):
        configuration = config(origin)
        with pytest.raises((NotionAcquisitionError, ValueError)):
            capture_notion_onboarding_canary_v1(
                configuration=configuration,
                credential=SourceRuntimeCredentialV1(secret=SecretStr("synthetic-token")),
                root=tmp_path,
                current_configuration=lambda: configuration,
                item_limit=1,
            )
    assert len(requests) == 3 and not TrialFileCustody(tmp_path).is_sealed()


def test_sealed_preview_rechecks_scope_and_raw_hash_before_cache_reuse(tmp_path):
    with mock_source(responses(payloads())) as (origin, requests):
        configuration = config(origin)
        arguments = dict(
            configuration=configuration,
            credential=SourceRuntimeCredentialV1(secret=SecretStr("synthetic-token")),
            root=tmp_path,
            current_configuration=lambda: configuration,
            item_limit=1,
        )
        assert capture_notion_onboarding_canary_v1(**arguments) == 1
        assert capture_notion_onboarding_canary_v1(**arguments) == 1
        assert len(requests) == 3
        changed = configuration.model_copy(update={"enabled": True})
        with pytest.raises(NotionAcquisitionError, match="changed"):
            capture_notion_onboarding_canary_v1(
                **{**arguments, "current_configuration": lambda: changed}
            )
        custody = TrialFileCustody(tmp_path)
        receipt, _ = custody.read_resource_pages("notion", "blocks:page-root")[0]
        raw_path = tmp_path / receipt.raw_object_key
        raw_path.write_bytes(b"tampered")
        with pytest.raises(TrialCustodyError):
            capture_notion_onboarding_canary_v1(**arguments)
        assert len(requests) == 3
