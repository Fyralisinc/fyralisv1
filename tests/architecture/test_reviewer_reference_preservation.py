"""Historical reference-codec preservation remains mapped after production reviewer retirement."""

from scripts.check_consolidation_preservation import REQUIRED_HISTORY_GUARANTEES, check
from tests.architecture.test_consolidation_preservation import _case

GUARANTEE = "native-review-short-goal-references"


def test_short_goal_choices_cannot_be_removed_from_the_consolidation_inventory(tmp_path):
    assert GUARANTEE in REQUIRED_HISTORY_GUARANTEES
    manifest = _case(tmp_path)
    assert check(tmp_path, manifest) == []
    manifest["guarantees"] = [row for row in manifest["guarantees"] if row["id"] != GUARANTEE]
    manifest["required_guarantee_ids"].remove(GUARANTEE)
    assert "historically lost requirements cannot be removed from the gate" in check(
        tmp_path, manifest
    )
