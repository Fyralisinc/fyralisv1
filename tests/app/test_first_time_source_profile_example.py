"""A deployer can provision empty app slots without copying provider credentials into config."""

from pathlib import Path

from fyralis.app.source_onboarding_runtime import SourceOnboardingRuntimeConfigV1


def test_example_starts_without_any_provider_client_id_or_secret():
    path = (
        Path(__file__).resolve().parents[2]
        / "deploy/examples/first-time-oauth-source-profiles.json"
    )
    raw = path.read_text()
    config = SourceOnboardingRuntimeConfigV1.model_validate_json(raw, strict=True)
    assert config.jira.publisher_app is not None
    assert config.slack_notion.slack_app is not None and config.slack_notion.notion_app is not None
    assert '"client_id"' not in raw and '"client_secret"' not in raw
    assert '"oauth_client_id"' not in raw and '"slack_client_id"' not in raw
    assert config.jira.publisher_app.secret_target.secret_name == "jira-publisher-app"
