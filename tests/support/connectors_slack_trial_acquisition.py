"""Shared scenario builders; contains no test cases."""

from pathlib import Path

from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceHttpLimitsV1,
)
from fyralis.connectors.slack import (
    SlackInstallationConfigV1,
    SlackTrialLimitsV1,
)

FIXTURES = (
    (
        Path(__file__).resolve().parents[2] / "tests/connectors/test_slack_trial_acquisition.py"
    ).parent
    / "fixtures"
    / "slack"
    / "trial_v1"
)


def config(base_url: str, **changes: object) -> SlackInstallationConfigV1:
    values: dict[str, object] = {
        "tenant_id": "tenant-synthetic",
        "source_instance_id": "slack:synthetic",
        "connector_installation_id": "slack-installation-synthetic",
        "installation_generation": 3,
        "enabled": True,
        "base_url": base_url,
        "expected_workspace_id": "T-SYNTHETIC",
        "credential_reference": EnvironmentSecretReferenceV1(variable_name="FYRALIS_SLACK_TOKEN"),
        "allowed_channel_ids": frozenset({"C-ALLOWED"}),
        "oldest_timestamp": "1704067200.000000",
        "http_limits": SourceHttpLimitsV1(),
        "limits": SlackTrialLimitsV1(),
    }
    values.update(changes)
    return SlackInstallationConfigV1.model_validate(values, strict=True)


def fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()
