"""Selection policy reaches actual producers; these checks do not score model judgment."""

import pytest

from fyralis.foundation import ObjectId, RunId
from fyralis.providers.codex_cli import (
    _atomic_joint_prompt,
    _belief_reconciliation_prompt,
)
from fyralis.semantic_loop.learning import LearningStateEntryVersion, LearningTrajectory
from fyralis.semantic_loop.prompts import INQUIRY_SELECTION_GUIDANCE, trusted_instructions
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryRequest,
    LearningFrontierEntry,
    LearningHypothesisRequest,
    LearningOwnerCandidate,
    batch_learning_hypothesis_requests,
    learning_hypothesis_instructions,
    render_learning_discovery_prompt,
    render_learning_hypothesis_batch_prompt,
    render_learning_hypothesis_prompt,
)
from fyralis.semantic_loop.types import RunMode, SemanticToolName
from tests.support.providers_belief_reconciliation import _request


def _hypothesis() -> LearningHypothesisRequest:
    return LearningHypothesisRequest(
        seed_id="unexplained-exception",
        hypothesis="Why did the reported resource fix leave a later sequencer crash unexplained?",
        why_useful="The observation challenges the current account; its future value is unclear.",
        owner_candidates=(
            LearningOwnerCandidate(
                object_id=ObjectId("sequencer"),
                object_name="Sequencer",
                object_kind="system",
            ),
        ),
        trajectories=(
            LearningTrajectory(
                trajectory_id="sequencer-case",
                episode_id="incident",
                access_scope_digest="0" * 64,
                entries=(
                    LearningStateEntryVersion(
                        object_id=ObjectId("sequencer"),
                        state_version=1,
                        state_effect_digest="1" * 64,
                        entry_version_id="sequencer-v1",
                        dimension="incident",
                        statement="A resource fix was reported, followed by another crash.",
                    ),
                ),
            ),
        ),
    )


@pytest.mark.parametrize("path", ["ordinary", "state_only", "belief_wire", "atomic_joint"])
def test_ingestion_selection_policy_is_delivered_without_publishing_a_pattern(path):
    request = _request().model_copy(
        update={
            "allowed_tools": (
                SemanticToolName.UPDATE_OBJECT_STATE,
                SemanticToolName.OPEN_INVESTIGATION,
                SemanticToolName.NO_CHANGE,
            )
        }
    )
    if path in {"ordinary", "state_only"}:
        prompt = trusted_instructions(
            RunMode.ASSIMILATE,
            state_only=path == "state_only",
            allowed_tools=request.allowed_tools,
        )
    elif path == "belief_wire":
        prompt = _belief_reconciliation_prompt(request)
    else:
        prompt = _atomic_joint_prompt(
            request,
            [],
            goal_lookup_enabled=False,
            investigation_lookup_enabled=True,
            repair_feedback=None,
        )
    assert prompt.count(INQUIRY_SELECTION_GUIDANCE) == 1
    assert "In materiality explain the concrete" in prompt
    assert "highest-consequence upstream gating unknown" not in prompt
    assert "Do not infer recurring patterns or general rules" not in prompt


@pytest.mark.parametrize("path", ["discovery", "single", "batch", "exploratory"])
def test_learning_selection_preserves_discovery_with_unclear_future_value(path):
    hypothesis = _hypothesis()
    if path == "discovery":
        request = LearningDiscoveryRequest(
            learning_run_id=RunId("discovery"),
            frontier_entries=(
                LearningFrontierEntry(
                    learning_sequence=1,
                    entry_id="sequencer-entry",
                    entry_version_id="sequencer-v1",
                    object_id=ObjectId("sequencer"),
                    object_name="Sequencer",
                    dimension="incident",
                    statement=hypothesis.trajectories[0].entries[0].statement,
                ),
            ),
        )
        prompt = render_learning_discovery_prompt(request)
        assert "grounded consequences or explanatory potential" in prompt
    elif path == "single":
        prompt = render_learning_hypothesis_prompt(hypothesis)
    elif path == "batch":
        prompt = render_learning_hypothesis_batch_prompt(
            batch_learning_hypothesis_requests((hypothesis,))
        )
    else:
        prompt = learning_hypothesis_instructions(exploratory=True)
    assert prompt.count(INQUIRY_SELECTION_GUIDANCE) == 1
    assert "One surprising observation can qualify" in prompt
    assert (
        "immediate\n  business payoff, recurrence and a known answer are not prerequisites"
        in prompt
    )
    assert "Present answerability affects the next step, not eligibility for discovery" in prompt


def test_read_only_and_ingestion_without_opening_do_not_receive_opening_permission():
    ordinary = trusted_instructions(
        RunMode.ASSIMILATE,
        allowed_tools=(SemanticToolName.UPDATE_OBJECT_STATE, SemanticToolName.NO_CHANGE),
    )
    read_only = trusted_instructions(
        RunMode.QUESTION,
        allowed_tools=(SemanticToolName.ANSWER, SemanticToolName.ABSTAIN),
    )
    for prompt in (ordinary, read_only):
        assert INQUIRY_SELECTION_GUIDANCE not in prompt
    request = _request().model_copy(
        update={"allowed_tools": (SemanticToolName.RESOLVE_INVESTIGATION,)}
    )
    assert "Opening is disabled for this request" in _belief_reconciliation_prompt(request)
