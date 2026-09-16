import hashlib
import json
from pathlib import Path

import pytest

from scripts.run_github_learned_code_embedding_ablation import (
    PINNED_MODEL_REPOSITORY,
    PINNED_MODEL_REVISION,
    _verify_model_files,
)

ROOT = Path(__file__).resolve().parents[2]
RECEIPT = (
    ROOT
    / "artifacts/evaluation/github-learned-code-embedding-ablation-v1/local-onnx-candidate.json"
)


def test_pinned_model_identity_is_exact_and_file_verification_fails_closed(
    tmp_path: Path,
) -> None:
    model = tmp_path / "model"
    (model / "onnx").mkdir(parents=True)
    (model / "onnx/model_quantized.onnx").write_bytes(b"model")
    (model / "tokenizer.json").write_bytes(b"tokenizer")
    expected = {
        "onnx/model_quantized.onnx": hashlib.sha256(b"model").hexdigest(),
        "tokenizer.json": hashlib.sha256(b"tokenizer").hexdigest(),
    }

    assert _verify_model_files(model, expected) == expected
    assert PINNED_MODEL_REPOSITORY == "jinaai/jina-embeddings-v2-base-code"
    assert PINNED_MODEL_REVISION == "516f4baf13dec4ddddda8631e019b5737c8bc250"

    (model / "tokenizer.json").write_bytes(b"changed")
    with pytest.raises(ValueError, match="digest mismatch"):
        _verify_model_files(model, expected)


def test_pinned_model_verification_rejects_missing_files(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="missing"):
        _verify_model_files(tmp_path, {"config.json": "0" * 64})


def test_committed_candidate_receipt_is_integral_and_does_not_authorize_runtime() -> None:
    receipt = json.loads(RECEIPT.read_bytes())
    digest = receipt.pop("receipt_digest")

    assert (
        digest
        == hashlib.sha256(
            json.dumps(receipt, separators=(",", ":"), sort_keys=True).encode()
        ).hexdigest()
    )
    assert receipt["fixture_unchanged_from_gh_f0"] is True
    assert receipt["model_value_observed"] is True
    assert receipt["replay_verified"] is True
    assert receipt["model_source"]["remote_model_code_executed"] is False
    assert receipt["resource_observation"]["maximum_rss_bytes"] > 0
    assert receipt["authorizes_persistence"] is False
    assert receipt["authorizes_runtime"] is False
