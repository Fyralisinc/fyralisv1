"""Shared scenario builders; contains no test cases."""

from pathlib import Path

from fyralis.connectors import (
    EnvironmentSecretReferenceV1,
    JiraCloudTrialInstallationConfigV1,
    SourceHttpLimitsV1,
)

FIXTURES = (
    (
        Path(__file__).resolve().parents[2]
        / "tests/connectors/test_jira_trial_capture_normalize.py"
    ).parent
    / "fixtures"
    / "jira"
    / "trial_v2"
)


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _config(**changes: object) -> JiraCloudTrialInstallationConfigV1:
    values: dict[str, object] = {
        "tenant_id": "tenant-synthetic",
        "source_instance_id": "jira:synthetic",
        "connector_installation_id": "installation-synthetic",
        "installation_generation": 7,
        "enabled": True,
        "site_url": "https://synthetic.atlassian.net",
        "account_email": "owner@example.invalid",
        "expected_account_id": "account-owner",
        "credential_reference": EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_COMPANY_JIRA_API_TOKEN"
        ),
        "allowed_project_ids": frozenset({"10001"}),
        "http_limits": SourceHttpLimitsV1(),
    }
    values.update(changes)
    return JiraCloudTrialInstallationConfigV1.model_validate(values, strict=True)


def _responses() -> list[tuple[int, dict[str, str], bytes]]:
    return [
        (200, {}, _fixture("myself.json")),
        (200, {}, _fixture("issues_page_1.json")),
        (200, {}, _fixture("comments_20001_page_1.json")),
    ]
