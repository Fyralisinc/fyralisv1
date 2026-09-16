"""Shared scenario builders; contains no test cases."""

from fyralis.foundation import ObjectId
from fyralis.semantic_loop.learning import (
    ActiveSynthesizedEntry,
    LearningStateEntryVersion,
    LearningTrajectory,
)
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisRequest,
    LearningOwnerCandidate,
)


def request_with_entries(*, lineage_size=0):
    entries = tuple(
        LearningStateEntryVersion(
            object_id=ObjectId("project"),
            state_version=i + 1,
            state_effect_digest="0" * 64,
            entry_version_id=f"entry-{i}",
            dimension="ownership",
            statement="é" * 1980,
            source_lineage_ids=(("source-" + "x" * lineage_size),),
        )
        for i in range(6)
    )
    history = LearningTrajectory(
        trajectory_id="history",
        episode_id="object:project",
        access_scope_digest="1" * 64,
        entries=entries,
    )
    return LearningHypothesisRequest(
        seed_id="seed",
        hypothesis="Compare ownership.",
        why_useful="Check evolution.",
        trajectories=(history,),
        owner_candidates=(
            LearningOwnerCandidate(
                object_id=ObjectId("company"), object_name="Company", object_kind="organization"
            ),
        ),
        target_entry_version_id="learned",
        active_synthesized_entries=(
            ActiveSynthesizedEntry(
                owner_object_id=ObjectId("company"),
                entry_version_id="learned",
                dimension="ownership pattern",
                statement="Temporary pairing does not establish delivery ownership.",
            ),
        ),
    )
