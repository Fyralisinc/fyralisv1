"""Question contacts settle normally; native checkpoints preserve every remaining question."""

import asyncio
import json
import subprocess
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_transport import CodexCliProtocolError
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryRequest,
    LearningFrontierEntry,
)
from tests.goals.test_unified_goal_reasoning import postgres_database_url as postgres_database_url
from tests.providers.test_learning_phase_deadlines import _native, _page, _question
from tests.semantic_loop.conftest import evidence_ledger as evidence_ledger
from tests.semantic_loop.conftest import object_registry as object_registry
from tests.support.learning_authored_replay import current_authored_arguments
from tests.support.native_mcp import client


@pytest.mark.parametrize(
    "elapsed,terminal,paused",
    [
        (209.532, {"status": "completed"}, True),
        (160.0, {"status": "completed"}, True),
        (159.9, {"status": "completed"}, True),
        (160.0, {}, True),
        (159.9, {}, True),
        (209.532, "not JSON", False),
        (209.532, {"status": "wrong"}, False),
        (209.532, {"status": "completed", "extra": True}, False),
    ],
)
def test_standalone_terminal_acknowledgement_settles_reserve(elapsed, terminal, paused):
    clock, checkpoints, receipts, completions, preparations = [0.0], [], [], {}, []
    seeds = tuple(f"seed-{number}" for number in range(1, 5))
    original = _question()

    def checkpoint(payload):
        checkpoints.append(payload)
        receipt = {
            "status": "budget_paused",
            "checkpoint": {
                "reason": "question_yield",
                "paused_seed_ids": [seed for seed in seeds if seed not in completions],
                "completed_seed_ids": list(completions),
            },
        }
        receipts.append(receipt)
        return receipt

    def prepare(seed):
        preparations.append(seed)
        context = original.initial.model_copy(
            update={
                "seed_id": seed,
                "working_explanation": "A bounded supported account.",
            }
        )

        def submit(output):
            completions[seed] = output
            return {"status": "accepted", "outcome": {"disposition": "no_candidate"}}

        return replace(
            original,
            initial=context,
            current=lambda: context,
            submit=submit,
            outcome=lambda: completions.get(seed),
            checkpoint_budget=checkpoint,
        )

    def runner(command, prompt, workspace, timeout, environment, abort):
        assert timeout == 240

        async def actor():
            async with client(command, environment) as sdk:
                selected = await sdk.call_tool(
                    "select_learning_questions",
                    {
                        "result": {"seeds": []},
                    },
                )
                assert not selected.is_error
                for index, seed in enumerate(seeds[:1]):
                    clock[0] = 20 + 40 * index
                    if index:
                        prepared = await sdk.call_tool(
                            "prepare_learning_question",
                            {
                                "seed_id": seed,
                            },
                        )
                        assert not prepared.is_error
                    accepted = await sdk.call_tool(
                        "submit_learning_result",
                        {
                            "seed_id": seed,
                            "result": {"decision": "no_candidate", "reason": "Bounded result."},
                        },
                    )
                    assert accepted.structured_content["status"] == "accepted"
                # The author follows the reserve guidance and ends normally without another
                # discretionary native call. Terminal settlement belongs to the host.
                clock[0] = elapsed

        asyncio.run(actor())
        abort()
        Path(command[command.index("--output-last-message") + 1]).write_text(
            terminal if isinstance(terminal, str) else json.dumps(terminal)
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    native_runner = Mock(side_effect=runner)
    forbidden = Mock(side_effect=AssertionError("No model transport is authorized in this test"))
    provider = CodexCliProvider(
        CodexCliConfig(timeout_seconds=240),
        runner=forbidden,
        tool_runner=native_runner,
    )
    with patch("fyralis.providers.codex_cli.monotonic", side_effect=lambda: clock[0]):

        def invoke():
            provider.run_learning_pass_with_tools(
                LearningDiscoveryRequest(
                    learning_run_id="standalone-terminal-settlement",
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
                lambda output: seeds,
                prepare,
            )

        if paused:
            invoke()
        else:
            expected = "final status"
            with pytest.raises(CodexCliProtocolError, match=expected):
                invoke()

    assert preparations == list(seeds[:1])
    assert list(completions) == list(seeds[:1])
    # Native progress is checkpointed before the receipt, even if the model's
    # later terminal message is malformed. That message still fails validation.
    assert len(checkpoints) == 1
    assert checkpoints[0]["tool"] == "question_completed"
    assert checkpoints[0]["arguments"]["phase"] == "learning"
    assert checkpoints[0]["arguments"]["limit_seconds"] == 216
    assert checkpoints[0]["arguments"]["pending_tool"] == {
        "tool": "submit_learning_result",
        "arguments": {"seed_id": seeds[0]},
    }
    if paused:
        assert receipts == [
            {
                "status": "budget_paused",
                "checkpoint": {
                    "reason": "question_yield",
                    "paused_seed_ids": list(seeds[1:]),
                    "completed_seed_ids": list(seeds[:1]),
                },
            }
        ]
    native_runner.assert_called_once()
    forbidden.assert_not_called()


@pytest.mark.parametrize("resumed", [False, True])
def test_standalone_terminal_settlement_requires_acknowledged_context(resumed):
    clock, checkpoints = [0.0], []

    def checkpoint(payload):
        checkpoints.append(payload)
        return {"status": "budget_paused", "checkpoint": {"paused_seed_ids": ["seed"]}}

    question = replace(_question(), checkpoint_budget=checkpoint)

    async def actor(sdk):
        clock[0] = 240

    def invoke():
        _native(
            clock,
            question,
            actor,
            config=CodexCliConfig(timeout_seconds=240),
            resume_seed_ids=("seed",) if resumed else None,
        )

    if resumed:
        invoke()
        assert len(checkpoints) == 1
    else:
        with pytest.raises(CodexCliProtocolError, match="unacknowledged questions"):
            invoke()
        assert not checkpoints


@pytest.mark.parametrize("native_checkpoint", [False, True])
def test_standalone_terminal_pause_restarts_only_pending_questions_with_fresh_authority(
    connection_factory, instant, evidence_ledger, object_registry, tenant, native_checkpoint
):
    from fyralis.foundation import FrozenClock
    from fyralis.semantic_loop import PostgresInvestigationStore, PostgresObjectLocalStateStore
    from fyralis.semantic_loop.errors import SemanticRunConflict
    from fyralis.semantic_loop.learning import LearningRunIndeterminate, PostgresLearningStateWriter
    from fyralis.semantic_loop.scientific_learning import PostgresScientificLearningLoop
    from tests.support.semantic_loop_scientific_learning import _runtime

    clock, contacts, chosen, submitted, resumed_choices = [0.0], [], [], [], []

    def forbidden(*args, **kwargs):
        raise AssertionError("No live model or implicit recovery contact")

    def driver(command, prompt, workspace, timeout, environment, abort):
        contacts.append(True)
        assert 0 < timeout <= 240

        async def actor():
            async with client(command, environment) as sdk:
                if len(contacts) == 1:
                    discovery = json.JSONDecoder().raw_decode(
                        prompt.split("FROZEN FRONTIER\n", 1)[1]
                    )[0]
                    entries = discovery["frontier_entries"]
                    assert len(entries) >= 4
                    selection = {
                        "seeds": [
                            {
                                "ordinal": number + 1,
                                "hypothesis": (
                                    f"Does ownership explain readiness in case {number + 1}?"
                                ),
                                "why_useful": "Compare the issued readiness observations.",
                                "focus_object_ids": list(
                                    dict.fromkeys(row["object_id"] for row in entries[number::4])
                                )[:2],
                                "source_entry_version_ids": [
                                    row["entry_version_id"] for row in entries[number::4]
                                ],
                            }
                            for number in range(4)
                        ]
                    }
                    response = await sdk.call_tool(
                        "select_learning_questions",
                        current_authored_arguments(
                            "select_learning_questions", {"result": selection}
                        ),
                    )
                    assert not response.is_error, response
                    chosen.extend(response.structured_content["seed_ids"])
                    pending = chosen[:1]
                else:
                    assert 2 <= len(contacts) <= 4 and "RESUME CHECKPOINTED RESEARCH" in prompt
                    pending = json.JSONDecoder().raw_decode(
                        prompt.split("Prepare and continue only these unfinished seed IDs: ", 1)[1]
                    )[0]
                    # Short handles are issued afresh for each physical contact.
                    assert len(pending) == len(chosen[len(contacts) - 1 :])
                    pending = pending[:1]
                    resumed_choices.append(chosen[len(contacts) - 1])
                for number, seed_id in enumerate(pending):
                    clock[0] = 20 + 40 * number
                    response = await sdk.call_tool(
                        "prepare_learning_question", {"seed_id": seed_id, "view": "restore"}
                    )
                    assert not response.is_error, response
                    packet = response.structured_content
                    reference = next(row for row in packet["index"] if row["kind"] == "observed")
                    material = await sdk.call_tool(
                        "read_learning_material",
                        {
                            "seed_id": seed_id,
                            "entry_version_ids": [reference["entry_version_id"]],
                        },
                    )
                    assert not material.is_error, material
                    entry = material.structured_content["entries"][0]
                    reason = "This scripted comparison declines a new scientific claim."
                    response = await sdk.call_tool(
                        "submit_learning_result",
                        {
                            "seed_id": seed_id,
                            "explanation": reason,
                            "result": {
                                "decision": "no_candidate",
                                "reason": reason,
                                "capability_review": {
                                    "disposition": "not_supported",
                                    "reason": "This fixture does not establish a reusable program.",
                                    "observations": [
                                        {
                                            "entry_version_id": entry["entry_version_id"],
                                            "quote": entry["statement"],
                                        }
                                    ],
                                },
                            },
                        },
                    )
                    assert response.structured_content["status"] == "accepted", response
                    submitted.append((len(contacts), chosen[len(contacts) - 1]))
                # Preserve terminal-ACK recovery, and also exercise host-owned stopping
                # before an ACK through the same durable native resume/replay boundaries.
                clock[0] = 209.532
                if native_checkpoint and len(contacts) == 1:
                    stopped = await sdk.call_tool(
                        "prepare_learning_question",
                        {
                            "seed_id": chosen[1],
                        },
                    )
                    assert stopped.structured_content["status"] == "budget_paused"

        asyncio.run(actor())
        abort()
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    class LegacyTerminalProvider(CodexCliProvider):
        def run_learning_pass_with_tools(self, request, select, prepare, **kwargs):
            # Exercise the legacy terminal protocol when the adapter has no host
            # material callbacks. Native selection and restart authority stay active.
            kwargs.pop("authorize_discovery", None)

            def prepare_legacy_question(seed_id):
                return replace(prepare(seed_id), authorize_context=None)

            return super().run_learning_pass_with_tools(
                request,
                select,
                prepare_legacy_question,
                **kwargs,
            )

    provider = LegacyTerminalProvider(
        CodexCliConfig(executable="/providers-disabled/codex", timeout_seconds=240),
        runner=forbidden,
        tool_runner=driver,
    )
    loop, frontier, seed = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        provider,
        fallback_owner=True,
    )
    with patch("fyralis.providers.codex_cli.monotonic", side_effect=lambda: clock[0]):
        paused = loop.run_pass_with_tools(frontier, seed)
    with connection_factory() as connection:
        canonical_chosen = [
            row[0]
            for row in connection.execute(
                "SELECT seed_id FROM semantic_runs.learning_seeds ORDER BY seed_ordinal"
            ).fetchall()
        ]
    assert len(canonical_chosen) == len(chosen) == 4
    assert paused.status == "budget_paused" and paused.paused_seed_ids == tuple(
        canonical_chosen[1:]
    )
    assert tuple(item.seed_id for item in paused.outcomes) == tuple(canonical_chosen[:1])
    with connection_factory() as connection:
        prefix = connection.execute(
            "SELECT seed_id,terminal_outcome FROM semantic_runs.learning_seeds "
            "WHERE status='completed' ORDER BY seed_ordinal"
        ).fetchall()
        checkpoint = connection.execute(
            "SELECT budget_checkpoint FROM semantic_runs.learning_passes"
        ).fetchone()[0]
    assert checkpoint["pending_tool"]["arguments"]["pending_tool"] == {
        "tool": "submit_learning_result",
        "arguments": {"seed_id": canonical_chosen[0]},
    }
    assert checkpoint["reason"] == "question_yield"
    assert checkpoint["paused_seed_ids"] == canonical_chosen[1:]

    frozen_clock = FrozenClock(instant)
    states = PostgresObjectLocalStateStore(connection_factory, clock=frozen_clock)
    restarted = PostgresScientificLearningLoop(
        connection_factory,
        provider,
        states,
        PostgresLearningStateWriter(connection_factory, states, clock=frozen_clock),
        PostgresInvestigationStore(connection_factory, clock=frozen_clock),
        clock=frozen_clock,
    )
    replay = restarted.run_pass_with_tools(frontier, seed)
    assert replay.replayed and replay.paused_seed_ids == paused.paused_seed_ids
    assert len(contacts) == 1
    with connection_factory() as connection:
        connection.execute("UPDATE evidence.items SET access_compartments=ARRAY['withdrawn']")
    with pytest.raises((PermissionError, SemanticRunConflict, LearningRunIndeterminate)):
        restarted.run_pass_with_tools(frontier, seed, resume_budget_paused=True)
    assert len(contacts) == 1
    with connection_factory() as connection:
        connection.execute("UPDATE evidence.items SET access_compartments=ARRAY[]::text[]")
    for expected_contacts in range(2, 5):
        clock[0] = 0
        with patch("fyralis.providers.codex_cli.monotonic", side_effect=lambda: clock[0]):
            completed = restarted.run_pass_with_tools(frontier, seed, resume_budget_paused=True)
        assert len(contacts) == expected_contacts
    assert completed.status == "completed" and completed.provider_sessions == 4
    assert submitted == list(enumerate(chosen, start=1))
    assert resumed_choices == chosen[1:]
    assert len(set(submitted)) == 4 and len(contacts) == 4
    assert tuple(item.seed_id for item in completed.outcomes) == tuple(canonical_chosen)
    assert restarted.run_pass_with_tools(frontier, seed).replayed
    assert len(contacts) == 4
    with connection_factory() as connection:
        assert (
            connection.execute(
                "SELECT seed_id,terminal_outcome FROM semantic_runs.learning_seeds "
                "WHERE seed_id=ANY(%s) ORDER BY seed_ordinal",
                (canonical_chosen[:1],),
            ).fetchall()
            == prefix
        )
        assert connection.execute("SELECT count(*) FROM semantic_runs.attempts").fetchone() == (4,)


@pytest.mark.parametrize(
    "tool,completed_count,elapsed",
    [
        ("prepare_learning_question", 1, 190),
        ("search_state_history", 1, 190),
        ("lookup_investigations", 1, 190),
        ("read_learning_capabilities", 1, 190),
        # First discretionary boundary after the reserve in the retained actual CLI timeline.
        ("prepare_learning_question", 1, 184.326),
    ],
)
def test_standalone_reserve_checkpoints_before_more_research(tool, completed_count, elapsed):
    clock, checkpoints, completions, preparations = [0.0], [], {}, []
    seeds = tuple(f"seed-{number}" for number in range(1, 5))
    original = _question()

    def checkpoint(payload):
        checkpoints.append(payload)
        return {
            "status": "budget_paused",
            "checkpoint": {
                "reason": "question_yield",
                "paused_seed_ids": [seed for seed in seeds if seed not in completions],
                "completed_seed_ids": list(completions),
            },
        }

    def prepare(seed):
        preparations.append(seed)
        context = original.initial.model_copy(
            update={
                "seed_id": seed,
                "working_explanation": "A bounded supported account.",
            }
        )

        def submit(output):
            completions[seed] = output
            return {"status": "accepted", "outcome": {"disposition": "no_candidate"}}

        return replace(
            original,
            initial=context,
            current=lambda: context,
            submit=submit,
            outcome=lambda: completions.get(seed),
            checkpoint_budget=checkpoint,
        )

    async def actor(sdk):
        selection = await sdk.call_tool("select_learning_questions", {"result": {"seeds": []}})
        assert not selection.is_error
        for index, seed in enumerate(seeds[:completed_count]):
            clock[0] = 20 + 40 * index
            if index:
                prepared = await sdk.call_tool("prepare_learning_question", {"seed_id": seed})
                assert not prepared.is_error
            accepted = await sdk.call_tool(
                "submit_learning_result",
                {
                    "seed_id": seed,
                    "result": {"decision": "no_candidate", "reason": "Bounded supported result."},
                },
            )
            assert accepted.structured_content["status"] == "accepted"

        completed_before_pause = dict(completions)
        clock[0] = elapsed
        pending = list(seeds[completed_count:])
        arguments = {"seed_id": pending[0]}
        if tool == "search_state_history":
            arguments["questions"] = ["Another discretionary search"]
        elif tool == "lookup_investigations":
            arguments = {
                "query": {
                    "seed_id": pending[0],
                    "question": "Another inquiry",
                    "resolution_need": "A later answer",
                }
            }
        elif tool == "read_learning_capabilities":
            arguments["query"] = {}
        for name, payload in (
            (tool, arguments),
            # A normal submission after the checkpoint cannot publish pending work.
            (
                "submit_learning_result",
                {
                    "seed_id": pending[0],
                    "result": {"decision": "no_candidate", "reason": "Too late."},
                },
            ),
        ):
            paused = await sdk.call_tool(name, payload)
            assert not paused.is_error, paused
            receipt = paused.structured_content
            assert receipt.get("status") == "budget_paused", receipt
            assert receipt["checkpoint"]["paused_seed_ids"] == pending
            assert receipt["checkpoint"]["completed_seed_ids"] == list(seeds[:completed_count])
            assert receipt["session_time_budget"]["remaining_seconds"] == round(240 - elapsed, 1)
            assert "Goal" not in receipt["instruction"]
        assert completions == completed_before_pause
        # This is the normal terminal author acknowledgement, within the original allowance.
        clock[0] += 5

    def runner(command, prompt, workspace, timeout, environment, abort):
        assert timeout == 240

        async def invoke():
            async with client(command, environment) as sdk:
                await actor(sdk)

        asyncio.run(invoke())
        abort()
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    forbidden = Mock(side_effect=AssertionError("No model transport is authorized in this test"))
    provider = CodexCliProvider(
        CodexCliConfig(timeout_seconds=240),
        runner=forbidden,
        tool_runner=runner,
    )
    with patch("fyralis.providers.codex_cli.monotonic", side_effect=lambda: clock[0]):
        provider.run_learning_pass_with_tools(
            LearningDiscoveryRequest(
                learning_run_id="standalone-graceful-stop",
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
            lambda output: seeds,
            prepare,
        )

    assert preparations == list(seeds[:completed_count])
    assert list(completions) == list(seeds[:completed_count])
    assert len(checkpoints) == 1
    assert checkpoints[0]["tool"] == "question_completed"
    assert clock[0] < provider.config.timeout_seconds
    forbidden.assert_not_called()


def test_standalone_reserve_keeps_exact_read_correction_and_atomic_submission():
    clock, outcome = [0.0], [None]
    original = _question()
    context = original.initial.model_copy(update={"working_explanation": "A bounded account."})
    checkpoint = Mock(side_effect=AssertionError("No discretionary work needs a checkpoint"))
    source = Mock(side_effect=lambda locator, offset=None: _page(locator, offset))

    def submit(output):
        clock[0] += 5
        outcome[0] = output
        return {"status": "accepted", "outcome": {"disposition": "no_candidate"}}

    question = replace(
        original,
        initial=context,
        current=lambda: context,
        read_source=source,
        submit=submit,
        outcome=lambda: outcome[0],
        checkpoint_budget=checkpoint,
    )

    async def actor(sdk):
        await sdk.call_tool("select_learning_questions", {"result": {"seeds": []}})
        clock[0] = 190
        continuation = None
        for _ in range(2):
            page = await sdk.call_tool(
                "read_learning_source",
                {
                    "seed_id": "seed",
                    "source_locator": "jira://fixture/RELEASE-21",
                    "continuation": continuation,
                },
            )
            assert not page.is_error, page
            assert page.structured_content["context"]["evidence"]
            continuation = page.structured_content["continuation"]
        wrong = await sdk.call_tool(
            "submit_learning_result",
            {
                "seed_id": "seed",
                "result": {"decision": "unsupported", "reason": "Mistake"},
            },
        )
        assert wrong.structured_content["remaining_corrections"] == 2
        accepted = await sdk.call_tool(
            "submit_learning_result",
            {
                "seed_id": "seed",
                "result": {"decision": "no_candidate", "reason": "Bounded."},
            },
        )
        assert accepted.structured_content["status"] == "accepted"
        assert accepted.structured_content["session_time_budget"]["remaining_seconds"] == 45

    _native(clock, question, actor, config=CodexCliConfig(timeout_seconds=240))
    assert outcome[0] is not None
    assert source.call_count == 2
    checkpoint.assert_not_called()
