#!/usr/bin/env python3
import argparse
from pathlib import Path

from fyralis.evaluation.long_horizon import (
    LongHorizonCorpusManifest,
    materialize_long_horizon_corpus,
    validate_materialized_corpus,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / "src" / "fyralis" / "evaluation" / "phase9_long_horizon_manifest_v3.json"
DEFAULT_OUTPUT = ROOT / "artifacts" / "evaluation" / "phase9-long-horizon-v3"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args()
    manifest = LongHorizonCorpusManifest.load(args.manifest)
    if args.validate_only:
        result = validate_materialized_corpus(manifest, args.output)
    else:
        result = materialize_long_horizon_corpus(manifest, args.output)
        validate_materialized_corpus(manifest, args.output)
    print(
        "long-horizon corpus: PASS — "
        f"{result.total_signals} signals from {result.total_native_records} native records, "
        f"{result.source_channel_count} source profiles, "
        f"{result.total_semantic_events} semantic events, {result.total_questions} questions; "
        f"digest={result.corpus_digest}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
