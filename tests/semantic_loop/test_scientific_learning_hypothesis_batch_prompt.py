from fyralis.foundation import ObjectId
from fyralis.semantic_loop.learning import LearningStateEntryVersion, LearningTrajectory
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisRequest,
    LearningOwnerCandidate,
    batch_learning_hypothesis_requests,
    render_learning_hypothesis_batch_prompt,
)


def _trajectory(trajectory_id: str, object_id: str, statement: str) -> LearningTrajectory:
    return LearningTrajectory(
        trajectory_id=trajectory_id,
        episode_id=f"episode:{object_id}",
        access_scope_digest="0" * 64,
        entries=(
            LearningStateEntryVersion(
                object_id=ObjectId(object_id),
                state_version=1,
                state_effect_digest="1" * 64,
                entry_version_id=f"{trajectory_id}-v1",
                dimension="current status",
                statement=statement,
            ),
        ),
    )


def _request(
    seed_id: str,
    owner_id: str,
    trajectories: tuple[LearningTrajectory, ...],
) -> LearningHypothesisRequest:
    return LearningHypothesisRequest(
        seed_id=seed_id,
        hypothesis=f"Hypothesis for {seed_id}.",
        why_useful="The result could improve future project interpretation.",
        trajectories=trajectories,
        owner_candidates=(
            LearningOwnerCandidate(
                object_id=ObjectId(owner_id),
                object_name=f"Owner {owner_id}",
                object_kind="system",
            ),
        ),
    )


def test_batch_prompt_renders_shared_context_once_and_keeps_seed_authority_explicit() -> None:
    first = _trajectory("trajectory-1", "project-1", "Project one is active.")
    shared = _trajectory(
        "trajectory-shared",
        "project-shared",
        "This shared trajectory content must appear once.",
    )
    second = _trajectory("trajectory-2", "project-2", "Project two is active.")
    batch = batch_learning_hypothesis_requests(
        (
            _request("seed-1", "workflow-1", (first, shared)),
            _request("seed-2", "workflow-2", (second, shared)),
        )
    )

    prompt = render_learning_hypothesis_batch_prompt(batch)

    assert prompt.count("Assess the claim, not the number of Objects") == 1
    assert prompt.count("This shared trajectory content must appear once.") == 1
    assert prompt.count('"trajectory_id": "trajectory-shared"') == 1
    assert prompt.count('"trajectory-shared"') == 3  # catalog plus one reference per seed
    assert prompt.count('"trajectory_ids": [') == 2
    assert '"seed_id": "seed-1"' in prompt and '"object_id": "workflow-1"' in prompt
    assert '"seed_id": "seed-2"' in prompt and '"object_id": "workflow-2"' in prompt
    assert "Judge every seed\nindependently" in prompt
    assert "Sharing the trajectory catalog does not expand that authority boundary" in prompt
    assert "Each seed that requires Search may ask at most three" in prompt
    assert "at least two distinct assessed grounding cases" in prompt
    assert "formal assessment/publication still requires issued observed\nState quotes" in prompt
    assert "combined Search phase" not in prompt
