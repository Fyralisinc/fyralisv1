import json
from pathlib import Path

import pytest

from fyralis.evaluation.memory_feedback import MemoryFeedbackArm, MemoryFeedbackArmObservation
from scripts.run_memory_feedback_ablation import _live_metrics, main


def test_provider_free_memory_feedback_ablation_is_deterministic_and_immutable(
    tmp_path: Path,
) -> None:
    output = tmp_path / "memory-feedback.json"

    assert main(("--output", str(output))) == 0
    first = output.read_bytes()
    assert main(("--output", str(output))) == 0
    assert output.read_bytes() == first

    receipt = json.loads(first)
    assert receipt["physical_model_call_cap"] == 0
    assert receipt["report"]["provider_free"] is True
    assert receipt["report"]["passed"] is True
    counts = {
        item["arm"]: item["visible_proposition_count"] for item in receipt["report"]["observations"]
    }
    assert counts == {"compact_six": 6, "noisy_nineteen": 19, "noisy_excluded": 0}

    changed = json.loads(first)
    changed["passed"] = False
    output.write_text(json.dumps(changed), encoding="utf-8")
    with pytest.raises(RuntimeError, match="refusing to overwrite"):
        main(("--output", str(output)))


def test_live_metrics_distinguish_remember_from_same_as() -> None:
    observation = MemoryFeedbackArmObservation(
        arm=MemoryFeedbackArm.COMPACT,
        known_proposition_count=6,
        visible_proposition_count=6,
        prompt_digest="a" * 64,
        prompt_characters=100,
        physical_model_calls=1,
        responses=(
            {
                "finalization": {
                    "actions": [
                        {"tool": "same_as", "statement": "same ⟦E1⟧"},
                        {"tool": "remember", "statement": "new ⟦E2⟧"},
                    ]
                }
            },
        ),
    )

    metrics = _live_metrics(observation)

    assert metrics["action_counts"] == [2]
    assert metrics["remember_counts"] == [1]
    assert metrics["same_as_counts"] == [1]
    assert metrics["routine_remembers"] == 1
