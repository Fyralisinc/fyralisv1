import json
from pathlib import Path
from typing import Any

from fyralis.foundation import ObjectId
from fyralis.semantic_loop.learning import LearningStateEntryVersion, LearningTrajectory
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisBatchOutput,
    LearningHypothesisBatchResult,
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    LearningOwnerCandidate,
    batch_learning_hypothesis_requests,
)
from scripts.run_full_system_e2e_100 import (
    _LiveScientificLearningModel,
    _ProviderFreeScientificLearningModel,
)


def _request(ordinal: int) -> LearningHypothesisRequest:
    trajectory = LearningTrajectory(
        trajectory_id=f"trajectory-{ordinal}",
        episode_id=f"episode-{ordinal}",
        access_scope_digest="0" * 64,
        entries=(
            LearningStateEntryVersion(
                object_id=ObjectId(f"project-{ordinal}"),
                state_version=1,
                state_effect_digest=f"{ordinal:064x}",
                entry_version_id=f"entry-{ordinal}-v1",
                dimension="current status",
                statement=f"Project {ordinal} is active.",
            ),
        ),
    )
    return LearningHypothesisRequest(
        seed_id=f"seed-{ordinal}",
        hypothesis=f"Hypothesis {ordinal}.",
        why_useful="The result could improve future interpretation.",
        trajectories=(trajectory,),
        owner_candidates=(
            LearningOwnerCandidate(
                object_id=ObjectId(f"workflow-{ordinal}"),
                object_name=f"Workflow {ordinal}",
                object_kind="system",
            ),
        ),
    )


def _result(request: LearningHypothesisRequest) -> LearningHypothesisOutput:
    return LearningHypothesisOutput(
        decision="no_candidate",
        falsification_trajectory_ids=tuple(item.trajectory_id for item in request.trajectories),
        reason=f"{request.seed_id} does not support a reusable conclusion.",
    )


def _output(requests: tuple[LearningHypothesisRequest, ...]) -> LearningHypothesisBatchOutput:
    return LearningHypothesisBatchOutput(
        results=tuple(
            LearningHypothesisBatchResult(seed_id=item.seed_id, output=_result(item))
            for item in requests
        )
    )


def test_evaluation_learning_adapters_batch_live_once_and_delegate_provider_free(
    tmp_path: Path,
) -> None:
    requests = tuple(_request(ordinal) for ordinal in range(1, 5))
    batch = batch_learning_hypothesis_requests(requests)
    expected = _output(requests)

    class FakeLiveProvider:
        def __init__(self) -> None:
            self.requests: list[Any] = []

        def test_learning_hypotheses(self, request: Any) -> LearningHypothesisBatchOutput:
            self.requests.append(request)
            return expected

    provider = FakeLiveProvider()
    log_path = tmp_path / "learning-model-calls.jsonl"
    live = _LiveScientificLearningModel(provider, log_path)  # type: ignore[arg-type]

    live_output = live.test_learning_hypotheses(batch)

    assert live_output == expected
    assert provider.requests == [batch]
    assert live.physical_calls == 1
    assert live.hypothesis_requests == list(requests)
    log = json.loads(log_path.read_text(encoding="utf-8"))
    assert log["protocol"] == "learning_hypothesis_batch"
    assert len(log["response"]["results"]) == 4

    class DeterministicProviderFree(_ProviderFreeScientificLearningModel):
        def test_learning_hypothesis(
            self, request: LearningHypothesisRequest
        ) -> LearningHypothesisOutput:
            self.hypothesis_requests.append(request)
            return _result(request)

    provider_free = DeterministicProviderFree()

    provider_free_output = provider_free.test_learning_hypotheses(batch)

    assert provider_free_output == expected
    assert provider_free.hypothesis_requests == list(requests)
