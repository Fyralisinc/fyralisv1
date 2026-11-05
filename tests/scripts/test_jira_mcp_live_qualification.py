from __future__ import annotations

import json
import stat
from pathlib import Path
from typing import ClassVar

from fyralis.app.jira_mcp_onboarding import jira_mcp_vault_key_v1
from fyralis.connectors.jira import JIRA_MCP_REQUIRED_TOOLS
from fyralis.connectors.jira.qualification import JiraMcpLiveQualificationConfigV1
from fyralis.connectors.mcp import (
    McpExecutionV1,
    McpInstallationAuthorityV1,
    McpToolCatalogV1,
    McpToolDefinitionV1,
)
from scripts import run_jira_mcp_live_qualification as runner


def _tool(name: str) -> McpToolDefinitionV1:
    required = {
        "listJiraProjects": ["cloudId"],
        "searchJiraIssuesUsingJql": ["cloudId", "jql"],
        "listJiraIssueComments": ["cloudId", "issueIdOrKey"],
        "listJiraIssueChangelogs": ["cloudId", "issueIdOrKey"],
    }.get(name, [])
    properties = {
        field: {"type": "string"}
        for field in (
            "cloudId",
            "cursor",
            "fields",
            "issueId",
            "issueIdOrKey",
            "issueKey",
            "jql",
            "limit",
            "maxResults",
            "nextPageToken",
            "startAt",
        )
    }
    return McpToolDefinitionV1(
        name=name,
        input_schema={
            "type": "object",
            "properties": properties,
            "required": required,
        },
        output_schema={"type": "object"},
        annotations={"readOnlyHint": True},
    )


def _catalog() -> McpToolCatalogV1:
    return McpToolCatalogV1(
        protocol_version="2025-11-25",
        server_name="Atlassian MCP",
        server_version="qualification-fixture",
        tools=tuple(_tool(name) for name in JIRA_MCP_REQUIRED_TOOLS),
    )


def _configuration(tmp_path: Path, *, enabled: bool = True) -> JiraMcpLiveQualificationConfigV1:
    catalog = _catalog()
    tenant_id = "tenant-approved"
    vault_key = jira_mcp_vault_key_v1(tenant_id)
    authority = McpInstallationAuthorityV1(
        enabled=enabled,
        tenant_id=tenant_id,
        source_instance_id="jira-mcp:cloud-1",
        connector_installation_id="jira-mcp-qualification",
        installation_generation=1,
        source_type="jira",
        protocol_mode="legacy",
        server_url="https://mcp.atlassian.com/v2/mcp?tools=all",
        credential_reference=f"secret://trial-vault/{vault_key}",
        allowed_tool_names=JIRA_MCP_REQUIRED_TOOLS,
        expected_tool_profile_digest=catalog.profile_digest(JIRA_MCP_REQUIRED_TOOLS),
    )
    return JiraMcpLiveQualificationConfigV1(
        enabled=enabled,
        authorization_reference="approval://jira-live-001",
        authority=authority,
        vault_path=tmp_path / "credentials.gpg",
        credential_vault_key=vault_key,
        expected_catalog_digest=catalog.digest,
        expected_principal_account_id="account-1",
        expected_cloud_id="cloud-1",
        selected_project_ids=("10001",),
    )


def _write_configuration(
    path: Path, tmp_path: Path, *, enabled: bool = True
) -> JiraMcpLiveQualificationConfigV1:
    configuration = _configuration(tmp_path, enabled=enabled)
    path.write_text(configuration.model_dump_json(), encoding="utf-8")
    path.chmod(0o600)
    return configuration


class _Client:
    calls: ClassVar[list[tuple[str, dict[str, object]]]] = []
    fail_after: ClassVar[int | None] = None

    def __init__(self, configuration: JiraMcpLiveQualificationConfigV1, token: str) -> None:
        assert token == "synthetic-oauth-token"
        self.catalog = _catalog()
        assert configuration.expected_catalog_digest == self.catalog.digest

    async def __aenter__(self) -> _Client:
        return self

    async def __aexit__(self, *args: object) -> None:
        return None

    async def discover(self) -> McpToolCatalogV1:
        return self.catalog

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        if self.fail_after is not None and len(type(self).calls) == self.fail_after:
            raise OSError("synthetic interruption")
        type(self).calls.append((tool_name, arguments))
        values = {
            "atlassianUserInfo": {"accountId": "account-1", "displayName": "Approved Admin"},
            "getAccessibleAtlassianResources": [
                {"id": "cloud-1", "name": "Approved Jira", "url": "https://test.invalid"}
            ],
            "listJiraProjects": {
                "projects": [
                    {"id": "10001", "key": "ENG", "name": "Engineering"},
                    {"id": "10002", "key": "OPS", "name": "Operations"},
                ],
                "isLast": True,
            },
            "searchJiraIssuesUsingJql": {
                "issues": [
                    {
                        "id": "20001",
                        "key": "ENG-1",
                        "fields": {"project": {"id": "10001"}},
                    }
                ],
                "isLast": True,
            },
            "listJiraIssueComments": {"comments": [{"id": "30001"}], "isLast": True},
            "listJiraIssueChangelogs": {"histories": [{"id": "40001"}], "isLast": True},
        }
        value = values[tool_name]
        return McpExecutionV1(
            catalog=self.catalog,
            result={"structuredContent": value},
            derived_structured_content=value,  # type: ignore[arg-type]
        )


def _arguments(configuration: Path, output: Path, scope_digest: str) -> list[str]:
    return [
        "--configuration",
        str(configuration),
        "--output-root",
        str(output),
        "--acknowledge-live-read",
        scope_digest,
    ]


def _prepare_live(monkeypatch) -> None:
    monkeypatch.setattr(runner, "_vault_token", lambda _configuration: "synthetic-oauth-token")
    monkeypatch.setattr(runner, "_live_client", _Client)
    _Client.calls = []
    _Client.fail_after = None


def test_runner_captures_selected_project_and_replays_without_credentials(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    configuration_path = tmp_path / "jira.json"
    configuration = _write_configuration(configuration_path, tmp_path)
    output = tmp_path / "qualification"
    _prepare_live(monkeypatch)

    command = _arguments(configuration_path, output, configuration.scope_digest)
    assert runner.main(command) == 0
    receipt_bytes = (output / "qualification-receipt.json").read_bytes()
    receipt = json.loads(receipt_bytes)
    assert receipt["capture"] == {
        "canonical_candidates": 3,
        "custodied_exchanges": 6,
        "normalized_observations": 3,
        "raw_source_pages": 3,
        "rejected": 0,
    }
    assert receipt["claims"] == {
        "canonical_write": False,
        "company_content_in_receipt": False,
        "jira_write": False,
        "model_egress": False,
        "production_activation": False,
        "think_activation": False,
    }
    rendered = receipt_bytes.decode()
    for private_value in ("account-1", "cloud-1", "10001", "10002", "ENG-1"):
        assert private_value not in rendered
    assert stat.S_IMODE(output.stat().st_mode) == 0o700
    assert all(
        stat.S_IMODE(path.stat().st_mode) == 0o600 for path in output.rglob("*") if path.is_file()
    )

    monkeypatch.setattr(
        runner,
        "_vault_token",
        lambda _configuration: (_ for _ in ()).throw(
            AssertionError("vault resolved during replay")
        ),
    )
    monkeypatch.setattr(
        runner,
        "_live_client",
        lambda *_args: (_ for _ in ()).throw(AssertionError("provider constructed during replay")),
    )
    replay = [
        "--configuration",
        str(configuration_path),
        "--output-root",
        str(output),
        "--replay-only",
    ]
    assert runner.main(replay) == 0
    assert (output / "qualification-receipt.json").read_bytes() == receipt_bytes
    assert "model_calls=0 jira_writes=0" in capsys.readouterr().out


def test_exact_acknowledgement_precedes_vault_and_provider(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    configuration_path = tmp_path / "jira.json"
    configuration = _write_configuration(configuration_path, tmp_path)
    output = tmp_path / "qualification"
    touched = False

    def forbidden(*_args: object) -> str:
        nonlocal touched
        touched = True
        raise AssertionError("credential or provider touched")

    monkeypatch.setattr(runner, "_vault_token", forbidden)
    monkeypatch.setattr(runner, "_live_client", forbidden)
    base = ["--configuration", str(configuration_path), "--output-root", str(output)]
    assert runner.main(base) == 1
    assert runner.main([*base, "--acknowledge-live-read", "0" * 64]) == 1
    assert touched is False
    assert "exact scope" in capsys.readouterr().err

    changed = configuration.model_copy(
        update={"authorization_reference": "approval://jira-live-002"}
    )
    configuration_path.write_text(changed.model_dump_json(), encoding="utf-8")
    configuration_path.chmod(0o600)
    assert runner.main(_arguments(configuration_path, output, configuration.scope_digest)) == 1
    assert touched is False


def test_full_catalog_drift_stops_before_tool_execution(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    configuration_path = tmp_path / "jira.json"
    configuration = _write_configuration(configuration_path, tmp_path)
    output = tmp_path / "qualification"
    _prepare_live(monkeypatch)

    class _DriftClient(_Client):
        async def discover(self) -> McpToolCatalogV1:
            return self.catalog.model_copy(update={"tools": (*self.catalog.tools, _tool("write"))})

    _DriftClient.calls = []
    monkeypatch.setattr(runner, "_live_client", _DriftClient)
    assert runner.main(_arguments(configuration_path, output, configuration.scope_digest)) == 1
    assert _DriftClient.calls == []
    assert "full catalog changed" in capsys.readouterr().err


def test_interrupted_restart_replays_custodied_prefix_and_fetches_missing_suffix(
    tmp_path: Path, monkeypatch
) -> None:
    configuration_path = tmp_path / "jira.json"
    configuration = _write_configuration(configuration_path, tmp_path)
    output = tmp_path / "qualification"
    command = _arguments(configuration_path, output, configuration.scope_digest)
    _prepare_live(monkeypatch)
    _Client.fail_after = 4

    assert runner.main(command) == 1
    assert [name for name, _ in _Client.calls] == [
        "atlassianUserInfo",
        "getAccessibleAtlassianResources",
        "listJiraProjects",
        "searchJiraIssuesUsingJql",
    ]

    class _ResumeClient(_Client):
        pass

    _ResumeClient.calls = []
    _ResumeClient.fail_after = None
    monkeypatch.setattr(runner, "_live_client", _ResumeClient)
    assert runner.main(command) == 0
    assert [name for name, _ in _ResumeClient.calls] == [
        "listJiraIssueComments",
        "listJiraIssueChangelogs",
    ]
    restart = json.loads((output / "restart-proof.json").read_text(encoding="utf-8"))
    assert restart["replayed_prefix"] == 4
    assert restart["captured_suffix"] == 2


def test_disabled_or_in_repository_configuration_stops_before_credentials(
    tmp_path: Path, monkeypatch
) -> None:
    configuration_path = tmp_path / "jira.json"
    disabled = _write_configuration(configuration_path, tmp_path, enabled=False)
    touched = False

    def forbidden(*_args: object) -> str:
        nonlocal touched
        touched = True
        raise AssertionError("credential or provider touched")

    monkeypatch.setattr(runner, "_vault_token", forbidden)
    monkeypatch.setattr(runner, "_live_client", forbidden)
    assert runner.main(_arguments(configuration_path, tmp_path / "out", disabled.scope_digest)) == 1
    assert touched is False

    repository = tmp_path / "repository"
    repository.mkdir()
    enabled_path = repository / "jira.json"
    enabled = _write_configuration(enabled_path, tmp_path)
    monkeypatch.setattr(runner, "_REPOSITORY_ROOT", repository.resolve())
    assert runner.main(_arguments(enabled_path, tmp_path / "other", enabled.scope_digest)) == 1
    assert touched is False
