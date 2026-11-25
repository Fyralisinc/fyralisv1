"""The initial draft uses the same references as canonical identity conversion."""

import copy
import json
from types import SimpleNamespace

import pytest

from fyralis.app.shared_identity_batch import _BatchSession
from fyralis.providers import IdentityWireBatchDecisions, validate_known_state
from fyralis.providers.source_passages import issue_passages
from fyralis.semantic_loop import reconciliation_request
from tests.providers.test_common_sibling_prechecks import joint_local_case


@pytest.mark.parametrize("local_id", ["N1", "S1/N1"])
def test_precheck_and_canonical_converter_agree_on_creation_reference(local_id):
    turn, payload, _ = joint_local_case()
    request = reconciliation_request(turn, identity_pending=True)
    original_request = request.model_dump_json()
    creation = payload["identity_batch"]["sources"][0]["decisions"]["proposals"][0]
    creation["local_id"] = local_id
    original = copy.deepcopy(payload)
    content = "New project is an enduring recovery project."
    passages = issue_passages("S1", content)
    session = SimpleNamespace(
        refs={"S1": "source"},
        tenant="tenant",
        principal=None,
        app=SimpleNamespace(
            evidence=SimpleNamespace(
                get=lambda *args: SimpleNamespace(candidate=SimpleNamespace(content=content)),
            )
        ),
        candidate_selectors={"S1": {}},
        issued_passages={"S1": {p.handle: p for p in passages}},
    )
    session._locate_wire_mention = lambda *args: _BatchSession._locate_wire_mention(session, *args)
    converted, _ = _BatchSession._convert_wire(
        session,
        IdentityWireBatchDecisions.model_validate_json(json.dumps(payload["identity_batch"])),
    )
    assert converted.sources[0].decisions.proposals[0].local_id == "N1"
    assert validate_known_state(payload, request) == payload
    assert payload == original and request.model_dump_json() == original_request


@pytest.mark.parametrize("local_id", ["S2/N1", "S1/S1/N1"])
def test_precheck_rejects_cross_source_and_double_qualified_creations(local_id):
    turn, payload, _ = joint_local_case()
    payload["identity_batch"]["sources"][0]["decisions"]["proposals"][0]["local_id"] = local_id
    with pytest.raises(ValueError, match="belong to its source"):
        validate_known_state(payload, reconciliation_request(turn, identity_pending=True))


def test_first_joint_creation_keeps_capability_and_correction_scope_checks():
    from fyralis.semantic_loop import RunCapability, SemanticPhase, SemanticToolName

    turn, payload, _ = joint_local_case()
    turn = turn.model_copy(
        update={
            "object_state_target_handles": (),
            "required_state_review_entry_handles": (),
            "allowed_tools": tuple(
                t for t in turn.allowed_tools if t != SemanticToolName.UPDATE_OBJECT_STATE
            ),
        }
    )
    payload["response"]["objects"] = payload["response"]["objects"][1:]
    request = reconciliation_request(turn, identity_pending=True)
    assert not request.objects
    assert SemanticToolName.UPDATE_OBJECT_STATE in request.allowed_tools
    assert validate_known_state(payload, request) == payload
    correction = turn.model_copy(update={"phase": SemanticPhase.SEMANTIC_REPAIR})
    assert (
        SemanticToolName.UPDATE_OBJECT_STATE
        not in reconciliation_request(
            correction,
            identity_pending=True,
        ).allowed_tools
    )
    denied = turn.model_copy(
        update={
            "capabilities": turn.capabilities - {RunCapability.OBJECT_STATE},
        }
    )
    with pytest.raises(ValueError, match="requires Object-state capability"):
        reconciliation_request(denied, identity_pending=True)


def test_upfront_mention_choices_use_the_exact_admission_locator():
    from fyralis.providers.source_passages import ambiguous_mention_choices, locate_surface

    content = "The deployments repo needs a review. The deployments repo has no approval."
    passage = issue_passages("S23", content)[0]
    rows = ambiguous_mention_choices(content, (passage,), ("deployments repo",))
    assert len(rows) == 1 and len(rows[0]["occurrence_choices"]) == 2
    choices = rows[0]["occurrence_choices"]
    for choice in choices:
        span = locate_surface(content, passage, "deployments repo", choice=choice["choice"])
        assert content[slice(*span)] == "deployments repo"
    assert locate_surface(content, passage, "deployments repo", choice=choices[0]["choice"])[0] == 4
    assert not rows[0]["occurrence_choices_truncated"]
    assert ambiguous_mention_choices(content, (passage,), ("absent",)) == []


def test_required_review_delta_supplies_owner_question_and_explicit_choices():
    from fyralis.providers.identity_wire import ReconciliationDelta

    old = {"objects": [], "required_state_review_entry_handles": []}
    current = {
        "objects": [
            {
                "object": "R1",
                "current_beliefs": [
                    {
                        "belief": "R2",
                        "stable_question": "What storage migration was reported?",
                    }
                ],
            }
        ],
        "required_state_review_entry_handles": ["R2"],
    }
    delta = ReconciliationDelta(old)
    expected = {
        "replace": [
            {
                "object": "R1",
                "belief": "R2",
                "question": "What storage migration was reported?",
            }
        ]
    }
    assert delta.update(current)["required_state_reviews"] == expected
    # The outstanding obligation stays prominent in later otherwise-empty updates.
    assert delta.update(current)["required_state_reviews"] == expected
    assert delta.update(old)["required_state_reviews"] == {"replace": []}


def test_missing_review_and_independent_locator_feedback_correct_together_after_restore():
    from fyralis.providers.state_review_session import StateReviewSession, StateValidationFeedback

    turn, payload, _ = joint_local_case()
    request = reconciliation_request(turn, identity_pending=True)
    belief = request.objects[0].beliefs[0].belief
    request = request.model_copy(update={"required_state_review_entry_handles": (belief,)})
    explicit_review = copy.deepcopy(payload["response"]["objects"][0]["beliefs"][0])
    payload["response"]["objects"][0]["beliefs"] = []
    proposal = payload["identity_batch"]["sources"][0]["decisions"]["proposals"][0]
    proposal["mention"]["choice"] = None
    saved = []

    def locator_check(value, _request):
        mention = value["identity_batch"]["sources"][0]["decisions"]["proposals"][0]["mention"]
        if mention.get("choice") is None:
            return StateValidationFeedback(
                ("identity locators require correction",),
                details={
                    "code": "identity_rejected",
                    "issues": [
                        {
                            "occurrence_choices": [
                                {
                                    "choice": "S1/P1/Mfirst",
                                    "text": "New project",
                                    "context": "Named project",
                                },
                            ]
                        }
                    ],
                },
            )
        return ()

    session = StateReviewSession(
        lambda: request,
        validator=locator_check,
        independent_validator=locator_check,
        checkpoint=saved.append,
    )
    rejected = session.stage_issued(payload)
    assert not rejected["settled"]
    assert rejected["required_state_reviews"][0]["belief"] == belief.token
    assert rejected["additional_feedback"][0]["code"] == "identity_rejected"
    objects_before = copy.deepcopy(payload["response"]["objects"][1:])
    beliefs_target = next(
        c["target"]
        for c in rejected["edit_targets"]
        if c.get("label") == "beliefs" and c.get("owner") == request.objects[0].object.token
    )
    mention_target = next(
        c["target"] for c in rejected["edit_targets"] if c.get("label") == "mention"
    )
    restored = StateReviewSession(
        lambda: request,
        validator=locator_check,
        independent_validator=locator_check,
        restored=saved[-1],
    )
    settled = restored.amend_issued(
        {
            "additions": [{"target": beliefs_target, "value": explicit_review}],
            "updates": [{"target": mention_target, "fields": {"choice": "S1/P1/Mfirst"}}],
        }
    )
    assert settled["settled"], settled
    final = restored.finalize({"result": {"done": True}})
    assert final["response"]["objects"][1:] == objects_before


def test_batched_state_originals_share_reads_and_reauthorize_on_retry():
    from fyralis.providers.evidence_navigation import EvidenceNavigation

    records = [
        {"handle": "E1", "content": "First original."},
        {"handle": "E2", "content": "Second original."},
    ]
    calls = {"context": 0, "contents": [], "selections": [], "delta": 0}
    allowed = True

    def current():
        calls["context"] += 1
        return {"evidence": records}

    def select(belief, continuation):
        calls["selections"].append((belief, continuation))
        return {
            "belief": belief,
            "evidence": ["E1"] if belief == "B1" else ["E1", "E2"],
            "support_evidence_count": 2,
            "complete": True,
            "continuation": None,
        }

    def contents(handles):
        calls["contents"].append(handles)
        if not allowed:
            raise ValueError("source is no longer authorized")
        return {r["handle"]: r["content"] for r in records if r["handle"] in handles}

    def delta():
        calls["delta"] += 1
        return {"current": True}

    nav = EvidenceNavigation(
        {"evidence": []},
        current,
        read_contents=contents,
        read_state_originals=select,
        context_delta=delta,
    )
    queries = [
        {"belief": "B1", "part": "full"},
        {"belief": "B2", "part": "full", "continuation": "issued-next"},
    ]
    result = nav.read_selected(queries)
    assert calls == {
        "context": 1,
        "contents": [("E1", "E2")],
        "selections": [("B1", None), ("B2", "issued-next")],
        "delta": 1,
    }
    assert [r["evidence"] for r in result["reads"]] == ["E1", "E2"]
    assert [r["passages"][0]["text"] for r in result["reads"]] == [r["content"] for r in records]
    assert [s["belief"] for s in result["state_sources"]] == ["B1", "B2"]
    saved = copy.deepcopy(nav.receipts)
    allowed = False
    with pytest.raises(ValueError, match="authorized"):
        nav.read_selected(queries)
    assert nav.receipts == saved
    allowed = True
    assert all(r["already_read"] for r in nav.read_selected(queries)["reads"])


def test_multi_page_batch_failure_does_not_credit_undelivered_originals():
    from fyralis.providers.evidence_navigation import EvidenceNavigation

    records = [{"handle": f"E{i}", "content": f"Original {i}."} for i in range(9)]
    fail = True

    def select(belief, continuation):
        return {
            "belief": belief,
            "evidence": [r["handle"] for r in records[: 8 if belief == "B1" else 9]],
            "support_evidence_count": 9,
            "continuation": None,
            "complete": True,
        }

    def contents(handles):
        assert len(handles) <= 8
        if fail and "E8" in handles:
            raise ValueError("last original withdrawn")
        return {r["handle"]: r["content"] for r in records if r["handle"] in handles}

    nav = EvidenceNavigation(
        {"evidence": []},
        lambda: {"evidence": records},
        read_contents=contents,
        read_state_originals=select,
    )
    queries = [{"belief": "B1"}, {"belief": "B2"}]
    with pytest.raises(ValueError, match="withdrawn"):
        nav.read_selected(queries)
    assert nav.receipts == [] and nav._reads == {}
    fail = False
    restored = nav.read_selected(queries)
    assert len(restored["reads"]) == 9
    assert not any(r["already_read"] for r in restored["reads"])


def test_rejected_draft_does_not_invoke_an_ordinary_canonical_validator():
    from fyralis.providers.state_review_session import StateReviewSession

    turn, payload, _ = joint_local_case()
    payload["response"]["objects"][1]["object"] = "h_unissued"

    def forbidden(*args):
        raise AssertionError("Only explicitly independent read checks may run on a malformed draft")

    session = StateReviewSession(
        lambda: reconciliation_request(turn, identity_pending=True),
        validator=forbidden,
    )
    assert not session.stage_issued(payload)["settled"]
