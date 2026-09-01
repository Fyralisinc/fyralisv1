import json
from pathlib import Path

from scripts.run_positive_lifecycle_canary import main


def test_positive_lifecycle_canary_proves_exact_effects_and_replay(tmp_path: Path) -> None:
    output = tmp_path / "positive-lifecycle.json"

    assert main(("--output", str(output))) == 0
    first = output.read_bytes()
    assert main(("--output", str(output))) == 0
    assert output.read_bytes() == first

    receipt = json.loads(first)
    report = receipt["report"]
    assert report["effects"] == ["replace", "retire", "support"]
    assert report["replay_verified"] is True
    assert report["replace"]["basis"] == ["evidence-2"]
    assert report["retire"]["reason_evidence"] == ["evidence-4"]
    assert report["support"]["corroborating_evidence"] == ["evidence-6"]
    assert receipt["passed"] is True
