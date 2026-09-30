"""Stable rank fusion and candidate deduplication for Retrieval programs."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass

from fyralis.retrieval.algebra import CandidateDomain, RetrievalPathway

RRF_K = 60
RRF_SCALE = 1_000_000
PATHWAY_BREADTH_SCALE = 100_000_000
EXACT_BONUS = 10_000_000_000
FUSION_VERSION = "integer-rrf-v6"
LEGACY_FUSION_VERSION = "integer-rrf-v5"
CandidateStableTieKey = tuple[int, tuple[str, ...]]


@dataclass(frozen=True, order=True)
class CandidateKey:
    domain: CandidateDomain
    canonical_id: str


@dataclass(frozen=True)
class CandidateReceipt:
    need_id: str
    program_id: str
    pathway: RetrievalPathway
    candidate: CandidateKey
    rank: int
    stable_tie_key: CandidateStableTieKey | None = None
    feature_codes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.rank < 1:
            raise ValueError("candidate rank must be positive")


@dataclass(frozen=True)
class FusedCandidate:
    candidate: CandidateKey
    score: int
    receipts: tuple[CandidateReceipt, ...]


def fuse_by_need(
    receipts: tuple[CandidateReceipt, ...],
    *,
    version: str = FUSION_VERSION,
) -> dict[str, tuple[FusedCandidate, ...]]:
    """Fuse independently per information need before sharing a hydration budget."""

    if version not in {FUSION_VERSION, LEGACY_FUSION_VERSION}:
        raise ValueError("unsupported fusion version")
    need_ids = sorted({receipt.need_id for receipt in receipts})
    return {
        need_id: _fuse_one_need(
            tuple(receipt for receipt in receipts if receipt.need_id == need_id), version=version
        )
        for need_id in need_ids
    }


def merge_round_robin(
    fused_by_need: dict[str, tuple[FusedCandidate, ...]],
    *,
    limit: int | None = None,
) -> tuple[FusedCandidate, ...]:
    """Merge per-need rankings fairly while hydrating each canonical record once."""

    if limit is not None and limit < 1:
        raise ValueError("merged fusion limit must be positive")
    ordered: list[FusedCandidate] = []
    positions: dict[CandidateKey, int] = {}
    depth = 0
    while any(depth < len(items) for items in fused_by_need.values()):
        for need_id in sorted(fused_by_need):
            items = fused_by_need[need_id]
            if depth >= len(items):
                continue
            item = items[depth]
            position = positions.get(item.candidate)
            if position is None:
                if limit is not None and len(ordered) >= limit:
                    return tuple(ordered)
                positions[item.candidate] = len(ordered)
                ordered.append(item)
                continue
            existing = ordered[position]
            receipts = tuple(
                sorted(
                    {*existing.receipts, *item.receipts},
                    key=lambda receipt: (
                        receipt.need_id,
                        receipt.program_id,
                        receipt.rank,
                        receipt.pathway,
                    ),
                )
            )
            ordered[position] = FusedCandidate(
                candidate=existing.candidate,
                score=max(existing.score, item.score),
                receipts=receipts,
            )
        depth += 1
    return tuple(ordered)


def fuse(
    receipts: tuple[CandidateReceipt, ...], *, version: str = FUSION_VERSION
) -> tuple[FusedCandidate, ...]:
    """Fuse per need and deterministically merge without duplicate hydration."""

    return merge_round_robin(fuse_by_need(receipts, version=version))


def _fuse_one_need(
    receipts: tuple[CandidateReceipt, ...], *, version: str
) -> tuple[FusedCandidate, ...]:
    """Fuse by stable within-path rank for exactly one information need."""

    grouped: dict[CandidateKey, dict[tuple[str, str], CandidateReceipt]] = {}
    for receipt in receipts:
        key = (receipt.program_id, receipt.need_id)
        current = grouped.setdefault(receipt.candidate, {}).get(key)
        if current is None or receipt.rank < current.rank:
            grouped[receipt.candidate][key] = receipt
    fused: list[FusedCandidate] = []
    for candidate, by_program in grouped.items():
        ordered = tuple(
            sorted(
                by_program.values(),
                key=lambda item: (item.need_id, item.program_id, item.rank),
            )
        )
        best_by_pathway: dict[RetrievalPathway, int] = {}
        for item in ordered:
            best_by_pathway[item.pathway] = min(
                item.rank,
                best_by_pathway.get(item.pathway, item.rank),
            )
        score = rank_fusion_score(
            tuple(best_by_pathway.values()),
            exact=RetrievalPathway.EXACT in best_by_pathway,
        )
        fused.append(FusedCandidate(candidate=candidate, score=score, receipts=ordered))
    return tuple(sorted(fused, key=lambda item: _fused_sort_key(item, version=version)))


def rank_fusion_score(best_pathway_ranks: Collection[int], *, exact: bool = False) -> int:
    """Score one best rank per distinct pathway, without assuming a retrieval domain."""

    return (
        len(best_pathway_ranks) * PATHWAY_BREADTH_SCALE
        + sum(RRF_SCALE // (RRF_K + rank) for rank in best_pathway_ranks)
        + (EXACT_BONUS if exact else 0)
    )


def _fused_sort_key(
    item: FusedCandidate, *, version: str
) -> tuple[bool, int, int, CandidateDomain, bool, CandidateStableTieKey, str]:
    stable_keys = {
        receipt.stable_tie_key for receipt in item.receipts if receipt.stable_tie_key is not None
    }
    if len(stable_keys) > 1:
        raise ValueError("one canonical candidate produced conflicting stable tie keys")
    stable_key = next(iter(stable_keys), (0, ()))
    content = [
        r for r in item.receipts if r.pathway in (RetrievalPathway.LEXICAL, RetrievalPathway.VECTOR)
    ]
    broad_content = [r for r in content if "hard_only" in r.feature_codes]
    content_rank = min((r.rank for r in (broad_content or content)), default=2**31)
    return (
        not any(r.pathway == RetrievalPathway.EXACT for r in item.receipts),
        content_rank if version == LEGACY_FUSION_VERSION else -item.score,
        -item.score if version == LEGACY_FUSION_VERSION else content_rank,
        item.candidate.domain,
        not stable_keys,
        stable_key,
        item.candidate.canonical_id,
    )


def relevant_by_need(
    fused: tuple[FusedCandidate, ...],
) -> dict[str, tuple[CandidateKey, ...]]:
    needs = {receipt.need_id for item in fused for receipt in item.receipts}
    return {
        need_id: tuple(
            item.candidate
            for item in fused
            if any(receipt.need_id == need_id for receipt in item.receipts)
        )
        for need_id in sorted(needs)
    }
