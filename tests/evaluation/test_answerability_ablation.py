import json
from pathlib import Path

from scripts.run_answerability_ablation import main


def test_provider_free_answerability_ablation_is_equal_budget_and_replayable(
    tmp_path: Path,
) -> None:
    output = tmp_path / "answerability.json"

    assert main(("--output", str(output))) == 0
    first = output.read_bytes()
    assert main(("--output", str(output))) == 0
    assert output.read_bytes() == first

    receipt = json.loads(first)
    assert receipt["checkpoint_ordinals"] == [200, 400, 600, 800, 1000]
    assert receipt["physical_model_calls"] == 0
    assert receipt["report"]["equal_budget_verified"] is True
    assert len(receipt["report"]["scores"]) == 15
    assert receipt["replay_verified"] is True
    assert receipt["passed"] is True
