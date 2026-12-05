"""The retired core reviewer has no selectable provider or native MCP transport."""

import asyncio
import inspect

import pytest

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_cli import _mcp_command_config
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from tests.providers.test_interaction_contracts import sdk_client


def test_codex_provider_exposes_authoring_without_a_core_reviewer_entry_or_flag():
    def forbidden(*args, **kwargs):
        pytest.fail("Retired review inventory must not contact a provider")

    provider = CodexCliProvider(CodexCliConfig(), runner=forbidden, tool_runner=forbidden)
    assert provider.supports_atomic_joint_staging
    assert callable(provider.propose_atomic_joint_batch)
    for name in (
        "review_core_goal_participation",
        "_review_core_goal_participation_terminal",
        "requires_core_goal_participation_review",
        "supports_core_goal_participation_acquisition",
    ):
        assert not hasattr(provider, name)


def test_retired_core_review_cannot_be_selected_through_mcp_constructor_or_cli_config():
    parameters = inspect.signature(CodexSearchMcpServer).parameters
    assert not any("core_goal" in name for name in parameters)
    assert "core_goal_review_enabled" not in inspect.signature(_mcp_command_config).parameters
    with pytest.raises(TypeError, match="core_goal_review_submit"):
        CodexSearchMcpServer(None, core_goal_review_submit=lambda value: value)
    with pytest.raises(TypeError, match="core_goal_review_enabled"):
        _mcp_command_config("http://fixture", "TOKEN", 10, core_goal_review_enabled=True)


def test_actual_native_registry_has_no_core_review_submission_tool():
    calls = []
    server = CodexSearchMcpServer(lambda query: calls.append(query))

    async def exercise():
        async with sdk_client(server) as sdk:
            names = {tool.name for tool in (await sdk.list_tools()).tools}
            assert names == {"search_memory"}
            assert "submit_core_goal_participation" not in names
            refused = await sdk.call_tool("submit_core_goal_participation", {"result": {}})
            assert refused.is_error
            assert calls == []

    with server:
        asyncio.run(exercise())


def test_current_author_guidance_preserves_roles_without_promising_a_later_semantic_review():
    from fyralis.providers.codex_cli import _atomic_joint_prompt
    from tests.support.providers_question_review import fixture

    request, _ = fixture()
    prompt = _atomic_joint_prompt(
        request,
        [],
        goal_lookup_enabled=False,
        investigation_lookup_enabled=False,
        repair_feedback=None,
    )
    assert "Preserve people whose source-supported involvement matters to the pursuit" in prompt
    assert "validates the joint proposal, and commits accepted changes" in prompt
    assert "Successful validation is not proof of correct interpretation." in prompt
    assert "atomic canonical publication; a current authority or admission failure" in prompt
    assert "publication independently checks participation" not in prompt
    assert "reviewer is a check" not in prompt
    assert "The host independently reviews configured semantics" not in prompt
