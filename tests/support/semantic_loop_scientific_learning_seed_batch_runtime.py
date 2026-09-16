"""Shared scenario builders; contains no test cases."""

from __future__ import annotations

from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryOutput,
    LearningDiscoveryRequest,
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    LearningSeedProposal,
)
from fyralis_evaluation.learning_meaning_fixture import fixture_output


class _SingleSeedScientificModel:
    def __init__(self) -> None:
        self.hypothesis_requests: list[LearningHypothesisRequest] = []

    def discover_learning(self, request: LearningDiscoveryRequest) -> LearningDiscoveryOutput:
        entries = request.frontier_entries
        groups = tuple(entries[index::4] for index in range(4))
        return LearningDiscoveryOutput(
            seeds=tuple(
                LearningSeedProposal(
                    ordinal=ordinal,
                    hypothesis=f"Hypothesis {ordinal} may describe a repeated readiness pattern.",
                    why_useful="It may improve interpretation of future readiness changes.",
                    focus_object_ids=tuple(sorted({item.object_id for item in group}, key=str))[:8],
                    source_entry_version_ids=tuple(item.entry_version_id for item in group),
                )
                for ordinal, group in enumerate(groups, start=1)
            )
        )

    def test_learning_hypothesis(
        self, request: LearningHypothesisRequest
    ) -> LearningHypothesisOutput:
        self.hypothesis_requests.append(request)
        searches = ":seed:3:" in request.seed_id or ":seed:4:" in request.seed_id
        if searches and not request.search_rounds:
            return fixture_output(
                request,
                decision="search",
                search_questions=(f"What State history could falsify {request.seed_id}?",),
                reason="One bounded falsification search is required.",
            )
        return _no_candidate(request)


def _no_candidate(request: LearningHypothesisRequest) -> LearningHypothesisOutput:
    return LearningHypothesisOutput(
        decision="no_candidate",
        basis_entry_version_ids=tuple(
            sorted(
                {entry.entry_version_id for case in request.trajectories for entry in case.entries}
            )
        ),
        grounding_trajectory_ids=tuple(item.trajectory_id for item in request.trajectories),
        reason="The bounded evidence does not establish a reusable conclusion.",
    )
