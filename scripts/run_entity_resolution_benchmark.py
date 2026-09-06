import argparse
import json
from pathlib import Path

from fyralis.evaluation.contextual_qualification import (
    ContextualQualificationBenchmark,
    contextual_qualification_control,
    score_contextual_qualification,
)
from fyralis.evaluation.entity_resolution_benchmark import (
    EntityResolutionBenchmark,
    candidate_control,
    current_exact_control,
    extraction_control,
    gold_submission,
    m3_extraction_gate_failures,
    m5_candidate_gate_failures,
    m6_review_gate_failures,
    review_assistance_control,
    score_submission,
)

DEFAULT_ROOT = Path(__file__).resolve().parents[1] / "benchmarks" / "entity_resolution_v1"
DEFAULT_EXTRACTION_ROOT = (
    Path(__file__).resolve().parents[1] / "benchmarks" / "entity_resolution_v2"
)
DEFAULT_CONTEXTUAL_ROOT = (
    Path(__file__).resolve().parents[1] / "benchmarks" / "entity_resolution_contextual_v2"
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the frozen entity-resolution v1 benchmark")
    parser.add_argument("--root", type=Path)
    parser.add_argument(
        "--control",
        choices=("current", "extraction", "candidate", "review", "qualified", "gold"),
        default="current",
    )
    parser.add_argument("--require-pass", action="store_true")
    args = parser.parse_args()

    if args.control == "qualified":
        contextual_benchmark = ContextualQualificationBenchmark.load(
            args.root or DEFAULT_CONTEXTUAL_ROOT
        )
        contextual_submission = contextual_qualification_control(
            contextual_benchmark.manifest.benchmark_version,
            contextual_benchmark.runtime_cases(),
        )
        contextual_score = score_contextual_qualification(
            contextual_benchmark,
            contextual_submission,
        )
        print(json.dumps(contextual_score.model_dump(mode="json"), indent=2, sort_keys=True))
        if args.require_pass and not contextual_score.passed:
            raise SystemExit(1)
        return

    root = args.root or (
        DEFAULT_EXTRACTION_ROOT
        if args.control in {"extraction", "candidate", "review"}
        else DEFAULT_ROOT
    )
    benchmark = EntityResolutionBenchmark.load(root)
    controls = {
        "current": lambda: current_exact_control(
            benchmark.benchmark_version, benchmark.runtime_cases()
        ),
        "extraction": lambda: extraction_control(
            benchmark.benchmark_version, benchmark.runtime_cases()
        ),
        "candidate": lambda: candidate_control(
            benchmark.benchmark_version, benchmark.runtime_cases()
        ),
        "review": lambda: review_assistance_control(
            benchmark.benchmark_version, benchmark.runtime_cases()
        ),
        "gold": lambda: gold_submission(benchmark),
    }
    submission = controls[args.control]()
    score = score_submission(benchmark, submission)
    payload = score.model_dump(mode="json")
    required_pass = score.passed
    if args.control == "extraction":
        failures = m3_extraction_gate_failures(benchmark, score)
        payload["m3_extraction_gate"] = {"passed": not failures, "failures": failures}
        required_pass = not failures
    elif args.control == "candidate":
        failures = m5_candidate_gate_failures(benchmark, score)
        payload["m5_candidate_gate"] = {"passed": not failures, "failures": failures}
        required_pass = not failures
    elif args.control == "review":
        failures = m6_review_gate_failures(benchmark, score)
        payload["m6_review_gate"] = {"passed": not failures, "failures": failures}
        required_pass = not failures
    print(json.dumps(payload, indent=2, sort_keys=True))
    if args.require_pass and not required_pass:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
