"""Actual MCP Learning contact boundaries, fake clock/model only."""

from dataclasses import replace
from unittest.mock import Mock

from fyralis.providers import CodexCliConfig
from tests.providers.test_learning_phase_deadlines import _native, _question


def test_standalone_research_uses_actual_deadline_not_the_old_acknowledgement_reserve():
    clock, outcome = [0.0], [None]
    base = _question()
    context = base.initial.model_copy(
        update={"working_explanation": "A bounded supported account."}
    )
    base = replace(base, initial=context, current=lambda: context)
    catalog = Mock(return_value={"capabilities": []})
    checkpoint = Mock(side_effect=AssertionError("No premature checkpoint"))

    def submit(output):
        # Admitted work finishes atomically even when it crosses into terminal time.
        clock[0] = 220
        outcome[0] = output
        return {"status": "accepted", "outcome": {"disposition": "no_candidate"}}

    question = replace(
        base,
        outcome=lambda: outcome[0],
        read_capabilities=catalog,
        checkpoint_budget=checkpoint,
        submit=submit,
    )

    async def actor(sdk):
        await sdk.call_tool("select_learning_questions", {"result": {"seeds": []}})
        clock[0] = 190
        result = await sdk.call_tool(
            "read_learning_capabilities", {"seed_id": "seed", "query": {"query": "bounded catalog"}}
        )
        assert not result.is_error and result.structured_content.get("capabilities") == [], result
        clock[0] = 214
        accepted = await sdk.call_tool(
            "submit_learning_result",
            {"seed_id": "seed", "result": {"decision": "no_candidate", "reason": "Bounded."}},
        )
        assert accepted.structured_content["status"] == "accepted"

    _native(clock, question, actor, config=CodexCliConfig(timeout_seconds=240))
    catalog.assert_called_once()
    checkpoint.assert_not_called()


def test_completed_question_yields_cleanly_without_preparing_or_losing_the_next_question():
    clock, outcomes, prepared, checkpoints = [0.0], {}, [], []
    base = _question()
    seeds = ("first", "second")

    def checkpoint(payload):
        value = {
            "status": "budget_paused",
            "checkpoint": {
                "reason": "question_yield",
                "paused_seed_ids": ["second"],
                "issued_context_digests": {},
                "pending_tool": payload,
            },
        }
        checkpoints.append(value)
        return value

    def prepare(seed):
        prepared.append(seed)
        context = base.initial.model_copy(
            update={"seed_id": seed, "working_explanation": "A bounded supported account."}
        )

        def submit(output):
            assert seed not in outcomes
            outcomes[seed] = output
            return {"status": "accepted", "outcome": {"disposition": "no_candidate"}}

        return replace(
            base,
            initial=context,
            current=lambda: context,
            submit=submit,
            outcome=lambda: outcomes.get(seed),
            checkpoint_budget=checkpoint,
        )

    async def actor(sdk):
        await sdk.call_tool("select_learning_questions", {"result": {"seeds": []}})
        clock[0] = 100
        done = await sdk.call_tool(
            "submit_learning_result",
            {"seed_id": "first", "result": {"decision": "no_candidate", "reason": "Bounded."}},
        )
        assert done.structured_content["status"] == "accepted"
        held = await sdk.call_tool("prepare_learning_question", {"seed_id": "second"})
        assert not held.is_error and held.structured_content["status"] == "budget_paused"
        assert held.structured_content["checkpoint"]["reason"] == "question_yield"

    # Supply the actual host preparation callback while reusing the real MCP runner.
    _native(
        clock,
        base,
        actor,
        config=CodexCliConfig(timeout_seconds=240),
        select=lambda _: seeds,
        prepare=prepare,
    )
    assert prepared == ["first"] and tuple(outcomes) == ("first",) and len(checkpoints) == 1
