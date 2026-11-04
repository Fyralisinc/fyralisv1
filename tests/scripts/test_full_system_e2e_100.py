import gzip
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.providers import CodexCliProtocolError, CodexCliTimeout
from fyralis_evaluation import (
    CorpusPartition,
    LongHorizonMaterializedCorpus,
    LongHorizonSignal,
    NativeSourceRecord,
)
from fyralis_evaluation.companyyear_bundle import json_digest
from scripts import run_multisource_automatic_learning_pilot_200 as multisource
from scripts.run_full_system_e2e_100 import (
    BATCH_SIZE,
    EXPECTED_BATCH_COUNT,
    LEARNING_CALL_LIMIT,
    PREFLIGHT,
    RESTART_AFTER,
    SEMANTIC_CALL_LIMIT,
    SIGNAL_COUNT,
    TOTAL_CALL_LIMIT,
    _cites_expected_evidence,
    _LiveScientificLearningModel,
    _materialize_runtime_slice,
    _ProviderFreeSemanticModel,
    _runtime_digest,
    _validate_live_preflight,
)
from scripts.run_state_only_normal_live_canary import _ResponseRecorder

ROOT = Path(__file__).resolve().parents[2]
CORPUS_ROOT = ROOT / "artifacts" / "evaluation" / "phase9-long-horizon-v3"


def test_live_learning_log_retains_timeout_diagnostics_once(tmp_path: Path) -> None:
    path = tmp_path / "learning-calls.jsonl"
    model = _LiveScientificLearningModel(None, path)  # type: ignore[arg-type]
    request = SimpleNamespace(model_dump=lambda **kwargs: {"request": "frozen"})
    diagnostics = {"stderr_markers": ["reconnecting"], "cli_event_count": 1}

    def timeout() -> None:
        raise CodexCliTimeout("deadline", diagnostics=diagnostics)

    with pytest.raises(CodexCliTimeout):
        model._call(protocol="learning_hypothesis", request=request, prompt="test", invoke=timeout)
    records = [json.loads(line) for line in path.read_text().splitlines()]
    assert model.physical_calls == len(records) == 1
    assert records[0]["provider_diagnostics"] == diagnostics
    assert records[0]["succeeded"] is False


def test_state_canary_log_retains_timeout_diagnostics_once(tmp_path: Path) -> None:
    path = tmp_path / "state-calls.jsonl"
    diagnostics = {"stderr_markers": ["network"]}

    def timeout(request: object) -> None:
        raise CodexCliTimeout("deadline", diagnostics=diagnostics)

    delegate = SimpleNamespace(
        render_prompt=lambda request: "test",
        render_payload=lambda request: {},
        deliberate=timeout,
    )
    request = SimpleNamespace(
        context=SimpleNamespace(snapshot=SimpleNamespace(scope_id="run")),
        phase=SimpleNamespace(value="investigation"),
        model_dump=lambda **kwargs: {"request": "frozen"},
    )
    model = _ResponseRecorder(delegate, path)
    with pytest.raises(CodexCliTimeout):
        model.deliberate(request)
    records = [json.loads(line) for line in path.read_text().splitlines()]
    assert len(records) == 1
    assert records[0]["provider_diagnostics"] == diagnostics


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


def test_source_answer_accepts_exact_discovered_citation_without_redundant_search() -> None:
    assert _cites_expected_evidence(("evidence-expected",), "evidence-expected")
    assert not _cites_expected_evidence(("evidence-other",), "evidence-expected")


def test_provider_free_source_answer_uses_exact_visible_evidence_without_search() -> None:
    exact_handle = RunHandle(kind=HandleKind.EVIDENCE, token="exact-evidence")
    distractor_handle = RunHandle(kind=HandleKind.EVIDENCE, token="state-distractor")
    request = SimpleNamespace(
        mode=SimpleNamespace(value="question"),
        context=SimpleNamespace(
            trigger=SimpleNamespace(
                question=(
                    "What does Qualtrics report in the record that says Project 1056EE is watching?"
                )
            ),
            visible_evidence=(
                SimpleNamespace(
                    handle=exact_handle,
                    content="[Qualtrics/survey] Project 1056EE is watching.",
                ),
                SimpleNamespace(
                    handle=distractor_handle,
                    content="Project 1056EE is approved and awaiting deployment.",
                ),
            ),
        ),
        search_results=(),
        object_local_states=(
            SimpleNamespace(
                entries=(
                    SimpleNamespace(
                        dimension="execution status",
                        statement="Project 1056EE is approved and awaiting deployment.",
                        supporting_evidence_handles=(distractor_handle,),
                    ),
                )
            ),
        ),
    )

    response = _ProviderFreeSemanticModel().deliberate(request)

    answer = response.calls[0]
    assert answer.tool == "answer"
    assert answer.segments[0].citation_handles == (exact_handle,)
    assert answer.segments[0].text == "[Qualtrics/survey] Project 1056EE is watching."


def test_live_preflight_requires_exact_git_commit(tmp_path: Path) -> None:
    path = tmp_path / "preflight.json"
    payload = {
        "lane": "provider_free",
        "passed": True,
        "physical_model_calls": 0,
        "runtime_digest": "a" * 64,
        "git_commit": "b" * 40,
        "environment": {"git_dirty_paths": []},
    }
    path.write_text(
        json.dumps({**payload, "receipt_digest": json_digest(payload)}),
        encoding="utf-8",
    )

    _validate_live_preflight(path, "a" * 64, "b" * 40)
    with pytest.raises(RuntimeError, match="matching clean passing provider-free preflight"):
        _validate_live_preflight(path, "a" * 64, "c" * 40)


@pytest.mark.parametrize("seed_work_complete", [True, False, None])
def test_multisource_quality_review_is_digest_bound_and_uses_dynamic_counts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    seed_work_complete: bool | None,
) -> None:
    monkeypatch.setattr(multisource, "SIGNAL_COUNT", 40)
    monkeypatch.setattr(multisource, "EXPECTED_BATCH_COUNT", 2)
    monkeypatch.setattr(multisource, "BATCH_SIZE", 20)
    run_dir = tmp_path / "provider-free-quality"
    native_path = run_dir / "input" / "runtime" / "open-native-records.jsonl.gz"
    native_path.parent.mkdir(parents=True)
    with gzip.open(CORPUS_ROOT / "runtime" / "open-native-records.jsonl.gz", "rt") as stream:
        template = NativeSourceRecord.model_validate_json(next(stream))
    source_keys = [
        "issue_tracker",
        "executive_email",
        "wiki",
        "document_drive",
        "team_chat",
        *(f"source-{ordinal:02d}" for ordinal in range(35)),
    ]
    with gzip.open(native_path, "wt", encoding="utf-8") as stream:
        for source_key in source_keys:
            stream.write(template.model_copy(update={"source_key": source_key}).model_dump_json())
            stream.write("\n")

    export_path = run_dir / "tenant-state.jsonl.gz"
    with gzip.open(export_path, "wt", encoding="utf-8") as stream:
        for entry_ordinal in range(8):
            for version, operation in ((1, "add"), (2, "revise")):
                stream.write(
                    json.dumps(
                        {
                            "schema": "semantic_runs",
                            "table": "object_local_state_entry_versions",
                            "row": {
                                "entry_id": f"entry-{entry_ordinal}",
                                "entry_version": version,
                                "formation_mode": "observed",
                                "operation": operation,
                            },
                        }
                    )
                    + "\n"
                )

    base_receipt_digest = "d" * 64
    receipt = {
        "execution_id": "provider-free-dynamic-quality",
        "receipt_digest": base_receipt_digest,
        "lane": "provider_free",
        "passed": True,
        "batches": [{"member_count": 20}, {"member_count": 20}],
        "learning": {
            "frontiers": [
                {"from_learning_sequence": 0, "through_learning_sequence": 1, "seed_ids": ["s1"]},
                {"from_learning_sequence": 1, "through_learning_sequence": 2, "seed_ids": []},
                {"from_learning_sequence": 2, "through_learning_sequence": 3, "seed_ids": []},
            ],
            "seed_outcomes": [{"disposition": "no_candidate"}],
            "discovery_request_count": 1,
            "hypothesis_request_count": 1,
        },
        "invariants": {
            "automatic_learning_replay_zero_calls": True,
            "automatic_learning_tail_below_trigger_threshold": True,
            "automatic_learning_cadence_respected": True,
        },
    }
    if seed_work_complete is not None:
        receipt["invariants"]["automatic_learning_seed_work_complete"] = seed_work_complete
    (run_dir / "receipt.json").write_text(json.dumps(receipt), encoding="utf-8")

    assert multisource._quality_review(run_dir) is (seed_work_complete is True)
    quality = json.loads((run_dir / multisource.QUALITY_REVIEW).read_text(encoding="utf-8"))
    quality_digest = quality.pop("receipt_digest")

    assert json_digest(quality) == quality_digest
    assert quality["base_receipt_digest"] == base_receipt_digest
    assert quality["checks"]["exactly_2_true_width_20_batches"] is True
    assert quality["checks"]["automatic_learning_cadence_respected"] is True
    assert quality["checks"]["hypothesis_seed_work_complete"] is (seed_work_complete is True)
    assert "40 assimilations" in quality["proof_boundary"]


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
