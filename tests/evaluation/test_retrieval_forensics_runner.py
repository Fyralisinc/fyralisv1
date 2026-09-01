import json
import sys
from pathlib import Path

import pytest

from scripts.analyze_companyyear_retrieval_forensics import main


def test_forensic_runner_writes_immutable_queryable_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    labels = tmp_path / "labels.json"
    traces = tmp_path / "traces.json"
    source = tmp_path / "run.json"
    output = tmp_path / "receipt.json"
    labels.write_text(
        json.dumps(
            [
                {
                    "case_id": "need-1",
                    "question": "What explains Atlas?",
                    "minimum_sufficient_evidence_sets": [["evidence-1"]],
                    "expected_semantic_consequence": "dependency",
                }
            ]
        )
    )
    traces.write_text(
        json.dumps(
            [
                {
                    "case_id": "need-1",
                    "question_asked": True,
                    "compiled_program_ids": ["program-1"],
                    "raw_candidate_ids": ["evidence-1"],
                    "unique_candidate_ids": ["evidence-1"],
                    "ranked_candidate_ids": ["evidence-1"],
                    "selected_candidate_ids": ["evidence-1"],
                    "protected_candidate_ids": ["evidence-1"],
                    "issued_candidate_ids": ["evidence-1"],
                    "cited_candidate_ids": ["evidence-1"],
                    "actual_semantic_consequence": "dependency",
                }
            ]
        )
    )
    source.write_text(
        json.dumps(
            {
                "execution_id": "source-run",
                "runtime_digest": "a" * 64,
                "configuration_digest": "b" * 64,
                "database_identity": "c" * 64,
                "corpus_digest": "d" * 64,
                "tenant_id": "tenant-a",
            }
        )
    )
    argv = (
        "analyze_companyyear_retrieval_forensics.py",
        "--labels",
        str(labels),
        "--traces",
        str(traces),
        "--source-run",
        str(source),
        "--output",
        str(output),
    )
    monkeypatch.setattr(sys, "argv", argv)

    assert main() == 0
    first = output.read_bytes()
    assert main() == 0
    assert output.read_bytes() == first
    receipt = json.loads(first)
    assert receipt["reversed_order_replay_verified"] is True
    assert receipt["report"]["passed_cases"] == 1
    assert receipt["report"]["provider_calls"] == 0
    assert receipt["report"]["database_writes"] == 0

    traces.write_text(traces.read_text().replace("dependency", "object_state_only"))
    with pytest.raises(RuntimeError, match="refusing to overwrite differing"):
        main()
