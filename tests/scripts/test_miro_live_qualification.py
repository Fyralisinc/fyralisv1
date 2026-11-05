from __future__ import annotations

import asyncio
import copy
import json
import stat
from datetime import UTC, datetime
from pathlib import Path
from typing import ClassVar, cast

from pydantic import JsonValue

from fyralis.connectors.mcp import (
    McpExecutionV1,
    McpIngestionError,
    McpInstallationAuthorityV1,
    McpRateLimitError,
    McpRuntimeCredentialV1,
    McpToolCatalogV1,
)
from fyralis.connectors.miro import MIRO_READ_TOOLS, MiroMcpAuthorityV2
from fyralis.foundation import SourceInstanceId, TenantId
from scripts import run_miro_live_qualification

_FIXTURES = Path(__file__).parents[1] / "ingestion" / "fixtures" / "miro"


def _catalog() -> McpToolCatalogV1:
    return McpToolCatalogV1.model_validate_json(
        (_FIXTURES / "catalog-v2.json").read_bytes(), strict=True
    )


def _calls() -> list[dict[str, object]]:
    return json.loads((_FIXTURES / "team-run-v2.json").read_text())  # type: ignore[no-any-return]


def _configuration(
    path: Path,
    *,
    enabled: bool = True,
    team_id: str = "team-1",
    excluded_board_ids: tuple[str, ...] = (),
) -> run_miro_live_qualification.MiroLiveQualificationConfigV1:
    catalog = _catalog()
    generic = McpInstallationAuthorityV1(
        enabled=enabled,
        tenant_id=TenantId("tenant-synthetic"),
        source_instance_id=SourceInstanceId(f"miro:{team_id}"),
        connector_installation_id="miro-synthetic-installation",
        installation_generation=1,
        source_type="miro",
        server_url="https://mcp.miro.com",
        credential_reference="secret://environment/FYRALIS_MIRO_OAUTH_ACCESS_TOKEN",
        allowed_tool_names=MIRO_READ_TOOLS,
        expected_tool_profile_digest=catalog.profile_digest(MIRO_READ_TOOLS),
    )
    configuration = run_miro_live_qualification.MiroLiveQualificationConfigV1(
        authority=MiroMcpAuthorityV2(
            enabled=enabled,
            tenant_id=TenantId("tenant-synthetic"),
            source_instance_id=SourceInstanceId(f"miro:{team_id}"),
            connector_installation_id="miro-synthetic-installation",
            installation_generation=1,
            team_id=team_id,
            excluded_board_ids=excluded_board_ids,
            maximum_calls=100,
            maximum_items=1_000,
            maximum_total_result_bytes=10_000_000,
            mcp=generic,
        ),
        observed_at=datetime(2026, 11, 4, 9, tzinfo=UTC),
        expected_catalog_digest=catalog.digest,
        approved_oauth_scopes=("boards:read", "identity:read"),
        credential_environment_variable="FYRALIS_MIRO_OAUTH_ACCESS_TOKEN",
        authorization_reference="synthetic-authorization-reference",
    )
    path.write_text(configuration.model_dump_json(), encoding="utf-8")
    path.chmod(0o600)
    return configuration


class _LiveClient:
    starts = 0
    calls = _calls()
    failure: Exception | None = None
    failure_at: int | None = None
    requested: ClassVar[list[tuple[str, dict[str, object]]]] = []

    def __init__(
        self,
        authority: McpInstallationAuthorityV1,
        credential: McpRuntimeCredentialV1,
    ) -> None:
        type(self).starts += 1
        assert authority.server_url == "https://mcp.miro.com"
        assert credential.bearer_token.get_secret_value() == "synthetic-oauth-token"
        self.catalog = _catalog()
        self.offset = 0

    async def __aenter__(self) -> _LiveClient:
        return self

    async def __aexit__(self, *args: object) -> None:
        del args

    async def discover(self) -> McpToolCatalogV1:
        return self.catalog

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        type(self).requested.append((tool_name, arguments))
        if self.failure is not None and (self.failure_at is None or self.failure_at == self.offset):
            raise self.failure
        expected = self.calls[self.offset]
        assert (tool_name, arguments) == (expected["tool"], expected["arguments"])
        self.offset += 1
        return McpExecutionV1(
            catalog=self.catalog,
            result={
                "structuredContent": cast(JsonValue, expected["structuredContent"]),
                "isError": cast(bool, expected.get("isError", False)),
            },
        )


def _arguments(config: Path, output: Path, scope_digest: str) -> list[str]:
    return [
        "--configuration",
        str(config),
        "--output-root",
        str(output),
        "--acknowledge-live-read",
        scope_digest,
    ]


def test_runner_seals_v3_custody_and_replays_without_provider_client(
    tmp_path: Path, monkeypatch
) -> None:
    config = tmp_path / "miro.json"
    configuration = _configuration(config)
    scope_digest = run_miro_live_qualification._scope_digest(configuration)
    output = tmp_path / "qualification"
    monkeypatch.setenv("FYRALIS_MIRO_OAUTH_ACCESS_TOKEN", "synthetic-oauth-token")
    monkeypatch.setattr(run_miro_live_qualification, "StreamableHttpMcpClientV1", _LiveClient)
    _LiveClient.starts = 0
    _LiveClient.failure = None
    _LiveClient.failure_at = None
    _LiveClient.calls = _calls()
    _LiveClient.requested = []

    assert run_miro_live_qualification.main(_arguments(config, output, scope_digest)) == 0
    assert _LiveClient.starts == 1
    receipt_raw = (output / "qualification-receipt.json").read_bytes()
    receipt = json.loads(receipt_raw)
    assert receipt["capture"]["calls"] == 20
    assert receipt["coverage"] == {
        "absence_is_deletion_evidence": False,
        "board_search_enumeration_available": True,
        "certified_team_inventory_complete": False,
        "discovered_board_count": 2,
        "discovery_surfaces_exhausted": True,
        "excluded_board_count": 0,
        "inaccessible_board_count": 0,
        "observed_board_count": 2,
        "unassigned_board_count": 1,
        "unsearchable_board_count": 0,
    }
    assert receipt["claims"]["production_qualified"] is False
    assert receipt["catalogue"]["write_tools_allowed"] is False
    assert stat.S_IMODE(output.stat().st_mode) == 0o700
    assert stat.S_IMODE((output / "capture" / "manifest.json").stat().st_mode) == 0o600
    assert len(tuple((output / "capture" / "objects").glob("*.json"))) == 20

    class _ForbiddenClient:
        def __init__(self, *args: object, **kwargs: object) -> None:
            del args, kwargs
            raise AssertionError("provider client constructed during replay")

    monkeypatch.setattr(run_miro_live_qualification, "StreamableHttpMcpClientV1", _ForbiddenClient)
    monkeypatch.delenv("FYRALIS_MIRO_OAUTH_ACCESS_TOKEN")
    replay = [
        "--configuration",
        str(config),
        "--output-root",
        str(output),
        "--replay-only",
    ]
    assert run_miro_live_qualification.main(replay) == 0
    assert (output / "qualification-receipt.json").read_bytes() == receipt_raw
    proof = json.loads((output / "provider-off-replay.json").read_bytes())
    assert proof["provider_client_constructed"] is False
    assert proof["replay_equal"] is True


def test_runner_rejects_missing_or_stale_exact_scope_before_secret_or_client(
    tmp_path: Path, monkeypatch
) -> None:
    config = tmp_path / "miro.json"
    configuration = _configuration(config)
    original_scope = run_miro_live_qualification._scope_digest(configuration)
    output = tmp_path / "qualification"

    class _ForbiddenClient:
        def __init__(self, *args: object, **kwargs: object) -> None:
            del args, kwargs
            raise AssertionError("provider client constructed before acknowledgement")

    monkeypatch.setattr(
        run_miro_live_qualification,
        "_credential_value",
        lambda configuration: (_ for _ in ()).throw(
            AssertionError("secret reference read before acknowledgement")
        ),
    )
    monkeypatch.setattr(run_miro_live_qualification, "StreamableHttpMcpClientV1", _ForbiddenClient)
    missing = _arguments(config, output, original_scope)
    missing.remove("--acknowledge-live-read")
    missing.remove(original_scope)
    assert run_miro_live_qualification.main(missing) == 1
    assert not output.exists()

    changed = _configuration(config, excluded_board_ids=("board-2",))
    assert run_miro_live_qualification._scope_digest(changed) != original_scope
    assert run_miro_live_qualification.main(_arguments(config, output, original_scope)) == 1
    assert not output.exists()


def test_interrupted_live_run_replays_custodied_prefix_then_fetches_only_missing_suffix(
    tmp_path: Path, monkeypatch
) -> None:
    config = tmp_path / "miro.json"
    configuration = _configuration(config)
    scope = run_miro_live_qualification._scope_digest(configuration)
    output = tmp_path / "qualification"
    all_calls = _calls()
    monkeypatch.setenv("FYRALIS_MIRO_OAUTH_ACCESS_TOKEN", "synthetic-oauth-token")
    monkeypatch.setattr(run_miro_live_qualification, "StreamableHttpMcpClientV1", _LiveClient)

    _LiveClient.starts = 0
    _LiveClient.calls = all_calls
    _LiveClient.failure = McpIngestionError("synthetic interruption")
    _LiveClient.failure_at = 3
    _LiveClient.requested = []
    assert run_miro_live_qualification.main(_arguments(config, output, scope)) == 1
    assert len(tuple((output / "capture" / "checkpoints").glob("*.json"))) == 3
    assert len(tuple((output / "capture" / "objects").glob("*.json"))) == 3

    _LiveClient.calls = all_calls[3:]
    _LiveClient.failure = None
    _LiveClient.failure_at = None
    _LiveClient.requested = []
    assert run_miro_live_qualification.main(_arguments(config, output, scope)) == 0
    assert _LiveClient.requested == [
        (cast(str, item["tool"]), cast(dict[str, object], item["arguments"]))
        for item in all_calls[3:]
    ]
    receipt_raw = (output / "qualification-receipt.json").read_bytes()
    proofs = tuple((output / "restart-proofs").glob("*.json"))
    assert len(proofs) == 1
    proof = json.loads(proofs[0].read_bytes())
    assert proof["custodied_prefix_calls"] == 3
    assert proof["provider_suffix_calls"] == 17
    assert proof["prefix_refetched"] is False

    class _ForbiddenClient:
        def __init__(self, *args: object, **kwargs: object) -> None:
            del args, kwargs
            raise AssertionError("provider client constructed during provider-off replay")

    monkeypatch.setattr(run_miro_live_qualification, "StreamableHttpMcpClientV1", _ForbiddenClient)
    monkeypatch.delenv("FYRALIS_MIRO_OAUTH_ACCESS_TOKEN")
    assert (
        run_miro_live_qualification.main(
            [
                "--configuration",
                str(config),
                "--output-root",
                str(output),
                "--replay-only",
            ]
        )
        == 0
    )
    assert (output / "qualification-receipt.json").read_bytes() == receipt_raw


def test_disabled_config_and_team_identity_mismatch_fail_before_client(
    tmp_path: Path, monkeypatch
) -> None:
    config = tmp_path / "miro.json"
    configuration = _configuration(config, enabled=False)
    scope = run_miro_live_qualification._scope_digest(configuration)

    class _ForbiddenClient:
        def __init__(self, *args: object, **kwargs: object) -> None:
            del args, kwargs
            raise AssertionError("disabled config constructed a provider client")

    monkeypatch.setattr(run_miro_live_qualification, "StreamableHttpMcpClientV1", _ForbiddenClient)
    assert run_miro_live_qualification.main(_arguments(config, tmp_path / "out", scope)) == 1

    value = json.loads(config.read_text())
    value["authority"]["source_instance_id"] = "miro:other-team"
    config.write_text(json.dumps(value), encoding="utf-8")
    config.chmod(0o600)
    assert (
        run_miro_live_qualification.main(["--configuration", str(config), "--print-scope-digest"])
        == 1
    )


def test_pinned_client_rejects_write_and_catalog_drift_before_delegate_call() -> None:
    catalog = _catalog()

    class _Delegate:
        calls = 0

        async def discover(self) -> McpToolCatalogV1:
            return catalog

        async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
            del tool_name, arguments
            self.calls += 1
            return McpExecutionV1(catalog=catalog, result={"structuredContent": {}})

    delegate = _Delegate()
    pinned = run_miro_live_qualification._PinnedMiroClient(
        delegate,
        expected_catalog_digest=catalog.digest,
        expected_profile_digest=catalog.profile_digest(MIRO_READ_TOOLS),
    )
    try:
        asyncio.run(pinned.execute("board_delete", {"team_id": "team-1"}))
    except McpIngestionError as error:
        assert "write or unknown" in str(error)
    else:
        raise AssertionError("write tool was accepted")
    assert delegate.calls == 0

    drifted = copy.deepcopy(catalog).model_copy(update={"server_version": "changed"})

    class _Drifted(_Delegate):
        async def discover(self) -> McpToolCatalogV1:
            return drifted

    drifted_pinned = run_miro_live_qualification._PinnedMiroClient(
        _Drifted(),
        expected_catalog_digest=catalog.digest,
        expected_profile_digest=catalog.profile_digest(MIRO_READ_TOOLS),
    )
    try:
        asyncio.run(drifted_pinned.discover())
    except McpIngestionError as error:
        assert "complete catalogue changed" in str(error)
    else:
        raise AssertionError("catalogue drift was accepted")


def test_rate_limit_writes_only_content_free_disposition(tmp_path: Path, monkeypatch) -> None:
    config = tmp_path / "miro.json"
    configuration = _configuration(config)
    scope = run_miro_live_qualification._scope_digest(configuration)
    output = tmp_path / "qualification"
    monkeypatch.setenv("FYRALIS_MIRO_OAUTH_ACCESS_TOKEN", "synthetic-oauth-token")
    monkeypatch.setattr(run_miro_live_qualification, "StreamableHttpMcpClientV1", _LiveClient)
    _LiveClient.failure = McpRateLimitError(17)
    _LiveClient.failure_at = None
    _LiveClient.starts = 0

    assert run_miro_live_qualification.main(_arguments(config, output, scope)) == 1
    failures = tuple((output / "failures").glob("*.json"))
    assert len(failures) == 1
    failure = json.loads(failures[0].read_bytes())
    assert failure["disposition"] == "rate_limited"
    assert failure["retry_after_seconds"] == 17
    assert "synthetic-oauth-token" not in failures[0].read_text()
