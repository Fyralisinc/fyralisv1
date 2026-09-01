import argparse
import json
from pathlib import Path

from fyralis.evaluation.world_model_benchmark import (
    BenchmarkSubmission,
    WorldModelBenchmark,
    gold_submission,
    score_submission,
)

DEFAULT_ROOT = Path(__file__).resolve().parents[1] / "benchmarks" / "world_model_v1"


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate or score world-model benchmark v1")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--submission", type=Path)
    parser.add_argument("--emit-gold-submission", type=Path)
    args = parser.parse_args()

    benchmark = WorldModelBenchmark.load(args.root)
    if args.emit_gold_submission is not None:
        submission = gold_submission(benchmark)
        args.emit_gold_submission.write_text(
            json.dumps(submission.model_dump(mode="json"), indent=2, sort_keys=True) + "\n"
        )
    if args.submission is None:
        print(
            json.dumps(
                {
                    "benchmark_version": benchmark.benchmark_version,
                    "evidence_count": len(benchmark.evidence),
                    "object_count": len(benchmark.objects),
                    "checkpoint_count": len(benchmark.checkpoints),
                    "question_count": len(benchmark.questions),
                    "validated": True,
                },
                indent=2,
                sort_keys=True,
            )
        )
        return
    submission = BenchmarkSubmission.load(args.submission)
    score = score_submission(benchmark, submission)
    print(json.dumps(score.model_dump(mode="json"), indent=2, sort_keys=True))
    if not score.passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
