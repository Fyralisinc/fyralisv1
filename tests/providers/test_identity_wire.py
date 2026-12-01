import json

import pytest
from pydantic import ValidationError

from fyralis.foundation import EvidenceId, ObjectId
from fyralis.objects.discovery import (
    IdentityCandidate,
    IdentityContext,
    IdentityModelOutput,
    IdentitySource,
    IdentitySupport,
    anchor_identity_output,
)
from fyralis.objects.types import ObjectKind
from fyralis.providers.identity_batch import (
    IdentityBatchDecisions,
    IdentityWireBatchDecisions,
    IdentityWireMention,
    identity_wire_model_schema,
)
from fyralis.providers.identity_wire import (
    COMPACT_IDENTITY_GUIDANCE,
    ReconciliationDelta,
    compact_identity_context,
)


def test_shared_wire_accepts_quote_or_occurrence_but_requires_an_anchor():
    proposal = {
        "action": "match",
        "mention": {"text": "Jessica Payne", "occurrence": 2},
        "targets": ["S1/C1"],
        "local_id": None,
        "name": None,
        "kind": None,
        "support": [],
        "reason": "The second named mention is the established person.",
        "author_fallback": False,
    }
    envelope = {"sources": [{"source": "S1", "decisions": {"proposals": [proposal]}}]}
    assert IdentityWireBatchDecisions.model_validate_json(json.dumps(envelope)).sources[0]
    proposal["mention"] = {"text": "Jessica Payne", "quote": "Jessica Payne approved."}
    assert IdentityWireBatchDecisions.model_validate_json(json.dumps(envelope)).sources[0]
    proposal["mention"] = {"text": "Jessica Payne"}
    with pytest.raises(ValidationError):
        IdentityWireBatchDecisions.model_validate_json(json.dumps(envelope))


def test_current_model_selects_issued_choices_while_saved_occurrences_still_decode():
    import jsonschema

    schema = identity_wire_model_schema()
    assert schema["required"] == IdentityWireBatchDecisions.model_json_schema()["required"]
    mention = schema["$defs"]["IdentityWireMention"]
    assert set(mention["properties"]) == {"text", "passage", "choice"}
    assert set(mention["required"]) == {"text", "passage"}
    jsonschema.validate({"text": "Circle", "passage": "S1/P1"}, mention)
    jsonschema.validate({"text": "Circle", "passage": "S1/P1", "choice": "issued"}, mention)
    assert schema["properties"]["finish"]["default"] is True
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"text": "Circle", "passage": "S1/P1", "occurrence": 2}, mention)
    legacy = IdentityWireMention(text="Circle", occurrence=2)
    assert "choice" not in legacy.model_dump()
    assert legacy.occurrence == 2
    assert IdentityWireMention(text="Circle", passage="S1/P1", choice="issued").choice == "issued"
    with pytest.raises(ValidationError):
        IdentityWireMention(text="Circle", passage="S1/P1", choice="issued", occurrence=2)
    with pytest.raises(ValidationError):
        IdentityWireMention(text="Circle", choice="issued")


def test_compact_cards_do_not_repeat_candidate_history_or_source_already_read():
    source = IdentitySource(evidence_id=EvidenceId("E1"), text="Lantern ships August 7.")
    context = IdentityContext(
        trigger=source,
        candidates=(
            IdentityCandidate(
                object_id=ObjectId("O1"),
                name="Lantern",
                kind=ObjectKind.PROJECT,
                evidence=(source.model_copy(update={"text": "private unused history" * 100}),),
            ),
        ),
    )
    payload = compact_identity_context(context, [{"handle": "h1", "content": source.text}])
    assert payload["trigger"]["text_from_evidence"] == "h1"
    assert "text" not in payload["trigger"]
    assert "evidence" not in payload["candidates"][0]
    assert "private unused history" not in json.dumps(payload)
    assert len(json.dumps(payload)) < len(context.model_dump_json()) / 4


def test_binding_delta_omits_unchanged_raw_source_and_repeated_acceptance_is_empty():
    original = {
        "evidence": [
            {
                "handle": "E1",
                "content": "Long unchanged source",
                "bound_object_handles": [],
            }
        ],
        "objects": [],
    }
    updated = {
        "evidence": [{**original["evidence"][0], "bound_object_handles": ["O1"]}],
        "objects": [{"object": "O1", "current_beliefs": []}],
    }
    delivery = ReconciliationDelta(original)
    delta = delivery.update(updated)
    assert delta["evidence"]["upsert"] == [
        {
            "handle": "E1",
            "bound_object_handles": ["O1"],
            "text_from_evidence": "E1",
        }
    ]
    assert "Long unchanged source" not in json.dumps(delta)
    assert delivery.update(updated) == {}
    removed = delivery.update({"evidence": [], "objects": []})
    assert removed["evidence"]["remove"] == ["E1"]


def test_prompt_proposal_example_passes_both_wire_contracts_and_source_anchoring():
    proposal = json.loads(COMPACT_IDENTITY_GUIDANCE.split("```json\n", 1)[1].split("```", 1)[0])
    decisions = {"proposals": [proposal]}
    single = IdentityModelOutput.model_validate_json(json.dumps(decisions))
    batch = IdentityBatchDecisions.model_validate_json(
        json.dumps({"sources": [{"source": "S1", "decisions": decisions}], "finish": True})
    )
    assert batch.sources[0].decisions == single
    context = IdentityContext(
        trigger=IdentitySource(evidence_id=EvidenceId("E1"), text=proposal["mention"]["quote"]),
        candidate_coverage_complete=False,
        checked_candidate_names=("project cedar",),
    )
    # SharedIdentitySource attaches the trigger quote before the generic anchor validator.
    enriched = single.model_copy(
        update={
            "proposals": tuple(
                item.model_copy(
                    update={
                        "support": (
                            IdentitySupport(
                                evidence_id=context.trigger.evidence_id, quote=item.mention.quote
                            ),
                            *item.support,
                        )
                    }
                )
                for item in single.proposals
            )
        }
    )
    anchored = anchor_identity_output(context, enriched)
    assert anchored.proposals[0].mention.text == "Project Cedar"
    assert anchored.proposals[0].support[0].evidence_id == EvidenceId("E1")
    # Shape guidance grants neither unissued support nor creation without a registry check.
    with pytest.raises(ValueError, match="look up the proposed name"):
        anchor_identity_output(context.model_copy(update={"checked_candidate_names": ()}), enriched)


@pytest.mark.parametrize("action", ["CREATE", "MATCH"])
def test_observed_uppercase_plural_wire_failure_remains_rejected(action):
    proposal = json.loads(COMPACT_IDENTITY_GUIDANCE.split("```json\n", 1)[1].split("```", 1)[0])
    proposal["action"] = action
    proposal["mentions"] = [proposal.pop("mention")]
    with pytest.raises(ValidationError) as error:
        IdentityBatchDecisions.model_validate_json(
            json.dumps({"sources": [{"source": "S1", "decisions": {"proposals": [proposal]}}]})
        )
    assert {item["type"] for item in error.value.errors()} == {
        "literal_error",
        "missing",
        "extra_forbidden",
    }


def test_delta_orders_state_before_evidence_without_repeating_unchanged_values():
    before = {"evidence": [], "objects": [], "required_state_review_entry_handles": []}
    after = {
        "evidence": [{"handle": "source", "content": "New source"}],
        "objects": [{"object": "person", "current_beliefs": [{"belief": "status"}]}],
        "required_state_review_entry_handles": ["status"],
    }
    tracker = ReconciliationDelta(before)
    delta = tracker.update(after)
    assert list(delta) == [
        "objects",
        "required_state_review_entry_handles",
        "required_state_reviews",
        "evidence",
    ]
    assert delta["required_state_reviews"] == {
        "replace": [
            {"object": "person", "belief": "status", "question": ""},
        ]
    }
    assert tracker.update(after) == {}
