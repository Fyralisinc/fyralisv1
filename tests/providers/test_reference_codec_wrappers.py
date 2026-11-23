"""Reference identities survive actual delivery wrappers; no DB or model calls."""

import copy

import pytest

from fyralis.providers.assimilation_handles import AssimilationHandles, AssimilationReferenceError
from fyralis.providers.identity_wire import ReconciliationDelta
from fyralis.providers.learning_handles import LearningHandles


def initial():
    return {
        "objects": [
            {
                "object": "h_owner",
                "current_beliefs": [
                    {
                        "belief": "olste_old",
                        "stable_question": "Old question?",
                        "statement": "Old answer",
                    },
                ],
            }
        ],
        "required_state_review_entry_handles": [],
        "company_state_fallback_handle": "h_company_old",
        "retained_state_entry_handles": ["olste_old"],
        "evidence": [{"handle": "h_source", "content": "Literal h_source olste_new R1"}],
    }


def current():
    value = initial()
    value["objects"][0]["current_beliefs"] = [
        {"belief": "olste_new", "stable_question": "New question?", "statement": "New answer"},
        {
            "belief": "olste_other",
            "stable_question": "Other question?",
            "statement": "Other answer",
        },
    ]
    value["required_state_review_entry_handles"] = ["olste_new"]
    value["company_state_fallback_handle"] = "h_company_new"
    value["retained_state_entry_handles"] = ["olste_new", "olste_other"]
    return value


@pytest.mark.parametrize("prefix", [0, 100])
def test_required_review_replace_uses_the_belief_choice_across_double_canonical_issuance(prefix):
    refs = AssimilationHandles()
    refs.issue({"issued_references": [f"h_prefix_{i}" for i in range(prefix)]})
    old = initial()
    refs.issue(old)
    delta = ReconciliationDelta(old).update(current())
    untouched = copy.deepcopy(delta)
    first = refs.issue(delta)
    body = first["objects"]["upsert"][0]["current_beliefs"]["upsert"][0]["belief"]
    assert first["required_state_review_entry_handles"]["replace"] == [body]
    assert refs.decode({"belief": body}) == {"belief": "olste_new"}
    second = refs.issue({"context_delta": delta})
    assert second["context_delta"] == first
    assert refs.decode(second) == {"context_delta": delta}
    assert delta == untouched


def test_scalar_replace_keyed_remove_upsert_order_and_restore_preserve_exact_identity():
    refs = AssimilationHandles()
    before = initial()
    initial_view = refs.issue(before)
    delta = ReconciliationDelta(before).update(current())
    view = refs.issue(delta)
    assert view["company_state_fallback_handle"]["replace"].startswith("R")
    beliefs = view["objects"]["upsert"][0]["current_beliefs"]
    assert beliefs["remove"] == [initial_view["objects"][0]["current_beliefs"][0]["belief"]]
    assert beliefs["order"] == [row["belief"] for row in beliefs["upsert"]]
    assert refs.decode(view) == delta
    restored = AssimilationHandles()
    restored.issue({"evidence": "h_different_prefix"})
    full = restored.issue(current())
    assert restored.decode(full) == current()
    assert full["required_state_review_entry_handles"] == [
        full["objects"][0]["current_beliefs"][0]["belief"]
    ]
    assert refs.decode(refs.issue(current())) == restored.decode(full)
    restore_delta = ReconciliationDelta({}).update(current())
    restore_view = restored.issue(restore_delta)
    assert restore_view["required_state_review_entry_handles"]["replace"] == [
        restore_view["objects"]["replace"][0]["current_beliefs"][0]["belief"]
    ]
    assert restored.decode(restore_view) == restore_delta


@pytest.mark.parametrize(
    "field,canonical",
    [
        ("required_state_review_entry_handles", ["olste_new"]),
        ("retained_state_entry_handles", ["olste_new"]),
        ("company_state_fallback_handle", "h_company"),
        ("focus_objects", ["h_owner"]),
        ("text_from_evidence", "h_source"),
        ("current_answer_from_belief", "olste_new"),
    ],
)
def test_reference_replace_rejects_raw_and_unknown_and_accepts_issued_correction(field, canonical):
    refs = AssimilationHandles()
    issued = refs.issue({field: canonical})[field]
    bad = {field: {"replace": canonical}}
    with pytest.raises(AssimilationReferenceError) as error:
        refs.decode(bad)
    assert error.value.feedback["code"] == "unissued_reference"
    expected_path = f"/{field}/replace" + ("/0" if isinstance(canonical, list) else "")
    assert error.value.feedback["path"] == expected_path
    unknown = ["R99999"] if isinstance(canonical, list) else "R99999"
    with pytest.raises(AssimilationReferenceError):
        refs.decode({field: {"replace": unknown}})
    assert refs.decode({field: {"replace": issued}}) == bad


def test_feedback_does_not_issue_rejected_wrappers_and_never_rewrites_authored_nested_prose():
    refs = AssimilationHandles()
    issued = refs.issue({"belief": "olste_known"})["belief"]
    authored = {
        "content": "Literal olste_known R1",
        "quote": "olste_known",
        "reason": "Literal h_owner",
        "current_answer": "olste_known",
        "replace": "olste_known",
    }
    feedback = {
        "canonical_feedback": {
            "required_state_review_entry_handles": {"replace": ["olste_known", "olste_rejected"]},
        },
        "candidate": authored,
    }
    shown = refs.feedback(feedback)
    assert shown["canonical_feedback"]["required_state_review_entry_handles"]["replace"] == [
        issued,
        "olste_rejected",
    ]
    assert shown["candidate"] == authored
    assert refs.issue({"belief": "olste_later"})["belief"] == "R2"
    with pytest.raises(AssimilationReferenceError):
        refs.decode({"belief": "olste_rejected"})
    assert refs.issue({"content": {"replace": "olste_known"}}) == {
        "content": {"replace": "olste_known"},
    }


def test_an_unissued_choice_from_another_conversation_cannot_enter_a_reference_wrapper():
    current_refs, foreign_refs = AssimilationHandles(), AssimilationHandles()
    current_choice = current_refs.issue({"belief": "olste_current"})["belief"]
    foreign_refs.issue({"belief": "olste_foreign_prefix"})
    foreign_choice = foreign_refs.issue({"belief": "olste_foreign"})["belief"]
    with pytest.raises(AssimilationReferenceError):
        current_refs.decode({"required_state_review_entry_handles": {"replace": [foreign_choice]}})
    assert current_refs.decode(
        {"required_state_review_entry_handles": {"replace": [current_choice]}}
    ) == {
        "required_state_review_entry_handles": {"replace": ["olste_current"]},
    }


@pytest.mark.parametrize("key", ["value", "replacement", "current"])
def test_historical_reference_path_decoders_and_prose_are_preserved(key):
    refs = AssimilationHandles()
    refs.issue({"object": "h_owner", "evidence": "h_source"})
    canonical = {"path": "/response/objects/0/beliefs/0/basis_evidence_handles", key: ["h_source"]}
    assert refs.decode(refs.display(canonical)) == canonical
    prose = {
        "path": "/response/objects/0/beliefs/0/current_answer",
        key: "Literal h_owner R1 h_source",
    }
    assert refs.decode(refs.issue(prose)) == prose


def test_goal_only_compatibility_and_independent_learning_types_keep_existing_contracts():
    goal = "goal:0123456789abcdef01234567"
    refs = AssimilationHandles(goal_only=True)
    view = refs.issue({"goals": {"replace": [{"handle": goal, "basis_evidence": ["h_source"]}]}})
    assert view["goals"]["replace"][0] == {"handle": "R1", "basis_evidence": ["h_source"]}
    assert refs.decode(view)["goals"]["replace"][0]["handle"] == goal
    assert refs.decode({"goal": goal}) == {"goal": goal}  # Retained callback compatibility.
    with pytest.raises(AssimilationReferenceError):
        refs.decode({"goals": {"replace": [{"handle": "R999"}]}})
    learning = LearningHandles()
    canonical = {
        "entry_id": "same",
        "entry_version_id": "same",
        "object_id": "same",
        "quote": "same S1 O1 E1",
    }
    typed = learning.issue(canonical)
    assert (typed["entry_id"], typed["entry_version_id"], typed["object_id"]) == ("E1", "S1", "O1")
    assert learning.decode(typed) == canonical
    with pytest.raises(ValueError, match="Unknown S"):
        learning.decode({"entry_version_id": typed["entry_id"]})


def test_current_draft_add_update_and_explicit_removal_keep_choices_and_reference_fields_separate():
    refs = AssimilationHandles()
    refs.issue({"object": "h_owner", "evidence": "h_source", "belief": "olste_existing"})
    canonical = {
        "amendment": {
            "updates": [
                {
                    "target": "Dupdate",
                    "fields": {
                        "basis_evidence_handles": ["h_source"],
                        "current_answer": "Literal h_source R2",
                    },
                }
            ],
            "additions": [
                {
                    "target": "Dcollection",
                    "value": {
                        "object": "h_owner",
                        "beliefs": [],
                        "remove": [
                            {"belief": "olste_existing", "reason": "Literal olste_existing"}
                        ],
                    },
                }
            ],
            "removals": ["Dremove"],
        }
    }
    shown = refs.display(canonical)
    assert refs.decode(shown) == canonical
    assert shown["amendment"]["updates"][0]["target"] == "Dupdate"
    assert shown["amendment"]["updates"][0]["fields"]["current_answer"] == "Literal h_source R2"
    assert shown["amendment"]["removals"] == ["Dremove"]
    value = shown["amendment"]["additions"][0]["value"]
    assert value["object"] == "R1" and value["remove"][0]["belief"] == "R3"
    assert value["remove"][0]["reason"] == "Literal olste_existing"
    with pytest.raises(AssimilationReferenceError):
        refs.decode(
            {
                "amendment": {
                    "additions": [
                        {
                            "target": "Dcollection",
                            "value": {
                                "object": "h_owner",
                            },
                        }
                    ]
                }
            }
        )
