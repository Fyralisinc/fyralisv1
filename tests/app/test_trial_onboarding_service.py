import json
from pathlib import Path
from typing import cast

import pytest
from pydantic import SecretStr, ValidationError

from fyralis.app.source_onboarding import (
    TrialOnboardingError,
    build_slack_trial_configuration,
    write_private_contract,
)
from fyralis.app.trial_onboarding import (
    TrialOnboardingConfigV1,
    TrialOnboardingService,
)
from fyralis.app.trial_onboarding_oauth import (
    SLACK_REQUIRED_USER_SCOPES,
    TrialOAuthCoordinator,
    TrialOAuthSettingsV1,
    TrialOAuthStateStore,
    TrialSecretStore,
)
from fyralis.connectors import EnvironmentSecretReferenceV1
from fyralis.connectors.slack import (
    SlackDiscoveredConversationV1,
    SlackDiscoveryResultV1,
)
from fyralis.foundation import TenantId
from tests.connectors.test_source_http import mock_source

VAULT_PASSPHRASE = SecretStr("synthetic-vault-passphrase-for-tests")


def encrypted_store(path: Path) -> TrialSecretStore:
    return TrialSecretStore(path, passphrase=VAULT_PASSPHRASE)


def oauth_settings(base_url: str) -> TrialOAuthSettingsV1:
    return TrialOAuthSettingsV1(
        public_base_url="https://trial.example",
        slack_authorize_origin="https://slack.com",
        slack_api_origin=base_url,
        slack_client_id="slack-client-id",
        slack_client_secret_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_SLACK_CLIENT_SECRET"
        ),
        notion_authorize_origin="https://api.notion.com",
        notion_api_origin=base_url,
        notion_client_id="notion-client-id",
        notion_client_secret_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_NOTION_CLIENT_SECRET"
        ),
    )


def config(tmp_path: Path, base_url: str) -> TrialOnboardingConfigV1:
    return TrialOnboardingConfigV1(
        oauth=oauth_settings(base_url),
        tenant_id=TenantId("tenant-trial"),
        output_directory=tmp_path / "output",
        installation_generation=1,
        slack_oldest_timestamp="1.000000",
        notion_version="2022-06-28",
    )


def test_slack_callback_discovers_private_and_direct_resources_then_writes_disabled_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FYRALIS_SLACK_CLIENT_SECRET", "synthetic-client-secret")
    responses: list[tuple[int, dict[str, str], bytes]] = [
        (
            200,
            {},
            json.dumps(
                {
                    "ok": True,
                    "team": {"id": "T-ACME", "name": "Acme"},
                    "authed_user": {
                        "id": "U-ADMIN",
                        "scope": ",".join(SLACK_REQUIRED_USER_SCOPES),
                        "access_token": "xoxp-synthetic",
                        "refresh_token": "xoxe-synthetic",
                        "expires_in": 43200,
                    },
                }
            ).encode(),
        ),
        (200, {}, b'{"ok":true,"team_id":"T-ACME","team":"Acme","user_id":"U-ADMIN"}'),
        (
            200,
            {},
            b'{"ok":true,"channels":['
            b'{"id":"C-PUBLIC","name":"general","is_member":true},'
            b'{"id":"G-PRIVATE","name":"leadership","is_private":true,"is_member":true},'
            b'{"id":"D-DM","is_im":true,"user":"U-OTHER","is_member":true}'
            b'],"response_metadata":{"next_cursor":""}}',
        ),
    ]
    with mock_source(responses) as (base_url, _):
        settings = config(tmp_path, base_url)
        secret_store = encrypted_store(tmp_path / "secrets" / "credentials.gpg")
        service = TrialOnboardingService(
            settings,
            TrialOAuthCoordinator(
                settings.oauth,
                TrialOAuthStateStore(token_factory=lambda: "slack-state"),
                secret_store,
            ),
            secret_store,
        )
        service.begin("slack")
        snapshot = service.complete("slack", state="slack-state", code="code")
        result = service.save_selection(
            slack_conversation_ids=frozenset({"G-PRIVATE", "D-DM"}),
            notion_page_ids=frozenset(),
            slack_restricted_compartments={
                "G-PRIVATE": frozenset({"team:leadership"}),
                "D-DM": frozenset({"employee:U-ADMIN", "employee:U-OTHER"}),
            },
        )

    assert snapshot.slack is not None
    assert [item.kind for item in snapshot.slack.conversations] == [
        "public_channel",
        "direct_message",
        "private_channel",
    ]
    assert result.slack_configuration_path is not None
    saved = json.loads(result.slack_configuration_path.read_text())
    assert saved["enabled"] is False
    assert saved["allowed_channel_ids"] == ["D-DM", "G-PRIVATE"]
    assert saved["conversation_kinds"] == ["direct_message", "private_channel"]
    assert saved["credential_reference"] == {"variable_name": "FYRALIS_COMPANY_SLACK_USER_TOKEN"}


def test_notion_callback_discovers_only_shared_pages_and_rejects_unseen_selection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FYRALIS_NOTION_CLIENT_SECRET", "synthetic-notion-secret")
    responses: list[tuple[int, dict[str, str], bytes]] = [
        (
            200,
            {},
            b'{"access_token":"ntn_synthetic","refresh_token":"nrt_synthetic",'
            b'"token_type":"bearer",'
            b'"workspace_id":"workspace-1","workspace_name":"Acme"}',
        ),
        (
            200,
            {},
            b'{"bot":{"workspace_id":"workspace-1","workspace_name":"Acme"}}',
        ),
        (
            200,
            {},
            b'{"results":[{"object":"page","id":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",'
            b'"url":"https://example.invalid/page","properties":{"title":{"type":"title",'
            b'"title":[{"plain_text":"Roadmap"}]}}}],"has_more":false,"next_cursor":null}',
        ),
    ]
    with mock_source(responses) as (base_url, _):
        settings = config(tmp_path, base_url)
        secret_store = encrypted_store(tmp_path / "secrets" / "credentials.gpg")
        service = TrialOnboardingService(
            settings,
            TrialOAuthCoordinator(
                settings.oauth,
                TrialOAuthStateStore(token_factory=lambda: "notion-state"),
                secret_store,
            ),
            secret_store,
        )
        service.begin("notion")
        snapshot = service.complete("notion", state="notion-state", code="code")

    assert snapshot.notion is not None
    assert snapshot.notion.pages[0].display_name == "Roadmap"
    with pytest.raises(TrialOnboardingError, match="outside Notion discovery"):
        service.save_selection(
            slack_conversation_ids=frozenset(),
            notion_page_ids=frozenset({"unseen-page"}),
        )


def test_onboarding_rejects_zero_slack_history_boundary(tmp_path: Path) -> None:
    payload = config(tmp_path, "http://127.0.0.1:7001").model_dump()
    payload["slack_oldest_timestamp"] = "0.000000"

    with pytest.raises(ValidationError, match="greater than zero"):
        TrialOnboardingConfigV1.model_validate(payload)


class _ExistingSecrets:
    def resolve(self, _variable_name: str) -> SecretStr:
        return SecretStr("existing-provider-token")


def test_restart_rediscovers_slack_and_exact_checks_existing_disabled_config(
    tmp_path: Path,
) -> None:
    responses = [
        (200, {}, b'{"ok":true,"team_id":"T-ACME","team":"Acme","user_id":"U-1"}'),
        (
            200,
            {},
            b'{"ok":true,"channels":[{"id":"C-PUBLIC","name":"general",'
            b'"is_member":true}],"response_metadata":{"next_cursor":""}}',
        ),
        (200, {}, b'{"ok":true,"team_id":"T-ACME","team":"Acme","user_id":"U-1"}'),
        (
            200,
            {},
            b'{"ok":true,"channels":[{"id":"C-PUBLIC","name":"general",'
            b'"is_member":true}],"response_metadata":{"next_cursor":""}}',
        ),
    ]
    with mock_source(responses) as (base_url, requests):
        settings = config(tmp_path, base_url)
        inventory = SlackDiscoveryResultV1(
            workspace_id="T-ACME",
            workspace_name="Acme",
            authorizing_user_id="U-1",
            conversations=(
                SlackDiscoveredConversationV1(
                    conversation_id="C-PUBLIC",
                    display_name="#general",
                    kind="public_channel",
                    is_member=True,
                ),
            ),
        )
        disabled = build_slack_trial_configuration(
            inventory,
            selected_conversation_ids=frozenset({"C-PUBLIC"}),
            tenant_id=settings.tenant_id,
            source_instance_id="trial-slack-T-ACME",
            connector_installation_id="trial-slack-T-ACME",
            installation_generation=1,
            credential_variable_name="FYRALIS_COMPANY_SLACK_USER_TOKEN",
            oldest_timestamp="1.000000",
            base_url=base_url,
        )
        path = settings.output_directory / "slack-installation.json"
        write_private_contract(path, disabled)
        service = TrialOnboardingService(
            settings,
            cast(TrialOAuthCoordinator, object()),
            cast(TrialSecretStore, _ExistingSecrets()),
        )

        result = service.recompose_existing(
            "slack",
            expected_workspace_identity="T-ACME",
            selected_scope_ids=frozenset({"C-PUBLIC"}),
        )
        path.unlink()
        write_private_contract(path, disabled.model_copy(update={"enabled": True}))
        changed = TrialOnboardingService(
            settings,
            cast(TrialOAuthCoordinator, object()),
            cast(TrialSecretStore, _ExistingSecrets()),
        )
        with pytest.raises(TrialOnboardingError, match="configuration does not match"):
            changed.recompose_existing(
                "slack",
                expected_workspace_identity="T-ACME",
                selected_scope_ids=frozenset({"C-PUBLIC"}),
            )

    assert result.slack_configuration_path == path
    assert service.snapshot().slack == inventory
    assert changed.snapshot().slack is None
    expected_requests = [
        "/api/auth.test",
        "/api/conversations.list?exclude_archived=true&limit=100&types="
        "public_channel%2Cprivate_channel%2Cim%2Cmpim",
    ]
    assert [request_path for request_path, _ in requests] == expected_requests * 2


def test_restart_notion_workspace_mismatch_leaves_inventory_unattached(tmp_path: Path) -> None:
    responses = [
        (200, {}, b'{"bot":{"workspace_id":"workspace-other","workspace_name":"Other"}}'),
        (200, {}, b'{"results":[],"has_more":false,"next_cursor":null}'),
    ]
    with mock_source(responses) as (base_url, _requests):
        settings = config(tmp_path, base_url)
        service = TrialOnboardingService(
            settings,
            cast(TrialOAuthCoordinator, object()),
            cast(TrialSecretStore, _ExistingSecrets()),
        )
        with pytest.raises(TrialOnboardingError, match="different workspace"):
            service.recompose_existing(
                "notion",
                expected_workspace_identity="workspace-expected",
            )

    assert service.snapshot().notion is None
