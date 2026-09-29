import pytest

from fyralis.foundation import EvidenceId, ObjectId
from fyralis.objects import Mention, ObjectKind
from fyralis.objects.discovery import (
    IdentityCandidate,
    IdentityContext,
    IdentityOutput,
    IdentityProposal,
    IdentitySource,
    IdentitySupport,
    IdentityValidationError,
    validate_identity_output,
)
from tests.support.objects_identity_core import context, proposal


def test_creation_and_same_batch_match():
    ctx = context("Launch Lantern. Lantern starts today.")
    first = proposal()
    second = IdentityProposal(
        mention=Mention(text="Lantern", start=16, end=23),
        action="match",
        targets=("new:1",),
        support=first.support,
        reason="same explicit name",
    )
    out = IdentityOutput(proposals=(first, second))
    assert validate_identity_output(ctx, out) == out


@pytest.mark.parametrize(
    "change",
    [
        {"mention": Mention(text="Wrong", start=7, end=14)},
        {"support": ()},
        {"support": (IdentitySupport(evidence_id=EvidenceId("hidden"), quote="secret"),)},
        {"targets": ("obj_fake",)},
    ],
)
def test_invalid_creation_rejected(change):
    with pytest.raises(IdentityValidationError):
        validate_identity_output(context(), IdentityOutput(proposals=(proposal(**change),)))


def test_incomplete_candidate_coverage_blocks_creation():
    with pytest.raises(IdentityValidationError):
        validate_identity_output(
            context().model_copy(update={"candidate_coverage_complete": False}),
            IdentityOutput(proposals=(proposal(),)),
        )


def test_ambiguous_and_unresolved_are_distinct():
    ctx = IdentityContext(
        trigger=IdentitySource(evidence_id=EvidenceId("ev"), text="Alex"),
        candidates=tuple(
            IdentityCandidate(object_id=ObjectId(f"obj_{i}"), name="Alex", kind=ObjectKind.PERSON)
            for i in (1, 2)
        ),
    )
    p = IdentityProposal(
        mention=Mention(text="Alex", start=0, end=4),
        action="ambiguous",
        targets=("obj_1", "obj_2"),
        support=(IdentitySupport(evidence_id=EvidenceId("ev"), quote="Alex"),),
        reason="no distinguishing context",
    )
    validate_identity_output(ctx, IdentityOutput(proposals=(p,)))
    collective = validate_identity_output(
        ctx, IdentityOutput(proposals=(p.model_copy(update={"action": "match"}),))
    )
    assert collective.proposals[0].targets == p.targets
    unresolved = p.model_copy(update={"action": "unresolved", "targets": ()})
    assert validate_identity_output(ctx, IdentityOutput(proposals=(unresolved,))).proposals == (
        unresolved,
    )
    with pytest.raises(IdentityValidationError):
        validate_identity_output(
            ctx, IdentityOutput(proposals=(unresolved.model_copy(update={"targets": p.targets}),))
        )


def test_namesake_creations_require_distinct_local_ids():
    ctx = context("Launch Lantern. Lantern starts today.")
    first = proposal()
    second = proposal(mention=Mention(text="Lantern", start=16, end=23), local_id="new:2")
    result = validate_identity_output(ctx, IdentityOutput(proposals=(first, second)))
    assert result.proposals == (first, second)
    with pytest.raises(IdentityValidationError):
        validate_identity_output(
            ctx,
            IdentityOutput(
                proposals=(first, second.model_copy(update={"local_id": first.local_id}))
            ),
        )


@pytest.mark.parametrize("gap", ["\n", "\r\n", "\t", "   "])
def test_support_reanchors_only_whitespace_to_exact_source(gap):
    ctx = context("Launch" + gap + "Lantern.")
    p = proposal(mention=Mention(text="Lantern", start=6 + len(gap), end=13 + len(gap)))
    result = validate_identity_output(ctx, IdentityOutput(proposals=(p,)))
    assert result.proposals[0].support[0].quote == ctx.trigger.text
    assert p.support[0].quote == "Launch Lantern."  # Raw proposal is unchanged.
    assert validate_identity_output(ctx, result) == result


@pytest.mark.parametrize("quote", ["launch Lantern.", "Launch Lantern!", "Start Lantern.", "  "])
def test_support_reanchoring_rejects_non_whitespace_changes(quote):
    p = proposal(support=(IdentitySupport(evidence_id=EvidenceId("ev"), quote=quote),))
    with pytest.raises(IdentityValidationError):
        validate_identity_output(context("Launch\nLantern."), IdentityOutput(proposals=(p,)))


def test_support_reanchoring_rejects_multiple_possible_anchors():
    ctx = context("Launch\nLantern. Launch\tLantern.")
    with pytest.raises(IdentityValidationError, match="unambiguous"):
        validate_identity_output(ctx, IdentityOutput(proposals=(proposal(),)))


def test_ambiguous_plural_can_match_issued_author():
    ctx = IdentityContext(
        trigger=IdentitySource(
            evidence_id=EvidenceId("ev"),
            text="We owe Hana the sequence.",
            author_object_id=ObjectId("obj_noah"),
        ),
        candidates=(
            IdentityCandidate(
                object_id=ObjectId("obj_noah"), name="Noah Williams", kind=ObjectKind.PERSON
            ),
        ),
    )
    p = IdentityProposal(
        mention=Mention(text="We", start=0, end=2),
        action="match",
        targets=("obj_noah",),
        support=(IdentitySupport(evidence_id=EvidenceId("ev"), quote=ctx.trigger.text),),
        reason="author fallback: the group is unspecified; Noah originated the signal",
        author_fallback=True,
    )
    assert validate_identity_output(ctx, IdentityOutput(proposals=(p,))).proposals[0] == p
    with pytest.raises(IdentityValidationError, match="not issued"):
        validate_identity_output(
            ctx.model_copy(update={"candidates": ()}), IdentityOutput(proposals=(p,))
        )
