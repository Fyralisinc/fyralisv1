"""Shared scenario builders; contains no test cases."""

from fyralis.foundation import ObjectId
from fyralis.semantic_loop.learning import (
    LearningStateEntryVersion,
    LearningTrajectory,
)


def _cases():
    return tuple(
        LearningTrajectory(
            trajectory_id=f"case-{i}",
            episode_id=f"object:{i}",
            access_scope_digest="0" * 64,
            entries=tuple(
                LearningStateEntryVersion(
                    object_id=ObjectId(f"object-{i}"),
                    state_version=1,
                    state_effect_digest="1" * 64,
                    entry_version_id=f"{i}-{dimension}",
                    dimension=dimension,
                    statement=f"{dimension} fact.",
                )
                for dimension in ("duration", "ownership", "unrelated-deployment")
            ),
        )
        for i in range(3)
    )
