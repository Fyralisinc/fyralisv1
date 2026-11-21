import json
import stat

import pytest

from fyralis.app.source_onboarding import (
    TrialOnboardingError,
    build_notion_trial_configuration,
    build_slack_trial_configuration,
    write_private_contract,
)
from fyralis.connectors.notion import NotionDiscoveredPageV1, NotionDiscoveryResultV1
from fyralis.connectors.slack import (
    SlackDiscoveredConversationV1,
    SlackDiscoveryResultV1,
)


def slack_inventory() -> SlackDiscoveryResultV1:
    return SlackDiscoveryResultV1(
        workspace_id="T-ACME",
        workspace_name="Acme",
        authorizing_user_id="U-CONSENTING",
        conversations=(
            SlackDiscoveredConversationV1(
                conversation_id="C-PUBLIC",
                display_name="#general",
                kind="public_channel",
                is_member=True,
            ),
            SlackDiscoveredConversationV1(
                conversation_id="D-PRIVATE",
                display_name="Direct message with U-OTHER",
                kind="direct_message",
                is_member=True,
            ),
        ),
    )


def notion_inventory() -> NotionDiscoveryResultV1:
    return NotionDiscoveryResultV1(
        workspace_identity="workspace-1",
        workspace_name="Acme",
        pages=(
            NotionDiscoveredPageV1(
                page_id="39770bc4-6e41-8044-866e-d8d161a51864",
                display_name="Atlas",
                url="https://notion.example/atlas",
            ),
        ),
    )


def test_builds_disabled_secret_reference_only_configurations() -> None:
    slack = build_slack_trial_configuration(
        slack_inventory(),
        selected_conversation_ids=frozenset({"C-PUBLIC", "D-PRIVATE"}),
        tenant_id="tenant-acme",
        source_instance_id="slack:T-ACME:U-CONSENTING",
        connector_installation_id="install-slack-acme",
        installation_generation=1,
        credential_variable_name="FYRALIS_COMPANY_SLACK_USER_TOKEN",
        oldest_timestamp="1.000000",
        base_url="https://slack.com",
        restricted_compartments={"D-PRIVATE": frozenset({"employee:U-CONSENTING"})},
    )
    notion = build_notion_trial_configuration(
        notion_inventory(),
        selected_page_ids=frozenset({"39770bc46e418044866ed8d161a51864"}),
        tenant_id="tenant-acme",
        source_instance_id="notion:workspace-1",
        connector_installation_id="install-notion-acme",
        installation_generation=1,
        credential_variable_name="FYRALIS_COMPANY_NOTION_TOKEN",
        base_url="https://api.notion.com",
        notion_version="2022-06-28",
        page_compartments={
            "39770bc46e418044866ed8d161a51864": frozenset({"team:product"})
        },
    )

    assert slack.enabled is False
    assert slack.expected_workspace_id == "T-ACME"
    assert slack.allowed_channel_ids == frozenset({"C-PUBLIC", "D-PRIVATE"})
    assert notion.enabled is False
    assert notion.expected_workspace_identity == "workspace-1"
    assert notion.allowed_page_ids == frozenset({"39770bc4-6e41-8044-866e-d8d161a51864"})
    rendered = slack.model_dump_json() + notion.model_dump_json()
    assert "xox" not in rendered
    assert "secret" not in rendered.lower()


def test_configuration_generation_rejects_undiscovered_resources() -> None:
    with pytest.raises(TrialOnboardingError, match="outside Slack discovery"):
        build_slack_trial_configuration(
            slack_inventory(),
            selected_conversation_ids=frozenset({"C-NOT-DISCOVERED"}),
            tenant_id="tenant-acme",
            source_instance_id="slack:T-ACME:U-CONSENTING",
            connector_installation_id="install-slack-acme",
            installation_generation=1,
            credential_variable_name="FYRALIS_COMPANY_SLACK_USER_TOKEN",
            oldest_timestamp="1.000000",
            base_url="https://slack.com",
        )


def test_private_contract_write_is_atomic_mode_0600_and_collision_safe(tmp_path) -> None:
    path = tmp_path / "protected" / "slack-inventory.json"
    inventory = slack_inventory()

    write_private_contract(path, inventory)
    write_private_contract(path, inventory)

    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    assert json.loads(path.read_text())["workspace_id"] == "T-ACME"
    with pytest.raises(TrialOnboardingError, match="different bytes"):
        write_private_contract(
            path,
            inventory.model_copy(update={"workspace_name": "Different"}),
        )
