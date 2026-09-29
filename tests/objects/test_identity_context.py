"""Postmortem counterexamples: names are hints, and source evidence carries context."""

import pytest

from fyralis.foundation import EvidenceId, ObjectId
from fyralis.objects import (
    IdentityCandidate,
    IdentityContext,
    IdentityMention,
    IdentityModelOutput,
    IdentityModelProposal,
    IdentitySource,
    IdentitySupport,
    IdentityValidationError,
    ObjectKind,
    anchor_identity_output,
)


def notebook_context():
    return IdentityContext(
        trigger=IdentitySource(
            evidence_id=EvidenceId("customer"),
            text="Cedar's notebook is different from Ben's experimental notebook.",
        ),
        candidates=(
            IdentityCandidate(object_id=ObjectId("ben"), name="notebook", kind=ObjectKind.DOCUMENT),
            IdentityCandidate(
                object_id=ObjectId("cedar"), name="Cedar notebook", kind=ObjectKind.DOCUMENT
            ),
        ),
    )


def decide(ctx, **fields):
    return anchor_identity_output(
        ctx,
        IdentityModelOutput(
            proposals=(
                IdentityModelProposal(
                    mention=IdentityMention(text="notebook", quote="Cedar's notebook"),
                    support=(
                        IdentitySupport(
                            evidence_id=ctx.trigger.evidence_id, quote=ctx.trigger.text
                        ),
                    ),
                    reason="Source explicitly distinguishes the customer's notebook from Ben's.",
                    **fields,
                ),
            )
        ),
    )


@pytest.mark.parametrize("label", ["notebook", "Ben notebook", "Cedar notebook"])
def test_display_name_cannot_veto_supported_contextual_match(label):
    ctx = notebook_context()
    ctx = ctx.model_copy(
        update={
            "candidates": (
                ctx.candidates[0].model_copy(update={"name": label}),
                ctx.candidates[1],
            )
        }
    )
    output = decide(ctx, action="match", targets=("cedar",))
    assert output.proposals[0].targets == ("cedar",)


def test_same_named_document_creation_is_structurally_valid():
    """Structural control only; live eligibility is scored by identity_sequences_v3."""
    ctx = notebook_context().model_copy(update={"candidates": notebook_context().candidates[:1]})
    out = decide(ctx, action="create", local_id="new", name="notebook", kind=ObjectKind.DOCUMENT)
    assert out.proposals[0].name == "notebook"


def test_unknown_target_is_still_rejected():
    with pytest.raises(IdentityValidationError, match="not issued"):
        decide(notebook_context(), action="match", targets=("invented",))


def test_candidate_excerpts_are_separate_exact_sources_not_synthetic_joined_text():
    source_id = EvidenceId("origin")
    ctx = notebook_context()
    ctx = ctx.model_copy(
        update={
            "candidates": (
                ctx.candidates[0],
                ctx.candidates[1].model_copy(
                    update={
                        "evidence": (
                            IdentitySource(
                                evidence_id=source_id, text="Cedar owns the customer notebook."
                            ),
                            IdentitySource(
                                evidence_id=source_id,
                                text="Ben owns a separate experimental notebook.",
                            ),
                        )
                    }
                ),
            )
        }
    )
    p = IdentityModelProposal(
        mention=IdentityMention(text="notebook", quote="Cedar's notebook"),
        action="match",
        targets=("cedar",),
        reason="Source-backed ownership distinction.",
        support=(
            IdentitySupport(evidence_id=source_id, quote="Cedar owns the customer notebook."),
        ),
    )
    assert anchor_identity_output(ctx, IdentityModelOutput(proposals=(p,))).proposals[
        0
    ].targets == ("cedar",)
    p = p.model_copy(
        update={
            "support": (
                IdentitySupport(
                    evidence_id=source_id,
                    quote="customer notebook. Ben owns a separate",
                ),
            )
        }
    )
    with pytest.raises(IdentityValidationError):
        anchor_identity_output(ctx, IdentityModelOutput(proposals=(p,)))


def test_collective_referent_is_model_judgment_but_targets_remain_issued():
    ctx = IdentityContext(
        trigger=IdentitySource(evidence_id=EvidenceId("s"), text="Alex"),
        candidates=tuple(
            IdentityCandidate(object_id=ObjectId(key), name="Alex", kind=ObjectKind.PERSON)
            for key in ("one", "two")
        ),
    )
    p = IdentityModelProposal(
        mention=IdentityMention(text="Alex", quote="Alex"),
        action="match",
        targets=("one", "two"),
        support=(IdentitySupport(evidence_id=EvidenceId("s"), quote="Alex"),),
        reason="Unsupported attempt to turn alternatives into a group.",
    )
    result = anchor_identity_output(ctx, IdentityModelOutput(proposals=(p,)))
    assert result.proposals[0].targets == ("one", "two")
    with pytest.raises(IdentityValidationError, match="not issued"):
        anchor_identity_output(
            ctx,
            IdentityModelOutput(proposals=(p.model_copy(update={"targets": ("one", "unissued")}),)),
        )


@pytest.mark.parametrize("start,expected", [(3, True), (5, True), (6, False)])
def test_source_window_union_does_not_bridge_gaps(start, expected):
    from fyralis.objects.discovery import merge_identity_excerpts

    raw = "abcdefghijk"
    ctx = IdentityContext(
        trigger=IdentitySource(evidence_id=EvidenceId("trigger"), text="question"),
        context=(
            IdentitySource(evidence_id=EvidenceId("doc"), text=raw[:5], source_start=0),
            IdentitySource(evidence_id=EvidenceId("doc"), text=raw[start:], source_start=start),
        ),
    )
    result = merge_identity_excerpts(ctx)
    assert any(s.text == raw for s in result.sources) == expected
    assert all(
        s.text == raw[s.source_start : s.source_start + len(s.text)]
        for s in result.sources
        if s.evidence_id == EvidenceId("doc")
    )


def test_source_windows_never_join_different_evidence_or_conflicting_bytes():
    from fyralis.objects.discovery import merge_identity_excerpts

    ctx = IdentityContext(
        trigger=IdentitySource(evidence_id=EvidenceId("a"), text="abc", source_start=0),
        context=(IdentitySource(evidence_id=EvidenceId("b"), text="def", source_start=3),),
    )
    assert merge_identity_excerpts(ctx) == ctx
    bad = ctx.model_copy(
        update={
            "context": (IdentitySource(evidence_id=EvidenceId("a"), text="xyz", source_start=1),)
        }
    )
    with pytest.raises(IdentityValidationError, match="disagree"):
        merge_identity_excerpts(bad)
