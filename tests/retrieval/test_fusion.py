from fyralis.retrieval.algebra import CandidateDomain, RetrievalPathway
from fyralis.retrieval.fusion import (
    CandidateKey,
    CandidateReceipt,
    fuse,
    fuse_by_need,
    merge_round_robin,
    relevant_by_need,
)


def _receipt(
    need: str,
    program: str,
    pathway: RetrievalPathway,
    candidate: str,
    rank: int,
    stable_tie_key: tuple[int, tuple[str, ...]] | None = None,
) -> CandidateReceipt:
    return CandidateReceipt(
        need_id=need,
        program_id=program,
        pathway=pathway,
        candidate=CandidateKey(CandidateDomain.PROPOSITION, candidate),
        rank=rank,
        stable_tie_key=stable_tie_key,
    )


def test_fusion_is_order_independent_and_deduplicates_per_program() -> None:
    receipts = (
        _receipt("need-1", "lexical", RetrievalPathway.LEXICAL, "p1", 2),
        _receipt("need-1", "vector", RetrievalPathway.VECTOR, "p1", 1),
        _receipt("need-1", "lexical", RetrievalPathway.LEXICAL, "p1", 3),
        _receipt("need-1", "lexical", RetrievalPathway.LEXICAL, "p2", 1),
    )

    assert fuse(receipts) == fuse(tuple(reversed(receipts)))
    p1 = next(item for item in fuse(receipts) if item.candidate.canonical_id == "p1")
    assert len(p1.receipts) == 2


def test_exact_reference_is_mandatory_and_one_candidate_can_serve_multiple_needs() -> None:
    receipts = (
        _receipt("need-1", "lexical-1", RetrievalPathway.LEXICAL, "p1", 1),
        _receipt("need-2", "lexical-2", RetrievalPathway.LEXICAL, "p1", 1),
        _receipt("need-1", "exact", RetrievalPathway.EXACT, "p2", 10),
    )
    result = fuse(receipts)

    assert result[0].candidate.canonical_id == "p2"
    by_need = relevant_by_need(result)
    assert CandidateKey(CandidateDomain.PROPOSITION, "p1") in by_need["need-1"]
    assert CandidateKey(CandidateDomain.PROPOSITION, "p1") in by_need["need-2"]


def test_content_match_outranks_breadth_of_structural_paths() -> None:
    receipts = (
        *(
            _receipt("need-1", f"lexical-{index}", RetrievalPathway.LEXICAL, "narrow", 1)
            for index in range(10)
        ),
        _receipt("need-1", "object", RetrievalPathway.OBJECT, "broad", 9),
        _receipt("need-1", "source", RetrievalPathway.SOURCE, "broad", 9),
        _receipt("need-1", "actor", RetrievalPathway.ACTOR, "broad", 9),
    )

    result = fuse(receipts)

    assert result[0].candidate.canonical_id == "narrow"


def test_stable_tie_key_precedes_opaque_canonical_id() -> None:
    receipts = (
        _receipt(
            "need-1",
            "object-a",
            RetrievalPathway.OBJECT,
            "opaque-a",
            1,
            (-10, ("source-z", "item", "r1")),
        ),
        _receipt(
            "need-1",
            "object-b",
            RetrievalPathway.OBJECT,
            "opaque-z",
            1,
            (-10, ("source-a", "item", "r1")),
        ),
    )

    assert [item.candidate.canonical_id for item in fuse(receipts)] == [
        "opaque-z",
        "opaque-a",
    ]


def test_per_need_fusion_round_robins_before_shared_hydration() -> None:
    receipts = (
        _receipt("need-1", "n1-object", RetrievalPathway.OBJECT, "n1-first", 1),
        _receipt("need-1", "n1-source", RetrievalPathway.SOURCE, "n1-first", 1),
        _receipt("need-1", "n1-second", RetrievalPathway.LEXICAL, "n1-second", 1),
        _receipt("need-2", "n2-only", RetrievalPathway.LEXICAL, "n2-first", 1),
    )

    by_need = fuse_by_need(receipts)
    merged = merge_round_robin(by_need)

    assert [item.candidate.canonical_id for item in merged] == [
        "n1-second",
        "n2-first",
        "n1-first",
    ]


def test_round_robin_hydrates_a_cross_need_candidate_once() -> None:
    receipts = (
        _receipt("need-1", "n1", RetrievalPathway.LEXICAL, "shared", 1),
        _receipt("need-2", "n2", RetrievalPathway.SOURCE, "shared", 1),
    )

    merged = merge_round_robin(fuse_by_need(receipts))

    assert len(merged) == 1
    assert {item.need_id for item in merged[0].receipts} == {"need-1", "need-2"}


def test_vector_only_content_is_not_displaced_by_weak_lexical_matches() -> None:
    result = fuse(
        (
            _receipt("need", "vector", RetrievalPathway.VECTOR, "semantic-match", 1),
            _receipt("need", "lexical", RetrievalPathway.LEXICAL, "weak-words", 40),
        )
    )
    assert result[0].candidate.canonical_id == "semantic-match"
