from pathlib import Path

import pytest
from pydantic import SecretStr

from fyralis.app.source_onboarding import TrialOnboardingError, write_private_contract
from fyralis.app.source_onboarding_slack_notion_native import (
    SlackNotionNativeOnboardingOperationsV1,
)
from fyralis.connectors import (
    EnvironmentSecretReferenceV1,
    NotionInstallationConfigV1,
    NotionTrialLimitsV1,
    NotionTrustedPageV1,
    SlackInstallationConfigV1,
    SlackTrialLimitsV1,
    SlackTrustedChannelV1,
    SourceHttpLimitsV1,
)
from fyralis.foundation import AccessLabel
from tests.connectors.test_source_http import mock_source


def _slack(base_url: str) -> SlackInstallationConfigV1:
    return SlackInstallationConfigV1(
        tenant_id="tenant-synthetic",
        source_instance_id="slack:synthetic",
        connector_installation_id="slack-installation-synthetic",
        installation_generation=7,
        enabled=False,
        base_url=base_url,
        expected_workspace_id="T-SYNTHETIC",
        credential_reference=EnvironmentSecretReferenceV1(variable_name="FYRALIS_SLACK_TOKEN"),
        allowed_channel_ids=frozenset({"C-ALLOWED"}),
        authorized_user_id="U-1",
        selected_conversations=(
            SlackTrustedChannelV1(
                channel_id="C-ALLOWED",
                display_name="general",
                access=AccessLabel(tenant_id="tenant-synthetic", required_compartments=frozenset()),
            ),
        ),
        oldest_timestamp="1704067200.000000",
        http_limits=SourceHttpLimitsV1(),
        limits=SlackTrialLimitsV1(),
    )


def _notion(base_url: str) -> NotionInstallationConfigV1:
    return NotionInstallationConfigV1(
        tenant_id="tenant-synthetic",
        source_instance_id="notion:synthetic",
        connector_installation_id="notion-installation-synthetic",
        installation_generation=7,
        enabled=False,
        base_url=base_url,
        expected_workspace_identity="notion-workspace-synthetic",
        credential_reference=EnvironmentSecretReferenceV1(variable_name="FYRALIS_NOTION_TOKEN"),
        allowed_page_ids=frozenset({"page-root"}),
        selected_pages=(
            NotionTrustedPageV1(
                page_id="page-root",
                display_name="Root",
                access=AccessLabel(tenant_id="tenant-synthetic"),
            ),
        ),
        notion_version="2022-06-28",
        http_limits=SourceHttpLimitsV1(),
        limits=NotionTrialLimitsV1(),
    )


def _operations(active: Path) -> SlackNotionNativeOnboardingOperationsV1:
    return SlackNotionNativeOnboardingOperationsV1(
        resolve_secret=lambda _: SecretStr("provider-secret"),
        activation_directory=active,
    )


def test_slack_native_canary_and_activation_use_exact_disabled_generation(tmp_path) -> None:
    responses = [
        (200, {}, b'{"ok":true,"team_id":"T-SYNTHETIC","user_id":"U-1"}'),
        (
            200,
            {},
            b'{"ok":true,"channel":{"id":"C-ALLOWED","name":"general"}}',
        ),
        (
            200,
            {},
            b'{"ok":true,"messages":[{"ts":"1704067300.0","text":"Actual work",'
            b'"user":"U-1"}],"has_more":false,'
            b'"response_metadata":{"next_cursor":""}}',
        ),
    ]
    with mock_source(responses) as (base_url, _):
        disabled = tmp_path / "disabled" / "slack-installation.json"
        write_private_contract(disabled, _slack(base_url))
        operations = _operations(tmp_path / "active")
        assert operations.run_bounded_canary("slack", disabled, 2) == 1

    operations.activate_installation("slack", disabled, 7, "T-SYNTHETIC")
    active = SlackInstallationConfigV1.model_validate_json(
        (tmp_path / "active" / "slack-installation.json").read_bytes(), strict=True
    )
    assert active.enabled is True
    assert active.installation_generation == 7
    assert (tmp_path / "active" / "slack-installation.json").stat().st_mode & 0o077 == 0


def test_notion_native_canary_and_activation_use_exact_disabled_generation(tmp_path) -> None:
    responses = [
        (
            200,
            {},
            b'{"bot":{"workspace_id":"notion-workspace-synthetic"}}',
        ),
        (
            200,
            {},
            b'{"id":"page-root","created_time":"2026-01-01T00:00:00Z",'
            b'"last_edited_time":"2026-01-02T00:00:00Z","properties":{}}',
        ),
        (
            200,
            {},
            b'{"results":[],"has_more":false,"next_cursor":null}',
        ),
    ]
    with mock_source(responses) as (base_url, _):
        disabled = tmp_path / "disabled" / "notion-installation.json"
        write_private_contract(disabled, _notion(base_url))
        operations = _operations(tmp_path / "active")
        assert operations.run_bounded_canary("notion", disabled, 3) == 0

    operations.activate_installation("notion", disabled, 7, "notion-workspace-synthetic")
    active = NotionInstallationConfigV1.model_validate_json(
        (tmp_path / "active" / "notion-installation.json").read_bytes(), strict=True
    )
    assert active.enabled is True
    assert active.installation_generation == 7


def test_restart_validates_exact_enabled_artifact_for_slack_and_notion(tmp_path) -> None:
    active_directory = tmp_path / "active"
    operations = _operations(active_directory)
    slack_disabled = tmp_path / "disabled" / "slack-installation.json"
    notion_disabled = tmp_path / "disabled" / "notion-installation.json"
    write_private_contract(slack_disabled, _slack("http://127.0.0.1:7001"))
    write_private_contract(notion_disabled, _notion("http://127.0.0.1:7006"))
    operations.activate_installation("slack", slack_disabled, 7, "T-SYNTHETIC")
    operations.activate_installation("notion", notion_disabled, 7, "notion-workspace-synthetic")

    operations.validate_active_installation("slack", slack_disabled, 7, "T-SYNTHETIC")
    operations.validate_active_installation(
        "notion", notion_disabled, 7, "notion-workspace-synthetic"
    )

    active_path = active_directory / "slack-installation.json"
    changed = SlackInstallationConfigV1.model_validate_json(
        active_path.read_bytes(), strict=True
    ).model_copy(update={"oldest_timestamp": "1704067201.000000"})
    active_path.unlink()
    write_private_contract(active_path, changed)
    with pytest.raises(TrialOnboardingError, match="validation failed safely"):
        operations.validate_active_installation("slack", slack_disabled, 7, "T-SYNTHETIC")


def test_native_operations_fail_closed_on_broad_file_or_changed_authority(tmp_path) -> None:
    disabled = tmp_path / "disabled" / "slack-installation.json"
    write_private_contract(disabled, _slack("http://127.0.0.1:7001"))
    operations = _operations(tmp_path / "active")

    disabled.chmod(0o644)
    with pytest.raises(TrialOnboardingError, match="failed safely"):
        operations.run_bounded_canary("slack", disabled, 1)

    disabled.chmod(0o600)
    with pytest.raises(TrialOnboardingError, match="failed safely"):
        operations.activate_installation("slack", disabled, 7, "T-OTHER")
    assert not (tmp_path / "active" / "slack-installation.json").exists()


def test_native_operations_reject_non_secret_resolver_without_exposing_value(tmp_path) -> None:
    disabled = tmp_path / "disabled" / "notion-installation.json"
    write_private_contract(disabled, _notion("http://127.0.0.1:7006"))
    operations = SlackNotionNativeOnboardingOperationsV1(
        resolve_secret=lambda _: "raw-provider-secret",  # type: ignore[return-value]
        activation_directory=tmp_path / "active",
    )

    with pytest.raises(TrialOnboardingError) as failure:
        operations.run_bounded_canary("notion", disabled, 1)
    assert "raw-provider-secret" not in str(failure.value)
