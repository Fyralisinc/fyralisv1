"""Additive required reviews keep the final logical correction slot and prior draft."""

import copy
from types import SimpleNamespace

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner, _validation_targets
from fyralis.providers.native_joint_wire import expand
from fyralis.providers.state_review_session import StateReviewSession
from fyralis.semantic_loop import (
    ObjectLocalStateContext,
    ObjectLocalStateEntryContext,
    RunCapability,
    question_review,
    reconciliation_request,
)
from fyralis.semantic_loop.object_states import ObjectLocalStateEntryHandle
from tests.support.draft_edit_choices import draft_choice
from tests.support.providers_native_belief_search import native_turn


def test_last_logical_attempt_routes_one_full_author_with_retained_sibling_and_explicit_addition():
    turn = native_turn()
    owner = turn.object_state_target_handles[0]
    missing = ObjectLocalStateEntryHandle(token="olste_missing")
    sibling = ObjectLocalStateEntryHandle(token="olste_sibling")
    turn = turn.model_copy(
        update={
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=owner,
                    entries=(
                        ObjectLocalStateEntryContext(
                            entry=missing,
                            dimension="What limits release?",
                            statement="Release remains bounded.",
                        ),
                        ObjectLocalStateEntryContext(
                            entry=sibling,
                            dimension="What remains approved?",
                            statement="Only the original scope is approved.",
                        ),
                    ),
                ),
            ),
            "required_state_review_entry_handles": (missing,),
        }
    )
    request = reconciliation_request(turn, identity_pending=True)
    previous = expand(
        {
            "identity_batch": None,
            "response": {
                "kind": "finalize",
                "objects": [
                    {
                        "object": owner.token,
                        "beliefs": [{"belief": sibling.token, "decision": "unaffected"}],
                        "remove": [],
                    }
                ],
                "open_investigations": [],
                "investigation_decisions": [],
            },
        }
    )
    try:
        question_review.normalize(previous, request)
        raise AssertionError("The original required review is missing")
    except ValueError as error:
        feedback = {
            "code": "joint_response_invalid",
            "path": "response",
            "error": str(error),
            "targets": _validation_targets(error, previous),
            "required_state_reviews": error.required_state_reviews,
        }
    calls, preflights, checkpoints, admitted = [], [], [], []

    class Model:
        supports_atomic_joint_staging = True
        remaining_contacts = 1

        def preflight_stage(self, stage):
            assert self.remaining_contacts == 1
            preflights.append(stage)

        def review_atomic_joint_proposal(self, *args, **kwargs):
            raise AssertionError("A missing additive review must not enter the row-only corrector")

        def propose_atomic_joint_batch(self, initial, cards, search, lookup, current, **kwargs):
            calls.append("full-author")
            assert self.remaining_contacts == 1
            self.remaining_contacts -= 1
            restored = kwargs["restored_state"]
            assert restored["payload"] == previous
            assert restored["feedback"]["settled"] is False
            review = StateReviewSession(
                lambda: reconciliation_request(current(), identity_pending=True),
                restored=restored,
                normalize=expand,
                checkpoint=kwargs["state_checkpoint"],
            )
            view = review.read_issued({})
            assert view["submission"] == previous
            (required,) = view["feedback"]["canonical_feedback"]["required_state_reviews"]
            accepted = review.amend_issued(
                {
                    "additions": [
                        {
                            "target": draft_choice(
                                view, kind="collection", label="beliefs", owner=owner.token
                            ),
                            "value": {"belief": required["belief"], "decision": "unaffected"},
                        }
                    ]
                }
            )
            assert accepted["settled"]
            result = review.finalize({"result": {"done": True}})
            assert (
                result["response"]["objects"][0]["beliefs"][0]
                == (previous["response"]["objects"][0]["beliefs"][0])
            )
            return result

    runner = SharedIdentityBatchRunner.__new__(SharedIdentityBatchRunner)
    runner.model = Model()
    runner.app = SimpleNamespace(
        normal_write_capabilities=frozenset({RunCapability.OBJECT_STATE}),
        semantic_loop=SimpleNamespace(
            initial_investigation_catalog=lambda _: {
                "complete": True,
                "items": [],
            }
        ),
    )
    active = SimpleNamespace(
        tenant="tenant-a",
        _context_preparation=None,
        inquiry_lookup_ids=set(),
        refs={"S1": "source"},
        _delivered_turn=turn,
        state_draft={
            "atomic_joint_status": "rejected",
            "attempt": 2,
            "proposal": previous,
            "feedback": feedback,
        },
        request=lambda: None,
        turn=lambda: turn,
        search=lambda *a, **k: None,
        lookup=lambda *a, **k: None,
        lookup_investigations=lambda *a, **k: None,
        fence=lambda: None,
        save_recovery=lambda: None,
    )

    def checkpoint(value):
        checkpoints.append(copy.deepcopy(value))
        active.state_draft = value

    def admit(session, candidate, **kwargs):
        # This pure routing gate stops at the admission seam. The separate native SQL
        # test proves the real writer/cold path; do not label this injected seam durable.
        question_review.normalize(candidate, request)
        admitted.append(copy.deepcopy(candidate))
        return "admitted-once"

    active.checkpoint_state = checkpoint
    runner._admit_atomic_native = admit
    result = runner._run_atomic_native(
        active,
        [{"source": "S1", "passages": []}],
        SimpleNamespace(batch_id="batch"),
        (),
        "owner",
        lambda callback: callback,
        lambda: None,
    )
    assert result == "admitted-once" and calls == ["full-author"]
    assert preflights == ["atomic-joint-batch"]
    assert runner.model.remaining_contacts == 0
    assert len(admitted) == 1 and checkpoints
    assert active.state_draft["attempt"] == 3
    assert len(admitted[0]["response"]["objects"][0]["beliefs"]) == 2
    assert previous["response"]["objects"][0]["beliefs"][0]["belief"] == sibling.token
