from pathlib import Path

import pytest

from fyralis.evaluation.state_admission_context_competition import (
    NEWSROOM_EVIDENCE_ID,
    PROPOSAL_EVIDENCE_ID,
    StateAdmissionFixture,
    contract_perfect_output,
    merge_outputs,
    score_state_admission,
)
from fyralis.foundation import HandleKind, RunHandle
from fyralis.semantic_loop import (
    BeliefReconciliationOutput,
    InvestigationAssessment,
    ObjectLocalStateLifecycle,
    ReconciledBelief,
    ReconciledObject,
)

ROOT = Path(__file__).resolve().parents[2]
FIXTURE_ROOT = ROOT / "benchmarks" / "state_admission_context_competition_v1"


def test_fixture_reconstructs_exact_full_model_contract() -> None:
    fixture = StateAdmissionFixture.load(FIXTURE_ROOT)

    request = fixture.request(fixture.evidence_ids)

    assert len(request.evidence) == 18
    assert len(request.sources) == 13
    assert {item.handle for item in request.sources} == {
        item.source_handle for item in request.evidence
    }
    assert {item.signal_type for item in request.signal_types} == {
        item.signal_type for item in request.evidence
    }
    assert request.activated_investigations == ()
    assert all(item.beliefs == () for item in request.objects)
    assert request.remaining_search_rounds == 0


@pytest.mark.parametrize(
    "evidence_ids",
    (
        (PROPOSAL_EVIDENCE_ID,),
        (NEWSROOM_EVIDENCE_ID,),
        (PROPOSAL_EVIDENCE_ID, NEWSROOM_EVIDENCE_ID),
    ),
)
def test_contract_perfect_output_passes_each_primary_boundary(
    evidence_ids: tuple[str, ...],
) -> None:
    fixture = StateAdmissionFixture.load(FIXTURE_ROOT)
    request = fixture.request(evidence_ids)

    score = score_state_admission(request, contract_perfect_output(request))

    assert score.passed
    assert score.errors == ()


def test_scorer_rejects_newsroom_promotion() -> None:
    fixture = StateAdmissionFixture.load(FIXTURE_ROOT)
    request = fixture.request((NEWSROOM_EVIDENCE_ID,))
    newsroom = RunHandle(kind=HandleKind.EVIDENCE, token=NEWSROOM_EVIDENCE_ID)
    project = request.evidence[0].bound_object_handles[2]
    output = BeliefReconciliationOutput(
        objects=(
            ReconciledObject(
                object=project,
                beliefs=(
                    ReconciledBelief(
                        belief=None,

                        topic="execution status",
                        lifecycle=ObjectLocalStateLifecycle.CONTINUOUS,
                        statement="The company publicly reports Project 0BE61D as complete.",
                        admission_path="direct_durable",
                        consequence="This establishes the current Project status.",
                        basis_evidence_handles=(newsroom,),
                    ),
                ),
            ),
        ),
        investigation_assessment=InvestigationAssessment(
            disposition="none",
            reason="The public status exposes no consequential unresolved question.",
        ),
    )

    score = score_state_admission(request, output)

    assert not score.passed
    assert "unexpected_state_update" in score.errors
    assert "newsroom_not_evidence_only" in score.errors
    assert "newsroom_promoted_to_state" in score.errors


def test_connected_partition_outputs_merge_to_the_full_expected_state() -> None:
    fixture = StateAdmissionFixture.load(FIXTURE_ROOT)
    partitions = fixture.connected_partitions()

    outputs = tuple(
        contract_perfect_output(fixture.request(evidence_ids)) for evidence_ids in partitions
    )
    score = score_state_admission(
        fixture.request(fixture.evidence_ids),
        merge_outputs(outputs),
    )

    assert tuple(len(item) for item in partitions) == (1, 1, 1, 1, 4, 5, 5)
    assert score.passed


def test_fixture_digest_rejects_mutation(tmp_path: Path) -> None:
    (tmp_path / "request.json").write_bytes((FIXTURE_ROOT / "request.json").read_bytes() + b"\n")
    (tmp_path / "manifest.json").write_bytes((FIXTURE_ROOT / "manifest.json").read_bytes())

    with pytest.raises(ValueError, match="digest mismatch"):
        StateAdmissionFixture.load(tmp_path)
