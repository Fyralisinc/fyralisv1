"""Pure fair selection of durable Learning obligations, independent of model claims."""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class LearningWork:
    key: str
    kind: Literal["maintenance", "subject"]
    first_sequence: int
    through_sequence: int


def select_learning_work(
    work: tuple[LearningWork, ...], capacity: int = 4
) -> tuple[LearningWork, ...]:
    """Reserve one subject opportunity while draining oldest support reviews first.

    The caller retains every unselected obligation. Input order is not priority, and
    repeated changes retain their original first_sequence rather than jumping the queue.
    """
    if capacity < 1:
        raise ValueError("Learning capacity must be positive")
    if len({item.key for item in work}) != len(work):
        raise ValueError("Learning work keys must be unique")
    ordered = sorted(work, key=lambda item: (item.first_sequence, item.key))
    if capacity == 1:
        return tuple(ordered[:1])  # Neither kind can starve the other in a shared Goal pass.
    maintenance = [item for item in ordered if item.kind == "maintenance"]
    subjects = [item for item in ordered if item.kind == "subject"]
    reserved = 1 if subjects else 0
    selected = maintenance[: capacity - reserved]
    selected += subjects[: capacity - len(selected)]
    return tuple(selected)
