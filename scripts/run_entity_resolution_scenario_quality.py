import argparse
import json
from pathlib import Path

from fyralis.evaluation.entity_resolution_scenario_quality import (
    EntityResolutionScenarioBenchmark,
    gold_scenario_submission,
    score_scenario_submission,
)

DEFAULT_ROOT = Path(__file__).resolve().parents[1] / "benchmarks" / "entity_resolution_scenarios_v1"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the frozen provider-free ER scenario quality benchmark"
    )
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--control", choices=("gold",), default="gold")
    parser.add_argument("--require-pass", action="store_true")
    args = parser.parse_args()

    benchmark = EntityResolutionScenarioBenchmark.load(args.root)
    submission = gold_scenario_submission(benchmark)
    score = score_scenario_submission(benchmark, submission)
    print(json.dumps(score.model_dump(mode="json"), indent=2, sort_keys=True))
    if args.require_pass and not score.passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
