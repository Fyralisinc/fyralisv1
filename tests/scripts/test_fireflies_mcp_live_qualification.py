from __future__ import annotations

import json
from pathlib import Path
from typing import ClassVar

from pydantic import SecretStr

from fyralis.connectors.fireflies import (
    FIREFLIES_MCP_TOOLS,
    FirefliesCoverageModeV1,
    FirefliesInstallationConfigV1,
    FirefliesMcpQualificationConfigV1,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.connectors.mcp import (
    McpExecutionV1,
    McpInstallationAuthorityV1,
    McpRateLimitError,
    McpRuntimeCredentialV1,
    McpToolCatalogV1,
)
from scripts import run_fireflies_mcp_live_qualification
from tests.connectors.test_fireflies_mcp_ingestion import _catalog, _reference, _transcript


def _configuration(path: Path, *, pinned: bool) -> FirefliesMcpQualificationConfigV1:
    catalog = _catalog()
    source = FirefliesInstallationConfigV1(
        enabled=True,
        tenant_id="tenant-live-synthetic",
        source_instance_id="fireflies:mcp-live-synthetic",
        connector_installation_id="fireflies-mcp-live-synthetic",
        installation_generation=2,
        credential_reference=EnvironmentSecretReferenceV1(
            variable_name="UNUSED_NATIVE_FIREFLIES_TOKEN"
        ),
        expected_user_id="user-synthetic",
        coverage_mode=FirefliesCoverageModeV1.PRINCIPAL_ACCESSIBLE,
        limits={"page_size": 50, "max_pages": 3, "max_transcripts": 10, "max_requests": 20},
        http_limits={"max_attempts": 2, "max_retry_after_seconds": 1},
    )
    generic = McpInstallationAuthorityV1(
        enabled=True,
        tenant_id=source.tenant_id,
        source_instance_id=source.source_instance_id,
        connector_installation_id=source.connector_installation_id,
        installation_generation=source.installation_generation,
        source_type="fireflies",
        protocol_mode="modern",
        server_url="https://api.fireflies.ai/mcp",
        credential_reference="secret://environment/FYRALIS_FIREFLIES_MCP_TOKEN",
        allowed_tool_names=FIREFLIES_MCP_TOOLS,
        expected_tool_profile_digest=(
            catalog.profile_digest(FIREFLIES_MCP_TOOLS) if pinned else None
        ),
    )
    config = FirefliesMcpQualificationConfigV1(source=source, mcp=generic)
    path.write_text(config.model_dump_json(), encoding="utf-8")
    path.chmod(0o600)
    return config


class _FakeClient:
    catalog = _catalog()
    calls: ClassVar[list[tuple[str, dict[str, object]]]] = []
    forbidden: ClassVar[set[str]] = set()
    malformed_list = False
    oversized_result = False
    partial_plaintext = False

    def __init__(self, authority, credential, **kwargs) -> None:  # type: ignore[no-untyped-def]
        assert authority.server_url == "https://api.fireflies.ai/mcp"
        assert credential == McpRuntimeCredentialV1(
            bearer_token=SecretStr("synthetic-fireflies-secret")
        )
        assert kwargs["timeout_seconds"] == 30

    async def __aenter__(self):  # type: ignore[no-untyped-def]
        return self

    async def __aexit__(self, *args):  # type: ignore[no-untyped-def]
        return None

    async def discover(self) -> McpToolCatalogV1:
        return self.catalog

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        if tool_name in self.forbidden:
            raise AssertionError(f"resumed call repeated: {tool_name}")
        type(self).calls.append((tool_name, arguments))
        if tool_name == "fireflies_get_user":
            value: object = {
                "user_id": "user-synthetic",
                "name": "Secret Person",
                "email": "secret-person@example.invalid",
                "is_admin": False,
                "transcript_count": 12,
            }
        elif tool_name == "fireflies_get_transcripts":
            value = {"items": []} if self.malformed_list else [_reference()]
        elif tool_name == "fireflies_get_transcript":
            if self.partial_plaintext:
                return McpExecutionV1(
                    catalog=self.catalog,
                    result={
                        "content": [
                            {
                                "type": "text",
                                "text": (
                                    f"Id: {arguments['transcriptId']}\n"
                                    "DateString: 2026-10-02T00:00:00.000Z\n\n"
                                    "⚠️ Partial results: provider response was truncated"
                                ),
                            }
                        ],
                        "structuredContent": None,
                        "isError": False,
                    },
                    derived_structured_content=None,
                )
            value = {"transcript": _transcript(str(arguments["transcriptId"]))}
        elif tool_name == "fireflies_get_summary":
            if self.partial_plaintext:
                return McpExecutionV1(
                    catalog=self.catalog,
                    result={
                        "content": [
                            {
                                "type": "text",
                                "text": f"Id: {arguments['transcriptId']}\nSummary: unavailable",
                            }
                        ],
                        "structuredContent": None,
                        "isError": False,
                    },
                    derived_structured_content=None,
                )
            value = {
                "summary": {
                    "transcript_id": arguments["transcriptId"],
                    "action_items": "confidential action",
                }
            }
        else:  # pragma: no cover
            raise AssertionError(tool_name)
        result_text = "x" * 2_048 if self.oversized_result else "confidential provider content"
        return McpExecutionV1(
            catalog=self.catalog,
            result={
                "content": [{"type": "text", "text": result_text}],
                "structuredContent": value,
                "isError": False,
            },
            derived_structured_content=value,  # type: ignore[arg-type]
        )


def _args(config: Path, output: Path, stage: str) -> list[str]:
    result = [
        "--configuration",
        str(config),
        "--output-root",
        str(output),
        "--stage",
        stage,
    ]
    if stage in {"capture", "replay-only", "failure-replay"}:
        result.extend(
            [
                "--from-date",
                "2026-10-01T00:00:00Z",
                "--to-date",
                "2026-11-01T00:00:00Z",
            ]
        )
    if stage == "capture":
        result.append("--acknowledge-live-read")
    return result


def _prepare(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    _FakeClient.calls = []
    _FakeClient.forbidden = set()
    _FakeClient.malformed_list = False
    _FakeClient.oversized_result = False
    _FakeClient.partial_plaintext = False
    _FakeClient.catalog = _catalog()
    monkeypatch.setenv("FYRALIS_FIREFLIES_MCP_TOKEN", "synthetic-fireflies-secret")
    monkeypatch.setattr(
        run_fireflies_mcp_live_qualification,
        "StreamableHttpMcpClientV1",
        _FakeClient,
    )


def test_discover_records_exact_selected_profile_without_calling_data_tools(
    tmp_path: Path, monkeypatch
) -> None:
    _prepare(monkeypatch)
    config = tmp_path / "fireflies-mcp.json"
    _configuration(config, pinned=False)
    output = tmp_path / "discover"

    assert run_fireflies_mcp_live_qualification.main(_args(config, output, "discover")) == 0

    receipt = json.loads((output / "discover-receipt.json").read_bytes())
    assert receipt["selected_tools"] == list(FIREFLIES_MCP_TOOLS)
    assert receipt["tool_profile_digest"] == _catalog().profile_digest(FIREFLIES_MCP_TOOLS)
    assert receipt["provider_content_read"] is False
    assert _FakeClient.calls == []
    assert (output / "selected-tool-profile.json").stat().st_mode & 0o777 == 0o600


def test_capture_custodies_split_reads_and_replays_without_credential_or_client(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    _prepare(monkeypatch)
    config = tmp_path / "fireflies-mcp.json"
    _configuration(config, pinned=True)
    output = tmp_path / "capture"

    assert run_fireflies_mcp_live_qualification.main(_args(config, output, "capture")) == 0
    receipt_bytes = (output / "qualification-receipt.json").read_bytes()
    receipt = json.loads(receipt_bytes)
    assert receipt["capture"] == {
        "discovery_pages": 1,
        "exchange_count": 4,
        "meetings": 1,
        "summaries": 1,
        "transcripts": 1,
    }
    assert receipt["claims"] == {
        "database_write": False,
        "deletion_complete": False,
        "evidence_write": False,
        "fireflies_write": False,
        "model_egress": False,
        "production_qualified": False,
        "think_enabled": False,
        "webhook_lifecycle_complete": False,
        "workspace_complete": False,
    }
    assert receipt["limitations"] == {
        "inventory_numeric_timestamp_parity": "unavailable"
    }
    rendered = receipt_bytes.decode()
    for secret in (
        "synthetic-fireflies-secret",
        "Secret Person",
        "secret-person@example.invalid",
        "confidential action",
        "confidential provider content",
        "meeting-synthetic-001",
    ):
        assert secret not in rendered
    assert len(tuple((output / "observations").glob("*.json"))) == 1
    assert [name for name, _ in _FakeClient.calls] == [
        "fireflies_get_user",
        "fireflies_get_transcripts",
        "fireflies_get_transcript",
        "fireflies_get_summary",
    ]
    assert "credential_logged=false" in capsys.readouterr().out

    class _ForbiddenClient:
        def __init__(self, *args, **kwargs) -> None:  # type: ignore[no-untyped-def]
            raise AssertionError("replay constructed a provider client")

    monkeypatch.setattr(
        run_fireflies_mcp_live_qualification,
        "StreamableHttpMcpClientV1",
        _ForbiddenClient,
    )
    monkeypatch.delenv("FYRALIS_FIREFLIES_MCP_TOKEN")
    assert run_fireflies_mcp_live_qualification.main(_args(config, output, "replay-only")) == 0
    assert (output / "qualification-receipt.json").read_bytes() == receipt_bytes


def test_failure_replay_seals_explicit_partial_result_without_provider_or_dossier(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    _prepare(monkeypatch)
    config = tmp_path / "fireflies-mcp.json"
    _configuration(config, pinned=True)
    output = tmp_path / "capture"
    _FakeClient.partial_plaintext = True

    assert run_fireflies_mcp_live_qualification.main(_args(config, output, "capture")) == 1
    assert "qualified JSON object" in capsys.readouterr().err

    class _ForbiddenClient:
        def __init__(self, *args, **kwargs) -> None:  # type: ignore[no-untyped-def]
            raise AssertionError("failure replay constructed a provider client")

    monkeypatch.setattr(
        run_fireflies_mcp_live_qualification,
        "StreamableHttpMcpClientV1",
        _ForbiddenClient,
    )
    monkeypatch.delenv("FYRALIS_FIREFLIES_MCP_TOKEN")
    replay = _args(config, output, "failure-replay")
    assert run_fireflies_mcp_live_qualification.main(replay) == 0
    receipt_bytes = (output / "qualification-failure-receipt.json").read_bytes()
    receipt = json.loads(receipt_bytes)
    assert receipt["capture"] == {
        "discovery_items": 1,
        "exchange_count": 4,
        "hydration_attempts": 1,
    }
    assert receipt["terminal_disposition"] == {
        "reason": "official_transcript_explicit_partial_results",
        "status": "incomplete",
    }
    assert receipt["capabilities"] == {
        "analyses_summary": "inconclusive",
        "bounded_discovery": "pass",
        "canonical_content": "inconclusive",
        "deletion_revocation": "inconclusive",
        "full_transcript_hydration": "fail",
        "incremental_access_lifecycle": "inconclusive",
        "principal_identity": "pass",
        "webhook_lifecycle": "unsupported",
    }
    assert tuple((output / "observations").glob("*.json")) == ()
    assert "meeting-synthetic-001" not in receipt_bytes.decode()
    assert "provider response was truncated" not in receipt_bytes.decode()

    assert run_fireflies_mcp_live_qualification.main(replay) == 0
    assert (output / "qualification-failure-receipt.json").read_bytes() == receipt_bytes


def test_capture_resumes_custodied_exchanges_after_interruption(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    _prepare(monkeypatch)
    config = tmp_path / "fireflies-mcp.json"
    _configuration(config, pinned=True)
    output = tmp_path / "capture"

    class _Interrupted(_FakeClient):
        async def execute(self, tool_name, arguments):  # type: ignore[no-untyped-def]
            if tool_name == "fireflies_get_summary":
                raise OSError("synthetic interruption")
            return await super().execute(tool_name, arguments)

    monkeypatch.setattr(
        run_fireflies_mcp_live_qualification,
        "StreamableHttpMcpClientV1",
        _Interrupted,
    )
    assert run_fireflies_mcp_live_qualification.main(_args(config, output, "capture")) == 1
    assert "synthetic-fireflies-secret" not in capsys.readouterr().err

    _FakeClient.calls = []
    _FakeClient.forbidden = {
        "fireflies_get_user",
        "fireflies_get_transcripts",
        "fireflies_get_transcript",
    }
    monkeypatch.setattr(
        run_fireflies_mcp_live_qualification,
        "StreamableHttpMcpClientV1",
        _FakeClient,
    )
    assert run_fireflies_mcp_live_qualification.main(_args(config, output, "capture")) == 0
    assert _FakeClient.calls == [
        ("fireflies_get_summary", {"transcriptId": "meeting-synthetic-001"})
    ]


def test_malformed_result_is_custodied_before_capture_fails(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    _prepare(monkeypatch)
    config = tmp_path / "fireflies-mcp.json"
    _configuration(config, pinned=True)
    output = tmp_path / "capture"
    _FakeClient.malformed_list = True

    assert run_fireflies_mcp_live_qualification.main(_args(config, output, "capture")) == 1
    assert "transcript list" in capsys.readouterr().err
    raw_objects = tuple((output / "capture" / "raw").glob("*.json"))
    assert len(raw_objects) == 2


def test_oversized_result_is_rejected_before_raw_custody(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    _prepare(monkeypatch)
    config = tmp_path / "fireflies-mcp.json"
    value = _configuration(config, pinned=True)
    config.write_text(
        value.model_copy(
            update={"mcp": value.mcp.model_copy(update={"max_result_bytes": 1_024})}
        ).model_dump_json(),
        encoding="utf-8",
    )
    config.chmod(0o600)
    output = tmp_path / "capture"
    _FakeClient.oversized_result = True

    assert run_fireflies_mcp_live_qualification.main(_args(config, output, "capture")) == 1
    assert "byte bound" in capsys.readouterr().err
    assert tuple((output / "capture" / "raw").glob("*.json")) == ()


def test_capture_retries_one_rate_limit_within_the_configured_bound(
    tmp_path: Path, monkeypatch
) -> None:
    _prepare(monkeypatch)
    config = tmp_path / "fireflies-mcp.json"
    _configuration(config, pinned=True)
    output = tmp_path / "capture"

    class _RateLimited(_FakeClient):
        attempts: ClassVar[int] = 0

        async def execute(self, tool_name, arguments):  # type: ignore[no-untyped-def]
            if tool_name == "fireflies_get_transcripts":
                type(self).attempts += 1
                if type(self).attempts == 1:
                    raise McpRateLimitError(0)
            return await super().execute(tool_name, arguments)

    monkeypatch.setattr(
        run_fireflies_mcp_live_qualification,
        "StreamableHttpMcpClientV1",
        _RateLimited,
    )

    assert run_fireflies_mcp_live_qualification.main(_args(config, output, "capture")) == 0
    assert _RateLimited.attempts == 2


def test_capture_stops_at_the_source_request_bound(tmp_path: Path, monkeypatch, capsys) -> None:
    _prepare(monkeypatch)
    config = tmp_path / "fireflies-mcp.json"
    value = _configuration(config, pinned=True)
    config.write_text(
        value.model_copy(
            update={
                "source": value.source.model_copy(
                    update={"limits": value.source.limits.model_copy(update={"max_requests": 1})}
                )
            }
        ).model_dump_json(),
        encoding="utf-8",
    )
    config.chmod(0o600)
    output = tmp_path / "capture"

    assert run_fireflies_mcp_live_qualification.main(_args(config, output, "capture")) == 1
    assert "request bound" in capsys.readouterr().err
    assert [name for name, _ in _FakeClient.calls] == ["fireflies_get_user"]


def test_preflight_rejects_wrong_principal_after_exact_custody(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    _prepare(monkeypatch)
    config = tmp_path / "fireflies-mcp.json"
    value = _configuration(config, pinned=True)
    config.write_text(
        value.model_copy(
            update={
                "source": value.source.model_copy(update={"expected_user_id": "expected-other"})
            }
        ).model_dump_json(),
        encoding="utf-8",
    )
    config.chmod(0o600)
    output = tmp_path / "preflight"

    assert run_fireflies_mcp_live_qualification.main(_args(config, output, "preflight")) == 1
    assert "unexpected principal" in capsys.readouterr().err
    assert len(tuple((output / "preflight" / "raw").glob("*.json"))) == 1
    assert _FakeClient.calls == [("fireflies_get_user", {})]


def test_runner_fails_before_client_without_acknowledgement_secret_or_profile(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    _prepare(monkeypatch)
    config = tmp_path / "fireflies-mcp.json"
    _configuration(config, pinned=True)
    output = tmp_path / "capture"
    called = False

    class _ForbiddenClient:
        def __init__(self, *args, **kwargs) -> None:  # type: ignore[no-untyped-def]
            nonlocal called
            called = True

    monkeypatch.setattr(
        run_fireflies_mcp_live_qualification,
        "StreamableHttpMcpClientV1",
        _ForbiddenClient,
    )
    command = _args(config, output, "capture")
    command.remove("--acknowledge-live-read")
    assert run_fireflies_mcp_live_qualification.main(command) == 1
    assert "acknowledged" in capsys.readouterr().err
    assert not called

    command.append("--acknowledge-live-read")
    monkeypatch.delenv("FYRALIS_FIREFLIES_MCP_TOKEN")
    assert run_fireflies_mcp_live_qualification.main(command) == 1
    assert "credential reference is unavailable" in capsys.readouterr().err
    assert not called


def test_runner_rejects_unpinned_capture_unsafe_profile_and_repository_output(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    _prepare(monkeypatch)
    config = tmp_path / "fireflies-mcp.json"
    _configuration(config, pinned=False)
    assert (
        run_fireflies_mcp_live_qualification.main(_args(config, tmp_path / "unpinned", "capture"))
        == 1
    )
    assert "pinned" in capsys.readouterr().err

    _configuration(config, pinned=False)
    tools = tuple(
        tool.model_copy(update={"annotations": None})
        if tool.name == "fireflies_get_summary"
        else tool
        for tool in _catalog().tools
    )
    _FakeClient.catalog = _catalog().model_copy(update={"tools": tools})
    assert (
        run_fireflies_mcp_live_qualification.main(_args(config, tmp_path / "unsafe", "discover"))
        == 1
    )
    assert "read-only" in capsys.readouterr().err

    _FakeClient.catalog = _catalog()
    repository_output = (
        Path(run_fireflies_mcp_live_qualification.__file__).resolve().parents[1] / ".bad"
    )
    assert (
        run_fireflies_mcp_live_qualification.main(_args(config, repository_output, "discover")) == 1
    )
    assert "outside the repository" in capsys.readouterr().err
    assert not repository_output.exists()
