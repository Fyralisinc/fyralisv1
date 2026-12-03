"""Producer-derived Goal evidence bounds; these never grant execution capacity."""

from fyralis.foundation import FyralisError


class GoalInputCapacity(FyralisError, ValueError):
    """An unchanged bounded input cannot be repaired by another planning contact."""

    error_code = "input_incomplete"


GOAL_ASSESSMENT_SOURCES = 32
GOAL_NEXT_BASIS = 8
# An assessment contains at least one intent source, omitted from Work originals.
GOAL_STEP_ORIGINALS = GOAL_ASSESSMENT_SOURCES - 1 + GOAL_NEXT_BASIS

# Optional discovery leads and currently executable offers have different bounds.
GOAL_DISCOVERY_LEADS = 16
GOAL_EXECUTION_BINDINGS = 64
GOAL_MANAGED_DESTINATIONS = 32
GOAL_RELATED_CANDIDATES = GOAL_DISCOVERY_LEADS + GOAL_MANAGED_DESTINATIONS
