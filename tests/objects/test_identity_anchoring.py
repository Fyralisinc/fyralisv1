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
    [("Noah", "Alex spoke."), ("Alex", "Alex invented this."), ("alex", "Alex spoke.")],
)
def test_fabrication_and_case_changes_fail(mention, quote):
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
