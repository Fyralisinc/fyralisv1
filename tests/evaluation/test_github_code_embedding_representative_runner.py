import hashlib
import json
from pathlib import Path

from scripts.run_github_code_embedding_ablation import _documents
from scripts.run_github_code_embedding_representative import (
    DEFAULT_REPRESENTATIVE_FIXTURE,
    _load_representative_fixture,
)

ROOT = Path(__file__).resolve().parents[2]
RECEIPT = ROOT / "artifacts/evaluation/github-code-embedding-representative-v1/local-onnx.json"


def test_representative_runner_requires_the_exact_fixture_schema(tmp_path: Path) -> None:
    fixture, raw = _load_representative_fixture(DEFAULT_REPRESENTATIVE_FIXTURE)

    assert fixture["schema_version"] == "github-code-embedding-representative-v1"
    assert hashlib.sha256(raw).hexdigest() == (
        "486b96bb8d243addee4a3beed17e66b0bfba3f20faeec39a081c297a32d4c7dd"
    )
    documents = _documents(fixture, "gix_v1_" + hashlib.sha256(raw).hexdigest())
    assert len(documents) == 32

    invalid = tmp_path / "invalid.json"
    invalid.write_text('{"schema_version":"wrong"}\n', encoding="utf-8")
    try:
        _load_representative_fixture(invalid)
    except ValueError as error:
        assert "unsupported" in str(error)
    else:
        raise AssertionError("unsupported representative fixture was accepted")


def test_committed_representative_receipt_is_integral_and_fail_closed() -> None:
    receipt = json.loads(RECEIPT.read_bytes())
    digest = receipt.pop("receipt_digest")

    assert (
        digest
        == hashlib.sha256(
            json.dumps(receipt, separators=(",", ":"), sort_keys=True).encode()
        ).hexdigest()
    )
    assert receipt["fixture_sha256"] == (
        "486b96bb8d243addee4a3beed17e66b0bfba3f20faeec39a081c297a32d4c7dd"
    )
    assert receipt["fixture_counts"] == {
        "cases": 32,
        "controls": 8,
        "files": 32,
        "semantic": 24,
    }
    assert receipt["representative_value_observed"] is True
    assert receipt["replay_verified"] is True
    assert receipt["authorizes_persistence"] is False
    assert receipt["authorizes_runtime"] is False
