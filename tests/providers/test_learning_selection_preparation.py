from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.learning_material import material_context
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryRequest,
    LearningFrontierEntry,
    NativeLearningQuestion,
)
from tests.support.providers_learning_material import request_with_entries


def _drive(
    invoke, select, prepare, *, resume_seed_ids=None, inspect_prompt=None, goal_reasoning=None
):
    class BoundaryChecked(Exception):
        pass

    request = LearningDiscoveryRequest(
        learning_run_id="selection-preparation",
        frontier_entries=(
            LearningFrontierEntry(
                learning_sequence=1,
                entry_id="entry",
                entry_version_id="entry-0",
                object_id="project",
                object_name="Project",
                dimension="ownership",
                statement="Ownership remains temporary through August 7.",
            ),
        ),
    )
    provider = CodexCliProvider(CodexCliConfig())
    with (
        patch("fyralis.providers.codex_cli.CodexSearchMcpServer") as server,
        patch.object(provider, "_run_structured_stage") as stage,
    ):
        endpoint = server.return_value.__enter__.return_value
        endpoint.url = "http://localhost/mcp"
        endpoint.token_environment_variable = "TEST_LEARNING_TOKEN"
        endpoint.token = "test-token"

        def inspect(**kwargs):
            expected = (
                provider.config.learning_goal_timeout_seconds
                if goal_reasoning is not None
                else provider.config.timeout_seconds
            )
            assert kwargs["timeout_seconds"] == expected
            if inspect_prompt is not None:
                inspect_prompt(kwargs["prompt"])
            invoke(server.call_args.kwargs["learning_pass_tools"])
            # These boundary tests deliberately stop before publication/final settlement.
            raise BoundaryChecked

        stage.side_effect = inspect
        with pytest.raises(BoundaryChecked):
            provider.run_learning_pass_with_tools(
                request,
                select,
                prepare,
                resume_seed_ids=resume_seed_ids,
                goal_reasoning=goal_reasoning,
            )


def _question():
    request = request_with_entries()
    return NativeLearningQuestion(
        initial=request,
        current=lambda: request,
        search=Mock(),
        submit=Mock(),
        reject=Mock(),
        outcome=lambda: None,
        trigger_entry_version_ids=(),
        publish_capabilities=Mock(),
    )


def test_selection_returns_one_preparation_and_repeats_only_acknowledge():
    question = _question()
    select = Mock(return_value=("seed", "later"))
    prepare = Mock(return_value=question)

    def invoke(tools):
        selected = tools["select_learning_questions"]({"result": {"seeds": []}})
        assert selected["seed_ids"] == ["Q1", "Q2"]
        context = selected["prepared_question"]
        assert context["seed_id"] == "Q1"
        assert context["question"] == question.initial.hypothesis
        assert context["target"]["statement"] == material_context(question.initial).target.statement
        assert len(context["index"]) == len(material_context(question.initial).index)
        assert context["owners"][0]["object_id"].startswith("O")
        prepare.assert_called_once_with("seed")
        assert tools["select_learning_questions"]({"result": {"seeds": []}}) == {
            "seed_ids": ["Q1", "Q2"],
            "session_time_budget": selected["session_time_budget"],
        }
        again = tools["prepare_learning_question"]({"seed_id": "Q1"})
        assert again["index"] == []
        assert again["eligible_entry_version_ids"] == context["eligible_entry_version_ids"]
        assert again["question"] == context["question"]
        prepare.assert_called_once_with("seed")
        assert select.call_count == 2

    _drive(invoke, select, prepare)


def test_empty_selection_never_prepares_material():
    prepare = Mock(side_effect=AssertionError("Empty selection must not prepare"))

    def invoke(tools):
        selected = tools["select_learning_questions"]({"result": {"seeds": []}})
        assert selected == {
            "seed_ids": [],
            "session_time_budget": {
                "limit_seconds": CodexCliConfig().timeout_seconds,
                "elapsed_seconds": 0.0,
                "remaining_seconds": CodexCliConfig().timeout_seconds,
                "work_remaining_seconds": CodexCliConfig().timeout_seconds * 0.9,
                "terminal_handoff_seconds": CodexCliConfig().timeout_seconds * 0.1,
            },
        }
        assert tools["select_learning_questions"]({"result": {"seeds": []}}) == selected

    select = Mock(return_value=())
    _drive(invoke, select, prepare)
    assert select.call_count == 2
    prepare.assert_not_called()


def test_preparation_failure_keeps_selection_and_its_remaining_correction_budget():
    select = Mock(return_value=("seed",))
    prepare = Mock(side_effect=[ValueError("Material unavailable"), _question()])

    def invoke(tools):
        for _ in range(2):
            with pytest.raises(ValueError):
                tools["select_learning_questions"]({"result": {"seeds": "invalid"}})
        select.assert_not_called()
        prepare.assert_not_called()
        selected = tools["select_learning_questions"]({"result": {"seeds": []}})
        assert selected == {
            "seed_ids": ["Q1"],
            "preparation_error": "Material unavailable",
            "session_time_budget": {
                "limit_seconds": CodexCliConfig().timeout_seconds,
                "elapsed_seconds": 0.0,
                "remaining_seconds": CodexCliConfig().timeout_seconds,
                "work_remaining_seconds": CodexCliConfig().timeout_seconds * 0.9,
                "terminal_handoff_seconds": CodexCliConfig().timeout_seconds * 0.1,
            },
        }
        # This would exhaust the selection budget if preparation's error counted as selection.
        assert tools["select_learning_questions"]({"result": {"seeds": []}}) == {
            "seed_ids": ["Q1"],
            "session_time_budget": selected["session_time_budget"],
        }
        assert prepare.call_count == 1
        recovered = tools["prepare_learning_question"]({"seed_id": "Q1"})
        assert recovered["seed_id"] == "Q1"
        assert prepare.call_count == 2
        assert select.call_count == 2

    _drive(invoke, select, prepare)


def test_infrastructure_failure_is_not_disguised_as_a_recoverable_tool_result():
    select = Mock(return_value=("seed",))
    prepare = Mock(side_effect=RuntimeError("Database interrupted"))

    def invoke(tools):
        with pytest.raises(RuntimeError, match="Database interrupted"):
            tools["select_learning_questions"]({"result": {"seeds": []}})
        assert tools["select_learning_questions"]({"result": {"seeds": []}}) == {
            "seed_ids": ["Q1"],
            "session_time_budget": {
                "limit_seconds": CodexCliConfig().timeout_seconds,
                "elapsed_seconds": 0.0,
                "remaining_seconds": CodexCliConfig().timeout_seconds,
                "work_remaining_seconds": CodexCliConfig().timeout_seconds * 0.9,
                "terminal_handoff_seconds": CodexCliConfig().timeout_seconds * 0.1,
            },
        }
        assert select.call_count == 2
        prepare.assert_called_once_with("seed")

    _drive(invoke, select, prepare)


def test_acknowledged_selection_cannot_be_replaced_after_preparation_failure():
    select = Mock(side_effect=[("seed",), ValueError("Selection already acknowledged")])
    prepare = Mock(side_effect=ValueError("Material unavailable"))

    def invoke(tools):
        tools["select_learning_questions"]({"result": {"seeds": []}})
        replacement = {
            "seeds": [
                {
                    "hypothesis": "Compare ownership changes.",
                    "why_useful": "New responsibility could change delivery expectations.",
                    "focus_object_ids": ["O1"],
                    "source_entry_version_ids": ["S1"],
                }
            ],
        }
        with pytest.raises(ValueError, match="already acknowledged"):
            tools["select_learning_questions"]({"result": replacement})
        assert select.call_count == 2
        prepare.assert_called_once()

    _drive(invoke, select, prepare)


def test_invalid_host_selection_does_not_prepare_and_retains_existing_budget():
    select = Mock(side_effect=ValueError("Required maintenance missing"))
    prepare = Mock()

    def invoke(tools):
        for _ in range(3):
            with pytest.raises(ValueError, match="Required maintenance missing"):
                tools["select_learning_questions"]({"result": {"seeds": []}})
        with pytest.raises(ValueError, match="correction budget exhausted"):
            tools["select_learning_questions"]({"result": {"seeds": []}})
        prepare.assert_not_called()
        assert select.call_count == 3

    _drive(invoke, select, prepare)


def test_cross_question_reuse_preserves_scoped_reads_and_search_expansion():
    first = _question()
    history = first.initial.trajectories[0]
    current = first.initial.model_copy(
        update={
            "seed_id": "later",
            "trajectories": (history.model_copy(update={"entries": history.entries[:1]}),),
            "active_synthesized_entries": (),
            "target_entry_version_id": None,
        }
    )

    def search(_questions):
        nonlocal current
        current = current.model_copy(update={"trajectories": (history,)})
        return current

    later = NativeLearningQuestion(
        initial=current,
        current=lambda: current,
        search=search,
        submit=Mock(),
        reject=Mock(),
        outcome=lambda: None,
    )
    select = Mock(return_value=("seed", "later"))
    prepare = Mock(side_effect=lambda seed: first if seed == "seed" else later)

    def invoke(tools):
        full = tools["select_learning_questions"]({"result": {"seeds": []}})["prepared_question"]
        restricted = tools["prepare_learning_question"]({"seed_id": "Q2"})
        assert not restricted["index"]
        assert len(restricted["eligible_entry_version_ids"]) == 1
        excluded = next(
            e["entry_version_id"]
            for e in full["index"]
            if e["kind"] == "observed"
            and e["entry_version_id"] not in restricted["eligible_entry_version_ids"]
        )
        with pytest.raises(ValueError, match="issued"):
            tools["read_learning_material"]({"seed_id": "Q2", "entry_version_ids": [excluded]})
        expanded = tools["search_state_history"](
            {"seed_id": "Q2", "questions": ["Find the history"]}
        )
        assert excluded in expanded["eligible_entry_version_ids"]
        assert not expanded["index"]  # Present in the catalog, newly eligible here.
        read = tools["read_learning_material"]({"seed_id": "Q2", "entry_version_ids": [excluded]})
        assert read["entries"][0]["statement"] == history.entries[1].statement

    _drive(invoke, select, prepare, goal_reasoning=SimpleNamespace(started=False))


def test_provider_reissues_checkpointed_research_without_selection_or_sibling_work():
    question = _question()
    context = question.initial.model_copy(
        update={
            "search_round_limit": None,
            "working_explanation": "A saved partial explanation.",
            "budget_checkpoint": {"reason": "tool_budget", "pending_tool": {"tool": "Search"}},
        }
    )
    question = replace(question, initial=context, current=lambda: context)
    select = Mock(side_effect=AssertionError("Resumption cannot rediscover"))
    prepare = Mock(return_value=question)

    def invoke(tools):
        with pytest.raises(ValueError, match="selection is frozen"):
            tools["select_learning_questions"]({"result": {"seeds": []}})
        with pytest.raises(ValueError, match="only a selected question"):
            tools["prepare_learning_question"]({"seed_id": "accepted-sibling"})
        material = tools["prepare_learning_question"]({"seed_id": "Q1"})
        assert material["remaining_search_rounds"] is None
        assert material["working_explanation"] == context.working_explanation
        assert material["budget_checkpoint"] == context.budget_checkpoint
        assert material["index"]

    def inspect_prompt(prompt):
        assert "RESUME CHECKPOINTED RESEARCH" in prompt
        assert "Do not call select_learning_questions" in prompt
        assert "Ownership remains temporary through August 7" not in prompt

    _drive(invoke, select, prepare, resume_seed_ids=("seed",), inspect_prompt=inspect_prompt)
    select.assert_not_called()
    prepare.assert_called_once_with("seed")


def test_combined_session_uses_bounded_aggregate_deadline():
    session = SimpleNamespace(completed=False, started=False)

    def invoke(tools):
        selected = tools["select_learning_questions"]({"result": {"seeds": []}})
        assert selected["session_time_budget"] == {
            "limit_seconds": CodexCliConfig().learning_goal_timeout_seconds,
            "elapsed_seconds": 0.0,
            "remaining_seconds": CodexCliConfig().learning_goal_timeout_seconds,
        }

    def inspect_prompt(prompt):
        assert (
            f"This native session has {CodexCliConfig().learning_goal_timeout_seconds:g} "
            "seconds in total" in prompt
        )

    _drive(
        invoke,
        Mock(return_value=()),
        Mock(),
        goal_reasoning=session,
        inspect_prompt=inspect_prompt,
    )
