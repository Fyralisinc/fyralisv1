"""Fake-clock native boundary proof; no provider, company API or retained data writes."""

import ast
import asyncio
import json
import subprocess
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from fyralis.foundation import EvidenceId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.learning_material import MaterialSourceRead
from fyralis.retrieval import EvidenceHydration, SourceReadPage
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryRequest,
    LearningFrontierEntry,
)
from tests.providers.test_learning_selection_preparation import _question as _targeted_question
from tests.support.native_mcp import client
from tests.support.providers_codex_cli import _request


def _question():
    # Deadline tests exercise new research, not the separate maintenance contract.
    question = _targeted_question()
    context = question.initial.model_copy(update={"target_entry_version_id": None})
    return replace(question, initial=context, current=lambda: context)


def _page(locator, offset):
    original = _request().context
    return SourceReadPage(
        source_locator=locator,
        snapshot=original.snapshot,
        offset=offset,
        total_records=2,
        next_offset=1 if offset == 0 else None,
        evidence_ids=(EvidenceId("source"),),
        context=EvidenceHydration(
            evidence=original.visible_evidence,
            objects=original.resolved_objects,
            sources=original.source_context,
        ),
    ).model_dump(mode="json")


def _native(
    clock,
    question,
    actor,
    *,
    config=None,
    goal=None,
    preparation_seconds=0,
    select=None,
    resume_seed_ids=None,
    prepare=None,
):
    def forbidden(*args, **kwargs):
        raise AssertionError("No paid model or company transport")

    def runner(command, prompt, workspace, timeout, environment, abort):
        expected = (
            config.learning_goal_timeout_seconds if goal is not None else config.timeout_seconds
        )
        assert timeout == expected - preparation_seconds
        if goal is not None:
            assert "necessary" in prompt.lower() and "durably checkpointed" in prompt

        async def invoke():
            async with client(command, environment) as sdk:
                await actor(sdk)

        asyncio.run(invoke())
        abort()
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    config = config or CodexCliConfig(timeout_seconds=200)
    provider = CodexCliProvider(config, runner=forbidden, tool_runner=runner)

    def host_preflight(stage):
        clock[0] += preparation_seconds

    with (
        patch("fyralis.providers.codex_cli.monotonic", side_effect=lambda: clock[0]),
        patch.object(provider, "preflight_stage", side_effect=host_preflight),
    ):
        provider.run_learning_pass_with_tools(
            LearningDiscoveryRequest(
                learning_run_id="native-phase-test",
                frontier_entries=(
                    LearningFrontierEntry(
                        learning_sequence=1,
                        entry_id="entry",
                        entry_version_id="entry-0",
                        object_id="project",
                        object_name="Project",
                        dimension="ownership",
                        statement="Ownership remains qualified.",
                    ),
                ),
            ),
            select or (lambda output: ("seed",)),
            prepare or (lambda seed: question),
            goal_reasoning=goal,
            resume_seed_ids=resume_seed_ids,
        )


def _goal(clock, *, checkpoint=None, seconds=0):
    goal = SimpleNamespace(started=False, completed=False, turn=None, deferred=None)

    def start():
        if goal.started:
            return
        clock[0] += seconds
        goal.started = True
        if checkpoint is not None and checkpoint:
            goal.deferred = {"status": "deferred", "reason": "shared_learning_budget_paused"}
        else:
            goal.completed = True

    goal.start = start
    return goal


def test_native_phase_accounts_host_work_and_finishes_correction_publication_handoff():
    from fyralis.semantic_loop.capabilities import CapabilityView
    from tests.capabilities.test_core import apply, create

    clock, outcome = [100.0], [None]
    first = _question()
    (record,) = apply((create(),))
    context = first.initial.model_copy(
        update={
            "working_explanation": "A bounded account.",
            "capability_context": (CapabilityView(record=record),),
        }
    )
    calls = []

    def read_source(locator, offset=None):
        calls.append(("source", locator, offset))
        clock[0] += 10
        return _page(locator, offset)

    def capabilities(query):
        calls.append(("capability", query))
        clock[0] += 3
        return {"capabilities": []}

    def explanation(text):
        clock[0] += 5
        return {"status": "saved"}

    def submit(output):
        clock[0] += 15
        outcome[0] = object()
        return {"status": "accepted", "outcome": {"disposition": "no_candidate"}}

    checkpoint = Mock(side_effect=AssertionError("Settled Learning needs no checkpoint"))
    question = replace(
        first,
        initial=context,
        current=lambda: context,
        outcome=lambda: outcome[0],
        search=Mock(side_effect=AssertionError("New Search is reserved")),
        read_source=read_source,
        read_capabilities=capabilities,
        explain=explanation,
        lookup_investigations=Mock(side_effect=AssertionError("New lookup is reserved")),
        submit=submit,
        checkpoint_budget=checkpoint,
    )
    goal = _goal(clock, seconds=40)

    async def actor(sdk):
        selected = (
            await sdk.call_tool("select_learning_questions", {"result": {"seeds": []}})
        ).structured_content
        assert selected["session_time_budget"]["elapsed_seconds"] == 10
        clock[0] = 295  # 195s elapsed; this necessary read crosses research cutoff safely.
        read = (
            await sdk.call_tool(
                "read_learning_source",
                {
                    "seed_id": "seed",
                    "source_locator": "jira://offline/STR-1",
                },
            )
        ).structured_content
        assert read.get("next_offset") == 1, read
        assert read["continuation"]
        assert read["session_time_budget"]["remaining_seconds"] == 795
        continuation = (
            await sdk.call_tool(
                "read_learning_source",
                {
                    "seed_id": "seed",
                    "source_locator": "jira://offline/STR-1",
                    "continuation": read["continuation"],
                },
            )
        ).structured_content
        assert continuation["next_offset"] is None
        assert continuation["session_time_budget"]["remaining_seconds"] == 785
        for name, arguments in (
            (
                "search_state_history",
                {"seed_id": "seed", "questions": ["New research"], "rationale": "Discretionary."},
            ),
            ("prepare_learning_question", {"seed_id": "another"}),
            ("read_learning_capabilities", {"seed_id": "seed", "query": {"query": "new"}}),
            (
                "lookup_investigations",
                {"query": {"seed_id": "seed", "question": "new", "resolution_need": "new"}},
            ),
        ):
            held = (await sdk.call_tool(name, arguments)).structured_content
            assert held.get("status") == "research_time_reserved_for_goals", (name, held)
            assert held["session_time_budget"]["elapsed_seconds"] == 215
        exact = (
            await sdk.call_tool(
                "read_learning_capabilities",
                {
                    "seed_id": "seed",
                    "query": {
                        "references": [
                            next(
                                choice
                                for choice, reference in selected["prepared_question"][
                                    "capability_choices"
                                ].items()
                                if reference
                                == {"capability_id": record.capability_id, "version": 1}
                            )
                        ]
                    },
                },
            )
        ).structured_content
        assert exact["session_time_budget"]["elapsed_seconds"] == 218
        clock[0] = 350
        saved = (
            await sdk.call_tool(
                "finish_learning_explanation",
                {
                    "seed_id": "seed",
                    "explanation": "Keep the bounded working account.",
                },
            )
        ).structured_content
        assert saved["session_time_budget"]["elapsed_seconds"] == 255
        wrong = (
            await sdk.call_tool(
                "submit_learning_result",
                {
                    "seed_id": "seed",
                    "result": {"decision": "unsupported", "reason": "Mistake"},
                },
            )
        ).structured_content
        assert wrong["remaining_corrections"] == 2
        assert wrong["session_time_budget"]["elapsed_seconds"] == 255
        clock[0] = 490
        accepted = (
            await sdk.call_tool(
                "submit_learning_result",
                {
                    "seed_id": "seed",
                    "result": {"decision": "no_candidate", "reason": "Bounded."},
                },
            )
        ).structured_content
        assert accepted["status"] == "accepted"
        # Atomic save begun within the window finishes safely; no false checkpoint.
        assert accepted["session_time_budget"]["elapsed_seconds"] == 405
        ended = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
        assert ended["status"] == "completed"
        assert ended["session_time_budget"]["remaining_seconds"] == 555

    _native(clock, question, actor, goal=goal, preparation_seconds=10)
    assert outcome[0] is not None and goal.completed
    assert [name for name, *_ in calls] == ["source", "source", "capability"]
    assert [row[2] for row in calls if row[0] == "source"] == [0, 1]
    checkpoint.assert_not_called()


@pytest.mark.parametrize("crossing", [False, True])
def test_native_phase_checkpoints_unfinished_work_once_and_defers_goal(crossing):
    clock, checkpoints = [0.0], []
    first = _question()

    def checkpoint(payload):
        checkpoints.append(payload)
        clock[0] += 2
        return {"status": "budget_paused", "checkpoint": {"paused_seed_ids": ["seed"]}}

    def source(locator, offset=None):
        clock[0] += 10
        return _page(locator, offset)

    submit = Mock(side_effect=AssertionError("Checkpointed work must not publish"))
    question = replace(first, checkpoint_budget=checkpoint, read_source=source, submit=submit)
    goal = _goal(clock, checkpoint=checkpoints)

    async def actor(sdk):
        await sdk.call_tool("select_learning_questions", {"result": {"seeds": []}})
        clock[0] = 395 if crossing else 401
        reply = (
            await sdk.call_tool(
                "read_learning_source",
                {
                    "seed_id": "seed",
                    "source_locator": "jira://offline/STR-1",
                },
            )
        ).structured_content
        receipt = reply["learning_checkpoint"] if crossing else reply
        assert receipt["status"] == "budget_paused"
        assert receipt["session_time_budget"]["elapsed_seconds"] == (407 if crossing else 403)
        if crossing:
            assert reply["context"]["evidence"]
            assert reply["session_time_budget"]["elapsed_seconds"] == 407
        again = (
            await sdk.call_tool(
                "submit_learning_result",
                {
                    "seed_id": "seed",
                    "result": {"decision": "no_candidate", "reason": "Too late"},
                },
            )
        ).structured_content
        assert again["status"] == "budget_paused"
        deferred = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
        assert deferred["status"] == "deferred"
        assert deferred["session_time_budget"]["limit_seconds"] == 1000

    _native(clock, question, actor, goal=goal)
    assert len(checkpoints) == 1 and goal.deferred and not goal.completed
    assert checkpoints[0]["tool"] == "provider_deadline"
    assert checkpoints[0]["arguments"]["phase"] == "learning"
    submit.assert_not_called()


def test_shared_override_is_explicit_and_standalone_allowance_unchanged():
    clock, done = [0.0], [False]
    first = _question()
    context = first.initial.model_copy(update={"working_explanation": "Bounded."})

    def submit(output):
        done[0] = True
        return {"status": "accepted", "outcome": {"disposition": "no_candidate"}}

    question = replace(
        first,
        initial=context,
        current=lambda: context,
        submit=submit,
        outcome=lambda: object() if done[0] else None,
    )

    async def actor(sdk):
        chosen = (
            await sdk.call_tool(
                "select_learning_questions",
                {
                    "result": {"seeds": []},
                },
            )
        ).structured_content
        assert chosen["session_time_budget"]["limit_seconds"] == 25
        clock[0] = 20
        reply = await sdk.call_tool(
            "submit_learning_result",
            {
                "seed_id": "seed",
                "result": {"decision": "no_candidate", "reason": "Bounded."},
            },
        )
        assert reply.structured_content["status"] == "accepted"

    _native(
        clock,
        question,
        actor,
        config=CodexCliConfig(
            timeout_seconds=25,
            learning_goal_timeout_seconds=600,
        ),
    )
    with pytest.raises(ValueError, match="learning_goal_timeout_seconds"):
        CodexCliConfig(learning_goal_timeout_seconds=0)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -1])
@pytest.mark.parametrize("field", ["timeout_seconds", "learning_goal_timeout_seconds"])
def test_native_deadlines_reject_nonfinite_or_nonpositive_values(field, value):
    with pytest.raises(ValueError, match=field):
        CodexCliConfig(**{field: value})


def test_native_source_delivery_metadata_does_not_change_historical_page_dump():
    page = _page("selected-source", 0)
    assert MaterialSourceRead.model_validate_json(json.dumps(page)).model_dump(mode="json") == page


def test_large_base_timeout_keeps_a_shared_goal_reserve():
    clock, checkpoints = [0.0], []
    first = _question()

    def checkpoint(payload):
        checkpoints.append(payload)
        return {"status": "budget_paused", "checkpoint": {"paused_seed_ids": ["seed"]}}

    question = replace(first, checkpoint_budget=checkpoint)
    goal = _goal(clock, checkpoint=checkpoints)

    async def actor(sdk):
        await sdk.call_tool("select_learning_questions", {"result": {"seeds": []}})
        clock[0] = 334
        reserved = (
            await sdk.call_tool(
                "search_state_history",
                {
                    "seed_id": "seed",
                    "questions": ["New discovery"],
                },
            )
        ).structured_content
        assert reserved["status"] == "research_time_reserved_for_goals"
        clock[0] = 667
        paused = (
            await sdk.call_tool(
                "submit_learning_result",
                {
                    "seed_id": "seed",
                    "result": {"decision": "no_candidate", "reason": "Late"},
                },
            )
        ).structured_content
        assert paused["status"] == "budget_paused"
        assert paused["session_time_budget"]["remaining_seconds"] == 333
        ended = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
        assert ended["status"] == "deferred"

    _native(clock, question, actor, config=CodexCliConfig(timeout_seconds=600), goal=goal)
    assert len(checkpoints) == 1


def test_delayed_discovery_can_explicitly_acknowledge_a_valid_empty_selection():
    clock = [0.0]
    goal = _goal(clock)

    async def actor(sdk):
        chosen = (
            await sdk.call_tool(
                "select_learning_questions",
                {
                    "result": {"seeds": []},
                },
            )
        ).structured_content
        assert chosen["seed_ids"] == []
        assert chosen["session_time_budget"]["elapsed_seconds"] == 450
        ended = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
        assert ended["status"] == "completed"

    _native(clock, _question(), actor, goal=goal, preparation_seconds=450, select=lambda output: ())


def test_delayed_unacknowledged_discovery_does_not_manufacture_checkpoint_or_completion():
    from fyralis.providers.codex_transport import CodexCliProtocolError

    clock = [0.0]
    goal = _goal(clock)

    async def actor(sdk):
        held = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
        assert held["status"] == "research_time_reserved_for_goals"
        assert "checkpoint" not in held
        assert "no research checkpoint or completion" in held["instruction"]
        assert not goal.started

    with pytest.raises(CodexCliProtocolError, match="unacknowledged questions"):
        _native(clock, _question(), actor, goal=goal, preparation_seconds=450)


def test_delayed_resumed_context_checkpoints_without_repreparing_or_rediscovery():
    clock, checkpoints = [0.0], []

    def checkpoint(payload):
        checkpoints.append(payload)
        return {"status": "budget_paused", "checkpoint": {"paused_seed_ids": ["seed"]}}

    question = replace(_question(), checkpoint_budget=checkpoint)
    goal = _goal(clock, checkpoint=checkpoints)

    async def actor(sdk):
        held = (
            await sdk.call_tool(
                "prepare_learning_question",
                {
                    "seed_id": "seed",
                },
            )
        ).structured_content
        assert held["status"] == "budget_paused"
        assert held["session_time_budget"]["elapsed_seconds"] == 450
        deferred = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
        assert deferred["status"] == "deferred"

    _native(clock, question, actor, goal=goal, preparation_seconds=450, resume_seed_ids=("seed",))
    assert len(checkpoints) == 1


def test_invalid_phase_control_is_still_a_host_fault(tmp_path):
    from tests.providers.test_learning_native_host_fault_contract import (
        _assert_abort_before_feedback,
    )

    _assert_abort_before_feedback(
        tmp_path,
        "read_learning_source",
        {"seed_id": "selected-question", "source_locator": "jira://offline/STR-1"},
        learning_pass_tools={
            "read_learning_source": lambda _: {
                "status": "budget_paused",
                "instruction": "Not a saved checkpoint.",
                "session_time_budget": {"limit_seconds": 1000.0},
            }
        },
    )


def test_combined_bound_metadata_and_shutdown_joins_leave_base_calls_unchanged():
    config = CodexCliConfig(timeout_seconds=240)
    provider = CodexCliProvider(config)
    assert provider.call_timeout_seconds == 240
    assert provider.learning_goal_timeout_seconds == 1000
    source = Path(__file__).parents[2] / "scripts/serve_company_preview.py"
    tree = ast.parse(source.read_text())
    main = next(
        node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "main"
    )
    team_host = next(
        node
        for node in main.body
        if isinstance(node, ast.If)
        and isinstance(node.test, ast.Name)
        and node.test.id == "operators"
    )
    # The team route runs human reports. The shared Learning session uses the single-operator route.
    team_nodes = set(ast.walk(team_host))
    joins = [
        node
        for node in ast.walk(main)
        if node not in team_nodes
        and isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "close"
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "automatic"
    ]
    assert len(joins) == 2
    for call in joins:
        timeout = next(keyword.value for keyword in call.keywords if keyword.arg == "timeout")
        actual = eval(
            compile(ast.Expression(timeout), str(source), "eval"),
            {
                "max": max,
                "config": config,
                "active_settings": SimpleNamespace(
                    automation=SimpleNamespace(learning_max_passes_per_cycle=2),
                ),
            },
        )
        assert actual == 2030


def test_native_goal_reserve_blocks_research_but_finishes_required_reads_and_correction():
    from fyralis.semantic_loop import SemanticToolName
    from tests.providers.test_goal_source_prerequisites import NativeSession, _case
    from tests.support.answer_basis import authored_answer

    clock, settled = [0.0], [False]
    turn, output = _case()
    turn = turn.model_copy(
        update={
            "allowed_tools": (*turn.allowed_tools, SemanticToolName.SEARCH_MEMORY),
        }
    )
    goal = NativeSession(turn)
    goal.started, goal.deferred = False, None
    goal.start = lambda: setattr(goal, "started", True)
    search = Mock(side_effect=AssertionError("Discretionary Goal Search must not execute"))
    goal.turn.execute_search = search
    first = _question()
    context = first.initial.model_copy(update={"working_explanation": "A bounded account."})

    def submit(value):
        settled[0] = True
        return {"status": "accepted", "outcome": {"disposition": "no_candidate"}}

    question = replace(
        first,
        initial=context,
        current=lambda: context,
        submit=submit,
        outcome=lambda: object() if settled[0] else None,
    )

    async def actor(sdk):
        await sdk.call_tool("select_learning_questions", {"result": {"seeds": []}})
        clock[0] = 100
        saved = (
            await sdk.call_tool(
                "submit_learning_result",
                {
                    "seed_id": "seed",
                    "result": {"decision": "no_candidate", "reason": "Bounded."},
                },
            )
        ).structured_content
        assert saved["status"] == "accepted"
        clock[0] = 800
        initial = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
        current_output = authored_answer(output, initial["response_schema"])
        held = (
            await sdk.call_tool(
                "search_goal_reasoning",
                {
                    "questions": ["Start another broad investigation"],
                },
            )
        ).structured_content
        assert held["status"] == "goal_time_reserved_for_finalization"
        assert held["context_delta"] == held["record_catalog_delta"] == {}
        assert held["session_time_budget"]["remaining_seconds"] == 200
        search.assert_not_called()
        assert goal.turn.current_turn() == turn
        routed = (
            await sdk.call_tool(
                "submit_goal_reasoning",
                {
                    "result": {
                        "calls": [
                            {"tool": "search_memory", "questions": ["Another broad investigation"]}
                        ],
                    }
                },
            )
        ).structured_content
        assert routed["status"] == "goal_time_reserved_for_finalization"
        search.assert_not_called()
        source = (await sdk.call_tool("read_goal_source", {"source": "e1"})).structured_content
        assert source["content"] and source["session_time_budget"]["remaining_seconds"] == 200
        rejected = (
            await sdk.call_tool("submit_goal_reasoning", {"result": current_output})
        ).structured_content
        assert rejected["status"] == "rejected"
        assert {row["handle"] for row in rejected["original_sources"]} == {"e_human", "e_condition"}
        for reference in ("e_human", "e_condition"):
            page = (
                await sdk.call_tool("read_goal_source", {"source": reference})
            ).structured_content
            assert page["next_offset"] is None
        corrected = (
            await sdk.call_tool("submit_goal_reasoning", {"result": current_output})
        ).structured_content
        assert corrected["status"] == "completed"
        assert corrected["session_time_budget"]["remaining_seconds"] == 200
        assert initial["response_schema"]

    _native(clock, question, actor, goal=goal)
    assert goal.completed and len(goal.accepted) == 1
    assert goal.accepted[0].calls[0].goal_gap.conditions[0].status == "unknown"
    search.assert_not_called()


def test_existing_full_material_reserve_view_keeps_strict_native_delivery():
    from fyralis.providers.learning_material import material_context
    from tests.providers.test_learning_restore import _through_sdk

    view = material_context(_question().initial).model_dump(mode="json")
    view.update(
        status="research_time_reserved_for_goals",
        session_time_budget={
            "limit_seconds": 600.0,
            "elapsed_seconds": 201.0,
            "remaining_seconds": 399.0,
        },
    )

    async def actor(sdk):
        reply = await sdk.call_tool(
            "search_state_history",
            {
                "seed_id": "seed",
                "questions": ["An existing prepared question"],
            },
        )
        assert not reply.is_error, reply
        assert reply.structured_content["seed_id"] == "seed"
        assert reply.structured_content["index"] == view["index"]
        assert reply.structured_content["session_time_budget"] == view["session_time_budget"]

    _through_sdk({"search_state_history": lambda _: view}, actor)
