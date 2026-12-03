"""Draft choices bind entries, not model-counted positions; no providers or database."""

import copy

import pytest

from fyralis.providers.state_review_session import (
    StateReviewSession,
    StateValidationFeedback,
    terminal_schema,
)
from fyralis.semantic_loop.state_change_review import apply_draft_edits, draft_edit_targets
from tests.support.providers_state_change_review import case


def proposal():
    return {
        "response": {
            "objects": [
                {
                    "object": "h_alchemy",
                    "beliefs": [
                        {
                            "stable_question": "Alchemy support",
                            "current_answer": "Partner requests testing.",
                            "basis_evidence_handles": ["h_a"],
                        },
                        {"stable_question": "Other Alchemy fact", "current_answer": "Keep A."},
                    ],
                    "remove": [],
                },
                {
                    "object": "h_bridge",
                    "beliefs": [
                        {
                            "stable_question": "Nag configuration",
                            "current_answer": "nag_interval = 600",
                        },
                        {"stable_question": "Other bridge fact", "current_answer": "Keep B."},
                    ],
                    "remove": [],
                },
            ],
            "goal_updates": [],
        },
        "identity_batch": None,
    }


def select(payload, label, *, scope="one", kind="fields", owner=None):
    choices, _ = draft_edit_targets(payload, scope)
    return next(
        c["target"]
        for c in choices
        if c["label"] == label and c["kind"] == kind and (owner is None or c.get("owner") == owner)
    )


def test_targeted_edit_survives_reordering_and_preserves_other_subject_and_siblings():
    original = proposal()
    target = select(original, "Alchemy support")
    reordered = copy.deepcopy(original)
    reordered["response"]["objects"].reverse()
    for owner in reordered["response"]["objects"]:
        owner["beliefs"].reverse()
    result = apply_draft_edits(
        reordered,
        {
            "updates": [
                {"target": target, "fields": {"current_answer": "Alchemy requested gas tokens."}}
            ]
        },
        "one",
    )
    bridge, alchemy = result["response"]["objects"]
    assert bridge == reordered["response"]["objects"][0]
    assert alchemy["beliefs"][0] == reordered["response"]["objects"][1]["beliefs"][0]
    assert alchemy["beliefs"][1]["current_answer"] == "Alchemy requested gas tokens."
    assert original == proposal()


def test_list_reconstruction_cannot_remove_unmentioned_draft_siblings():
    payload = proposal()
    owner = select(payload, "objects", owner="h_alchemy")
    with pytest.raises(ValueError, match="explicitly remove"):
        apply_draft_edits(
            payload,
            {
                "updates": [
                    {
                        "target": owner,
                        "fields": {"beliefs": [payload["response"]["objects"][0]["beliefs"][0]]},
                    }
                ]
            },
            "one",
        )
    root = select(payload, "proposal")
    with pytest.raises(ValueError, match="explicitly remove"):
        apply_draft_edits(
            payload,
            {
                "updates": [
                    {
                        "target": root,
                        "fields": {"response": {"objects": [payload["response"]["objects"][0]]}},
                    }
                ]
            },
            "one",
        )
    assert payload == proposal()


def test_container_update_cannot_silently_discard_an_addition():
    payload = proposal()
    root = select(payload, "proposal")
    collection = select(payload, "beliefs", kind="collection", owner="h_alchemy")
    with pytest.raises(ValueError, match="Cannot add inside"):
        apply_draft_edits(
            payload,
            {
                "updates": [{"target": root, "fields": {"identity_batch": None}}],
                "additions": [{"target": collection, "value": {"stable_question": "New"}}],
            },
            "one",
        )
    assert payload == proposal()


def test_update_add_and_explicit_remove_apply_to_original_identified_entries_together():
    payload = proposal()
    first = select(payload, "Alchemy support")
    second = select(payload, "Other Alchemy fact")
    collection = select(payload, "beliefs", kind="collection", owner="h_alchemy")
    new = {"stable_question": "New supported answer", "current_answer": "Added."}
    result = apply_draft_edits(
        payload,
        {
            "updates": [
                {
                    "target": first,
                    "fields": {"current_answer": "Revised.", "basis_evidence_handles": ["h_b"]},
                }
            ],
            "additions": [{"target": collection, "value": new}],
            "removals": [second],
        },
        "one",
    )
    assert result["response"]["objects"][0]["beliefs"] == [
        {
            **payload["response"]["objects"][0]["beliefs"][0],
            "current_answer": "Revised.",
            "basis_evidence_handles": ["h_b"],
        },
        new,
    ]
    assert result["response"]["objects"][1] == payload["response"]["objects"][1]
    assert payload == proposal()


def test_stale_foreign_and_owner_rebinding_fail_without_mutating_payload():
    payload = proposal()
    target = select(payload, "Alchemy support")
    changed = apply_draft_edits(
        payload, {"updates": [{"target": target, "fields": {"current_answer": "Changed."}}]}, "one"
    )
    for value, scope in [(changed, "one"), (payload, "other")]:
        with pytest.raises(ValueError, match="Unknown or stale"):
            apply_draft_edits(
                value,
                {"updates": [{"target": target, "fields": {"current_answer": "Wrong replay"}}]},
                scope,
            )
    owner = select(payload, "objects", owner="h_alchemy")
    with pytest.raises(ValueError, match="owner/identity"):
        apply_draft_edits(
            payload, {"updates": [{"target": owner, "fields": {"object": "h_bridge"}}]}, "one"
        )
    assert payload == proposal()


def test_native_session_rejects_changed_restage_then_corrects_issued_entry_and_finishes():
    request, payload = case("Before", "First answer")
    session = StateReviewSession(lambda: request)
    packet = session.stage_issued(payload)
    assert packet["settled"] and "amendment" not in packet
    read = session.read_issued({})
    assert read["edit_targets"] == packet["edit_targets"]
    assert read["submission"] == payload
    changed = copy.deepcopy(payload)
    changed["source_reviews"][0]["candidates"] = []
    refused = session.stage_issued(changed)
    assert not refused["settled"] and refused["edit_targets"]
    with pytest.raises(ValueError, match="rejected State proposal is pending"):
        session.finalize({"result": {"done": True}})
    target = next(
        c["target"] for c in refused["edit_targets"] if c.get("question") == "Current acceptance"
    )
    corrected = session.amend_issued(
        {"updates": [{"target": target, "fields": {"current_answer": "Corrected answer"}}]}
    )
    assert corrected["settled"]
    result = session.finalize({"result": {"done": True}})
    assert result["source_reviews"][0]["candidates"][0]["current_answer"] == "Corrected answer"
    assert len(result["source_reviews"][0]["candidates"]) == len(
        payload["source_reviews"][0]["candidates"]
    )


def test_pending_recovery_rebuilds_choices_and_corrects_retained_entry():
    request, payload = case("Before", "First answer")
    saved = []
    original = StateReviewSession(lambda: request, checkpoint=saved.append)
    first = original.stage_issued(payload)
    target = next(
        c["target"] for c in first["edit_targets"] if c.get("question") == "Current acceptance"
    )
    original.amend_issued(
        {"updates": [{"target": "Dforeign", "fields": {"current_answer": "Bad"}}]}
    )
    assert not saved[-1]["feedback"]["settled"]
    recovered = StateReviewSession(lambda: request, restored=saved[-1])
    view = recovered.read_issued({})
    assert target in {c["target"] for c in view["edit_targets"]}
    accepted = recovered.amend_issued(
        {"updates": [{"target": target, "fields": {"current_answer": "Recovered correction"}}]}
    )
    assert accepted["settled"]
    assert (
        recovered.finalize({"result": {"done": True}})["source_reviews"][0]["candidates"][0][
            "current_answer"
        ]
        == "Recovered correction"
    )


def test_exact_add_retry_revalidates_without_duplicating_the_new_row():
    request, payload = case("Before", "First answer")
    session = StateReviewSession(lambda: request)
    first = session.stage_issued(payload)
    source = payload["source_reviews"][0]
    collection = next(
        c["target"]
        for c in first["edit_targets"]
        if c["kind"] == "collection"
        and c["label"] == "candidates"
        and c.get("owner") == source["evidence"]
    )
    row = copy.deepcopy(source["candidates"][0])
    row.update(question="A separate source-supported question", current_answer="A second answer")
    edits = {"additions": [{"target": collection, "value": row}]}
    accepted = session.amend_issued(edits)
    assert accepted["settled"]
    retried = session.amend_issued(edits)
    assert retried["settled"] and retried["draft_digest"] == accepted["draft_digest"]
    assert len(session.finalize({"result": {"done": True}})["source_reviews"][0]["candidates"]) == 2


@pytest.mark.parametrize("require_review", [False, True])
def test_current_terminal_schema_offers_host_owned_completion_only(require_review):
    from jsonschema import ValidationError, validate

    schema = terminal_schema(
        {
            "type": "object",
            "additionalProperties": False,
            "required": ["response"],
            "properties": {"response": {"type": "object"}},
        },
        require_review=require_review,
    )
    validate({"result": {"done": True}}, schema)
    with pytest.raises(ValidationError):
        validate({"result": {"reviewed_draft": "model-copied-digest"}}, schema)
    if not require_review:
        validate({"result": {"response": {}}}, schema)


def test_current_feedback_instructions_are_projected_without_rewriting_stored_work():
    from fyralis.providers.assimilation_handles import GUIDANCE

    assert "issued edit_targets" in GUIDANCE
    assert "replacements" not in GUIDANCE
    assert '"done":true' in GUIDANCE
    request, payload = case("Before", "Authored repair_digest and path replacements quotation")
    authored = {"instructions": "Keep this authored candidate text byte-for-byte"}
    details = {
        "instructions": "Use repair_digest and path replacements",
        "issues": [{"instructions": "Copy repair_digest into replacements"}],
        "candidate": authored,
        "submission": payload,
    }
    saved = []
    session = StateReviewSession(
        lambda: request,
        checkpoint=saved.append,
        validator=lambda *_: StateValidationFeedback(("expected correction",), details=details),
    )
    rejected = session.stage_issued(payload)
    assert rejected["canonical_feedback"]["instructions"] == rejected["instructions"]
    assert rejected["canonical_feedback"]["issues"][0]["instructions"] == rejected["instructions"]
    assert rejected["canonical_feedback"]["candidate"] == authored
    assert rejected["canonical_feedback"]["submission"] == payload
    original_checkpoint = copy.deepcopy(saved[-1])
    for reader in (session, StateReviewSession(lambda: request, restored=saved[-1])):
        view = reader.read_issued({})
        assert view["feedback"]["instructions"] == view["instructions"]
        assert view["feedback"]["canonical_feedback"]["instructions"] == view["instructions"]
        assert "repair_digest" not in view["instructions"]
        assert "path replacements" not in view["instructions"]
        assert view["feedback"]["canonical_feedback"]["candidate"] == authored
        assert view["feedback"]["canonical_feedback"]["submission"] == payload
    assert saved[-1] == original_checkpoint
    assert "repair_digest" in session.read({})["feedback"]["instructions"]


def test_retirement_draft_rows_keep_siblings_and_require_identified_changes():
    payload = proposal()
    rows = [
        {
            "belief": "olste_a",
            "disposition": "no_longer_current",
            "reason": "A is no longer current.",
            "basis_evidence_handles": ["h_a"],
        },
        {
            "belief": "olste_b",
            "disposition": "no_longer_current",
            "reason": "B is no longer current.",
            "basis_evidence_handles": ["h_b"],
        },
    ]
    payload["response"]["objects"][0]["remove"] = copy.deepcopy(rows)
    owner = select(payload, "objects", owner="h_alchemy")
    with pytest.raises(ValueError, match="explicitly remove"):
        apply_draft_edits(
            payload,
            {
                "updates": [
                    {
                        "target": owner,
                        "fields": {"remove": [rows[0]]},
                    }
                ]
            },
            "one",
        )
    catalog, _ = draft_edit_targets(payload, "one")
    target = next(c["target"] for c in catalog if c.get("belief") == "olste_a")
    reordered = copy.deepcopy(payload)
    reordered["response"]["objects"][0]["remove"].reverse()
    revised = apply_draft_edits(
        reordered,
        {
            "updates": [
                {
                    "target": target,
                    "fields": {"reason": "A was explicitly withdrawn."},
                }
            ]
        },
        "one",
    )
    assert revised["response"]["objects"][0]["remove"] == [
        rows[1],
        {**rows[0], "reason": "A was explicitly withdrawn."},
    ]
    assert revised["response"]["objects"][1] == payload["response"]["objects"][1]
    catalog, _ = draft_edit_targets(revised, "one")
    changed_target = next(c["target"] for c in catalog if c.get("belief") == "olste_a")
    with pytest.raises(ValueError, match="keeps its owner/identity"):
        apply_draft_edits(
            revised,
            {
                "updates": [
                    {
                        "target": changed_target,
                        "fields": {"belief": "olste_b"},
                    }
                ]
            },
            "one",
        )
    collection = select(revised, "remove", kind="collection", owner="h_alchemy")
    added = {**rows[0], "belief": "olste_c", "reason": "C was withdrawn."}
    result = apply_draft_edits(
        revised,
        {
            "removals": [changed_target],
            "additions": [
                {
                    "target": collection,
                    "value": added,
                }
            ],
        },
        "one",
    )
    assert result["response"]["objects"][0]["remove"] == [rows[1], added]
    assert payload["response"]["objects"][0]["remove"] == rows
