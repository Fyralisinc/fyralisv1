from __future__ import annotations

import json
import stat
from pathlib import Path
from typing import ClassVar

from fyralis.connectors.figma import (
    FIGMA_MCP_ENDPOINT,
    FIGMA_READ_TOOLS,
    FigmaKnownFileV1,
    FigmaMcpInstallationAuthorityV1,
    figma_read_tools_v1,
)
from fyralis.connectors.figma.qualification import FigmaLiveQualificationConfigV1
from fyralis.connectors.mcp import (
    McpExecutionV1,
    McpInstallationAuthorityV1,
    McpToolCatalogV1,
    McpToolDefinitionV1,
)
from scripts import run_figma_live_qualification as runner

_FIXTURES = Path(__file__).parents[1] / "ingestion" / "fixtures" / "figma"


def _tool(name: str) -> McpToolDefinitionV1:
    return McpToolDefinitionV1(
        name=name,
        description=f"Qualified {name}",
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "clientFrameworks": {"type": "array", "items": {"type": "string"}},
                "clientLanguages": {"type": "array", "items": {"type": "string"}},
                "fileKey": {"type": "string"},
                "nodeId": {"type": "string"},
                "recursive": {"type": "boolean"},
            },
            "required": ["fileKey"],
        },
        output_schema={"type": "object"},
        annotations={"readOnlyHint": True},
    )


def _catalog() -> McpToolCatalogV1:
    return McpToolCatalogV1(
        protocol_version="2025-11-25",
        server_name="Figma MCP",
        server_version="qualification-fixture",
        tools=tuple(_tool(name) for name in FIGMA_READ_TOOLS),
    )


def _known_files() -> tuple[FigmaKnownFileV1, ...]:
    return (
        FigmaKnownFileV1(
            file_key="AbCdEf123",
            surface="design",
            required_compartments=frozenset({"figma:approved-design"}),
        ),
        FigmaKnownFileV1(
            file_key="ZyXwVu987",
            surface="figjam",
            required_compartments=frozenset({"figma:approved-figjam"}),
        ),
    )


def _configuration(*, enabled: bool = True) -> FigmaLiveQualificationConfigV1:
    catalog = _catalog()
    known_files = _known_files()
    tools = figma_read_tools_v1(known_files)
    shared = McpInstallationAuthorityV1(
        enabled=enabled,
        tenant_id="tenant-approved",
        source_instance_id="figma:approved-known-roots",
        connector_installation_id="figma-qualification",
        installation_generation=1,
        source_type="figma",
        protocol_mode="modern",
        server_url=FIGMA_MCP_ENDPOINT,
        credential_reference="secret://environment/FYRALIS_FIGMA_OAUTH_ACCESS_TOKEN",
        allowed_tool_names=tools,
        expected_tool_profile_digest=catalog.profile_digest(tools),
    )
    authority = FigmaMcpInstallationAuthorityV1(
        enabled=enabled,
        tenant_id=shared.tenant_id,
        source_instance_id=shared.source_instance_id,
        connector_installation_id=shared.connector_installation_id,
        installation_generation=shared.installation_generation,
        known_files=known_files,
        client_languages=("typescript",),
        client_frameworks=("react",),
        mcp=shared,
    )
    return FigmaLiveQualificationConfigV1(
        enabled=enabled,
        authorization_reference="approval://figma-qualification-001",
        authority=authority,
        expected_catalog=catalog,
    )


def _write_configuration(path: Path, *, enabled: bool = True) -> FigmaLiveQualificationConfigV1:
    configuration = _configuration(enabled=enabled)
    path.write_text(configuration.model_dump_json(), encoding="utf-8")
    path.chmod(0o600)
    return configuration


def _result(name: str) -> dict[str, object]:
    return json.loads((_FIXTURES / f"{name}_result.json").read_text(encoding="utf-8"))


def _results() -> dict[tuple[str, str, str | None], dict[str, object]]:
    return {
        ("get_metadata", "AbCdEf123", None): _result("metadata_root"),
        ("get_metadata", "AbCdEf123", "1:1"): _result("metadata_page_one"),
        ("get_metadata", "AbCdEf123", "2:2"): _result("metadata_page_two"),
        ("get_design_context", "AbCdEf123", "10:20"): _result("design_context_motion"),
        ("get_design_context", "AbCdEf123", "20:20"): _result("design_context"),
        ("get_design_context", "*", None): _result("design_context"),
        ("get_variable_defs", "*", None): _result("variable_defs"),
        ("get_code_connect_map", "*", None): _result("code_connect_map"),
        ("get_motion_context", "*", None): _result("motion_context"),
        ("get_figjam", "ZyXwVu987", None): _result("figjam"),
    }


class _Client:
    constructed = 0
    executions: ClassVar[list[tuple[str, dict[str, object]]]] = []

    def __init__(self, configuration: FigmaLiveQualificationConfigV1, secret: str) -> None:
        type(self).constructed += 1
        assert secret == "synthetic-oauth-access-token"
        self.catalog = configuration.expected_catalog
        self.results = _results()

    async def __aenter__(self) -> _Client:
        return self

    async def __aexit__(self, *args: object) -> None:
        return None

    async def discover(self) -> McpToolCatalogV1:
        return self.catalog

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        type(self).executions.append((tool_name, arguments))
        key = (tool_name, str(arguments["fileKey"]), arguments.get("nodeId"))
        result = self.results.get(key) or self.results[(tool_name, "*", None)]
        return McpExecutionV1(catalog=self.catalog, result=result)  # type: ignore[arg-type]


def _arguments(configuration: Path, output: Path, scope_digest: str) -> list[str]:
    return [
        "--configuration",
        str(configuration),
        "--output-root",
        str(output),
        "--acknowledge-live-read",
        scope_digest,
    ]


def test_runner_captures_exact_known_roots_and_replays_without_provider(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    configuration_path = tmp_path / "figma.json"
    configuration = _write_configuration(configuration_path)
    output = tmp_path / "qualification"
    monkeypatch.setenv("FYRALIS_FIGMA_OAUTH_ACCESS_TOKEN", "synthetic-oauth-access-token")
    monkeypatch.setattr(runner, "_live_client", _Client)
    _Client.constructed = 0
    _Client.executions = []

    command = _arguments(configuration_path, output, configuration.scope_digest)
    assert runner.main(command) == 0
    receipt_bytes = (output / "qualification-receipt.json").read_bytes()
    receipt = json.loads(receipt_bytes)
    assert receipt["capture"] == {
        "calls": 14,
        "items": 9,
        "known_roots": 2,
        "pagination_disposition": "not_supported_by_selected_tool",
        "snapshots": 14,
        "total_custodied_exchange_bytes": receipt["capture"]["total_custodied_exchange_bytes"],
    }
    assert receipt["claims"] == {
        "canonical_write": False,
        "company_content_in_receipt": False,
        "figma_write": False,
        "model_egress": False,
        "production_activation": False,
        "think_activation": False,
        "workspace_complete": False,
    }
    assert {item["surface"] for item in receipt["coverage"]} == {"design", "figjam"}
    assert all(item["workspace_complete"] is False for item in receipt["coverage"])
    assert "AbCdEf123" not in receipt_bytes.decode()
    assert "Checkout" not in receipt_bytes.decode()
    assert "synthetic-oauth-access-token" not in receipt_bytes.decode()
    assert all("nodeId" not in arguments for name, arguments in _Client.executions[:1])
    assert _Client.constructed == 1
    assert stat.S_IMODE(output.stat().st_mode) == 0o700
    assert all(
        stat.S_IMODE(path.stat().st_mode) == 0o600 for path in output.rglob("*") if path.is_file()
    )
    assert all(
        stat.S_IMODE(path.stat().st_mode) == 0o700 for path in output.rglob("*") if path.is_dir()
    )

    class _ForbiddenClient:
        def __init__(self, *args: object, **kwargs: object) -> None:
            raise AssertionError("provider client constructed during replay/restart")

    monkeypatch.setattr(runner, "_live_client", _ForbiddenClient)
    monkeypatch.delenv("FYRALIS_FIGMA_OAUTH_ACCESS_TOKEN")
    replay = [
        "--configuration",
        str(configuration_path),
        "--output-root",
        str(output),
        "--replay-only",
    ]
    assert runner.main(replay) == 0
    assert (output / "qualification-receipt.json").read_bytes() == receipt_bytes
    assert runner.main(command) == 0
    assert (output / "qualification-receipt.json").read_bytes() == receipt_bytes

    (output / "captured-run.json").unlink()
    (output / "qualification-receipt.json").unlink()
    assert runner.main(replay) == 0
    assert (output / "qualification-receipt.json").read_bytes() == receipt_bytes
    assert "company_content_in_receipt=false" in capsys.readouterr().out


def test_runner_rejects_missing_or_wrong_exact_acknowledgement_before_client(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    configuration_path = tmp_path / "figma.json"
    configuration = _write_configuration(configuration_path)
    output = tmp_path / "qualification"
    constructed = False

    def forbidden(*args: object, **kwargs: object) -> object:
        nonlocal constructed
        constructed = True
        raise AssertionError("provider client must not be constructed")

    monkeypatch.setattr(runner, "_live_client", forbidden)
    monkeypatch.setenv("FYRALIS_FIGMA_OAUTH_ACCESS_TOKEN", "synthetic-oauth-access-token")
    base = ["--configuration", str(configuration_path), "--output-root", str(output)]
    assert runner.main(base) == 1
    assert runner.main([*base, "--acknowledge-live-read", "0" * 64]) == 1
    assert constructed is False
    assert "exact scope" in capsys.readouterr().err

    changed = configuration.model_copy(
        update={"authorization_reference": "approval://figma-qualification-002"}
    )
    configuration_path.write_text(changed.model_dump_json(), encoding="utf-8")
    configuration_path.chmod(0o600)
    assert runner.main(_arguments(configuration_path, output, configuration.scope_digest)) == 1
    assert constructed is False


def test_full_catalog_mismatch_stops_before_any_tool_execution(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    configuration_path = tmp_path / "figma.json"
    configuration = _write_configuration(configuration_path)
    output = tmp_path / "qualification"
    monkeypatch.setenv("FYRALIS_FIGMA_OAUTH_ACCESS_TOKEN", "synthetic-oauth-access-token")

    class _CatalogDriftClient(_Client):
        async def discover(self) -> McpToolCatalogV1:
            return self.catalog.model_copy(
                update={"tools": (*self.catalog.tools, _tool("create_design"))}
            )

    _CatalogDriftClient.executions = []
    monkeypatch.setattr(runner, "_live_client", _CatalogDriftClient)

    assert runner.main(_arguments(configuration_path, output, configuration.scope_digest)) == 1
    assert _CatalogDriftClient.executions == []
    assert (output / "catalog.json").is_file()
    assert "full catalog changed" in capsys.readouterr().err


def test_interrupted_restart_reuses_custodied_prefix_and_fetches_only_missing_exchanges(
    tmp_path: Path, monkeypatch
) -> None:
    configuration_path = tmp_path / "figma.json"
    configuration = _write_configuration(configuration_path)
    output = tmp_path / "qualification"
    command = _arguments(configuration_path, output, configuration.scope_digest)
    monkeypatch.setenv("FYRALIS_FIGMA_OAUTH_ACCESS_TOKEN", "synthetic-oauth-access-token")

    class _InterruptedClient(_Client):
        async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
            if len(type(self).executions) == 1:
                raise OSError("synthetic interruption after first custodied exchange")
            return await super().execute(tool_name, arguments)

    _InterruptedClient.executions = []
    monkeypatch.setattr(runner, "_live_client", _InterruptedClient)
    assert runner.main(command) == 1
    assert len(_InterruptedClient.executions) == 1
    first_call = _InterruptedClient.executions[0]
    assert first_call[0] == "get_metadata"
    assert first_call[1]["fileKey"] == "AbCdEf123"
    assert "nodeId" not in first_call[1]

    class _ResumeClient(_Client):
        pass

    _ResumeClient.executions = []
    monkeypatch.setattr(runner, "_live_client", _ResumeClient)
    assert runner.main(command) == 0
    assert len(_ResumeClient.executions) == 13
    assert first_call not in _ResumeClient.executions
    receipt_bytes = (output / "qualification-receipt.json").read_bytes()

    class _ForbiddenClient:
        def __init__(self, *args: object, **kwargs: object) -> None:
            raise AssertionError("provider client constructed during provider-off replay")

    monkeypatch.setattr(runner, "_live_client", _ForbiddenClient)
    monkeypatch.delenv("FYRALIS_FIGMA_OAUTH_ACCESS_TOKEN")
    replay = [
        "--configuration",
        str(configuration_path),
        "--output-root",
        str(output),
        "--replay-only",
    ]
    assert runner.main(replay) == 0
    assert (output / "qualification-receipt.json").read_bytes() == receipt_bytes


def test_disabled_configuration_and_repository_output_fail_before_provider(
    tmp_path: Path, monkeypatch
) -> None:
    configuration_path = tmp_path / "figma.json"
    configuration = _write_configuration(configuration_path, enabled=False)
    constructed = False

    def forbidden(*args: object, **kwargs: object) -> object:
        nonlocal constructed
        constructed = True
        raise AssertionError("provider client must not be constructed")

    monkeypatch.setattr(runner, "_live_client", forbidden)
    assert (
        runner.main(_arguments(configuration_path, tmp_path / "out", configuration.scope_digest))
        == 1
    )
    assert constructed is False

    enabled = _write_configuration(configuration_path)
    assert (
        runner.main(
            _arguments(
                configuration_path, runner._REPOSITORY_ROOT / "forbidden", enabled.scope_digest
            )
        )
        == 1
    )
    assert constructed is False


def test_repository_configuration_fails_before_provider(tmp_path: Path, monkeypatch) -> None:
    repository = tmp_path / "repository"
    repository.mkdir()
    configuration_path = repository / "figma.json"
    configuration = _write_configuration(configuration_path)
    constructed = False

    def forbidden(*args: object, **kwargs: object) -> object:
        nonlocal constructed
        constructed = True
        raise AssertionError("provider client must not be constructed")

    monkeypatch.setattr(runner, "_REPOSITORY_ROOT", repository.resolve())
    monkeypatch.setattr(runner, "_live_client", forbidden)
    monkeypatch.setenv("FYRALIS_FIGMA_OAUTH_ACCESS_TOKEN", "synthetic-oauth-access-token")
    assert (
        runner.main(_arguments(configuration_path, tmp_path / "output", configuration.scope_digest))
        == 1
    )
    assert constructed is False
