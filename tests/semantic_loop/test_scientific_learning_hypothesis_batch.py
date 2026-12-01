from fyralis.foundation import ObjectId
from fyralis.semantic_loop.learning import LearningStateEntryVersion, LearningTrajectory
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisBatchOutput,
    LearningHypothesisBatchResult,
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    LearningOwnerCandidate,
    batch_learning_hypothesis_requests,
    validate_learning_hypothesis_batch_output,
)


def _trajectory(ordinal: int) -> LearningTrajectory:
    return LearningTrajectory(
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


def _request(seed_id: str, *trajectories: LearningTrajectory) -> LearningHypothesisRequest:
    return LearningHypothesisRequest(
        seed_id=seed_id,
        hypothesis=f"Hypothesis for {seed_id}.",
        why_useful="It could improve interpretation of later project changes.",
        trajectories=trajectories,
        owner_candidates=(
            LearningOwnerCandidate(
                object_id=ObjectId("shared-workflow"),
                object_name="Shared workflow",
                object_kind="system",
            ),
        ),
    )


def _no_candidate(request: LearningHypothesisRequest) -> LearningHypothesisOutput:
    return LearningHypothesisOutput(
        decision="no_candidate",
        basis_entry_version_ids=tuple(
            sorted(
                {entry.entry_version_id for case in request.trajectories for entry in case.entries}
            )
        ),
        grounding_trajectory_ids=tuple(item.trajectory_id for item in request.trajectories),
        reason="The issued trajectories do not support a reusable distinction.",
    )


def test_batch_deduplicates_shared_trajectories_and_round_trips_requests() -> None:
    from fyralis.semantic_loop.capability_inquiries import CapabilityQuestionRecipient

    first, shared, third = _trajectory(1), _trajectory(2), _trajectory(3)
    requests = (
        _request("seed-1", first, shared).model_copy(
            update={
                "question_recipients": (
                    CapabilityQuestionRecipient(
                        object_id=ObjectId("engineer"),
                        object_name="Engineer",
                        state_entry_version_ids=(first.entries[0].entry_version_id,),
                    ),
                )
            }
        ),
        _request("seed-2", shared, third),
    )

    batch = batch_learning_hypothesis_requests(requests)

    assert tuple(item.trajectory_id for item in batch.trajectory_catalog) == (
        "trajectory-1",
        "trajectory-2",
        "trajectory-3",
    )
    assert batch.individual_requests() == requests
    payload = batch.model_dump_json()
    assert payload.count('"trajectory_id":"trajectory-2"') == 1
    assert payload.count('"trajectory-2"') == 3  # catalog ID plus one reference per seed


def test_batch_keeps_search_results_independent() -> None:
    requests = (
        _request("seed-1", _trajectory(1), _trajectory(2)),
        _request("seed-2", _trajectory(2), _trajectory(3)),
    )
    batch = batch_learning_hypothesis_requests(requests)
    output = LearningHypothesisBatchOutput(
        results=(
            LearningHypothesisBatchResult(
                seed_id="seed-1",
                output=LearningHypothesisOutput(
                    decision="search",
                    search_questions=("Is there a reversal?", "What is the shared control?"),
                    reason="A concrete falsification check is still missing.",
                ),
            ),
            LearningHypothesisBatchResult(
                seed_id="seed-2",
                output=LearningHypothesisOutput(
                    decision="search",
                    search_questions=("  is THERE a reversal?  ",),
                    reason="The second seed needs the same reversal check.",
                ),
            ),
        )
    )

    validate_learning_hypothesis_batch_output(batch, output)

    assert output.results[0].output.search_questions == (
        "Is there a reversal?",
        "What is the shared control?",
    )
    assert output.results[1].output.search_questions == ("  is THERE a reversal?  ",)


def test_batch_terminal_references_stay_within_each_seed() -> None:
    requests = (
        _request("seed-1", _trajectory(1), _trajectory(2)),
        _request("seed-2", _trajectory(2), _trajectory(3)),
    )
    batch = batch_learning_hypothesis_requests(requests)
    exact = LearningHypothesisBatchOutput(
        results=(
            LearningHypothesisBatchResult(seed_id="seed-1", output=_no_candidate(requests[0])),
            LearningHypothesisBatchResult(seed_id="seed-2", output=_no_candidate(requests[1])),
        )
    )

    validate_learning_hypothesis_batch_output(batch, exact)


def test_company_fallback_orientation_survives_batch_and_old_requests() -> None:
    original = _request("seed-company", _trajectory(1))
    raw = original.model_dump(mode="json")
    assert "is_company_fallback" not in raw["owner_candidates"][0]
    assert LearningHypothesisRequest.model_validate_json(original.model_dump_json()) == original
    company = LearningOwnerCandidate(
        object_id=ObjectId("company"),
        object_name="Company",
        object_kind="organization",
        is_company_fallback=True,
    )
    marked = original.model_copy(update={"owner_candidates": (*original.owner_candidates, company)})
    unmarked = original.model_copy(update={"seed_id": "old"})
    batch = batch_learning_hypothesis_requests((marked, unmarked))
    assert batch.individual_requests() == (marked, unmarked)
    assert batch.individual_requests()[0].owner_candidates[-1].is_company_fallback
    assert not batch.individual_requests()[1].owner_candidates[0].is_company_fallback
