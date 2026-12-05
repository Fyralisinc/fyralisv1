"""Operational oracles independent of the provider's helpful action policy."""

import asyncio
from dataclasses import replace
from unittest.mock import Mock

import pytest

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.conversation_usage import ConversationBudget
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryRequest,
    LearningFrontierEntry,
)
from tests.providers.test_learning_selection_preparation import _drive, _question
from tests.support.native_mcp import client


def test_unchanged_preparation_keeps_contract_without_resending_it():
    def actor(tools):
        first = tools["select_learning_questions"]({"result": {"seeds": []}})["prepared_question"]
        assert first["submission_schema"] and first["capability_publication_schema"]
        again = tools["prepare_learning_question"]({"seed_id": "seed"})
        assert again["index"] == []
        assert "submission_schema" not in again
        assert "capability_publication_schema" not in again
        for name in (
            "question",
            "why_useful",
            "owners",
            "target",
            "inquiry",
            "truncated_history_ids",
            "remaining_search_rounds",
            "eligible_entry_version_ids",
        ):
            assert again[name] == first[name]

    _drive(actor, Mock(return_value=("seed",)), Mock(return_value=_question()))


def test_changed_applicable_contract_is_delivered_before_next_authoring():
    original = _question()
    current = [original.initial]
    question = replace(original, current=lambda: current[0])

    def actor(tools):
        first = tools["select_learning_questions"]({"result": {"seeds": []}})["prepared_question"]
        assert all(
            "capability_review" not in branch["required"]
            for branch in first["submission_schema"]["anyOf"]
        )
        # A host-side context change, not knowledge obtained through private model inputs.
        current[0] = original.initial.model_copy(update={"capability_review_required": True})
        changed = tools["prepare_learning_question"]({"seed_id": "seed"})
        assert changed["submission_schema"] != first["submission_schema"]
        assert all(
            "capability_review" in branch["required"]
            for branch in changed["submission_schema"]["anyOf"]
        )
        assert "capability_publication_schema" not in changed
        again = tools["prepare_learning_question"]({"seed_id": "seed"})
        assert "submission_schema" not in again

    _drive(actor, Mock(return_value=("seed",)), Mock(return_value=question))


def test_fresh_resumed_conversation_delivers_its_first_contract_again():
    def actor(tools):
        first = tools["prepare_learning_question"]({"seed_id": "seed"})
        assert first["submission_schema"] and first["capability_publication_schema"]
        assert "submission_schema" not in tools["prepare_learning_question"]({"seed_id": "seed"})

    # Each call creates a fresh session-local delivery owner over the same saved question.
    for _ in range(2):
        _drive(actor, Mock(), Mock(return_value=_question()), resume_seed_ids=("seed",))


def test_publication_review_contract_is_not_resent_on_unchanged_prepare():
    question = replace(
        _question(), publication_review={"phase": "publication_review", "seed_id": "seed"}
    )

    def actor(tools):
        first = tools["select_learning_questions"]({"result": {"seeds": []}})["prepared_question"]
        assert first["submission_schema"]
        assert "submission_schema" not in tools["prepare_learning_question"]({"seed_id": "seed"})

    _drive(actor, Mock(return_value=("seed",)), Mock(return_value=question))


def test_contract_continuity_through_actual_native_sdk():
    """The actor obtains schemas from SDK responses; host input mutation is the oracle."""
    original = _question()
    current = [original.initial]
    question = replace(original, current=lambda: current[0])
    request = LearningDiscoveryRequest(
        learning_run_id="native-contract-continuity",
        frontier_entries=(
            LearningFrontierEntry(
                learning_sequence=1,
                entry_id="entry",
                entry_version_id="entry-0",
                object_id="project",
                object_name="Project",
                dimension="ownership",
                statement="Ownership remains temporary.",
            ),
        ),
    )

    class DeliveryProved(Exception):
        pass

    def no_contact(*args, **kwargs):
        raise AssertionError("No model or company transport")

    def driver(command, prompt, workspace, timeout, environment, abort):
        async def actor():
            async with client(command, environment) as sdk:
                chosen = await sdk.call_tool("select_learning_questions", {"result": {"seeds": []}})
                assert not chosen.is_error, chosen
                first = chosen.structured_content["prepared_question"]
                seed_id = chosen.structured_content["seed_ids"][0]
                assert first["submission_schema"] and first["capability_publication_schema"]
                repeated = await sdk.call_tool("prepare_learning_question", {"seed_id": seed_id})
                assert not repeated.is_error, repeated
                assert "submission_schema" not in repeated.structured_content
                assert "capability_publication_schema" not in repeated.structured_content
                current[0] = original.initial.model_copy(
                    update={"capability_review_required": True}
                )
                changed = await sdk.call_tool("prepare_learning_question", {"seed_id": seed_id})
                assert not changed.is_error, changed
                assert all(
                    "capability_review" in branch["required"]
                    for branch in changed.structured_content["submission_schema"]["anyOf"]
                )
                assert "capability_publication_schema" not in changed.structured_content

        asyncio.run(actor())
        # Delivery-only proof ends before a semantic result; never fabricate completion.
        raise DeliveryProved

    provider = CodexCliProvider(
        CodexCliConfig(executable="/providers-disabled/codex"),
        runner=no_contact,
        tool_runner=driver,
    )
    with pytest.raises(DeliveryProved):
        provider.run_learning_pass_with_tools(
            request, Mock(return_value=("seed",)), Mock(return_value=question)
        )


def test_accounting_distinguishes_context_work_from_reported_tokens():
    budget = ConversationBudget(calls=1, input_bytes=10000, input_tokens=1000)
    ordinal = budget.begin_call("12345", b"{}")
    for i, count in enumerate([20, 30], 1):
        budget.observe(
            {"event": "mcp_response_body", "physical_call_ordinal": ordinal, "bytes": count}
        )
        event = {
            "event": "cli_progress",
            "physical_call_ordinal": ordinal,
            "cli_event": "item.completed",
            "item_type": "mcp_tool_call",
            "tool_call_id": str(i),
        }
        budget.observe(event)
        budget.observe(event)  # Repeated diagnostic is not another sampling opportunity.
    work = budget.admission_status()["native_context_work"]
    assert work["delivered_context_bytes"] == 57
    assert work["cumulative_tool_context_bytes"] == 7 + 27 + 57
    assert work["completed_tool_operations"] == 2
    assert budget.snapshot()["input_tokens"] is None
    assert work["is_backend_token_usage"] is False


def test_recovered_question_without_publication_delivers_only_scientific_submission():
    question = replace(_question(), publish_capabilities=None)
    question.reject.side_effect = AssertionError("unavailable action used a correction")

    def actor(tools):
        first = tools["prepare_learning_question"]({"seed_id": "seed"})
        assert first["submission_schema"]
        assert not first.get("capability_publication_schema")
        assert "submit_learning_result" in first["publication_instructions"]
        result = tools["publish_learning_capabilities"]({"seed_id": "seed", "publication": {}})
        assert result["status"] == "unavailable"
        assert "submit_learning_result" in result["instruction"]

    _drive(actor, Mock(), Mock(return_value=question), resume_seed_ids=("seed",))
