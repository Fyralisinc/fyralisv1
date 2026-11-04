"""Provider-free comparison of retrieval/compression context lanes.

The evaluator consumes declarative semantic-slot labels.  It does not judge free text, call a
model, or read hidden oracle data through the runtime.  Its purpose is to compare context policies
under the same access and character budget before any live-model qualification.
"""

import hashlib
from enum import StrEnum
from typing import Annotated

from pydantic import Field, model_validator

from fyralis.foundation import AccessLabel, Contract, PrincipalContext, can_read

NonEmpty = Annotated[str, Field(min_length=1)]


class RetrievalAblationVariant(StrEnum):
    PROPOSITION_FIRST = "proposition_first"
    EVIDENCE_ONLY = "evidence_only"
    ROLLING_SUMMARY = "rolling_summary"
    PROPOSITION_MEMORY = "proposition_memory"


class RetrievalAblationItem(Contract):
    item_id: NonEmpty
    text: NonEmpty
    access: AccessLabel
    rank: Annotated[int, Field(ge=1)]
    information_need_keys: tuple[NonEmpty, ...] = ()
    stale_or_forbidden: bool = False
    citation_available: bool = False
    requires_basis_closure: bool = False
    basis_closure_complete: bool = True

    @model_validator(mode="after")
    def coherent_basis(self) -> "RetrievalAblationItem":
        if not self.requires_basis_closure and not self.basis_closure_complete:
            raise ValueError("only a basis-bearing item can have incomplete basis closure")
        if len(set(self.information_need_keys)) != len(self.information_need_keys):
            raise ValueError("information need keys must be unique per ablation item")
        return self


class RetrievalAblationLane(Contract):
    variant: RetrievalAblationVariant
    items: tuple[RetrievalAblationItem, ...]

    @model_validator(mode="after")
    def unique_items(self) -> "RetrievalAblationLane":
        item_ids = tuple(item.item_id for item in self.items)
        if len(set(item_ids)) != len(item_ids):
            raise ValueError("retrieval ablation item IDs must be unique within a lane")
        return self


class RetrievalAblationCase(Contract):
    case_id: NonEmpty
    question: NonEmpty
    required_information_need_keys: tuple[NonEmpty, ...]
    lanes: tuple[RetrievalAblationLane, ...]

    @model_validator(mode="after")
    def complete_unique_matrix(self) -> "RetrievalAblationCase":
        variants = tuple(lane.variant for lane in self.lanes)
        if len(set(variants)) != len(variants):
            raise ValueError("retrieval ablation variants must be unique")
        if set(variants) != set(RetrievalAblationVariant):
            raise ValueError("retrieval ablation case must contain every variant")
        if len(set(self.required_information_need_keys)) != len(
            self.required_information_need_keys
        ):
            raise ValueError("required information need keys must be unique")
        return self


class RetrievalAblationScore(Contract):
    variant: RetrievalAblationVariant
    selected_item_ids: tuple[NonEmpty, ...]
    context_characters: Annotated[int, Field(ge=0)]
    raw_visible_characters: Annotated[int, Field(ge=0)]
    compression_ratio: Annotated[float, Field(ge=0)]
    semantic_slot_recall: Annotated[float, Field(ge=0, le=1)]
    stale_or_forbidden_rate: Annotated[float, Field(ge=0, le=1)]
    citation_availability_rate: Annotated[float, Field(ge=0, le=1)]
    complete_basis_closure_rate: Annotated[float, Field(ge=0, le=1)]
    omitted_information_need_keys: tuple[NonEmpty, ...]


class RetrievalAblationReport(Contract):
    case_id: NonEmpty
    max_input_characters: Annotated[int, Field(ge=1)]
    scores: tuple[RetrievalAblationScore, ...]
    replay_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    provider_free: bool = True


def evaluate_retrieval_ablation(
    case: RetrievalAblationCase,
    principal: PrincipalContext,
    *,
    max_input_characters: int,
) -> RetrievalAblationReport:
    """Score every lane with identical access filtering and character limits."""

    available = max_input_characters - len(case.question)
    if available < 0:
        raise ValueError("the ablation question alone exceeds the input budget")
    lanes = {lane.variant: lane for lane in case.lanes}
    raw_visible_characters = sum(
        len(item.text)
        for item in lanes[RetrievalAblationVariant.EVIDENCE_ONLY].items
        if can_read(item.access, principal)
    )
    scores = tuple(
        _score_lane(
            lane,
            principal,
            available=available,
            required=case.required_information_need_keys,
            raw_visible_characters=raw_visible_characters,
        )
        for lane in sorted(case.lanes, key=lambda item: item.variant.value)
    )
    unsigned = RetrievalAblationReport(
        case_id=case.case_id,
        max_input_characters=max_input_characters,
        scores=scores,
        replay_digest="0" * 64,
    )
    digest = hashlib.sha256(
        unsigned.model_dump_json(exclude={"replay_digest"}).encode()
    ).hexdigest()
    return unsigned.model_copy(update={"replay_digest": digest})


def _score_lane(
    lane: RetrievalAblationLane,
    principal: PrincipalContext,
    *,
    available: int,
    required: tuple[str, ...],
    raw_visible_characters: int,
) -> RetrievalAblationScore:
    selected: list[RetrievalAblationItem] = []
    used = 0
    for item in sorted(lane.items, key=lambda candidate: (candidate.rank, candidate.item_id)):
        if not can_read(item.access, principal) or used + len(item.text) > available:
            continue
        selected.append(item)
        used += len(item.text)
    covered = {key for item in selected for key in item.information_need_keys}
    omitted = tuple(key for key in required if key not in covered)
    denominator = len(selected)
    basis_items = tuple(item for item in selected if item.requires_basis_closure)
    return RetrievalAblationScore(
        variant=lane.variant,
        selected_item_ids=tuple(item.item_id for item in selected),
        context_characters=used,
        raw_visible_characters=raw_visible_characters,
        compression_ratio=(used / raw_visible_characters if raw_visible_characters else 0.0),
        semantic_slot_recall=((len(required) - len(omitted)) / len(required) if required else 1.0),
        stale_or_forbidden_rate=(
            sum(item.stale_or_forbidden for item in selected) / denominator if denominator else 0.0
        ),
        citation_availability_rate=(
            sum(item.citation_available for item in selected) / denominator if denominator else 0.0
        ),
        complete_basis_closure_rate=(
            sum(item.basis_closure_complete for item in basis_items) / len(basis_items)
            if basis_items
            else 1.0
        ),
        omitted_information_need_keys=omitted,
    )
