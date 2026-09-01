import gzip
import json
from pathlib import Path

import pytest

from fyralis.app.companyyear_bundle import json_digest
from fyralis.evaluation import CorpusPartition, LongHorizonMaterializedCorpus, LongHorizonSignal
from fyralis.providers import CodexCliProtocolError
from scripts.run_full_system_e2e_100 import (
    BATCH_SIZE,
    EXPECTED_BATCH_COUNT,
    LEARNING_CALL_LIMIT,
    PREFLIGHT,
    RESTART_AFTER,
    SEMANTIC_CALL_LIMIT,
    SIGNAL_COUNT,
    TOTAL_CALL_LIMIT,
    _LiveScientificLearningModel,
    _materialize_runtime_slice,
    _runtime_digest,
)

ROOT = Path(__file__).resolve().parents[2]
CORPUS_ROOT = ROOT / "artifacts" / "evaluation" / "phase9-long-horizon-v3"


def test_live_learning_log_preserves_invalid_response_bytes(tmp_path: Path) -> None:
    class Request:
        @staticmethod
        def model_dump(*, mode: str) -> dict[str, object]:
            assert mode == "json"
            return {"request": "frozen"}

    path = tmp_path / "learning-calls.jsonl"
    model = _LiveScientificLearningModel(None, path)  # type: ignore[arg-type]

    def reject() -> None:
        raise CodexCliProtocolError(
            "invalid Learning response",
            diagnostic_response_bytes=b'{"trajectory":"vendor-context"}',
        )

    with pytest.raises(CodexCliProtocolError):
        model._call(
            protocol="learning_hypothesis",
            request=Request(),
            prompt="bounded prompt",
            invoke=reject,
        )

    record = json.loads(path.read_text(encoding="utf-8"))
    assert record["succeeded"] is False
    assert record["diagnostic_response"] == '{"trajectory":"vendor-context"}'


def test_full_system_gate_freezes_100_signals_as_five_batches_of_20() -> None:
    assert SIGNAL_COUNT == 100
    assert BATCH_SIZE == 20
    assert EXPECTED_BATCH_COUNT == 5
    assert RESTART_AFTER == 40
    assert SEMANTIC_CALL_LIMIT == 39
    assert LEARNING_CALL_LIMIT == 65
    assert TOTAL_CALL_LIMIT == 104


def test_full_system_slice_has_explicit_connected_coverage_and_one_revision(
    tmp_path: Path,
) -> None:
    source_corpus = LongHorizonMaterializedCorpus.model_validate_json(
        (CORPUS_ROOT / "manifest.json").read_text(encoding="utf-8")
    )
    source_company = next(
        item for item in source_corpus.companies if item.company.partition == CorpusPartition.OPEN
    )

    slice_root, corpus, company, initial, revision = _materialize_runtime_slice(
        CORPUS_ROOT,
        source_corpus,
        source_company,
        tmp_path,
    )

    with gzip.open(slice_root / company.signals.path, "rt", encoding="utf-8") as stream:
        materialized = tuple(LongHorizonSignal.model_validate_json(line) for line in stream)
    assert len(initial) == SIGNAL_COUNT
    assert sum(item.role.value == "routine" for item in initial) == 97
    relational = tuple(item for item in initial if item.role.value == "long_document")
    assert len(relational) == 3
    shared_vendors = set.intersection(
        *(
            {entity_id for entity_id in item.entity_ids if entity_id.startswith("vendor-")}
            for item in relational
        )
    )
    assert len(shared_vendors) == 1
    assert (
        len(
            {
                entity_id
                for item in relational
                for entity_id in item.entity_ids
                if entity_id.startswith("project-")
            }
        )
        == 3
    )
    assert all(" owns one external dependency" in item.content for item in relational)
    assert all("The primary dependency is Vendor " in item.content for item in relational)
    assert tuple(item.ordinal for item in relational) == (BATCH_SIZE, RESTART_AFTER, SIGNAL_COUNT)
    assert all(item.duplicate_of is None for item in initial)
    assert tuple(item.ordinal for item in materialized) == tuple(range(1, 102))
    assert materialized[-1] == revision
    assert revision.role.value == "revision"
    assert revision.supersedes_signal_id in {item.signal_id for item in initial}
    assert revision.arrived_at > initial[-1].arrived_at
    assert company.metrics.signal_count == 101
    assert company.native_records.record_count == 101
    assert company.signals.record_count == 101
    assert corpus.total_signals == 101
    assert not (slice_root / company.oracle.path).exists()
    assert not (slice_root / company.checkpoints.path).exists()


def test_full_system_preflight_matches_current_runtime_and_required_scope() -> None:
    receipt = json.loads(PREFLIGHT.read_text(encoding="utf-8"))
    receipt_digest = receipt.pop("receipt_digest")

    assert json_digest(receipt) == receipt_digest
    assert receipt["runtime_digest"] == _runtime_digest()
    assert receipt["environment"]["git_dirty_paths"] == []
    assert receipt["passed"] is True
    assert receipt["physical_model_calls"] == 0
    assert all(receipt["invariants"].values())
    assert receipt["configuration"] == {
        "signal_count": SIGNAL_COUNT,
        "revision_probe_count": 1,
        "total_native_deliveries": SIGNAL_COUNT + 1,
        "batch_size": BATCH_SIZE,
        "restart_after": RESTART_AFTER,
        "binding_input": "normalized_evidence_text_plus_public_catalog",
        "signal_entity_ids_used_for_binding": False,
        "model": None,
        "reasoning_effort": None,
        "semantic_call_limit": 0,
        "learning_call_limit": 0,
        "total_call_limit": 0,
    }
    assert len(receipt["batches"]) == EXPECTED_BATCH_COUNT
    assert {item["member_count"] for item in receipt["batches"]} == {BATCH_SIZE}
    assert receipt["learning"]["automatic"] is True
    assert receipt["learning"]["discovery_request_count"] == 1
    assert receipt["learning"]["hypothesis_request_count"] == 0
    assert len(receipt["learning"]["frontiers"]) == 6
    assert receipt["learning"]["checkpoint_proof"]["pending_observed_versions"] < 3
    assert receipt["learning"]["replay_zero_calls"] is True
    assert receipt["questions"]["source_detail"]["searches"] >= 1
