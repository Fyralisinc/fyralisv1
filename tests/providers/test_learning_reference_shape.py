"""A reference-only correction cannot delete frozen result structure."""

import asyncio
import json
import subprocess
from copy import deepcopy
from pathlib import Path

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers import CodexCliConfig, CodexCliProtocolError, CodexCliProvider
from fyralis.providers.learning_wire import decode_learning_effect
from tests.providers.test_learning_effect_wire import _context, _learned_effect


@pytest.mark.parametrize("shape", ["related", "cases", "assessment"])
def test_reference_correction_shape_changes_reject_without_host_exception(shape):
    context = _context()
    acknowledged = []
    provider = CodexCliProvider(CodexCliConfig())
    _learning_controls = provider._learning_question_tools(
        context,
        lambda _: {},
        lambda value: acknowledged.append(value) or {"status": "accepted"},
        lambda: context,
        read_entry_version_ids={"entry-0", "entry-1"},
        decode_submission=lambda envelope: decode_learning_effect(envelope, context),
    )
    submit = _learning_controls.submit
    accepted = _learning_controls.accepted
    effect = _learned_effect()
    if shape == "related":
        effect["assessment"]["related_entry_version_ids"] = [
            "entry-0",
            "entry-1",
            "unissued-other-question",
        ]
    else:
        effect["assessment"]["cases"][1]["observations"][0]["entry_version_id"] = (
            "unissued-other-question"
        )
    feedback = submit({"result": effect})
    assert feedback["status"] == "rejected" and feedback["remaining_repairs"] == 1
    changed = deepcopy(effect)
    if shape == "related":
        changed["assessment"]["related_entry_version_ids"].pop()
    elif shape == "cases":
        changed["assessment"]["cases"].pop()
    else:
        changed = {"decision": "no_candidate", "reason": effect["reason"]}
    rejected = submit({"result": changed})
    assert rejected["status"] == "rejected" and rejected["remaining_repairs"] == 0
    assert "frozen valid content" in rejected["reason"]
    assert not acknowledged and accepted() is None


def test_exact_reference_replacement_still_completes_after_actionable_feedback():
    context = _context()
    acknowledged = []
    provider = CodexCliProvider(CodexCliConfig())
    _learning_controls = provider._learning_question_tools(
        context,
        lambda _: {},
        lambda value: acknowledged.append(value) or {"status": "accepted"},
        lambda: context,
        read_entry_version_ids={"entry-0", "entry-1"},
        decode_submission=lambda envelope: decode_learning_effect(envelope, context),
    )
    submit = _learning_controls.submit
    accepted = _learning_controls.accepted
    effect = _learned_effect()
    effect["assessment"]["related_entry_version_ids"] = ["entry-0", "unissued-other-question"]
    original = deepcopy(effect)
    feedback = submit({"result": effect})
    assert feedback["remaining_repairs"] == 1
    assert feedback["repair"]["issues"][0]["issued_references"] == ["entry-0", "entry-1", "learned"]
    effect["assessment"]["related_entry_version_ids"][1] = "entry-1"
    assert submit({"result": effect})["status"] == "accepted"
    assert len(acknowledged) == 1 and accepted() is not None
    assert original["assessment"]["related_entry_version_ids"][1] == "unissued-other-question"
    assert effect["reason"] == original["reason"]
    assert effect["assessment"]["cases"] == original["assessment"]["cases"]


@pytest.mark.parametrize("correction", ["exact", "shrink"])
def test_native_mcp_reference_correction_preserves_success_and_bounded_rejection(correction):
    context = _context()
    effect = _learned_effect()
    effect["assessment"]["related_entry_version_ids"] = ["entry-0", "unissued-other-question"]
    output, issues = decode_learning_effect({"result": effect}, context)
    assert output is not None and not issues
    wire = output.model_dump(
        mode="json",
        include={
            "decision",
            "reason",
            "assessment",
            "proposal",
            "search_questions",
            "capability_review",
            "request_assessment",
            "human_question",
            "read_coverage",
        },
    )
    submitted = []
    replies = []

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        prefix = "mcp_servers.fyralis_search.url="
        url = json.loads(
            next(value[len(prefix) :] for value in command if value.startswith(prefix))
        )

        async def actor():
            async with (
                httpx2.AsyncClient(
                    headers={"Authorization": "Bearer " + next(iter(environment.values()))}
                ) as client,
                streamable_http_client(url, http_client=client) as streams,
                ClientSession(*streams) as sdk,
            ):
                await sdk.initialize()
                first = await sdk.call_tool("submit_learning_result", {"result": wire})
                assert not first.is_error
                feedback = first.structured_content
                assert feedback.get("remaining_repairs") == 1, feedback
                corrected = deepcopy(wire)
                references = corrected["assessment"]["related_entry_version_ids"]
                if correction == "exact":
                    references[1] = "entry-1"
                else:
                    references.pop()
                second = await sdk.call_tool("submit_learning_result", {"result": corrected})
                assert not second.is_error
                replies.append(second.structured_content)

        asyncio.run(actor())
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)

    def run():
        return provider.test_learning_hypothesis_with_tools(
            context,
            lambda _: {},
            lambda value: submitted.append(value) or {"status": "accepted"},
            lambda: context,
        )

    if correction == "exact":
        assert run().decision == "learned_belief"
        assert replies[0]["status"] == "accepted" and len(submitted) == 1
    else:
        with pytest.raises(CodexCliProtocolError, match="without accepted submission"):
            run()
        assert replies[0]["remaining_repairs"] == 0 and not submitted
