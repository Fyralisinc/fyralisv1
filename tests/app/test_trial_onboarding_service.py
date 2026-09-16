import json
from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from fyralis.app.source_onboarding import TrialOnboardingError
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
from fyralis.foundation import TenantId
from tests.support.connectors_source_http import mock_source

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
            b'{"access_token":"ntn_synthetic","token_type":"bearer",'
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
