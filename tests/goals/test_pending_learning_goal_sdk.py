"""Actual provider/MCP transport driver for the pending-to-Goal native store gate."""

import asyncio
import json
import subprocess
from pathlib import Path

import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.learning_handles import LearningHandles
from fyralis.providers.learning_material import material_context
from tests.goals.test_pending_learning_goal_reasoning import PendingSharedModel
from tests.support.answer_basis import authored_answer
from tests.support.learning_authored_replay import current_authored_arguments
from tests.support.semantic_loop_native_learning_effect import native_effect


def wire(value):
    if isinstance(value, dict):
        if set(value) == {"kind", "token"}:
            return value["token"]
        return {key: wire(item) for key, item in value.items()}
    if isinstance(value, list):
        return [wire(item) for item in value]
    return value


class SdkPendingSharedModel(PendingSharedModel):
    def __init__(self, answer_model, *, early_goal=False):
        super().__init__(answer_model)
        self.early_goal = early_goal

    def run_learning_pass_with_tools(
        self, request, select, prepare, *, resume_seed_ids=None, goal_reasoning=None
    ):
        self.sessions += 1
        self.discovery = request
        self.native_goal = goal_reasoning
        self.questions = {}

        def prepared(seed_id):
            question = prepare(seed_id)
            self.questions[seed_id] = question
            return question

        def forbid(*args, **kwargs):
            raise AssertionError("No actual model/company provider is permitted")

        provider = CodexCliProvider(CodexCliConfig(), runner=forbid, tool_runner=self.drive)
        provider.run_learning_pass_with_tools(
            request,
            select,
            prepared,
            resume_seed_ids=resume_seed_ids,
            goal_reasoning=goal_reasoning,
        )

    def drive(self, command, prompt, workspace, timeout, environment, abort=None):
        assert "publication_pending" in prompt
        prefix = "mcp_servers.fyralis_search.url="
        url = json.loads(
            next(value[len(prefix) :] for value in command if value.startswith(prefix))
        )
        handles = LearningHandles()
        handles.issue(self.discovery.model_dump(mode="json"))

        async def invoke():
            async with (
                httpx2.AsyncClient(
                    headers={"Authorization": "Bearer " + next(iter(environment.values()))}
                ) as http,
                streamable_http_client(url, http_client=http) as streams,
                ClientSession(*streams) as sdk,
            ):
                await sdk.initialize()
                selected = await sdk.call_tool(
                    "select_learning_questions",
                    current_authored_arguments(
                        "select_learning_questions",
                        {
                            "result": handles.issue(
                                self.discover_learning(self.discovery).model_dump(mode="json")
                            )
                        },
                    ),
                )
                assert not selected.is_error, selected
                ids = selected.structured_content["seed_ids"]
                if self.early_goal:
                    early = await sdk.call_tool("read_goal_reasoning", {})
                    assert early.structured_content["status"] == "rejected"
                    assert (
                        "Finish selected Learning questions" in early.structured_content["reason"]
                    )
                    assert not self.native_goal.started and self.native_goal.turn is None
                for index, seed_id in enumerate(ids):
                    prepared = await sdk.call_tool(
                        "prepare_learning_question", {"seed_id": seed_id}
                    )
                    assert not prepared.is_error, prepared
                    assert len(self.questions) == index + 1
                    question = tuple(self.questions.values())[index]
                    context = question.current()
                    handles.issue(material_context(context).model_dump(mode="json"))
                    explained = await sdk.call_tool(
                        "finish_learning_explanation",
                        {
                            "seed_id": seed_id,
                            "explanation": "The recorded readiness case supports bounded "
                            "descriptive work.",
                        },
                    )
                    assert not explained.is_error, explained
                    published = await sdk.call_tool(
                        "publish_learning_capabilities",
                        current_authored_arguments(
                            "publish_learning_capabilities",
                            {
                                "seed_id": seed_id,
                                "publication": handles.issue(self.publication(context, index)),
                            },
                        ),
                    )
                    assert not published.is_error, published
                    assert published.structured_content["status"] == "published", (
                        published.structured_content
                    )
                    context = question.current()
                    handles.issue(material_context(context).model_dump(mode="json"))
                    output = self.test_learning_hypothesis(context)
                    explained = await sdk.call_tool(
                        "finish_learning_explanation",
                        {
                            "seed_id": seed_id,
                            "explanation": output.reason,
                        },
                    )
                    assert not explained.is_error, explained
                    submitted = await sdk.call_tool(
                        "submit_learning_result",
                        {
                            "seed_id": seed_id,
                            "result": handles.issue(native_effect(output, context)),
                        },
                    )
                    assert not submitted.is_error, submitted
                    assert submitted.structured_content["status"] == "publication_pending"
                goal = await sdk.call_tool("read_goal_reasoning", {})
                assert not goal.is_error, goal
                assert goal.structured_content["status"] == "pending"
                assert self.native_goal.learning_run_inputs[0].purpose == "observed_context"
                # A repeated read is a current snapshot, not another failed sealing attempt.
                again = await sdk.call_tool("read_goal_reasoning", {})
                assert again.structured_content["status"] == "pending"
                goal_schema = goal.structured_content["response_schema"]
                while self.native_goal.turn is not None:
                    turn = self.native_goal.turn.current_turn()
                    response = self.answer_model.deliberate(turn)
                    if response.calls[0].tool == "search_memory":
                        searched = await sdk.call_tool(
                            "search_goal_reasoning",
                            {"questions": list(response.calls[0].questions)},
                        )
                        assert not searched.is_error, searched
                        continue
                    sources = {
                        item.handle.token: item
                        for context in (turn.context, *(s.results for s in turn.search_results))
                        for item in context.visible_evidence
                        if item.handle in turn.model_evidence_handles
                    }
                    for token in sources:
                        continuation = None
                        while True:
                            page = await sdk.call_tool(
                                "read_goal_source",
                                {
                                    "source": token,
                                    "continuation": continuation,
                                },
                            )
                            assert not page.is_error, page
                            continuation = page.structured_content["continuation"]
                            if continuation is None:
                                break
                    output = wire(response.model_dump(mode="json"))
                    output = {
                        "calls": [
                            {key: value for key, value in call.items() if value is not None}
                            for call in output["calls"]
                        ]
                    }
                    # Saved domain JSON omits this empty array; native arguments
                    # must satisfy the registered schema before domain admission.
                    for call in output["calls"]:
                        for segment in call.get("segments", ()):
                            segment.setdefault("state_entry_version_ids", [])
                    gap = output["calls"][0].get("goal_gap")
                    if gap is not None and not gap["conditions"]:
                        segment = output["calls"][0]["segments"][0]
                        gap["conditions"] = [
                            {
                                "label": "Certificate issuance",
                                "summary": segment["text"],
                                "status": "unknown",
                                "basis_evidence": segment["citation_handles"],
                                "interventions": [],
                            }
                        ]
                    if gap is not None and turn.capability_context:
                        # Reported review paths do not establish certificate issuance.
                        for condition in gap["conditions"]:
                            condition["capability_uses"] = []
                    accepted = await sdk.call_tool(
                        "submit_goal_reasoning",
                        {"result": authored_answer(output, goal_schema)},
                    )
                    assert not accepted.is_error, accepted
                    assert accepted.structured_content["status"] != "rejected", (
                        accepted.structured_content.get("reason", accepted.structured_content)
                    )
                    goal_schema = accepted.structured_content.get("response_schema", goal_schema)
                assert accepted.structured_content["status"] == "completed"

        try:
            asyncio.run(invoke())
        except BaseException as error:
            self.transport_error = error
            raise
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")
