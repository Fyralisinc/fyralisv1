from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from fyralis.evaluation.consequential_reconciliation import (
    ConsequentialOutcome,
    ConsequentialReconciliationBenchmark,
    consequential_request,
    contract_perfect_consequential_output,
    score_consequential_output,
    score_consequential_output_v2,
)
from fyralis.evaluation.signal_semantics_plurality import (
    SignalSemanticsPluralityBenchmark,
    contract_perfect_plurality_output,
    plurality_request,
    score_plurality_output,
    score_plurality_output_v2,
    score_plurality_output_v3,
    score_plurality_output_v4,
)
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import (
    BeliefReconciliationOutput,
    ObjectLocalStateLifecycle,
    ReconciledBelief,
    ReconciledObject,
)

ROOT = Path(__file__).parents[2]
BENCHMARK = ROOT / "benchmarks" / "signal_semantics_plurality_v1"
FIXED_POINT_BENCHMARK = ROOT / "benchmarks" / "signal_semantics_plurality_v2"
SATURATION_BENCHMARK = ROOT / "benchmarks" / "signal_semantics_plurality_v3"
CONSEQUENTIAL_BENCHMARK = ROOT / "benchmarks" / "signal_semantics_plurality_v4"
INSTITUTIONAL_EVENT_BENCHMARK = ROOT / "benchmarks" / "signal_semantics_plurality_v5"
AUTHORITY_AGGREGATION_BENCHMARK = ROOT / "benchmarks" / "source_authority_aggregation_v1"
FIRST_LIVE = (
    ROOT
    / "artifacts"
    / "evaluation"
    / "signal-semantics-plurality-v1"
    / "runs"
    / "20260825T213928249655Z"
    / "receipt.json"
)


def test_frozen_plurality_benchmark_is_coherent() -> None:
    benchmark = SignalSemanticsPluralityBenchmark.load(BENCHMARK)

    assert benchmark.version == "signal-semantics-plurality-v1"
    assert len(benchmark.cases) == 9
    assert tuple(item.case_id for item in benchmark.cases) == tuple(
        f"SP{ordinal:02d}" for ordinal in range(1, 10)
    )


def test_contract_perfect_plurality_control_passes_every_case() -> None:
    benchmark = SignalSemanticsPluralityBenchmark.load(BENCHMARK)

    scores = tuple(
        score_plurality_output(case, contract_perfect_plurality_output(case))
        for case in benchmark.cases
    )

    assert all(item.passed for item in scores), scores


def test_fixed_point_plurality_benchmark_is_frozen_and_contract_perfect() -> None:
    benchmark = SignalSemanticsPluralityBenchmark.load(FIXED_POINT_BENCHMARK)

    assert benchmark.version == "signal-semantics-plurality-v2"
    assert len(benchmark.cases) == 10
    assert tuple(item.case_id for item in benchmark.cases) == tuple(
        f"SP{ordinal:02d}" for ordinal in range(1, 11)
    )
    assert [
        item.initial_belief.resolved_support_evidence_count
        for item in benchmark.cases
        if item.case_id in {"SP07", "SP08", "SP09"} and item.initial_belief is not None
    ] == [15, 16, 15]
    scores = tuple(
        score_plurality_output(case, contract_perfect_plurality_output(case))
        for case in benchmark.cases
    )
    assert all(item.passed for item in scores), scores


def test_saturation_plurality_benchmark_is_frozen_and_contract_perfect() -> None:
    benchmark = SignalSemanticsPluralityBenchmark.load(SATURATION_BENCHMARK)

    assert benchmark.version == "signal-semantics-plurality-v3"
    assert len(benchmark.cases) == 18
    assert tuple(item.case_id for item in benchmark.cases) == tuple(
        f"SP{ordinal:02d}" for ordinal in range(1, 19)
    )
    assert all(
        score_plurality_output_v3(case, contract_perfect_plurality_output(case)).passed
        for case in benchmark.cases
    )


def test_consequential_v4_preserves_v3_and_covers_the_full_reconciliation_boundary() -> None:
    benchmark = ConsequentialReconciliationBenchmark.load(CONSEQUENTIAL_BENCHMARK)

    assert benchmark.version == "signal-semantics-plurality-v4"
    assert len(benchmark.cases) == 10
    assert (CONSEQUENTIAL_BENCHMARK / "cases.jsonl").read_bytes() == (
        SATURATION_BENCHMARK / "cases.jsonl"
    ).read_bytes()
    assert {item.expected.outcome for item in benchmark.cases} == set(ConsequentialOutcome)
    scores = tuple(
        score_consequential_output(case, contract_perfect_consequential_output(case))
        for case in benchmark.cases
    )
    assert all(item.passed for item in scores), scores


def test_consequential_v4_manifest_rejects_tampering(tmp_path: Path) -> None:
    copied = tmp_path / "consequential-benchmark"
    shutil.copytree(CONSEQUENTIAL_BENCHMARK, copied)
    rows = (copied / "consequential-cases.jsonl").read_text().splitlines()
    first = json.loads(rows[0])
    first["description"] = "tampered"
    rows[0] = json.dumps(first, separators=(",", ":"))
    (copied / "consequential-cases.jsonl").write_text("\n".join(rows) + "\n")

    with pytest.raises(ValueError, match="freeze digest mismatch"):
        ConsequentialReconciliationBenchmark.load(copied)


def test_institutional_event_v5_preserves_v4_and_is_contract_perfect() -> None:
    benchmark = ConsequentialReconciliationBenchmark.load(INSTITUTIONAL_EVENT_BENCHMARK)

    assert benchmark.version == "signal-semantics-plurality-v5"
    assert len(benchmark.cases) == 21
    v4_rows = (CONSEQUENTIAL_BENCHMARK / "consequential-cases.jsonl").read_text().splitlines()
    v5_rows = (INSTITUTIONAL_EVENT_BENCHMARK / "consequential-cases.jsonl").read_text().splitlines()
    assert v5_rows[:10] == v4_rows
    assert (INSTITUTIONAL_EVENT_BENCHMARK / "cases.jsonl").read_bytes() == (
        CONSEQUENTIAL_BENCHMARK / "cases.jsonl"
    ).read_bytes()
    assert {item.case_id for item in benchmark.cases[10:]} == {
        f"CS{ordinal:02d}" for ordinal in range(11, 22)
    }
    scores = tuple(
        score_consequential_output(case, contract_perfect_consequential_output(case))
        for case in benchmark.cases
    )
    assert all(item.passed for item in scores), scores


def test_source_authority_aggregation_v1_is_frozen_and_contract_perfect() -> None:
    benchmark = SignalSemanticsPluralityBenchmark.load(AUTHORITY_AGGREGATION_BENCHMARK)

    assert benchmark.version == "source-authority-aggregation-v1"
    assert len(benchmark.cases) == 5
    assert benchmark.cases[0].object_name == "Product 8A6F7B"
    scores = tuple(
        score_plurality_output_v3(case, contract_perfect_plurality_output(case))
        for case in benchmark.cases
    )
    assert all(item.passed for item in scores), scores


def test_source_authority_v4_accepts_semantically_equivalent_qualification() -> None:
    benchmark = SignalSemanticsPluralityBenchmark.load(AUTHORITY_AGGREGATION_BENCHMARK)
    case = benchmark.cases[0]
    output = contract_perfect_plurality_output(case)
    belief = (
        output.objects[0]
        .beliefs[0]
        .model_copy(
            update={
                "statement": (
                    "Independent Buildkite activity and a Qualtrics response indicate that Product "
                    "8A6F7B was operating in a production pilot on 2022-05-08 with tracked value "
                    "47."
                )
            }
        )
    )
    equivalent = output.model_copy(
        update={"objects": (output.objects[0].model_copy(update={"beliefs": (belief,)}),)}
    )

    assert not score_plurality_output_v3(case, equivalent).passed
    assert score_plurality_output_v4(case, equivalent).passed


def test_consequential_v2_accepts_corruption_wording_equivalence() -> None:
    benchmark = ConsequentialReconciliationBenchmark.load(INSTITUTIONAL_EVENT_BENCHMARK)
    case = next(item for item in benchmark.cases if item.case_id == "CS08")
    output = contract_perfect_consequential_output(case)
    belief = (
        output.objects[0]
        .beliefs[0]
        .model_copy(
            update={
                "statement": "Atlas record corruption begins above 50k concurrent writes.",
            }
        )
    )
    equivalent = output.model_copy(
        update={
            "objects": (output.objects[0].model_copy(update={"beliefs": (belief,)}),),
        }
    )

    assert not score_consequential_output(case, equivalent).passed
    assert score_consequential_output_v2(case, equivalent).passed


def test_consequential_v2_accepts_durable_state_with_rejection() -> None:
    benchmark = ConsequentialReconciliationBenchmark.load(INSTITUTIONAL_EVENT_BENCHMARK)
    case = next(item for item in benchmark.cases if item.case_id == "CS09")
    request = consequential_request(case)
    output = contract_perfect_consequential_output(case)
    with_state = output.model_copy(
        update={
            "objects": (
                ReconciledObject(
                    object=request.objects[0].object,
                    beliefs=(
                        ReconciledBelief(
                            belief=None,

                            topic="Atlas record integrity under high concurrency",
                            lifecycle=ObjectLocalStateLifecycle.EPISODIC,
                            statement=(
                                "A final Atlas test found no record corruption through 100k "
                                "concurrent writes and identified a faulty test harness."
                            ),
                            admission_path="direct_durable",
                            consequence="The validation removes the identified scaling risk.",
                            basis_evidence_handles=request.trigger_evidence_handles,
                        ),
                    ),
                ),
            ),
            "no_change_evidence_handles": (),
        }
    )

    assert not score_consequential_output(case, with_state).passed
    assert score_consequential_output_v2(case, with_state).passed


def test_saturation_statement_bound_is_enforced() -> None:
    benchmark = SignalSemanticsPluralityBenchmark.load(SATURATION_BENCHMARK)
    case = next(item for item in benchmark.cases if item.case_id == "SP15")
    output = contract_perfect_plurality_output(case)
    statement = output.objects[0].beliefs[0].statement
    assert case.expected.max_statement_characters is not None

    overlong = output.model_copy(
        update={
            "objects": (
                output.objects[0].model_copy(
                    update={
                        "beliefs": (
                            output.objects[0]
                            .beliefs[0]
                            .model_copy(
                                update={
                                    "statement": statement
                                    + " Additional reporter chronology that is not current State."
                                    * 8
                                }
                            ),
                        )
                    }
                ),
            )
        }
    )

    score = score_plurality_output_v3(case, overlong)
    assert not score.passed
    assert "statement_too_long" in score.errors


def test_plurality_requests_render_only_used_signal_types_once() -> None:
    benchmark = SignalSemanticsPluralityBenchmark.load(BENCHMARK)
    provider = CodexCliProvider(CodexCliConfig())

    for case in benchmark.cases:
        request = plurality_request(case)
        payload = provider.render_belief_reconciliation_payload(request)
        expected = sorted({item.signal_type for item in case.evidence})
        assert [item["signal_type"] for item in payload["signal_types"]] == expected  # type: ignore[index]
        assert {item["signal_type"] for item in payload["evidence"]} == set(expected)  # type: ignore[index]


def test_plurality_manifest_rejects_tampering(tmp_path: Path) -> None:
    copied = tmp_path / "benchmark"
    shutil.copytree(BENCHMARK, copied)
    rows = (copied / "cases.jsonl").read_text().splitlines()
    first = json.loads(rows[0])
    first["description"] = "tampered"
    rows[0] = json.dumps(first, sort_keys=True)
    (copied / "cases.jsonl").write_text("\n".join(rows) + "\n")

    with pytest.raises(ValueError, match="freeze digest mismatch"):
        SignalSemanticsPluralityBenchmark.load(copied)


def test_originless_historical_shape_can_parse_without_proving_current_admission() -> None:
    benchmark = SignalSemanticsPluralityBenchmark.load(BENCHMARK)
    cases = {item.case_id: item for item in benchmark.cases}
    receipt = json.loads(FIRST_LIVE.read_text(encoding="utf-8"))
    raw_outputs = {
        item["case_id"]: item["response"]
        for item in receipt["results"]
        if item["response"] is not None
    }
    for case_id in ("SP01", "SP02", "SP04"):
        # Parsing a historical response is not source-grounded admission or live qualification.
        assert BeliefReconciliationOutput.model_validate(raw_outputs[case_id], strict=False)
    outputs = {
        case_id: BeliefReconciliationOutput.model_validate(raw_outputs[case_id], strict=False)
        for case_id in ("SP07", "SP09")
    }

    assert not score_plurality_output(cases["SP07"], outputs["SP07"]).passed
    assert score_plurality_output_v2(cases["SP07"], outputs["SP07"]).passed
    assert not score_plurality_output_v2(cases["SP09"], outputs["SP09"]).passed
