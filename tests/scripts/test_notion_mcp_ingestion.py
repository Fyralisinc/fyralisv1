from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType


def _module() -> ModuleType:
    path = Path(__file__).parents[2] / "scripts" / "run_notion_mcp_ingestion.py"
    specification = importlib.util.spec_from_file_location("run_notion_mcp_ingestion", path)
    if specification is None or specification.loader is None:
        raise AssertionError("Notion MCP live runner could not be loaded")
    module = importlib.util.module_from_spec(specification)
    sys.modules[specification.name] = module
    specification.loader.exec_module(module)
    return module


def test_manual_callback_preserves_rfc9207_issuer() -> None:
    callback_type = _module()._LoopbackOAuthCallback
    callback = callback_type("http://127.0.0.1:18765/oauth/notion/callback")

    result = callback._result_from_url(
        "http://127.0.0.1:18765/oauth/notion/callback"
        "?code=synthetic&state=expected&iss=https%3A%2F%2Fmcp.notion.com"
    )

    assert result.code == "synthetic"
    assert result.state == "expected"
    assert result.iss == "https://mcp.notion.com"


def test_notion_runner_uses_initialize_negotiation() -> None:
    module = _module()
    config = module.NotionMcpLiveConfigV1(
        enabled=False,
        tenant_id="tenant-personal",
        source_instance_id="notion:personal",
        connector_installation_id="notion-personal",
        installation_generation=1,
        auth_profile=module.NotionMcpAuthProfile.OAUTH_FULL_DISCOVERY,
        expected_workspace_id="pending",
        expected_principal_id="pending",
        expected_principal_email="pending@example.com",
    )

    authority = module._authority(config.model_copy(update={"enabled": True}))

    assert authority.mcp.protocol_mode == "legacy"
    assert authority.mcp.expected_tool_profile_digest is None
