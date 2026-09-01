import hashlib
import json
from pathlib import Path

import pytest

from scripts.run_retrieval_ablation import main


def _digest(value: object) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def test_runner_writes_deterministic_queryable_provider_free_receipt(tmp_path: Path) -> None:
    output = tmp_path / "retrieval-ablation.json"

    assert main(("--output", str(output))) == 0
    first_bytes = output.read_bytes()
    assert main(("--output", str(output))) == 0
    assert output.read_bytes() == first_bytes

    receipt = json.loads(first_bytes)
    digest = receipt.pop("receipt_digest")
    assert digest == _digest(receipt)
    assert receipt["kind"] == "provider_free_retrieval_ablation"
    assert receipt["provider_free"] is True
    assert receipt["physical_model_calls"] == 0
    assert receipt["replay_verified"] is True
    assert receipt["passed"] is True
    assert receipt["case"]["case_id"] == "provider-free-atlas-launch"

    scores = {item["variant"]: item for item in receipt["report"]["scores"]}
    assert scores["proposition_first"]["semantic_slot_recall"] == 1.0
    assert scores["evidence_only"]["semantic_slot_recall"] == 0.0
    assert "evidence-hidden-executive" not in {
        item_id for score in scores.values() for item_id in score["selected_item_ids"]
    }


def test_runner_refuses_to_replace_a_different_receipt(tmp_path: Path) -> None:
    output = tmp_path / "retrieval-ablation.json"
    output.write_text("{}\n", encoding="utf-8")

    with pytest.raises(RuntimeError, match="refusing to overwrite a differing receipt"):
        main(("--output", str(output)))

    assert output.read_text(encoding="utf-8") == "{}\n"
