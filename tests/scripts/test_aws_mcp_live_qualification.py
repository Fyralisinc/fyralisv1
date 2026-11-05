from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from fyralis.connectors.aws import (
    AWS_COLLECTORS,
    AWS_READ_TOOLS,
    AWS_RUN_SCRIPT_TOOL,
    AwsAccountProfileV2,
    AwsMcpAuthorityV2,
    aws_bootstrap_script_v2,
    aws_collector_script_v2,
)
from fyralis.connectors.mcp import (
    McpExecutionV1,
    McpInstallationAuthorityV1,
    McpToolCatalogV1,
    McpToolDefinitionV1,
)
from scripts import run_aws_mcp_live_qualification as runner

NOW = datetime(2026, 11, 4, 8, tzinfo=UTC)
ACCOUNT_ID = "123456789012"
PROFILE = "qualification-readonly"


def _catalog() -> McpToolCatalogV1:
    fixture = Path(__file__).parents[1] / "ingestion" / "fixtures" / "aws" / "catalog-v2.json"
    raw = json.loads(fixture.read_bytes())
    return McpToolCatalogV1(
        protocol_version=raw["protocolVersion"],
        server_name=raw["serverInfo"]["name"],
        server_version=raw["serverInfo"]["version"],
        tools=tuple(
            McpToolDefinitionV1(
                name=item["name"],
                input_schema=item["inputSchema"],
                annotations=item.get("annotations"),
            )
            for item in raw["tools"]
        ),
    )


def _configuration(path: Path, *, enabled: bool = True) -> runner.AwsLiveQualificationConfigV1:
    catalog = _catalog()
    excluded = tuple(
        collector.collector_id
        for collector in AWS_COLLECTORS
        if collector.collector_id != "global-governance"
    )
    authority = AwsMcpAuthorityV2(
        generic=McpInstallationAuthorityV1(
            enabled=enabled,
            tenant_id="tenant-qualification",
            source_instance_id="aws:qualification",
            connector_installation_id="aws-qualification-installation",
            installation_generation=1,
            source_type="aws",
            server_url="https://aws-mcp.us-east-1.api.aws/mcp",
            credential_reference="secret://aws/qualification-sigv4",
            allowed_tool_names=AWS_READ_TOOLS,
            expected_tool_profile_digest=catalog.profile_digest(AWS_READ_TOOLS),
        ),
        accounts=(
            AwsAccountProfileV2(
                profile_name=PROFILE,
                account_id=ACCOUNT_ID,
                excluded_collectors=excluded,
            ),
        ),
        required_compartments=frozenset({"platform"}),
        max_regions_per_account=2,
        max_exchanges=20,
        max_items=100,
        max_task_polls=2,
        maximum_result_bytes=1024 * 1024,
        maximum_total_result_bytes=4 * 1024 * 1024,
    )
    configuration = runner.AwsLiveQualificationConfigV1(
        enabled=enabled,
        authorization_reference="AUTH-AWS-SYNTHETIC-001",
        observed_at=NOW,
        expected_catalog_digest=catalog.digest,
        sigv4=runner.AwsSigV4SourceV1(
            mode="ambient",
            credential_reference="secret://aws/qualification-sigv4",
        ),
        authority=authority,
    )
    path.write_text(configuration.model_dump_json(), encoding="utf-8")
    path.chmod(0o600)
    return configuration


def _arguments(configuration: Path, output: Path) -> list[str]:
    return [
        "--configuration",
        str(configuration),
        "--output-root",
        str(output),
        "--acknowledge-live-read",
        runner._ACKNOWLEDGEMENT,
    ]


def _audit(service: str, operation: str) -> dict[str, str]:
    return {
        "service_name": service,
        "operation_name": operation,
        "region_name": "us-east-1",
    }


class _FakeClient:
    constructions = 0
    calls = 0

    def __init__(self, authority: AwsMcpAuthorityV2) -> None:
        type(self).constructions += 1
        self.authority = authority

    async def __aenter__(self) -> _FakeClient:
        return self

    async def __aexit__(self, *args: object) -> None:
        del args

    async def discover(self) -> McpToolCatalogV1:
        return _catalog()

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        type(self).calls += 1
        assert tool_name == AWS_RUN_SCRIPT_TOOL
        profile = self.authority.accounts[0]
        script = str(arguments["script"])
        if script == aws_bootstrap_script_v2(profile, "us-east-1"):
            result = {
                "isError": False,
                "structuredContent": {
                    "status": "success",
                    "return_value": {
                        "schema_version": "fyralis-aws-bootstrap-v2",
                        "profile_name": PROFILE,
                        "account_id": ACCOUNT_ID,
                        "enabled_regions": ["us-east-1"],
                    },
                    "api_calls": [
                        _audit("sts", "GetCallerIdentity"),
                        _audit("ec2", "DescribeRegions"),
                    ],
                },
            }
        else:
            collector = next(
                item for item in AWS_COLLECTORS if item.collector_id == "global-governance"
            )
            assert script == aws_collector_script_v2(profile, collector, region="us-east-1")
            values: list[dict[str, object]] = []
            calls: list[dict[str, str]] = []
            for index, operation in enumerate(collector.operations):
                value: dict[str, object] = {
                    "service_name": operation.service_name,
                    "operation_name": operation.operation_name,
                    "region_name": "us-east-1",
                    "status": "access_denied" if index == 0 else "ok",
                }
                if index == 0:
                    value["error_code"] = "AccessDenied"
                else:
                    value["data"] = {"Items": []}
                values.append(value)
                calls.append(_audit(operation.service_name, operation.operation_name))
            calls.append(_audit("sts", "GetCallerIdentity"))
            result = {
                "isError": False,
                "structuredContent": {
                    "status": "success",
                    "return_value": {
                        "schema_version": "fyralis-aws-collector-v2",
                        "profile_name": PROFILE,
                        "account_id": ACCOUNT_ID,
                        "collector_id": collector.collector_id,
                        "region_name": "us-east-1",
                        "results": values,
                    },
                    "api_calls": calls,
                },
            }
        return McpExecutionV1(catalog=_catalog(), result=result)


def test_runner_requires_enablement_and_exact_ack_before_credentials_or_client(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    configuration = tmp_path / "aws.json"
    _configuration(configuration, enabled=False)
    calls = {"auth": 0, "client": 0}

    def forbidden_auth(config: object) -> object:
        del config
        calls["auth"] += 1
        raise AssertionError("SigV4 credentials resolved before guards")

    def forbidden_client(config: object, auth: object) -> object:
        del config, auth
        calls["client"] += 1
        raise AssertionError("provider client constructed before guards")

    monkeypatch.setattr(runner, "_sigv4_auth", forbidden_auth)
    monkeypatch.setattr(runner, "_client", forbidden_client)
    command = _arguments(configuration, tmp_path / "disabled")
    assert runner.main(command) == 1
    assert calls == {"auth": 0, "client": 0}

    _configuration(configuration, enabled=True)
    command = _arguments(configuration, tmp_path / "unacknowledged")
    command[-1] = "yes"
    assert runner.main(command) == 1
    assert calls == {"auth": 0, "client": 0}
    assert "failed safely" in capsys.readouterr().err


def test_runner_custodies_iam_denial_and_replays_without_provider(
    tmp_path: Path, monkeypatch
) -> None:
    configuration_path = tmp_path / "aws.json"
    configuration = _configuration(configuration_path)
    output = tmp_path / "qualification"
    _FakeClient.constructions = 0
    _FakeClient.calls = 0
    monkeypatch.setattr(runner, "_sigv4_auth", lambda config: object())
    monkeypatch.setattr(
        runner,
        "_client",
        lambda config, auth: _FakeClient(config.authority),
    )

    assert runner.main(_arguments(configuration_path, output)) == 0
    assert _FakeClient.constructions == 1
    assert _FakeClient.calls == 2
    receipt_bytes = (output / "qualification-receipt.json").read_bytes()
    receipt = json.loads(receipt_bytes)
    assert receipt["authority"] == {
        "scope_digest": hashlib.sha256(configuration_path.read_bytes()).hexdigest(),
        "authorization_reference": "AUTH-AWS-SYNTHETIC-001",
        "catalog_digest": _catalog().digest,
        "profile_digest": configuration.authority.generic.expected_tool_profile_digest,
        "endpoint_region": "us-east-1",
        "account_count": 1,
        "installation_generation": 1,
        "credential_reference": "secret://aws/qualification-sigv4",
    }
    assert receipt["capture"]["exchange_count"] == 2
    assert receipt["capture"]["inaccessible"] == 1
    assert receipt["capture"]["excluded"] > 0
    assert receipt["claims"] == {
        "canonical_write": False,
        "company_content_in_receipt": False,
        "credential_logged": False,
        "model_egress": False,
        "production_activation": False,
        "think_activation": False,
    }
    assert ACCOUNT_ID not in receipt_bytes.decode()
    assert PROFILE not in receipt_bytes.decode()
    assert stat_mode(output) == 0o700
    assert all(stat_mode(path) == 0o600 for path in output.rglob("*") if path.is_file())
    assert all(stat_mode(path) == 0o700 for path in output.rglob("*") if path.is_dir())

    monkeypatch.setattr(runner, "_sigv4_auth", lambda config: forbidden())
    monkeypatch.setattr(runner, "_client", lambda config, auth: forbidden())
    replay = [
        "--configuration",
        str(configuration_path),
        "--output-root",
        str(output),
        "--replay-only",
    ]
    assert runner.main(replay) == 0
    assert (output / "qualification-receipt.json").read_bytes() == receipt_bytes
    assert _FakeClient.constructions == 1
    assert _FakeClient.calls == 2


def test_runner_restarts_after_custodied_bootstrap_then_replays_provider_off(
    tmp_path: Path, monkeypatch
) -> None:
    configuration_path = tmp_path / "aws.json"
    configuration = _configuration(configuration_path)
    output = tmp_path / "qualification"

    class _InterruptedClient(_FakeClient):
        calls = 0

        async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
            script = str(arguments["script"])
            if script != aws_bootstrap_script_v2(
                self.authority.accounts[0], self.authority.endpoint_region
            ):
                type(self).calls += 1
                raise OSError("synthetic interruption after durable bootstrap custody")
            return await super().execute(tool_name, arguments)

    interrupted = _InterruptedClient(configuration.authority)
    monkeypatch.setattr(runner, "_sigv4_auth", lambda config: object())
    monkeypatch.setattr(runner, "_client", lambda config, auth: interrupted)
    assert runner.main(_arguments(configuration_path, output)) == 1
    assert _InterruptedClient.calls == 2
    receipts = tuple((output / "custody" / "receipts").glob("*.json"))
    assert len(receipts) == 1
    assert not (output / "qualification-receipt.json").exists()

    class _ResumeClient(_FakeClient):
        calls = 0

        async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
            script = str(arguments["script"])
            assert script != aws_bootstrap_script_v2(
                self.authority.accounts[0], self.authority.endpoint_region
            ), "custodied bootstrap reached the provider during restart"
            return await super().execute(tool_name, arguments)

    resumed = _ResumeClient(configuration.authority)
    monkeypatch.setattr(runner, "_client", lambda config, auth: resumed)
    assert runner.main(_arguments(configuration_path, output)) == 0
    assert _ResumeClient.calls == 1
    assert len(tuple((output / "custody" / "receipts").glob("*.json"))) == 2
    final_receipt = (output / "qualification-receipt.json").read_bytes()

    monkeypatch.setattr(runner, "_sigv4_auth", lambda config: forbidden())
    monkeypatch.setattr(runner, "_client", lambda config, auth: forbidden())
    replay = [
        "--configuration",
        str(configuration_path),
        "--output-root",
        str(output),
        "--replay-only",
    ]
    assert runner.main(replay) == 0
    assert (output / "qualification-receipt.json").read_bytes() == final_receipt
    assert _ResumeClient.calls == 1


def stat_mode(path: Path) -> int:
    return path.stat().st_mode & 0o777


def forbidden() -> object:
    raise AssertionError("provider boundary reached during replay")


def test_runner_rejects_broad_config_permissions_and_repository_output(
    tmp_path: Path, monkeypatch
) -> None:
    configuration = tmp_path / "aws.json"
    _configuration(configuration)
    configuration.chmod(0o644)
    monkeypatch.setattr(runner, "_sigv4_auth", lambda config: forbidden())
    assert runner.main(_arguments(configuration, tmp_path / "broad")) == 1

    configuration.chmod(0o600)
    repository_output = runner._REPOSITORY_ROOT / ".forbidden-aws-qualification"
    assert runner.main(_arguments(configuration, repository_output)) == 1
    assert not repository_output.exists()


def test_runner_rejects_catalog_drift_before_fixed_script_calls(
    tmp_path: Path, monkeypatch
) -> None:
    configuration = tmp_path / "aws.json"
    _configuration(configuration)
    output = tmp_path / "qualification"

    class _DriftedClient(_FakeClient):
        async def discover(self) -> McpToolCatalogV1:
            catalog = _catalog()
            first = catalog.tools[0].model_copy(update={"description": "drifted"})
            return catalog.model_copy(update={"tools": (first, *catalog.tools[1:])})

    _DriftedClient.calls = 0
    drifted = _DriftedClient(_configuration(configuration).authority)
    monkeypatch.setattr(runner, "_sigv4_auth", lambda config: object())
    monkeypatch.setattr(runner, "_client", lambda config, auth: drifted)
    assert runner.main(_arguments(configuration, output)) == 1
    assert _DriftedClient.calls == 0
    assert not (output / "custody").exists()


def test_example_is_disabled_and_artifacts_are_write_once(tmp_path: Path) -> None:
    example = runner._REPOSITORY_ROOT / "docs/examples/aws-mcp-live-qualification-config.json"
    configuration = runner.AwsLiveQualificationConfigV1.model_validate_json(
        example.read_bytes(), strict=True
    )
    assert configuration.enabled is False
    assert configuration.authority.enabled is False
    assert configuration.sigv4.credential_reference.startswith("secret://")

    artifact = tmp_path / "protected" / "receipt.json"
    runner._write_once(artifact, b"first")
    runner._write_once(artifact, b"first")
    try:
        runner._write_once(artifact, b"different")
    except ValueError as error:
        assert "different bytes" in str(error)
    else:
        raise AssertionError("write-once artifact accepted conflicting bytes")


def test_config_rejects_credential_reference_and_enablement_drift(tmp_path: Path) -> None:
    path = tmp_path / "aws.json"
    configuration = _configuration(path)
    mismatched = configuration.model_copy(
        update={
            "sigv4": runner.AwsSigV4SourceV1(
                mode="ambient",
                credential_reference="secret://aws/different",
            )
        }
    )
    path.write_text(mismatched.model_dump_json(), encoding="utf-8")
    path.chmod(0o600)
    assert runner.main(_arguments(path, tmp_path / "mismatch")) == 1

    disabled_authority = configuration.authority.model_copy(
        update={"generic": configuration.authority.generic.model_copy(update={"enabled": False})}
    )
    drifted = configuration.model_copy(update={"authority": disabled_authority})
    path.write_text(drifted.model_dump_json(), encoding="utf-8")
    path.chmod(0o600)
    assert runner.main(_arguments(path, tmp_path / "drift")) == 1
