"""Read-only inquiry existence checks, distinct from the activation work shortlist."""

import re
from typing import Annotated

from pydantic import Field

from fyralis.foundation import Contract, ObjectId


class InquiryReviewRequired(ValueError):
    """Current inquiry candidates need an explicit, scoped reuse/novelty decision."""


class InvestigationLookupItem(Contract):
    investigation_id: str
    question: str
    resolution_need: str
    focus_object_ids: tuple[ObjectId, ...]
    access_compartments: tuple[str, ...] = ()
    status: str = "open"


class InvestigationLookupPage(Contract):
    items: tuple[InvestigationLookupItem, ...]
    total: Annotated[int, Field(ge=0)]
    next_offset: int | None = None
    # These IDs are read-only reuse references, never issued mutation handles.
    reference_authority: str = "reuse_only"


class InquiryLookupDelivery(Contract):
    """Host record of candidates returned for one question and resolution need."""

    question: str
    resolution_need: str
    investigation_ids: tuple[str, ...]


def inquiry_review_coverage(
    delivered: tuple[str, ...], candidates: tuple[InvestigationLookupItem, ...]
) -> tuple[str, ...]:
    """Cover only currently available candidates actually delivered by this host scope."""
    issued = set(delivered)
    return tuple(item.investigation_id for item in candidates if item.investigation_id in issued)


_STOP = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "be",
        "been",
        "by",
        "did",
        "do",
        "does",
        "for",
        "from",
        "has",
        "have",
        "how",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "that",
        "the",
        "this",
        "to",
        "was",
        "were",
        "what",
        "when",
        "which",
        "who",
        "why",
        "with",
    ]
)


def rank_open_inquiries(
    items: tuple[InvestigationLookupItem, ...],
    question: str,
    resolution_need: str,
    focus_object_ids: tuple[ObjectId, ...],
) -> tuple[InvestigationLookupItem, ...]:
    """Select possibilities; lexical/focus similarity never establishes equivalence."""

    def terms(text: str) -> set[str]:
        return set(re.findall(r"[\w'-]+", text.casefold())) - _STOP

    query = terms(question + " " + resolution_need)
    focus = set(focus_object_ids)
    exact = " ".join(question.casefold().split())
    ranked = []
    for item in items:
        if item.status != "open":
            continue
        overlap = len(query & terms(item.question + " " + item.resolution_need))
        same_focus = len(focus & set(item.focus_object_ids))
        same_question = " ".join(item.question.casefold().split()) == exact
        if not query or same_question or overlap >= 2:
            ranked.append((not same_question, -overlap, -same_focus, item.investigation_id, item))
    return tuple(row[-1] for row in sorted(ranked, key=lambda row: row[:-1]))


def review_inquiry_opening(
    candidates: tuple[InvestigationLookupItem, ...],
    *,
    reviewed_ids: tuple[str, ...],
    novelty_reason: str | None,
    reuse_id: str | None,
    access_compartments: tuple[str, ...],
) -> str | None:
    """Validate coverage and reuse authority, leaving semantic judgment to the model."""
    compatible = {
        item.investigation_id: item
        for item in candidates
        if item.access_compartments == access_compartments
    }
    reviewed = set(reviewed_ids)
    if reviewed - {item.investigation_id for item in candidates}:
        raise InquiryReviewRequired(
            "Inquiry novelty review references an unavailable lookup candidate"
        )
    if reuse_id is not None:
        if reuse_id not in compatible or reuse_id not in reviewed:
            raise InquiryReviewRequired(
                "Inquiry reuse requires a reviewed open candidate in the same access scope"
            )
        return reuse_id
    if compatible and (
        not set(compatible) & reviewed or not novelty_reason or not novelty_reason.strip()
    ):
        raise InquiryReviewRequired(
            "Inquiry novelty lookup requires reviewing an available same-scope candidate "
            "and explaining the distinct resolution need"
        )
    return None


def validate_inquiry_supersession(
    source: InvestigationLookupItem, canonical: InvestigationLookupItem
) -> None:
    if source.investigation_id == canonical.investigation_id:
        raise ValueError("An inquiry cannot supersede itself")
    if source.status != "open" or canonical.status != "open":
        raise ValueError("Supersession requires two open inquiries")
    if source.access_compartments != canonical.access_compartments:
        raise ValueError("Supersession requires the same access scope")
