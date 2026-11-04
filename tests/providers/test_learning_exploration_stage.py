"""The stateless first turn explores; later or targeted turns receive admission rules."""

import pytest

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop.scientific_learning import LearningHypothesisOutput, LearningSearchRound
from tests.support.providers_learning_material import request_with_entries


@pytest.mark.parametrize("stage", ["explore", "searched", "targeted"])
def test_provider_selects_stage_and_preserves_expanded_reason(monkeypatch, stage):
    request = request_with_entries()
    if stage != "targeted":
        request = request.model_copy(update={"target_entry_version_id": None})
    if stage == "searched":
        request = request.model_copy(
            update={
                "search_rounds": (
                    LearningSearchRound(
                        ordinal=1,
                        questions=("Which requirement changed?",),
                        trajectories=(),
                        result_digest="0" * 64,
                        rationale="The replacement may not preserve the requirement.",
                    ),
                )
            }
        )
    reason = "A qualified working explanation with unresolved assumptions. " * 70
    output = LearningHypothesisOutput(
        decision="no_candidate",
        reason=reason,
        grounding_trajectory_ids=(),
        falsification_trajectory_ids=(),
        counterexample_trajectory_ids=(),
    )

    def invoke(self, **kwargs):
        prompt = kwargs["prompt"]
        assert ("publication assessment follows after Search" in prompt) == (stage == "explore")
        assert ("A new empirical claim needs at least two" in prompt) == (stage != "explore")
        assert "compare materially different mechanisms" in prompt
        assert "strongest unexamined alternative" in prompt
        assert "Test the original strongest competing explanation" in prompt
        assert "source_reads" in prompt
        assert "initial question is a starting point" in prompt
        assert "relevant comments or later updates" in prompt
        assert "qualifications outside selected quotes" in prompt
        assert "maxLength" not in kwargs["schema"]["properties"]["reason"]
        return output.model_dump_json().encode()

    monkeypatch.setattr(CodexCliProvider, "_run_structured_stage", invoke)
    actual = CodexCliProvider(CodexCliConfig()).test_learning_hypothesis(request)
    assert actual.reason == reason
