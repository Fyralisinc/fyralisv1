"""Source-first wire controls; scripted proposals do not prove model discovery recall."""

import copy
import json
from pathlib import Path

import jsonschema
import pytest

from fyralis.providers import question_review
from fyralis.providers.codex_cli import (
    _belief_reconciliation_output_schema,
    _parse_belief_reconciliation_response,
)
from fyralis.providers.identity_batch import joint_identity_schema
from fyralis.semantic_loop import BeliefReconciliationRequest, reconciliation_request
from fyralis.semantic_loop.belief_reconciliation import compile_reconciliation
from tests.providers.test_native_belief_search import native_turn
from tests.providers.test_shared_identity_core import final


def reviewed_fixture(payload, triggers):
    """Encode already-scripted test intentions in the new wire format, never used at runtime."""
    result = copy.deepcopy(payload)
    reviews = {
        h: {
            "evidence": h,
            "existing_answer_comparison": "Compare existing answers before the scripted changes.",
            "candidates": [],
            "no_additional_changes_reason": "Existing decisions cover this fixture source.",
        }
        for h in triggers
    }
    for obj in result["response"]["objects"]:
        new = [b for b in obj["beliefs"] if b["belief"] is None or b["current_answer"] is not None]
        obj["beliefs"] = [b for b in obj["beliefs"] if b not in new]
        for belief in new:
            source = next(
                (h for h in triggers if h in belief["basis_evidence_handles"]), triggers[0]
            )
            reviews[source]["no_additional_changes_reason"] = None
            reviews[source]["candidates"].append(
                {
                    "belief": belief["belief"],
                    "inherit_prior_support": belief.get(
                        "inherit_prior_support", belief.get("retains_existing_meaning")
                    ),
                    "question": belief["stable_question"],
                    "disposition": "state",
                    "object": obj["object"],
                    "current_answer": belief["current_answer"],
                    "admission_path": belief["admission_path"],
                    "consequence": belief["consequence"],
                    "reason": None,
                    "basis_evidence_handles": belief["basis_evidence_handles"],
                }
            )
    result["response"]["objects"] = [
        o for o in result["response"]["objects"] if o["beliefs"] or o["remove"]
    ]
    result["source_reviews"] = list(reviews.values())
    return result


def fixture():
    turn = native_turn()
    req = reconciliation_request(turn)
    payload = final(req.objects[0].object.token)
    payload["identity_batch"] = None
    payload["response"].pop("investigation_assessment")
    belief = payload["response"]["objects"][0]["beliefs"][0]
    belief["basis_evidence_handles"] = [req.trigger_evidence_handles[0].token]
    return req, reviewed_fixture(payload, [req.trigger_evidence_handles[0].token])


@pytest.mark.parametrize("scope", ["direct", "affected_existing"])
def test_reviewed_state_compiles_once_without_repeating_the_answer(scope):
    req, payload = fixture()
    req = req.model_copy(
        update={"objects": tuple(o.model_copy(update={"write_scope": scope}) for o in req.objects)}
    )
    original = copy.deepcopy(payload)
    candidate = payload["source_reviews"][0]["candidates"][0]
    assert not payload["response"]["objects"]
    jsonschema.validate(
        payload,
        question_review.schema(
            joint_identity_schema(_belief_reconciliation_output_schema(req, dynamic_identity=True)),
            req,
        ),
    )
    normalized = question_review.normalize(payload, req)
    assert payload == original
    parsed = _parse_belief_reconciliation_response(
        req, json.dumps({"response": normalized["response"]}).encode()
    )
    compiled = compile_reconciliation(req, parsed)
    assert len(compiled.calls[0].add) == 1
    assert compiled.calls[0].add[0].statement == candidate["current_answer"]
    assert "source_reviews" not in normalized


@pytest.mark.parametrize("mode", ["duplicate", "missing", "foreign", "unexplained"])
def test_source_consideration_cannot_be_silently_omitted(mode):
    req, payload = fixture()
    if mode == "duplicate":
        payload["source_reviews"] *= 2
    elif mode == "missing":
        payload["source_reviews"] = []
    elif mode == "foreign":
        payload["source_reviews"][0]["evidence"] = "h_foreign"
    else:
        payload["source_reviews"][0]["candidates"] = []
    with pytest.raises(ValueError):
        question_review.normalize(payload, req)


@pytest.mark.parametrize(
    "reason",
    [
        "Routine reporter acknowledgement introduces no durable question.",
        "The existing question already records this same scoped assignment.",
        "The pronoun does not establish a new responsibility for any identifiable person.",
    ],
)
def test_evidence_only_review_neither_invents_state_nor_forces_creation(reason):
    req, payload = fixture()
    candidate = payload["source_reviews"][0]["candidates"][0]
    candidate.update(
        disposition="evidence_only",
        object=None,
        current_answer=None,
        admission_path=None,
        consequence=None,
        reason=reason,
    )
    payload["response"]["no_change_evidence_handles"] = [req.trigger_evidence_handles[0].token]
    normalized = question_review.normalize(payload, req)
    parsed = _parse_belief_reconciliation_response(
        req, json.dumps({"response": normalized["response"]}).encode()
    )
    compiled = compile_reconciliation(req, parsed)
    assert not normalized["response"]["objects"]
    assert len(compiled.calls) == 1 and compiled.calls[0].tool == "no_change"


def test_empty_review_has_explicit_reason_without_fabricating_candidates():
    req, payload = fixture()
    payload["source_reviews"][0].update(
        candidates=[], no_additional_changes_reason="Only a duplicate acknowledgement."
    )
    assert question_review.normalize(payload, req)["response"]["objects"] == []


@pytest.mark.parametrize("bad", ["missing_trigger", "foreign", "duplicate"])
def test_candidate_citations_remain_source_grounded(bad):
    req, payload = fixture()
    candidate = payload["source_reviews"][0]["candidates"][0]
    trigger = req.trigger_evidence_handles[0].token
    candidate["basis_evidence_handles"] = {
        "missing_trigger": ["h_other"],
        "foreign": [trigger, "h_other"],
        "duplicate": [trigger, trigger],
    }[bad]
    with pytest.raises(ValueError, match="candidate basis"):
        question_review.normalize(payload, req)


def test_new_questions_have_one_wire_path_and_ordinary_schema_is_preserved():
    req, payload = fixture()
    base = joint_identity_schema(_belief_reconciliation_output_schema(req, dynamic_identity=True))
    before = copy.deepcopy(base)
    updated = question_review.schema(base, req)
    assert base == before and next(iter(updated["properties"])) == "response"
    ordinary = question_review.normalize(payload, req)
    jsonschema.validate(ordinary, base)
    ordinary["source_reviews"] = payload["source_reviews"]
    with pytest.raises(ValueError, match="new State questions and changed answers belong"):
        question_review.normalize(ordinary, req)


def test_invented_owner_still_fails_ordinary_parser():
    req, payload = fixture()
    payload["source_reviews"][0]["candidates"][0]["object"] = "h_invented"
    normalized = question_review.normalize(payload, req)
    with pytest.raises(ValueError, match="unissued opaque handle"):
        _parse_belief_reconciliation_response(
            req, json.dumps({"response": normalized["response"]}).encode()
        )


def test_n003_independent_assignments_and_leave_compile_without_fusion_or_loss():
    # Frozen real N003 text/catalogue, reduced to six writable owners and no prior State.
    # Deliberately scripted semantic proposals: this proves transport/admission, not model recall.
    req = BeliefReconciliationRequest.model_validate_json(
        (Path(__file__).parent / "fixtures/question_review/n003-request.json").read_text()
    )
    owners = {o.canonical_name: o.object.token for o in req.objects}
    h = req.trigger_evidence_handles[0].token
    meanings = [
        (
            "Relay",
            "Who handles Relay's SDK work?",
            "The July allocation assigns Alex Morgan to Relay's SDK work.",
        ),
        (
            "Relay",
            "Who handles Relay's examples?",
            "The July allocation assigns Bea Collins to Relay's examples.",
        ),
        (
            "Relay",
            "Who handles Relay's customer check?",
            "The July allocation assigns Grace Liu to Relay's customer check.",
        ),
        (
            "Loom",
            "Who handles Loom engine integration?",
            "The July allocation assigns Luis Ortega to Loom engine integration.",
        ),
        (
            "Lens",
            "Who handles Lens capture manifests?",
            "The July allocation assigns Mei Tan to Lens capture manifests.",
        ),
        (
            "Quarry",
            "Who drives Quarry?",
            "The July allocation assigns Evan Brooks to drive Quarry.",
        ),
        (
            "Cedar",
            "Who is assigned to Cedar?",
            "The July allocation assigns Ilya Sokolov to Cedar.",
        ),
        (
            "Cedar",
            "Is Cedar on Harbor's release checklist?",
            "The July allocation excludes Cedar from Harbor's release checklist.",
        ),
        (
            "Alex Chen",
            "What leave is planned for Alex Chen?",
            "Alex Chen plans leave August 10-21; coverage will be named closer to the date.",
        ),
    ]
    payload = {
        "identity_batch": None,
        "source_reviews": [
            {
                "evidence": h,
                "existing_answer_comparison": "No prior State in this fixture.",
                "no_additional_changes_reason": None,
                "candidates": [
                    {
                        "belief": None,
                        "inherit_prior_support": False,
                        "question": question,
                        "disposition": "state",
                        "object": owners[owner],
                        "current_answer": answer,
                        "admission_path": "direct_durable",
                        "consequence": (
                            "The allocation governs planned responsibility or availability."
                        ),
                        "reason": None,
                        "basis_evidence_handles": [h],
                    }
                    for owner, question, answer in meanings
                ],
            }
        ],
        "response": {
            "kind": "finalize",
            "objects": [],
            "open_investigations": [],
            "investigation_decisions": [],
            "no_change_evidence_handles": [],
        },
    }
    jsonschema.validate(
        payload,
        question_review.schema(
            joint_identity_schema(_belief_reconciliation_output_schema(req, dynamic_identity=True)),
            req,
        ),
    )
    normalized = question_review.normalize(payload, req)
    parsed = _parse_belief_reconciliation_response(
        req, json.dumps({"response": normalized["response"]}).encode()
    )
    compiled = compile_reconciliation(req, parsed)
    additions = [(c.object.token, a.dimension, a.statement) for c in compiled.calls for a in c.add]
    assert set(additions) == {(owners[o], q, a) for o, q, a in meanings}
    assert len(additions) == 9


@pytest.mark.parametrize(
    "change",
    [
        {"disposition": "evidence_only"},
        {"current_answer": None},
        {"admission_path": None},
    ],
)
def test_candidate_disposition_cannot_contradict_its_state_fields(change):
    req, payload = fixture()
    payload["source_reviews"][0]["candidates"][0].update(change)
    with pytest.raises(ValueError):
        question_review.normalize(payload, req)


def test_review_compiles_operation_despite_redundant_no_change_label():
    req, payload = fixture()
    payload["response"]["no_change_evidence_handles"] = [req.trigger_evidence_handles[0].token]
    normalized = question_review.normalize(payload, req)
    parsed = _parse_belief_reconciliation_response(
        req, json.dumps({"response": normalized["response"]}).encode()
    )
    compiled = compile_reconciliation(req, parsed)
    assert any(call.tool == "update_object_state" for call in compiled.calls)


def test_shared_policy_reconciles_existing_questions_before_new_owner_proposals():
    req, _ = fixture()
    schema = question_review.schema(
        joint_identity_schema(_belief_reconciliation_output_schema(req, dynamic_identity=True)), req
    )
    fields = list(schema["properties"])
    assert fields.index("response") < fields.index("source_reviews")
    assert "Before revisiting issued State" not in question_review.GUIDANCE
    assert "across the relevant" in question_review.GUIDANCE
    assert "Omit unrelated entries" in question_review.GUIDANCE
    assert "current assignment/status answer" in question_review.GUIDANCE


def test_compact_reconciliation_retains_author_identity_with_state_first():
    from fyralis.providers.codex_cli import _belief_reconciliation_payload

    req, _ = fixture()
    author = req.object_catalog[0].object
    req = req.model_copy(
        update={
            "evidence": (
                req.evidence[0].model_copy(update={"author_object_handle": author}),
                *req.evidence[1:],
            )
        }
    )
    payload = _belief_reconciliation_payload(req)
    assert next(iter(payload)) == "objects"
    assert payload["evidence"][0]["author_object_handle"] == author.token


def test_source_review_can_target_existing_question_without_separate_object_decision():
    req, payload = fixture()
    candidate = payload["source_reviews"][0]["candidates"][0]
    candidate.update(belief="olste_existing", question=None, inherit_prior_support=True)
    normalized = question_review.normalize(payload, req)
    belief = normalized["response"]["objects"][0]["beliefs"][0]
    assert belief["belief"] == "olste_existing"
    assert belief["stable_question"] is None
    assert belief["inherit_prior_support"] is True
    assert candidate["current_answer"] == belief["current_answer"]


@pytest.mark.parametrize("target", ["olste_invented", "h_object_1"])
def test_review_target_must_be_an_issued_existing_entry(target):
    req, payload = fixture()
    payload["source_reviews"][0]["candidates"][0].update(
        belief=target, question=None, inherit_prior_support=True
    )
    normalized = question_review.normalize(payload, req)
    with pytest.raises(ValueError):
        _parse_belief_reconciliation_response(
            req, json.dumps({"response": normalized["response"]}).encode()
        )


def test_shared_schema_does_not_leave_a_second_changed_answer_route():
    req, payload = fixture()
    payload["source_reviews"][0]["candidates"][0].update(
        belief="olste_existing", question=None, inherit_prior_support=True
    )
    schema = question_review.schema(
        joint_identity_schema(_belief_reconciliation_output_schema(req, dynamic_identity=True)), req
    )
    jsonschema.validate(payload, schema)
    expanded = question_review.normalize(payload, req)
    expanded["source_reviews"] = payload["source_reviews"]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(expanded, schema)
    with pytest.raises(ValueError, match="changed answers belong"):
        question_review.normalize(expanded, req)


@pytest.mark.parametrize(
    "change",
    [
        {"belief": None, "question": None},
        {"belief": None, "inherit_prior_support": True},
        {"belief": "olste_existing", "question": "A different question"},
    ],
)
def test_new_and_existing_target_shapes_cannot_be_mixed(change):
    req, payload = fixture()
    payload["source_reviews"][0]["candidates"][0].update(change)
    with pytest.raises(ValueError):
        question_review.normalize(payload, req)


def test_explanatory_state_reason_is_not_a_publication_blocker():
    req, payload = fixture()
    candidate = payload["source_reviews"][0]["candidates"][0]
    candidate["reason"] = "The source directly establishes the milestone."
    schema = question_review.schema(
        joint_identity_schema(_belief_reconciliation_output_schema(req, dynamic_identity=True)), req
    )
    jsonschema.validate(payload, schema)
    normalized = question_review.normalize(payload, req)
    assert "reason" not in normalized["response"]["objects"][0]["beliefs"][0]
    assert (
        normalized["response"]["objects"][0]["beliefs"][0]["current_answer"]
        == candidate["current_answer"]
    )


def test_comparison_prose_is_not_an_executable_target_list():
    req, payload = fixture()
    row = payload["source_reviews"][0]
    row["existing_answer_comparison"] = "The source changes an existing answer."
    row["candidates"][0].update(belief="olste_existing", question=None)
    normalized = question_review.normalize(payload, req)
    assert normalized["response"]["objects"][0]["beliefs"][0]["belief"] == "olste_existing"
    assert "existing_answer_comparison" not in json.dumps(normalized)


def test_comparison_requires_explanation_not_an_all_entry_keep_checklist():
    req, payload = fixture()
    row = payload["source_reviews"][0]
    row["existing_answer_comparison"] = None
    with pytest.raises(ValueError):
        question_review.normalize(payload, req)
    row["existing_answer_comparison"] = "This source introduces a different milestone."
    assert question_review.normalize(payload, req)["response"]["objects"]


@pytest.mark.parametrize(
    "change",
    [
        {"object": None},
        {"current_answer": None},
        {"consequence": None},
        {"admission_path": None},
        {"belief": None, "question": None},
        {"belief": None, "inherit_prior_support": True},
        {"belief": "olste_existing", "question": "New question"},
    ],
)
def test_candidate_conditional_schema_agrees_with_python_validation(change):
    req, payload = fixture()
    payload["source_reviews"][0]["candidates"][0].update(change)
    schema = question_review.schema(
        joint_identity_schema(_belief_reconciliation_output_schema(req, dynamic_identity=True)), req
    )
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(payload, schema)
    with pytest.raises(ValueError):
        question_review.normalize(payload, req)


def test_all_six_recorded_state_reason_candidates_pass_without_rewriting_them():
    req, _ = fixture()
    raw = json.loads(
        (Path(__file__).parent / "fixtures/question_review/rejected-state-reasons.json").read_text()
    )
    schema = question_review.schema(
        joint_identity_schema(_belief_reconciliation_output_schema(req, dynamic_identity=True)), req
    )["$defs"]["_QuestionCandidate"]
    assert len(raw) == 6
    for candidate in raw:
        assert candidate["reason"] is not None
        live = {
            ("inherit_prior_support" if k == "retains_existing_meaning" else k): v
            for k, v in candidate.items()
        }
        jsonschema.validate(live, schema)
        checked = question_review._QuestionCandidate.model_validate_json(json.dumps(candidate))
        assert checked.model_dump(mode="json") == candidate


def test_corroborating_sources_share_one_update_without_duplicate_accounting():
    from fyralis.foundation import HandleKind, RunHandle

    req, payload = fixture()
    trigger = req.trigger_evidence_handles[0]
    second = RunHandle(kind=HandleKind.EVIDENCE, token="h_second")
    req = req.model_copy(
        update={
            "trigger_evidence_handles": (trigger, second),
            "evidence": (*req.evidence, req.evidence[0].model_copy(update={"handle": second})),
        }
    )
    row = payload["source_reviews"][0]
    row["candidates"][0].update(
        belief="olste_existing", question=None, basis_evidence_handles=[trigger.token, second.token]
    )
    payload["source_reviews"].append(
        {
            "evidence": second.token,
            "existing_answer_comparison": "This source corroborates the combined change.",
            "candidates": [],
            "no_additional_changes_reason": "Combined into the first source candidate.",
        }
    )
    normalized = question_review.normalize(payload, req)
    assert len(normalized["response"]["objects"][0]["beliefs"]) == 1
    payload["source_reviews"][0]["candidates"][0]["basis_evidence_handles"] = [trigger.token]
    result = question_review.normalize(payload, req)
    assert len(result["response"]["objects"][0]["beliefs"]) == 1


def test_source_comparison_is_ordered_before_proposals_and_null_explanation_is_schema_invalid():
    req, payload = fixture()
    schema = question_review.schema(
        joint_identity_schema(_belief_reconciliation_output_schema(req, dynamic_identity=True)), req
    )
    for variant in schema["$defs"]["_SourceQuestionReview"]["anyOf"]:
        fields = list(variant["properties"])
        assert fields.index("existing_answer_comparison") < fields.index("candidates")
    payload["source_reviews"][0]["existing_answer_comparison"] = None
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(payload, schema)


def test_exact_rook_proposals_survive_without_duplicate_comparison_lists():
    from fyralis.foundation import HandleKind, RunHandle
    from fyralis.semantic_loop import SemanticToolName

    captured = json.loads(
        (
            Path(__file__).parent / "fixtures/question_review/rook-comparison-mismatch.json"
        ).read_text()
    )
    original = captured["payload"]
    payload = copy.deepcopy(original)
    # Explicit offline wire migration only. Preserve the failed response as evidence;
    # runtime has no legacy dual-read contract. All executable proposal fields stay exact.
    for row in payload["source_reviews"]:
        row.pop("existing_answer_updates")
        reason = row.pop("existing_answers_unchanged_reason")
        row["existing_answer_comparison"] = reason or "Existing changes are proposed below."
        for candidate in row["candidates"]:
            candidate["inherit_prior_support"] = candidate.pop("retains_existing_meaning")
    for opening in payload["response"].get("open_investigations", []):
        opening.update(
            reviewed_investigation_ids=[], novelty_reason=None, reuse_investigation_id=None
        )
    req, _ = fixture()
    req = req.model_copy(
        update={
            "allowed_tools": tuple(SemanticToolName(t) for t in captured["allowed_tools"]),
            "trigger_evidence_handles": tuple(
                RunHandle(kind=HandleKind.EVIDENCE, token=h)
                for h in captured["trigger_evidence_handles"]
            ),
            "evidence": tuple(
                req.evidence[0].model_copy(
                    update={"handle": RunHandle(kind=HandleKind.EVIDENCE, token=h)}
                )
                for h in captured["visible_evidence_handles"]
            ),
        }
    )
    jsonschema.validate(
        payload,
        question_review.schema(
            joint_identity_schema(_belief_reconciliation_output_schema(req, dynamic_identity=True)),
            req,
        ),
    )
    normalized = question_review.normalize(payload, req)
    actual = [b for o in normalized["response"]["objects"] for b in o["beliefs"]]
    candidates = [
        c
        for r in original["source_reviews"]
        for c in r["candidates"]
        if c["disposition"] == "state"
    ]
    assert len(actual) == len(candidates)
    for c in candidates:
        match = [
            b
            for b in actual
            if b["belief"] == c["belief"] and b["stable_question"] == c["question"]
        ]
        assert len(match) == 1
        assert match[0]["current_answer"] == c["current_answer"]
        assert match[0]["basis_evidence_handles"] == c["basis_evidence_handles"]
    assert {
        "olste_80289d9d6bb04b096eac6cd02433cfff",  # Priya
        "olste_130e5a433c69ab7dffcee3c1cc4dfd2f",  # Hana
        "olste_b7ad730749fa8e319bd7e0a3958ec78d",  # Anchor
    } <= {b["belief"] for b in actual}
    assert captured["payload"] == original


def test_comparison_cannot_substitute_for_missing_executable_update():
    req, payload = fixture()
    row = payload["source_reviews"][0]
    row["existing_answer_comparison"] = "Update olste_missing to Done."
    row["candidates"] = []
    # A comparison cannot fabricate an answer. Unexplained omission still fails.
    with pytest.raises(ValueError, match="no change candidates requires an explanation"):
        question_review.normalize(payload, req)
    row["no_additional_changes_reason"] = (
        "The identity is unresolved; no grounded update is proposed."
    )
    assert question_review.normalize(payload, req)["response"]["objects"] == []
    # A claimed State update with no answer remains malformed, regardless of comparison prose.
    req, payload = fixture()
    payload["source_reviews"][0]["candidates"][0]["current_answer"] = None
    with pytest.raises(ValueError, match="state candidate requires"):
        question_review.normalize(payload, req)


def test_current_schema_has_no_duplicate_update_list_or_legacy_wire_path():
    req, payload = fixture()
    schema = question_review.schema(
        joint_identity_schema(_belief_reconciliation_output_schema(req, dynamic_identity=True)), req
    )
    jsonschema.validate(payload, schema)
    assert "existing_answer_updates" not in json.dumps(schema)
    assert "existing_answers_unchanged_reason" not in json.dumps(schema)
    payload["source_reviews"][0]["existing_answer_updates"] = []
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(payload, schema)
    with pytest.raises(ValueError):
        question_review.normalize(payload, req)


def test_unissued_owner_recovers_only_from_exact_existing_entry():
    from fyralis.semantic_loop.belief_reconciliation import ReconciliationBeliefContext
    from fyralis.semantic_loop.object_states import (
        ObjectLocalStateEntryHandle,
        ObjectLocalStateLifecycle,
    )

    req, payload = fixture()
    owner = req.objects[0]
    entry = ReconciliationBeliefContext(
        belief=ObjectLocalStateEntryHandle(token="entry-exact"),
        topic="Current status",
        lifecycle=ObjectLocalStateLifecycle.CONTINUOUS,
        statement="Queued.",
    )
    req = req.model_copy(update={"objects": (owner.model_copy(update={"beliefs": (entry,)}),)})
    candidate = payload["source_reviews"][0]["candidates"][0]
    candidate.update(belief=entry.belief.token, question=None, object="unissued-typo")
    normalized = question_review.normalize(payload, req)
    assert normalized["response"]["objects"][0]["object"] == owner.object.token
    assert candidate["object"] == "unissued-typo"  # original response remains unchanged
    candidate["belief"] = None
    candidate["question"] = "New question"
    normalized = question_review.normalize(payload, req)
    assert normalized["response"]["objects"][0]["object"] == "unissued-typo"
    with pytest.raises(ValueError, match="unissued opaque handle"):
        _parse_belief_reconciliation_response(
            req, json.dumps({"response": normalized["response"]}).encode()
        )

    from fyralis.foundation import HandleKind, RunHandle

    other = owner.model_copy(
        update={"object": RunHandle(kind=HandleKind.OBJECT, token="other-issued"), "beliefs": ()}
    )
    req = req.model_copy(update={"objects": (*req.objects, other)})
    candidate.update(belief=entry.belief.token, question=None, object=other.object.token)
    normalized = question_review.normalize(payload, req)
    assert normalized["response"]["objects"][0]["object"] == other.object.token
    with pytest.raises(ValueError, match="moved to another Object"):
        _parse_belief_reconciliation_response(
            req, json.dumps({"response": normalized["response"]}).encode()
        )


def test_candidate_schema_reserves_host_qualification_prefix():
    from fyralis.semantic_loop.object_states import MAX_OBJECT_STATE_ENTRY_CHARACTERS

    req, _ = fixture()
    result = question_review.schema(
        joint_identity_schema(_belief_reconciliation_output_schema(req)), req
    )
    for variant in result["$defs"]["_QuestionCandidate"]["anyOf"]:
        field = variant["properties"]["current_answer"]
        if field["type"] == "string":
            assert (
                field["maxLength"] + len("Qualified synthesis: ")
                <= MAX_OBJECT_STATE_ENTRY_CHARACTERS
            )
