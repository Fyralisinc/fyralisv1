import pytest

from fyralis.foundation import EvidenceId
from fyralis.objects import (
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


def ctx(text):
    return IdentityContext(trigger=IdentitySource(evidence_id=EvidenceId("ev"), text=text))


def decision(text, quote, **updates):
    fields = dict(
        mention=IdentityMention(text=text, quote=quote),
        action="unresolved",
        support=(IdentitySupport(evidence_id=EvidenceId("ev"), quote=quote),),
        reason="test source reference",
    )
    fields.update(updates)
    return IdentityModelProposal(**fields)


def anchor(text, *proposals):
    return anchor_identity_output(ctx(text), IdentityModelOutput(proposals=proposals))


@pytest.mark.parametrize(
    "source,mention,quote",
    [
        ("[09:32] Alex Chen: Ready.", "Alex Chen", "[09:32] Alex Chen: Ready."),
        ("😀 [09:33] Zoë: café ☕", "Zoë", "[09:33] Zoë: café ☕"),
        (
            "Grace coordinates the\ncustomer feed.",
            "customer feed",
            "Grace coordinates the customer feed.",
        ),
        ("[09:33]\tAlex\r\nChen: Ready.", "Alex Chen", "[09:33] Alex Chen: Ready."),
    ],
)
def test_positions_are_computed_from_source(source, mention, quote):
    output = anchor(source, decision(mention, quote))
    result = output.proposals[0].mention
    assert source[result.start : result.end] == result.text
    assert " ".join(result.text.split()) == " ".join(mention.split())
    assert output.model_response_json is not None
    assert output.unanchored_mentions == ()


def test_repeated_names_use_surrounding_quote():
    source = "Need Mei's sample. [09:33] Mei: I'll send it."
    output = anchor(
        source, decision("Mei", "Need Mei's sample."), decision("Mei", "[09:33] Mei: I'll send it.")
    )
    assert [p.mention.start for p in output.proposals] == [
        source.index("Mei"),
        source.rindex("Mei"),
    ]


@pytest.mark.parametrize(
    "text,quote",
    [("Alex spoke. Alex spoke.", "Alex spoke."), ("Alex asked Alex.", "Alex asked Alex.")],
)
def test_ambiguous_locations_have_no_fabricated_span(text, quote):
    output = anchor(text, decision("Alex", quote))
    assert output.proposals == ()
    assert output.unanchored_mentions[0].reason == "ambiguous_location"
    assert output.unanchored_mentions[0].proposal_index == 0


@pytest.mark.parametrize(
    "mention,quote",
    [("Noah", "Alex spoke."), ("Alex", "Alex invented this."), ("aLEX", "Alex spoke.")],
)
def test_fabrication_and_internal_case_changes_fail(mention, quote):
    with pytest.raises(IdentityValidationError):
        anchor("Alex spoke.", decision(mention, quote))


def test_unanchored_creation_cannot_authorize_dependent_match():
    output = anchor(
        "Lantern. Lantern. That project.",
        decision(
            "Lantern",
            "Lantern.",
            action="create",
            name="Lantern",
            kind=ObjectKind.PROJECT,
            local_id="local1",
        ),
        decision("That project", "That project.", action="match", targets=("local1",)),
    )
    assert len(output.unanchored_mentions) == 1
    assert output.proposals[0].action == "unresolved"
    assert output.proposals[0].targets == ()


def test_offset_contract_is_not_model_visible():
    schema = IdentityModelOutput.model_json_schema()
    properties = schema["$defs"]["IdentityMention"]["properties"]
    assert set(properties) == {"text", "quote"}


def test_saved_rook_standup_positions_are_reconstructed_without_model_offsets():
    import json
    from pathlib import Path

    fixture = json.loads((Path(__file__).parent / "fixtures/rook_standup_anchors.json").read_text())
    output = anchor(
        fixture["source"], *(decision(x["text"], x["quote"]) for x in fixture["mentions"])
    )
    assert len(output.proposals) == 13 and not output.unanchored_mentions
    assert [(p.mention.start, p.mention.end) for p in output.proposals] == [
        tuple(x["expected_offsets"]) for x in fixture["mentions"]
    ]


def test_sentence_initial_mention_case_uses_exact_source_spelling():
    source = "The console needs\nan honest freshness badge."
    output = anchor(source, decision("the console", source))
    mention = output.proposals[0].mention
    assert mention.text == "The console"
    assert source[mention.start : mention.end] == mention.text


def test_initial_case_repair_does_not_accept_changed_quote_or_internal_case():
    source = "The console needs a badge."
    with pytest.raises(IdentityValidationError, match="quote is absent"):
        anchor(source, decision("the console", "the console needs a badge."))
    with pytest.raises(IdentityValidationError, match="mention is absent"):
        anchor(source, decision("tHE console", source))


def test_repeated_case_normalized_mention_remains_ambiguous():
    source = "The console stopped. The console restarted."
    output = anchor(source, decision("the console", source))
    assert not output.proposals
    assert len(output.unanchored_mentions) == 1


def test_wrong_target_feedback_identifies_exact_proposal_without_resolving_it():
    from fyralis.foundation import ObjectId
    from fyralis.objects.discovery import IdentityCandidate

    source = "Ben is ready. Sara agrees."
    context = ctx(source).model_copy(
        update={
            "candidates": (
                IdentityCandidate(
                    object_id=ObjectId("obj_ben"), name="Ben Okafor", kind=ObjectKind.PERSON
                ),
                IdentityCandidate(
                    object_id=ObjectId("obj_sara_complete"), name="Sara Kim", kind=ObjectKind.PERSON
                ),
            )
        }
    )
    ben = decision("Ben", "Ben is ready.", action="match", targets=("obj_ben",))
    sara = decision("Sara", "Sara agrees.", action="match", targets=("obj_sara_complet",))
    with pytest.raises(IdentityValidationError) as error:
        anchor_identity_output(context, IdentityModelOutput(proposals=(ben, sara)))
    assert "proposal 2, subject 'Sara'" in str(error.value)
    assert "obj_sara_complete" in str(error.value)
    assert "not automatic matches" in str(error.value)
    corrected = sara.model_copy(update={"targets": ("obj_sara_complete",)})
    result = anchor_identity_output(context, IdentityModelOutput(proposals=(ben, corrected)))
    assert len(result.proposals) == 2


@pytest.mark.parametrize(
    "source,mention",
    [
        ("Reproduced locally. I'll fix the UI state tomorrow", "I"),
        ("Ann asked Joanne to help", "Ann"),
        ("its owner will inspect it", "it"),
        ("Zoë and Zoëlla reviewed it", "Zoë"),
    ],
)
def test_mentions_do_not_match_inside_other_words(source, mention):
    output = anchor(source, decision(mention, source))
    assert len(output.proposals) == 1
    assert not output.unanchored_mentions
    assert output.proposals[0].mention.text == mention


def test_clipped_quote_cannot_hide_a_mention_word_boundary():
    with pytest.raises(IdentityValidationError, match="mention is absent"):
        anchor("UI state", decision("I", "I state"))


def test_multiple_actual_pronouns_remain_ambiguous():
    source = "I checked UI; I will fix it."
    result = anchor(source, decision("I", source))
    assert result.unanchored_mentions
    assert not result.proposals
