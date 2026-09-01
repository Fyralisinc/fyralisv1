from types import SimpleNamespace

from scripts.run_automatic_scientific_learning_live_canary import (
    CONTEXT_DIMENSION,
    EPISODE_DIMENSION,
    _is_context_trajectory,
)


def test_provider_free_learning_classifies_context_by_state_question_not_shared_phrase() -> None:
    project = SimpleNamespace(
        entries=(
            SimpleNamespace(
                dimension=EPISODE_DIMENSION,
                statement=(
                    "Vendor BF83C1 operates the standard release-readiness review for Project A; "
                    "the Project completed approval after two days."
                ),
            ),
        ),
        trajectory_id="project-a",
    )
    vendor = SimpleNamespace(
        entries=(
            SimpleNamespace(
                dimension=CONTEXT_DIMENSION,
                statement="Vendor BF83C1 operates the standard release-readiness review.",
            ),
        ),
        trajectory_id="vendor-workflow",
    )

    assert not _is_context_trajectory(project)
    assert _is_context_trajectory(vendor)
