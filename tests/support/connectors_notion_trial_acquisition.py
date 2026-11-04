"""Shared scenario builders; contains no test cases."""

from pathlib import Path

from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceHttpLimitsV1,
)
from fyralis.connectors.notion import (
    NotionInstallationConfigV1,
    NotionTrialLimitsV1,
)

FIXTURES = (
    (
        Path(__file__).resolve().parents[2] / "tests/connectors/test_notion_trial_acquisition.py"
    ).parent
    / "fixtures"
    / "notion"
    / "trial_v1"
)


def config(base_url: str, **changes: object) -> NotionInstallationConfigV1:
    values: dict[str, object] = {
        "tenant_id": "tenant-synthetic",
        "source_instance_id": "notion:synthetic",
        "connector_installation_id": "notion-installation-synthetic",
        "installation_generation": 2,
        "enabled": True,
        "base_url": base_url,
        "expected_workspace_identity": "notion-workspace-synthetic",
        "credential_reference": EnvironmentSecretReferenceV1(variable_name="FYRALIS_NOTION_TOKEN"),
        "allowed_page_ids": frozenset({"page-root"}),
        "notion_version": "2022-06-28",
        "http_limits": SourceHttpLimitsV1(),
        "limits": NotionTrialLimitsV1(),
    }
    values.update(changes)
    return NotionInstallationConfigV1.model_validate(values, strict=True)


def fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()
