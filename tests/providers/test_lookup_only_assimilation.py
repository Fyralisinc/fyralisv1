"""Current ordinary Assimilation can finish a Goal lookup without a Search allowance."""

import asyncio
import copy
import json
import subprocess
from pathlib import Path

import jsonschema

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import SemanticToolName, compile_reconciliation, reconciliation_request
from fyralis.semantic_loop.goals import GoalContext, GoalHandle
from tests.support.draft_edit_choices import assess_fixture_support
from tests.support.native_mcp import client
from tests.support.providers_native_belief_search import native_turn


def test_sdk_lookup_only_issues_goal_corrects_and_finishes_current_ordinary_schema():
    initial = native_turn()
    initial = initial.model_copy(
        update={
            "allowed_tools": (
                SemanticToolName.UPDATE_OBJECT_STATE,
                SemanticToolName.UPDATE_GOAL,
                SemanticToolName.LOOKUP_GOALS,
                SemanticToolName.NO_CHANGE,
            ),
            "remaining_search_rounds": 0,
            "goals": (),
        }
    )
    current = [initial]
    owner = initial.object_state_target_handles[0]
    discovered = GoalContext(
        handle=GoalHandle(token="goal-issued-only-by-lookup"),
        owner=owner,
        desired_state="Deliver the bounded Atlas release after approval.",
        basis_evidence=(initial.model_evidence_handles[0],),
        version=1,
    )
    queries, validations, contacts = [], [], []

    def lookup(query):
        queries.append(query)
        current[0] = current[0].model_copy(update={"goals": (discovered,)})
        return {"complete": True, "results": []}

    def forbidden_search(_):
        raise AssertionError("The lawful Goal lookup must not need Search")

    def validate(response):
        validations.append(response)
        return (response.goal_rejection.error_code,) if response.goal_rejection is not None else ()

    def transport(command, prompt, workspace, timeout, environment, abort=None):
        contacts.append(prompt)
        issued = json.loads(
            prompt.split("BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN\n", 1)[1].split(
                "\nBELIEF_RECONCILIATION_REQUEST_JSON_END",
                1,
            )[0]
        )
        assert issued["goals"] == []

        async def interact():
            async with client(command, environment) as sdk:
                listed = {tool.name: tool for tool in (await sdk.list_tools()).tools}
                assert "lookup_goals" in listed
                lookup_owner = issued["objects"][0]["object"]
                page = await sdk.call_tool("lookup_goals", {"query": {"owner": lookup_owner}})
                assert not page.is_error, page
                assert page.structured_content.get("status") != "rejected", page
                (goal,) = page.structured_content["context_delta"]["goals"]["upsert"]
                revision = {
                    "operation": "revise",
                    "goal": goal["handle"],
                    "owner": None,
                    "desired_state": goal["desired_state"],
                    "standing": goal["standing"],
                    "grounded_objects": [],
                    "basis_evidence": [issued["trigger_evidence_handles"][0]],
                    "inherit_prior_support": True,
                    "close_reason": None,
                    "reason": "Retains the pursuit and its approval condition.",
                }
                sibling = {
                    "object": lookup_owner,
                    "beliefs": [
                        {
                            "belief": None,
                            "decision": "current",
                            "stable_question": "What is known about Atlas approval?",
                            "current_answer": issued["evidence"][0]["content"],
                            "inherit_prior_support": False,
                            "admission_path": "direct_durable",
                            "consequence": "Retains the governing approval condition.",
                            "basis_evidence_handles": [issued["trigger_evidence_handles"][0]],
                        }
                    ],
                    "remove": [],
                }
                proposal = {
                    "response": {
                        "kind": "finalize",
                        "objects": [sibling],
                        "goal_updates": [revision],
                        "open_investigations": [],
                        "investigation_decisions": [],
                    }
                }
                # The current dynamic contract admits the newly issued Goal but retains shape
                # validation and current-membership checks. An expected shape mistake is cheap.
                bad = copy.deepcopy(proposal)
                bad["response"]["goal_updates"][0]["reason"] = []
                refused = await assess_fixture_support(
                    sdk, await sdk.call_tool("stage_state_changes", {"submission": bad})
                )
                assert refused.is_error and validations == [], refused
                foreign = copy.deepcopy(proposal)
                foreign["response"]["goal_updates"][0]["goal"] = "unissued-goal"
                rejected = await assess_fixture_support(
                    sdk, await sdk.call_tool("stage_state_changes", {"submission": foreign})
                )
                packet = rejected.structured_content
                assert not rejected.is_error and packet["settled"] is False, rejected
                assert validations == []
                feedback = packet["canonical_feedback"]
                assert feedback["code"] == "joint_response_invalid"
                assert feedback["targets"] == [
                    {
                        "path": "/response/goal_updates/0",
                        "kind": "goal_row",
                    }
                ]
                assert "goal_proposal_invalid" in feedback["error"]
                assert any(
                    row.get("owner") == lookup_owner
                    and row.get("stable_question") == sibling["beliefs"][0]["stable_question"]
                    for row in packet["edit_targets"]
                )
                old = next(
                    row["target"]
                    for row in packet["edit_targets"]
                    if row["kind"] == "fields" and row.get("goal") == "unissued-goal"
                )
                collection = next(
                    row["target"]
                    for row in packet["edit_targets"]
                    if row["kind"] == "collection" and row["label"] == "goal_updates"
                )
                staged = await assess_fixture_support(
                    sdk,
                    await sdk.call_tool(
                        "amend_state_changes",
                        {
                            "amendment": {
                                "removals": [old],
                                "additions": [{"target": collection, "value": revision}],
                            }
                        },
                    ),
                )
                assert not staged.is_error and staged.structured_content["settled"], staged
                retained = await sdk.call_tool("read_state_draft", {"query": {}})
                assert not retained.is_error, retained
                assert retained.structured_content["submission"]["response"]["objects"] == [sibling]
                return {"result": {"done": True}}

        output = asyncio.run(interact())
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        jsonschema.validate(output, schema)
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(output))
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=transport)
    output = provider.reconcile_beliefs_with_search(
        initial,
        forbidden_search,
        lambda: current[0],
        lookup_goals=lookup,
        validate_proposal=validate,
    )
    assert len(contacts) == len(queries) == 1
    assert len(validations) == 1 and validations[0].goal_rejection is None
    assert len(validations[0].calls) == 2
    assert queries[0]["owner"]["token"] == owner.token
    assert output.goal_rejection is None
    assert output.goal_updates[0].goal == discovered.handle
    assert output.goal_updates[0].desired_state == discovered.desired_state
    assert output.objects[0].beliefs[0].statement == initial.context.visible_evidence[0].content
    compiled = compile_reconciliation(reconciliation_request(current[0]), output)
    assert len(compiled.calls) == 2 and compiled.goal_rejection is None
    assert {call.tool for call in compiled.calls} == {
        SemanticToolName.UPDATE_OBJECT_STATE,
        SemanticToolName.UPDATE_GOAL,
    }
