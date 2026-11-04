"""Shared scenario builders; contains no test cases."""

from fyralis.foundation import ObjectId
from fyralis.semantic_loop.learning import (
    LearningStateEntryVersion,
)


def _entry(dimension, version, *, statement=None):
    return LearningStateEntryVersion(
        object_id=ObjectId("project-a"),
        state_version=version,
        state_effect_digest="1" * 64,
        entry_version_id=f"{dimension}-{version}",
        dimension=dimension,
        statement=statement or f"{dimension} at revision {version}",
    )
