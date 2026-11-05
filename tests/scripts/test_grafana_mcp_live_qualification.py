from __future__ import annotations

import json
import shutil
import socket
import stat
import subprocess
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import ClassVar
from urllib.request import Request, urlopen

import pytest

from fyralis.connectors.grafana import (
    GRAFANA_MCP_TOOLS,
    GrafanaAnnotationScopeV1,
    GrafanaApiProfileV1,
    GrafanaInstallationConfigV1,
    GrafanaMcpInstallationAuthorityV1,
    grafana_authority_digest_v1,
)
from fyralis.connectors.grafana.mcp_qualification import GRAFANA_MCP_IMAGE
from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.connectors.mcp import (
    McpExecutionV1,
    McpInstallationAuthorityV1,
    McpRuntimeCredentialV1,
    McpToolCatalogV1,
)
from scripts import run_grafana_mcp_live_qualification

FIXTURES = Path(__file__).parents[1] / "connectors" / "fixtures" / "grafana"
CATALOG = McpToolCatalogV1.model_validate_json(
    (FIXTURES / "mcp_v2_2_0" / "full_tool_catalog.json").read_bytes(), strict=True
)
SELECTED_CATALOG = McpToolCatalogV1.model_validate_json(
    (FIXTURES / "mcp_v2_2_0" / "selected_tool_catalog.json").read_bytes(), strict=True
)


def _authority(
    path: Path,
    *,
    catalog: McpToolCatalogV1 = CATALOG,
    server_url: str = "http://127.0.0.1:18080/mcp",
) -> None:
    source = GrafanaInstallationConfigV1(
        tenant_id="tenant-synthetic",
        source_instance_id="grafana:synthetic",
        connector_installation_id="grafana-installation-synthetic",
        installation_generation=3,
        enabled=True,
        base_url="https://grafana.example.invalid",
        credential_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_GRAFANA_SERVICE_ACCOUNT_TOKEN"
        ),
        expected_organization_id=42,
        expected_organization_name="Synthetic Operations",
        api_profile=GrafanaApiProfileV1.APP_PLATFORM_V1,
        expected_major_version=13,
        selected_dashboard_uids=("dashboard-checkout",),
        selected_alert_rule_uids=("rule-checkout-latency",),
        annotation_scopes=(GrafanaAnnotationScopeV1(dashboard_uid="dashboard-checkout"),),
    )
    authority = GrafanaMcpInstallationAuthorityV1(
        source=source,
        mcp=McpInstallationAuthorityV1(
            enabled=True,
            tenant_id=source.tenant_id,
            source_instance_id=source.source_instance_id,
            connector_installation_id=source.connector_installation_id,
            installation_generation=source.installation_generation,
            source_type="grafana",
            protocol_mode="modern",
            server_url=server_url,
            credential_reference="secret://environment/FYRALIS_GRAFANA_MCP_CALLER_TOKEN",
            allowed_tool_names=GRAFANA_MCP_TOOLS,
            expected_tool_profile_digest=catalog.profile_digest(GRAFANA_MCP_TOOLS),
        ),
        expected_principal_login="fyralis-service-account",
    )
    path.write_text(authority.model_dump_json(), encoding="utf-8")
    path.chmod(0o600)


def _native_receipt(path: Path) -> Path:
    configuration_path = path.with_name("native-configuration.json")
    configuration = GrafanaInstallationConfigV1(
        tenant_id="tenant-synthetic",
        source_instance_id="grafana:synthetic",
        connector_installation_id="grafana-installation-synthetic",
        installation_generation=3,
        enabled=True,
        base_url="https://grafana.example.invalid",
        credential_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_GRAFANA_SERVICE_ACCOUNT_TOKEN"
        ),
        expected_organization_id=42,
        expected_organization_name="Synthetic Operations",
        api_profile=GrafanaApiProfileV1.APP_PLATFORM_V1,
        expected_major_version=13,
        selected_dashboard_uids=("dashboard-checkout",),
        selected_alert_rule_uids=("rule-checkout-latency",),
        annotation_scopes=(GrafanaAnnotationScopeV1(dashboard_uid="dashboard-checkout"),),
    )
    configuration_path.write_text(configuration.model_dump_json(), encoding="utf-8")
    configuration_path.chmod(0o600)
    path.write_text(
        json.dumps(
            {
                "schema_version": "grafana-live-qualification-v1",
                "authority": {
                    "tenant_id": "tenant-synthetic",
                    "source_instance_id": "grafana:synthetic",
                    "connector_installation_id": "grafana-installation-synthetic",
                    "installation_generation": 3,
                    "organization_id": 42,
                    "authority_digest": grafana_authority_digest_v1(configuration),
                },
                "annotation_window": {
                    "from_milliseconds": 1_793_699_000_000,
                    "to_milliseconds": 1_793_701_000_000,
                },
            },
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    path.chmod(0o600)
    return configuration_path


class _FakeClient:
    execute_calls: ClassVar[list[str]] = []
    fail_on: ClassVar[str | None] = None
    forbidden: ClassVar[set[str]] = set()
    principal_organizations: ClassVar[bool | None] = True

    def __init__(
        self,
        authority: McpInstallationAuthorityV1,
        credential: McpRuntimeCredentialV1,
        **_: object,
    ) -> None:
        assert authority.server_url == "http://127.0.0.1:18080/mcp"
        assert credential.bearer_token.get_secret_value() == "synthetic-caller-token"

    async def __aenter__(self) -> _FakeClient:
        return self

    async def __aexit__(self, *_: object) -> None:
        return None

    async def discover(self) -> McpToolCatalogV1:
        return CATALOG

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        if tool_name in type(self).forbidden:
            raise AssertionError(f"custodied call repeated: {tool_name}")
        type(self).execute_calls.append(tool_name)
        if tool_name == type(self).fail_on:
            raise OSError("synthetic MCP interruption")
        fixture = {
            "user_info": "principal.json",
            "get_dashboard_by_uid": "dashboard.json",
            "alerting_rules_read": "alert_rule.json",
            "get_annotations": "annotations.json",
        }[tool_name]
        structured = json.loads((FIXTURES / "mcp_v1" / fixture).read_bytes())
        if tool_name == "user_info" and type(self).principal_organizations is None:
            structured["orgs"] = None
        return McpExecutionV1(
            catalog=CATALOG,
            result={
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(structured, sort_keys=True, separators=(",", ":")),
                    }
                ],
                "isError": False,
            },
            derived_structured_content=structured,
        )


def _discover(configuration: Path, output: Path) -> list[str]:
    return [
        "discover",
        "--configuration",
        str(configuration),
        "--output-root",
        str(output),
    ]


def test_exact_sanitized_selected_catalog_matches_pinned_full_catalog() -> None:
    selected_from_full = CATALOG.model_copy(
        update={"tools": tuple(tool for tool in CATALOG.tools if tool.name in GRAFANA_MCP_TOOLS)}
    )
    assert selected_from_full == SELECTED_CATALOG
    assert SELECTED_CATALOG.digest == CATALOG.profile_digest(GRAFANA_MCP_TOOLS)


def _capture(configuration: Path, output: Path, native: Path) -> list[str]:
    return [
        "capture",
        "--configuration",
        str(configuration),
        "--output-root",
        str(output),
        "--native-receipt",
        str(native),
        "--native-configuration",
        str(native.with_name("native-configuration.json")),
        "--annotation-from-milliseconds",
        "1793699000000",
        "--annotation-to-milliseconds",
        "1793701000000",
        "--poll-revision",
        "7",
        "--acknowledge-live-read",
    ]


def test_runner_discovers_captures_and_replays_without_provider(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    configuration = tmp_path / "grafana-mcp.json"
    native = tmp_path / "native-receipt.json"
    output = tmp_path / "qualification"
    _authority(configuration)
    _native_receipt(native)
    monkeypatch.setenv("FYRALIS_GRAFANA_MCP_CALLER_TOKEN", "synthetic-caller-token")
    monkeypatch.setattr(
        run_grafana_mcp_live_qualification, "StreamableHttpMcpClientV1", _FakeClient
    )
    _FakeClient.execute_calls = []
    _FakeClient.fail_on = None
    _FakeClient.forbidden = set()
    _FakeClient.principal_organizations = True

    assert run_grafana_mcp_live_qualification.main(_discover(configuration, output)) == 0
    discovery = json.loads((output / "discovery-receipt.json").read_bytes())
    assert discovery["server"] == {
        "catalog_digest": CATALOG.digest,
        "name": "mcp-grafana",
        "profile_digest": CATALOG.profile_digest(GRAFANA_MCP_TOOLS),
        "protocol_version": "2026-07-28",
        "version": "2.2.0",
    }
    assert discovery["server_pin"]["image_digest"].endswith(
        "697336440e34878f8e0b26a69675db8d7e97b4d0daec25ec5441c85ac6c60e81"
    )
    assert discovery["claims"] == {
        "grafana_query": False,
        "grafana_write": False,
        "provider_content_read": False,
        "provider_write": False,
        "usage_reporting": False,
    }

    assert run_grafana_mcp_live_qualification.main(_capture(configuration, output, native)) == 0
    receipt_bytes = (output / "qualification-receipt.json").read_bytes()
    receipt = json.loads(receipt_bytes)
    assert receipt["schema_version"] == "grafana-mcp-live-qualification-v1"
    assert receipt["capture"] == {
        "annotations": 1,
        "configuration_resources": 2,
        "exchange_count": 4,
        "raw_object_count": 4,
    }
    assert receipt["claims"] == {
        "database_write": False,
        "evidence_write": False,
        "grafana_query": False,
        "grafana_write": False,
        "model_egress": False,
        "provider_write": False,
        "production_qualified": False,
        "think_enabled": False,
        "usage_reporting": False,
    }
    assert _FakeClient.execute_calls == [
        "user_info",
        "get_dashboard_by_uid",
        "alerting_rules_read",
        "get_annotations",
    ]
    assert all(
        stat.S_IMODE(path.stat().st_mode) == 0o700
        for path in output.rglob("*")
        if path.is_dir()
    )
    assert "synthetic-caller-token" not in receipt_bytes.decode()
    assert "Synthetic Operator" not in receipt_bytes.decode()

    class _ForbiddenClient:
        def __init__(self, *_: object, **__: object) -> None:
            raise AssertionError("network client constructed during replay")

    monkeypatch.setattr(
        run_grafana_mcp_live_qualification, "StreamableHttpMcpClientV1", _ForbiddenClient
    )
    monkeypatch.delenv("FYRALIS_GRAFANA_MCP_CALLER_TOKEN")
    replay = [
        "replay-only",
        "--configuration",
        str(configuration),
        "--output-root",
        str(output),
        "--native-receipt",
        str(native),
        "--native-configuration",
        str(native.with_name("native-configuration.json")),
    ]
    assert run_grafana_mcp_live_qualification.main(replay) == 0
    assert (output / "qualification-receipt.json").read_bytes() == receipt_bytes
    assert "credential_logged=false" in capsys.readouterr().out


def test_runner_uses_exact_native_authority_for_service_account_organization_proof(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    configuration = tmp_path / "grafana-mcp.json"
    native = tmp_path / "native-receipt.json"
    output = tmp_path / "qualification"
    _authority(configuration)
    native_configuration = _native_receipt(native)
    monkeypatch.setenv("FYRALIS_GRAFANA_MCP_CALLER_TOKEN", "synthetic-caller-token")
    monkeypatch.setattr(
        run_grafana_mcp_live_qualification, "StreamableHttpMcpClientV1", _FakeClient
    )
    _FakeClient.execute_calls = []
    _FakeClient.fail_on = None
    _FakeClient.forbidden = set()
    _FakeClient.principal_organizations = None

    assert run_grafana_mcp_live_qualification.main(_discover(configuration, output)) == 0
    assert run_grafana_mcp_live_qualification.main(_capture(configuration, output, native)) == 0

    original = GrafanaInstallationConfigV1.model_validate_json(
        native_configuration.read_bytes(), strict=True
    )
    changed = original.model_copy(update={"expected_organization_name": "Other Organization"})
    native_configuration.write_text(changed.model_dump_json(), encoding="utf-8")
    native_configuration.chmod(0o600)
    _FakeClient.execute_calls = []
    assert run_grafana_mcp_live_qualification.main(_capture(configuration, output, native)) == 1
    assert _FakeClient.execute_calls == []
    assert "protected authorities" in capsys.readouterr().err

    native_configuration.write_text(original.model_dump_json(), encoding="utf-8")
    native_configuration.chmod(0o600)
    native_receipt = json.loads(native.read_bytes())
    native_receipt["authority"]["authority_digest"] = "0" * 64
    native.write_text(json.dumps(native_receipt), encoding="utf-8")
    native.chmod(0o600)
    assert run_grafana_mcp_live_qualification.main(_capture(configuration, output, native)) == 1
    assert _FakeClient.execute_calls == []
    assert "native Grafana authority digest" in capsys.readouterr().err
    _FakeClient.principal_organizations = True


def test_runner_resumes_exact_custodied_exchanges_without_recalling_tools(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    configuration = tmp_path / "grafana-mcp.json"
    native = tmp_path / "native-receipt.json"
    output = tmp_path / "qualification"
    _authority(configuration)
    _native_receipt(native)
    monkeypatch.setenv("FYRALIS_GRAFANA_MCP_CALLER_TOKEN", "synthetic-caller-token")
    monkeypatch.setattr(
        run_grafana_mcp_live_qualification, "StreamableHttpMcpClientV1", _FakeClient
    )
    _FakeClient.execute_calls = []
    _FakeClient.fail_on = "alerting_rules_read"
    _FakeClient.forbidden = set()

    assert run_grafana_mcp_live_qualification.main(_discover(configuration, output)) == 0
    assert run_grafana_mcp_live_qualification.main(_capture(configuration, output, native)) == 1
    assert "synthetic MCP interruption" in capsys.readouterr().err

    _FakeClient.fail_on = None
    _FakeClient.forbidden = {"user_info", "get_dashboard_by_uid"}
    assert run_grafana_mcp_live_qualification.main(_capture(configuration, output, native)) == 0
    assert (
        json.loads((output / "qualification-receipt.json").read_bytes())["capture"][
            "exchange_count"
        ]
        == 4
    )


def test_runner_rejects_unpinned_catalog_and_missing_ack_before_tool_call(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    configuration = tmp_path / "grafana-mcp.json"
    native = tmp_path / "native-receipt.json"
    output = tmp_path / "qualification"
    _authority(configuration)
    _native_receipt(native)
    monkeypatch.setenv("FYRALIS_GRAFANA_MCP_CALLER_TOKEN", "synthetic-caller-token")
    monkeypatch.setattr(
        run_grafana_mcp_live_qualification, "StreamableHttpMcpClientV1", _FakeClient
    )
    _FakeClient.execute_calls = []

    command = _capture(configuration, output, native)
    command.remove("--acknowledge-live-read")
    assert run_grafana_mcp_live_qualification.main(command) == 1
    assert _FakeClient.execute_calls == []
    assert "acknowledged" in capsys.readouterr().err

    changed = CATALOG.model_copy(update={"server_version": "2.2.1"})

    class _ChangedCatalogClient(_FakeClient):
        async def discover(self) -> McpToolCatalogV1:
            return changed

    monkeypatch.setattr(
        run_grafana_mcp_live_qualification,
        "StreamableHttpMcpClientV1",
        _ChangedCatalogClient,
    )
    assert run_grafana_mcp_live_qualification.main(_discover(configuration, output)) == 1
    assert _FakeClient.execute_calls == []
    assert "pinned catalog" in capsys.readouterr().err


def test_runner_rejects_changed_discovery_receipt_before_tool_call(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    configuration = tmp_path / "grafana-mcp.json"
    native = tmp_path / "native-receipt.json"
    output = tmp_path / "qualification"
    _authority(configuration)
    _native_receipt(native)
    monkeypatch.setenv("FYRALIS_GRAFANA_MCP_CALLER_TOKEN", "synthetic-caller-token")
    monkeypatch.setattr(
        run_grafana_mcp_live_qualification, "StreamableHttpMcpClientV1", _FakeClient
    )
    _FakeClient.execute_calls = []

    assert run_grafana_mcp_live_qualification.main(_discover(configuration, output)) == 0
    receipt_path = output / "discovery-receipt.json"
    receipt = json.loads(receipt_path.read_bytes())
    receipt["authority_digest"] = "0" * 64
    receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
    receipt_path.chmod(0o600)

    assert run_grafana_mcp_live_qualification.main(_capture(configuration, output, native)) == 1
    assert _FakeClient.execute_calls == []
    assert "changed after review" in capsys.readouterr().err


def test_runner_rejects_non_loopback_or_broadly_readable_configuration(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    configuration = tmp_path / "grafana-mcp.json"
    _authority(configuration)
    configuration.chmod(0o644)
    assert (
        run_grafana_mcp_live_qualification.main(
            _discover(configuration, tmp_path / "qualification")
        )
        == 1
    )
    assert "permissions" in capsys.readouterr().err

    _authority(configuration)
    value = GrafanaMcpInstallationAuthorityV1.model_validate_json(
        configuration.read_bytes(), strict=True
    )
    value = value.model_copy(
        update={
            "mcp": value.mcp.model_copy(
                update={"server_url": "https://mcp-grafana.example.invalid/mcp"}
            )
        }
    )
    configuration.write_text(value.model_dump_json(), encoding="utf-8")
    configuration.chmod(0o600)
    assert (
        run_grafana_mcp_live_qualification.main(_discover(configuration, tmp_path / "non-loopback"))
        == 1
    )
    assert "loopback" in capsys.readouterr().err


def _free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


class _GrafanaBackend(BaseHTTPRequestHandler):
    requests: ClassVar[list[tuple[str, str]]] = []

    def log_message(self, *_: object) -> None:
        return None

    def do_GET(self) -> None:
        type(self).requests.append(("GET", self.path))
        path = self.path.split("?", maxsplit=1)[0]
        responses: dict[str, object] = {
            "/api/user": {
                "login": "fyralis-service-account",
                "email": "grafana@example.invalid",
                "name": "Fyralis Service Account",
                "isGrafanaAdmin": False,
                "orgId": 42,
            },
            "/api/user/orgs": [{"orgId": 42, "name": "Synthetic Operations", "role": "Viewer"}],
            "/api/dashboards/uid/dashboard-checkout": {
                "dashboard": {"title": "Checkout Overview", "uid": "dashboard-checkout"},
                "meta": {"folderUid": "folder-ops"},
            },
            "/api/v1/provisioning/alert-rules/rule-checkout-latency": {
                "uid": "rule-checkout-latency",
                "title": "Checkout latency",
                "folderUID": "folder-ops",
                "ruleGroup": "checkout-slo",
                "condition": "C",
                "data": [],
                "noDataState": "NoData",
                "execErrState": "Error",
                "for": "5m",
                "orgID": 42,
                "labels": {"service": "checkout"},
                "annotations": {"dashboard_uid": "dashboard-checkout", "panel_id": "7"},
                "isPaused": False,
            },
            "/api/prometheus/grafana/api/v1/rules": {"data": {"groups": []}},
            "/api/annotations": [
                {
                    "dashboardUID": "dashboard-checkout",
                    "id": 501,
                    "panelId": 7,
                    "tags": ["deployment", "production"],
                    "text": "Deployed checkout release 482",
                    "time": 1_793_700_000_000,
                    "timeEnd": 1_793_700_300_000,
                    "userId": 17,
                    "userName": "Synthetic Operator",
                }
            ],
        }
        if path not in responses:
            self.send_response(404)
            self.end_headers()
            return
        raw = json.dumps(responses[path], separators=(",", ":")).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def test_pinned_real_server_protocol_against_fake_grafana_backend(
    tmp_path: Path, monkeypatch
) -> None:
    docker = shutil.which("docker")
    if docker is None:
        pytest.skip("Docker is unavailable")
    inspected = subprocess.run(
        [docker, "image", "inspect", GRAFANA_MCP_IMAGE],
        check=False,
        capture_output=True,
        text=True,
    )
    if inspected.returncode != 0:
        pytest.skip("Pinned Grafana MCP image is not present locally")

    backend_port = _free_port()
    mcp_port = _free_port()
    backend = ThreadingHTTPServer(("127.0.0.1", backend_port), _GrafanaBackend)
    thread = threading.Thread(target=backend.serve_forever, daemon=True)
    thread.start()
    name = f"fyralis-grafana-mcp-test-{uuid.uuid4().hex[:12]}"
    _GrafanaBackend.requests = []
    started = subprocess.run(
        [
            docker,
            "run",
            "-d",
            "--name",
            name,
            "--network",
            "host",
            "-e",
            f"GRAFANA_URL=http://127.0.0.1:{backend_port}",
            "-e",
            "GRAFANA_SERVICE_ACCOUNT_TOKEN=synthetic-provider-token",
            "-e",
            "GRAFANA_ORG_ID=42",
            "-e",
            "MCP_GRAFANA_SERVER_TOKEN=synthetic-caller-token",
            "--entrypoint",
            "/app/mcp-grafana",
            GRAFANA_MCP_IMAGE,
            "--transport=streamable-http",
            "--address",
            f"127.0.0.1:{mcp_port}",
            "--allowed-hosts",
            f"127.0.0.1:{mcp_port}",
            "--enabled-tools=user,dashboard,alerting,annotations",
            "--disable-write",
            "--disable-query",
            "--usage-stats=disabled",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        assert started.returncode == 0, started.stderr
        health = f"http://127.0.0.1:{mcp_port}/healthz"
        for _ in range(50):
            try:
                with urlopen(
                    Request(
                        health,
                        headers={"Authorization": "Bearer synthetic-caller-token"},
                    ),
                    timeout=0.2,
                ) as response:
                    if response.status == 200:
                        break
            except OSError:
                time.sleep(0.1)
        else:
            pytest.fail("pinned Grafana MCP server did not become ready")

        configuration = tmp_path / "grafana-mcp.json"
        native = tmp_path / "native-receipt.json"
        output = tmp_path / "qualification"
        _authority(configuration, server_url=f"http://127.0.0.1:{mcp_port}/mcp")
        _native_receipt(native)
        monkeypatch.setenv("FYRALIS_GRAFANA_MCP_CALLER_TOKEN", "synthetic-caller-token")

        assert run_grafana_mcp_live_qualification.main(_discover(configuration, output)) == 0
        assert run_grafana_mcp_live_qualification.main(_capture(configuration, output, native)) == 0
        receipt = json.loads((output / "qualification-receipt.json").read_bytes())
        assert receipt["capture"]["exchange_count"] == 4
        assert {method for method, _ in _GrafanaBackend.requests} == {"GET"}
        assert not any(
            "/api/ds/query" in path or path.startswith("/api/annotations/")
            for _, path in _GrafanaBackend.requests
        )
    finally:
        subprocess.run([docker, "rm", "-f", name], check=False, capture_output=True, text=True)
        backend.shutdown()
        backend.server_close()
        thread.join(timeout=2)
