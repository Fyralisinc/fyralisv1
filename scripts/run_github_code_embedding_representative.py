#!/usr/bin/env python3
"""Run the frozen representative code-embedding benchmark locally."""

import argparse
import hashlib
import json
import resource
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from fyralis.evaluation.github_code_embedding_ablation import CodeAblationCaseV1
from fyralis.evaluation.github_code_embedding_representative import (
    MINIMUM_SEMANTIC_RECALL_GAIN,
    evaluate_representative_code_embedding_v1,
)

from scripts.run_github_code_embedding_ablation import _documents, _write_immutable
from scripts.run_github_learned_code_embedding_ablation import (
    PINNED_MODEL_FILES,
    PINNED_MODEL_REPOSITORY,
    PINNED_MODEL_REVISION,
    _canonical_digest,
    _JinaOnnxCodeEmbedder,
    _verify_model_files,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REPRESENTATIVE_FIXTURE = (
    ROOT / "tests/evaluation/fixtures/github_code_embedding_representative_v1.json"
)


def _load_representative_fixture(path: Path) -> tuple[dict[str, Any], bytes]:
    raw = path.read_bytes()
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("representative code embedding fixture must be an object")
    if value.get("schema_version") != "github-code-embedding-representative-v1":
        raise ValueError("unsupported representative code embedding fixture version")
    return value, raw


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-root", type=Path, required=True)
    parser.add_argument("--fixture", type=Path, default=DEFAULT_REPRESENTATIVE_FIXTURE)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--limit", type=int, default=3)
    args = parser.parse_args(argv)

    verified = _verify_model_files(args.model_root, PINNED_MODEL_FILES)
    fixture, fixture_bytes = _load_representative_fixture(args.fixture)
    fixture_digest = hashlib.sha256(fixture_bytes).hexdigest()
    documents = _documents(fixture, "gix_v1_" + fixture_digest)
    cases = tuple(CodeAblationCaseV1.model_validate(item, strict=True) for item in fixture["cases"])
    embedder = _JinaOnnxCodeEmbedder(args.model_root, verified)

    started = time.perf_counter()
    report = evaluate_representative_code_embedding_v1(
        documents, cases, embedder=embedder, limit=args.limit
    )
    replay = evaluate_representative_code_embedding_v1(
        tuple(reversed(documents)),
        tuple(reversed(cases)),
        embedder=embedder,
        limit=args.limit,
    )
    elapsed_milliseconds = round((time.perf_counter() - started) * 1000)
    maximum_rss_native = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    maximum_rss_bytes = (
        maximum_rss_native if sys.platform == "darwin" else maximum_rss_native * 1024
    )
    body: dict[str, Any] = {
        "schema_version": 1,
        "kind": "github_code_embedding_representative_v1",
        "provider_free": True,
        "network_access_performed": False,
        "physical_model_calls": 0,
        "local_inference_passes": 2,
        "fixture_sha256": fixture_digest,
        "fixture_counts": {
            "files": len(fixture["files"]),
            "cases": len(cases),
            "controls": sum(item.category == "control" for item in cases),
            "semantic": sum(item.category == "semantic" for item in cases),
        },
        "approved_gate": {
            "limit": args.limit,
            "control_rule": "no regression against either reference lane",
            "semantic_rule": "absolute recall gain over the stronger reference lane",
            "minimum_semantic_recall_gain": MINIMUM_SEMANTIC_RECALL_GAIN,
        },
        "claim_boundary": fixture["claim_boundary"],
        "model_source": {
            "repository": PINNED_MODEL_REPOSITORY,
            "revision": PINNED_MODEL_REVISION,
            "license_from_model_card": "Apache-2.0",
            "files": verified,
            "remote_model_code_executed": False,
        },
        "model_identity": embedder.identity.model_dump(mode="json"),
        "model_identity_digest": embedder.identity.identity_digest,
        "report": report.model_dump(mode="json"),
        "representative_value_observed": report.representative_value_observed,
        "replay_verified": report == replay,
        "resource_observation": {
            "elapsed_milliseconds_for_two_passes": elapsed_milliseconds,
            "maximum_rss_bytes": maximum_rss_bytes,
            "model_artifact_bytes": (args.model_root / "onnx/model_quantized.onnx").stat().st_size,
        },
        "authorizes_persistence": False,
        "authorizes_runtime": False,
    }
    receipt = {**body, "receipt_digest": _canonical_digest(body)}
    _write_immutable(args.output, receipt)
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if report.representative_value_observed and report == replay else 1


if __name__ == "__main__":
    raise SystemExit(main())
