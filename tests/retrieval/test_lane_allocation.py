from fyralis.foundation import EvidenceId, PropositionId
from fyralis.retrieval.algebra import CandidateDomain, RetrievalPathway
from fyralis.retrieval.fusion import CandidateKey, CandidateReceipt, FusedCandidate
from fyralis.retrieval.postgres import _allocate_optional_lanes
from fyralis.retrieval.types import BootstrapMode


def _candidate(
    domain: CandidateDomain,
    canonical_id: str,
    need_id: str,
    score: int,
) -> FusedCandidate:
    key = CandidateKey(domain=domain, canonical_id=canonical_id)
    return FusedCandidate(
        candidate=key,
        score=score,
        receipts=(
            CandidateReceipt(
                need_id=need_id,
                program_id=f"{need_id}-{domain.value}-{canonical_id}",
                pathway=RetrievalPathway.LEXICAL,
                candidate=key,
                rank=1,
            ),
        ),
    )


def test_optional_lane_allocation_prefers_memory_within_each_need_for_answers() -> None:
    evidence_a = _candidate(CandidateDomain.EVIDENCE, "e-a", "need-1", 300)
    proposition_a = _candidate(CandidateDomain.PROPOSITION, "p-a", "need-1", 200)
    evidence_b = _candidate(CandidateDomain.EVIDENCE, "e-b", "need-2", 100)

    allocation = _allocate_optional_lanes(
        (evidence_a, proposition_a, evidence_b),
        mode=BootstrapMode.ANSWER,
        proposition_ids=frozenset({PropositionId("p-a")}),
        evidence_ids=frozenset({EvidenceId("e-a"), EvidenceId("e-b")}),
        required_proposition_ids=frozenset(),
        required_evidence_ids=frozenset(),
        max_results=2,
    )

    assert tuple(item.candidate for item in allocation.candidates) == (
        proposition_a.candidate,
        evidence_b.candidate,
    )
    assert allocation.domain_limits == (1, 1)


def test_optional_lane_allocation_covers_semantic_needs_with_evidence_first() -> None:
    evidence_a = _candidate(CandidateDomain.EVIDENCE, "e-a", "need-1", 300)
    proposition_a = _candidate(CandidateDomain.PROPOSITION, "p-a", "need-1", 200)
    evidence_b = _candidate(CandidateDomain.EVIDENCE, "e-b", "need-2", 100)
    proposition_b = _candidate(CandidateDomain.PROPOSITION, "p-b", "need-2", 90)

    allocation = _allocate_optional_lanes(
        (evidence_a, proposition_a, evidence_b, proposition_b),
        mode=BootstrapMode.ASSIMILATION,
        proposition_ids=frozenset({PropositionId("p-a"), PropositionId("p-b")}),
        evidence_ids=frozenset({EvidenceId("e-a"), EvidenceId("e-b")}),
        required_proposition_ids=frozenset(),
        required_evidence_ids=frozenset(),
        max_results=4,
    )

    assert tuple(item.candidate for item in allocation.candidates) == (
        evidence_a.candidate,
        evidence_b.candidate,
        proposition_a.candidate,
        proposition_b.candidate,
    )
    assert allocation.evidence_ids == frozenset({EvidenceId("e-a"), EvidenceId("e-b")})


def test_optional_lane_allocation_excludes_required_closure_and_fills_memory_first() -> None:
    required = _candidate(CandidateDomain.PROPOSITION, "p-required", "need-1", 400)
    proposition = _candidate(CandidateDomain.PROPOSITION, "p-optional", "need-1", 200)
    evidence = _candidate(CandidateDomain.EVIDENCE, "e-optional", "need-1", 300)

    allocation = _allocate_optional_lanes(
        (required, evidence, proposition),
        mode=BootstrapMode.ANSWER,
        proposition_ids=frozenset({PropositionId("p-required"), PropositionId("p-optional")}),
        evidence_ids=frozenset({EvidenceId("e-optional")}),
        required_proposition_ids=frozenset({PropositionId("p-required")}),
        required_evidence_ids=frozenset(),
        max_results=2,
    )

    assert tuple(item.candidate for item in allocation.candidates) == (
        proposition.candidate,
        evidence.candidate,
    )
