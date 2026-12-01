import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from fyralis.app.commands import role_inspection
from fyralis.connectors.jira import (
    JiraAcquisitionLimitsV1,
    JiraAuthModeV1,
    JiraInstallationConfigV1,
    JiraRuntimeCredentialV1,
    JiraSecretReferenceV1,
)

FIXTURES = Path(__file__).parent / "fixtures" / "jira" / "acquisition_v1"
NOW = datetime(2026, 9, 3, 8, 0, tzinfo=UTC)


def installation(**changes: object) -> JiraInstallationConfigV1:
    values: dict[str, object] = {
        "tenant_id": "tenant-synthetic",
        "source_instance_id": "jira:synthetic",
        "connector_installation_id": "installation-synthetic",
        "installation_generation": 7,
        "enabled": False,
        "base_url": "http://127.0.0.1:43123",
        "account_email": "robot@example.invalid",
        "auth_mode": JiraAuthModeV1.BASIC_API_TOKEN,
        "credential_reference": JiraSecretReferenceV1(
            secret_name="jira-synthetic", secret_key="api-token"
        ),
        "allowed_project_ids": frozenset({"10001"}),
        "limits": JiraAcquisitionLimitsV1(),
    }
    values.update(changes)
    return JiraInstallationConfigV1.model_validate(values, strict=True)


def test_connector_is_disabled_by_default_and_contracts_are_strict() -> None:
    config = installation()

    assert config.enabled is False
    assert config.limits.page_size == 50
    assert config.limits.max_pages == 20
    assert config.limits.max_issues == 500
    assert config.limits.request_timeout_seconds == 10
    assert config.limits.max_attempts == 3
    assert config.limits.max_retry_after_seconds == 30

    values = config.model_dump(mode="python")
    values["unexpected"] = True
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        JiraInstallationConfigV1.model_validate(values, strict=True)


@pytest.mark.parametrize(
    "base_url",
    [
        "https://example.atlassian.net",
        "http://10.0.0.4:8080",
        "http://localhost.evil.invalid",
        "http://user:password@127.0.0.1:8080",
        "http://127.0.0.1:8080/jira",
        "http://127.0.0.1:8080?token=secret",
        "ftp://127.0.0.1:8080",
    ],
)
def test_local_subphase_rejects_non_loopback_or_ambiguous_endpoints(base_url: str) -> None:
    with pytest.raises(ValidationError, match=r"loopback|base URL"):
        installation(base_url=base_url)


def test_cloud_runtime_accepts_only_exact_oauth_gateway_authority() -> None:
    configuration = installation(
        base_url="https://api.atlassian.com",
        cloud_id="cloud-id-a",
        account_email=None,
        auth_mode=JiraAuthModeV1.OAUTH_BEARER,
    )

    assert configuration.provider_path("/rest/api/3/search/jql") == (
        "/ex/jira/cloud-id-a/rest/api/3/search/jql"
    )
    with pytest.raises(ValidationError, match="OAuth"):
        installation(base_url="https://api.atlassian.com")
    with pytest.raises(ValidationError, match="cloud ID"):
        installation(
            base_url="https://api.atlassian.com",
            account_email=None,
            auth_mode=JiraAuthModeV1.OAUTH_BEARER,
        )


def test_allowlist_and_bounds_reject_ambiguous_or_unbounded_values() -> None:
    with pytest.raises(ValidationError):
        installation(allowed_project_ids=frozenset())
    with pytest.raises(ValidationError):
        installation(allowed_project_ids=frozenset({"SAFE", "10001"}))
    with pytest.raises(ValidationError):
        JiraAcquisitionLimitsV1(page_size=101)
    with pytest.raises(ValidationError):
        JiraAcquisitionLimitsV1(max_pages=0)


def test_credentials_are_runtime_values_not_configuration_and_never_render_plaintext() -> None:
    token = "synthetic-token-never-log"
    credential = JiraRuntimeCredentialV1(secret=SecretStr(token))
    config = installation()

    assert token not in repr(credential)
    assert token not in credential.model_dump_json()
    assert token not in repr(config)
    assert "**********" in repr(credential)
    assert config.credential_reference.secret_name == "jira-synthetic"
    assert not hasattr(config, "credential")


def test_backfill_window_is_bounded_and_timezone_aware() -> None:
    config = installation(limits=JiraAcquisitionLimitsV1(max_backfill_age=timedelta(days=30)))

    assert config.validate_backfill_start(NOW - timedelta(days=30), now=NOW) == NOW - timedelta(
        days=30
    )
    with pytest.raises(ValueError, match="timezone-aware"):
        config.validate_backfill_start(datetime(2026, 9, 1), now=NOW)
    with pytest.raises(ValueError, match="backfill bound"):
        config.validate_backfill_start(NOW - timedelta(days=31), now=NOW)


def test_fixture_manifest_is_immutable_and_contains_no_customer_identifiers() -> None:
    import hashlib
    import json

    manifest = json.loads((FIXTURES / "manifest.json").read_text(encoding="utf-8"))
    for filename, expected_digest in manifest["files"].items():
        assert hashlib.sha256((FIXTURES / filename).read_bytes()).hexdigest() == expected_digest
    joined = b"".join((FIXTURES / name).read_bytes() for name in sorted(manifest["files"]))
    assert b"atlassian.net" not in joined
    assert b"tenant-acme" not in joined


def test_release_and_chart_keep_jira_acquisition_unwired_and_disabled() -> None:
    root = Path(__file__).resolve().parents[2]
    roles = role_inspection()
    poller = next(item for item in roles["roles"] if item["name"] == "poll-backfill")
    values = json.loads((root / "deploy" / "helm" / "fyralis" / "values.yaml").read_text())

    assert roles["defaults"]["source_intake_enabled"] is False
    assert poller["runtime_available"] is False
    assert values["gates"]["sourceIntake"] is False
    assert values["roles"]["pollBackfill"]["enabled"] is False
    assert "jira" not in json.dumps(values).lower()
