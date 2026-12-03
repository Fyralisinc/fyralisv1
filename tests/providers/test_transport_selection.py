"""An injected/metered transport cannot silently escape through native tools."""

import pytest

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import SemanticModelPreflightError


def test_custom_terminal_transport_requires_explicit_native_transport_before_contact(monkeypatch):
    import fyralis.providers.codex_cli as module

    contacts = []

    def forbidden(*args, **kwargs):
        contacts.append(True)
        raise AssertionError("The injected transport was bypassed")

    monkeypatch.setattr(module, "_run_process", forbidden)
    provider = CodexCliProvider(CodexCliConfig(), runner=forbidden)
    with pytest.raises(SemanticModelPreflightError, match="native_tool_runner_required"):
        provider._tool_runner(
            ("injected",),
            "private author prompt",
            "/synthetic",
            10,
            {"MCP": "secret"},
            lambda: None,
        )
    assert contacts == []


def test_explicit_native_transport_retains_mcp_environment_and_abort(monkeypatch):
    import fyralis.providers.codex_cli as module

    def forbidden(*args, **kwargs):
        raise AssertionError("Default transport must not be used")

    monkeypatch.setattr(module, "_run_process", forbidden)
    seen = []

    def native(*args):
        seen.append(args)
        return "transport-result"

    provider = CodexCliProvider(CodexCliConfig(), runner=forbidden, tool_runner=native)

    def abort():
        pass

    arguments = (("injected",), "private prompt", "/synthetic", 10, {"MCP": "secret"}, abort)
    assert provider._tool_runner(*arguments) == "transport-result"
    assert seen == [arguments]


def test_reported_cli_usage_stays_with_its_concurrent_invocation(monkeypatch, tmp_path):
    import subprocess
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    import fyralis.providers.codex_cli as module

    both_reported = Barrier(2)

    def process(command, prompt, workspace, timeout, *, diagnostic_sink):
        diagnostic_sink(
            {
                "event": "cli_progress",
                "cli_event": "turn.completed",
                "usage": {"input_tokens": int(prompt)},
            }
        )
        both_reported.wait(timeout=5)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(module, "_run_process", process)
    provider = CodexCliProvider(CodexCliConfig())

    def invoke(tokens):
        provider._runner(("injected",), str(tokens), tmp_path, 10)
        usage = provider.consume_reported_usage()
        assert provider.consume_reported_usage() is None
        return usage["input_tokens"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(invoke, (17, 29))) == [17, 29]
    assert provider.consume_reported_usage() is None
