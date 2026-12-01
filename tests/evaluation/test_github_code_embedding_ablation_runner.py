import hashlib
import json
from pathlib import Path

import pytest

from scripts.run_github_code_embedding_ablation import main

ROOT = Path(__file__).resolve().parents[2]
COMMITTED_RECEIPT = (
    ROOT / "artifacts/evaluation/github-code-embedding-ablation-v1/provider-free.json"
)


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()


def test_runner_writes_an_immutable_provider_free_supply_chain_receipt(tmp_path: Path) -> None:
    output = tmp_path / "github-code-embedding-ablation.json"

    assert main(("--output", str(output))) == 0
    first = output.read_bytes()
    assert main(("--output", str(output))) == 0
    assert output.read_bytes() == first

    receipt = json.loads(first)
    digest = receipt.pop("receipt_digest")
    assert digest == _digest(receipt)
    assert receipt["kind"] == "github_code_embedding_ablation_v1"
    assert receipt["provider_free"] is True
    assert receipt["physical_model_calls"] == 0
    assert receipt["candidate_value_observed"] is True
    assert receipt["authorizes_runtime"] is False
    assert receipt["candidate_configuration"]["dimensions"] == 512
    assert receipt["candidate_supply_chain"]["new_dependencies"] == []
    assert receipt["replay_verified"] is True


def test_runner_refuses_to_replace_a_different_receipt(tmp_path: Path) -> None:
    output = tmp_path / "github-code-embedding-ablation.json"
    output.write_text("{}\n", encoding="utf-8")

    with pytest.raises(RuntimeError, match="refusing to overwrite"):
        main(("--output", str(output)))

    assert output.read_text(encoding="utf-8") == "{}\n"


def test_committed_receipt_matches_current_runner_bytes(tmp_path: Path) -> None:
    output = tmp_path / "current.json"

    assert main(("--output", str(output))) == 0
    assert output.read_bytes() == COMMITTED_RECEIPT.read_bytes()
