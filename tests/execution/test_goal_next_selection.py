"""One native execution choice -> canonical Next -> authorized Work, without inference."""

import asyncio
import copy
import json
import os
import subprocess
import sys
from contextlib import closing

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.answering import GoalNextResolveRequest
from fyralis.app import compose_runtime
from fyralis.app.goal_reasoning import GoalReasoningSession
from fyralis.foundation import TenantId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.semantic_loop.goal_next import GoalNextExecutionRef
from fyralis_evaluation.goals.gap_cases import CASES, gap_config, seed_gap_case
from tests.execution.test_capability_execution import build_binding
from tests.execution.test_runner import frame
from tests.goals.test_goal_next_core import NextCoreModel
from tests.goals.test_unified_goal_reasoning import postgres_database_url as postgres_database_url
from tests.providers.test_native_goal_hardening import VisibleView
from tests.retrieval.conftest import principal


def test_native_execution_choice_corrects_publishes_cold_replays_and_reauthorizes(
    connection_factory,
    instant,
    tmp_path,
    record_property,
):
    tenant = TenantId("gap-core-" + CASES[0].name)
    _, cap_viewer, execution, definition, work, state = build_binding(
        connection_factory, tenant, instant
    )
    model = NextCoreModel()
    app = compose_runtime(
        connection_factory,
        model,
        goal_gap_config=gap_config(),
        goal_gap_authorizer=lambda p, g: True,
        goal_graph_reader_authorizer=lambda p, g: True,
        goal_next_authorizer=lambda p, g: True,
    )
    seeded, _, _ = seed_gap_case(app, CASES[0])
    reader = principal(tenant)
    gap, next_service = app.goal_gaps, app.goal_next
    goal = gap.get(reader, seeded.goal_id).goal
    assert cap_viewer == reader
    ref = GoalNextExecutionRef(
        capability=definition.capability,
        binding_version=definition.version,
    )
    next_service._execution_options = lambda p, g: (ref,)
    assessed = gap.refresh(reader, goal.goal_id, "native-selection-gap")
    command = GoalNextResolveRequest(
        command_id="native-selection-next",
        expected_goal_version_id=goal.version_id,
        expected_gap_assessment_id=assessed.assessment_id,
    )
    before_model_calls = len(model.requests)
    statement = "Read the permitted finding for this fixture."
    provider = CodexCliProvider(CodexCliConfig(executable="/providers-disabled/codex"))

    async def actor(server):
        view = VisibleView()
        async with (
            httpx2.AsyncClient(headers={"Authorization": "Bearer " + server.token}) as http,
            streamable_http_client(server.url, http_client=http) as streams,
            ClientSession(*streams) as sdk,
        ):
            await sdk.initialize()
            packet = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
            view.merge(packet)
            packet = (
                await sdk.call_tool(
                    "search_goal_reasoning",
                    {
                        "questions": ["Atlas certificate readiness?"],
                    },
                )
            ).structured_content
            assert packet["status"] == "pending", packet
            view.merge(packet)
            context = view.context["goal_next_context"]
            assert "execution_bindings" not in context
            (choice,) = context["execution_choices"]
            originals = {}
            for issued in packet["original_sources"]:
                text, continuation = "", issued["continuation"]
                while continuation is not None:
                    page = (
                        await sdk.call_tool(
                            "read_goal_source",
                            {
                                "source": issued["handle"],
                                "continuation": continuation,
                            },
                        )
                    ).structured_content
                    assert page.get("status") != "rejected", page
                    text += page["content"]
                    continuation = page["continuation"]
                originals[issued["handle"]] = text
            basis = next(
                h
                for h, text in originals.items()
                if "cobalt export certificate" in text and "has not been issued" in text
            )
            call = {
                "tool": "answer",
                "segments": [
                    {
                        "text": "The certificate remains unissued; its delivery date is unknown.",
                        "factual": True,
                        "citation_handles": [basis],
                        "state_entry_version_ids": [],
                    }
                ],
                "coverage_statement": "The supplied fixture Evidence only.",
                "goal_next": {
                    "status": "ready",
                    "recommendation": {
                        "type": "action",
                        "execution": choice["selection"],
                        "statement": statement,
                        "intended_effect": "Acquire the permitted operational result.",
                        "rationale": "The installed fixture route is available.",
                        "constraints": "Only the fixture resource.",
                        "subject_handles": [],
                        "state_entry_version_ids": [],
                        "capability_entry_version_ids": [],
                        "basis_evidence": [basis],
                        "target_condition_ids": [],
                        "expectation": None,
                        "no_expectation_reason": "This fixture qualifies operational execution only.",
                    },
                },
            }
            mistaken = copy.deepcopy(call)
            mistaken["goal_next"]["recommendation"]["execution"] = "execution:unissued"
            denied = (
                await sdk.call_tool(
                    "submit_goal_reasoning",
                    {
                        "result": {"calls": [mistaken]},
                    },
                )
            ).structured_content
            assert denied["status"] == "rejected", denied
            assert "issued execution choice" in json.dumps(denied)
            assert choice["selection"] in json.dumps(denied)
            completed = (
                await sdk.call_tool(
                    "submit_goal_reasoning",
                    {
                        "result": {"calls": [call]},
                    },
                )
            ).structured_content
            assert completed["status"] == "completed", completed

    with closing(
        GoalReasoningSession(
            app.answering,
            app.semantic_loop,
            next_service.resolve_steps(reader, goal.goal_id, command),
        )
    ) as native:
        with CodexSearchMcpServer(
            None,
            goal_reasoning_tools=provider._goal_reasoning_tools(native),
        ) as server:
            asyncio.run(actor(server))
        assert native.completed
        first = native.result
    assert len(model.requests) == before_model_calls
    saved = next_service.read(reader, goal.goal_id, first.run_id)
    assert saved.status == "completed" and saved.freshness == "current"
    assert saved.answer.goal_next.recommendation.execution == ref
    assert state["calls"] == []  # Publication is a proposal, with no execution authority.
    with connection_factory() as conn:
        database = conn.info.dbname
        assert conn.execute("SELECT count(*) FROM tool_execution.work").fetchone() == (0,)

    instructions = tmp_path / "selection-cold-input.json"
    instructions.write_text(
        json.dumps(
            {
                "database": database,
                "principal": reader.model_dump(mode="json"),
                "goal_id": goal.goal_id,
                "command": command.model_dump(mode="json"),
                "run_id": first.run_id,
                "execution": ref.model_dump(mode="json"),
            }
        )
    )
    cold_script = tmp_path / "selection-cold.py"
    cold_script.write_text("""import json,sys
import psycopg
from fyralis.app import compose_runtime
from fyralis.answering import GoalNextResolveRequest
from fyralis.foundation import PrincipalContext
from scripts.qualify_learning_saved_flow import ReplayCursor,SQL_PROOF,fingerprints
from fyralis_evaluation.goals.gap_cases import gap_config
data=json.load(open(sys.argv[1]))
connect=lambda:psycopg.connect(dbname=data['database'],cursor_factory=ReplayCursor)
class NoModel:
    def __getattr__(self,name):
        def forbidden(*a,**kw):raise AssertionError('No cold provider: '+name)
        return forbidden
before=fingerprints(connect)
app=compose_runtime(connect,NoModel(),goal_gap_config=gap_config(),
    goal_gap_authorizer=lambda p,g:True,goal_graph_reader_authorizer=lambda p,g:True,
    goal_next_authorizer=lambda p,g:True)
reader=PrincipalContext.model_validate_json(json.dumps(data['principal']))
command=GoalNextResolveRequest.model_validate_json(json.dumps(data['command']))
run=app.goal_next.resolve(reader,data['goal_id'],command)
assert run.run_id==data['run_id'] and run.replayed
assert run.answer.goal_next.recommendation.execution.model_dump(mode='json')==data['execution']
assert fingerprints(connect)==before
assert SQL_PROOF.get('write_attempts',0)==0
print(json.dumps({'passed':True,'providers':0,'unchanged_scopes':len(before),'sql':dict(SQL_PROOF)}))
""")
    cold = subprocess.run(
        [sys.executable, str(cold_script), str(instructions)],
        capture_output=True,
        text=True,
        timeout=60,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": "src:."},
    )
    assert cold.returncode == 0, cold.stderr
    record_property("next_selection_cold_replay", cold.stdout.splitlines()[-1])

    prior = work.authorize_input

    def authorize_input(p, item):
        if item.kind == "goal":
            current = next_service.read(p, item.reference, first.run_id)
            return current.freshness == "current" and current.goal_version_id == item.version
        return prior(p, item)

    work.authorize_input = authorize_input
    request = frame(
        command_id="native-selection-work",
        outcome=statement,
        goal_id=goal.goal_id,
        goal_version=goal.version_id,
        goal_next_run_id=first.run_id,
        capability_id=ref.capability.capability_id,
        capability_version=ref.capability.version,
        execution_binding_version=ref.binding_version,
    ).request

    def launch(item):
        return next_service.launch_work(
            reader,
            goal.goal_id,
            first.run_id,
            item,
            proposal_digest=first.proposal_digest,
            execution=execution,
        )

    with pytest.raises(ValueError, match="pin its capability and execution binding"):
        launch(request.model_copy(update={"execution_binding_version": ref.binding_version + 1}))
    execution.authorize = lambda p, b: False
    with pytest.raises(PermissionError):
        launch(request)
    assert state["calls"] == []
    execution.authorize = lambda p, b: True
    accepted = launch(request)
    assert launch(request) == accepted
    executed = work.tick(reader, request.command_id)
    assert executed.results[0].status == "completed" and len(state["calls"]) == 1
    execution.retire(reader, definition)
    with pytest.raises(PermissionError, match="unavailable or retired"):
        launch(request)
