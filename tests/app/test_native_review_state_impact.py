"""Late authorized acquisition preserves proposal-scoped State admission without a reviewer."""

import copy
import json
from pathlib import Path

import pytest

import fyralis.app.shared_identity_batch as native
from fyralis.providers import CodexCliConfig, CodexCliProvider, IdentityBatchLookup
from fyralis.semantic_loop import InlineSearchQuestions, reconciliation_request
from scripts.support.assimilation_fail_fast_cases import (
    _app,
    cold_replay_case,
    prepare_case,
    read_case,
)

FIXTURE = Path(__file__).parents[1] / "fixtures/assimilation_fail_fast/review_state_impact.json"


@pytest.mark.parametrize("interrupted", [False, True])
def test_late_source_acquisition_publishes_without_disjoint_author_repair(
    connection_factory,
    tmp_path,
    monkeypatch,
    interrupted,
):
    saved = json.loads(FIXTURE.read_text())
    case = prepare_case(
        connection_factory,
        "L6",
        tmp_path / "case",
        campaign_id=saved["campaign_id"],
    )
    captures = []
    original = native._new_unreviewed_state

    def capture(request, output, seen, **kwargs):
        captures.append((request, output, seen.copy()))
        return original(request, output, seen, **kwargs)

    monkeypatch.setattr(native, "_new_unreviewed_state", capture)

    class Model(CodexCliProvider):
        authors = reviews = 0

        def propose_atomic_joint_batch(self, request, cards, search, lookup, current_turn, **opts):
            self.authors += 1
            lookup(
                IdentityBatchLookup.model_validate_json(
                    json.dumps(
                        {
                            "sources": [{"source": "S1", "names": ["Arun Rao", "Mira Chen"]}],
                        }
                    )
                )
            )
            issued = reconciliation_request(current_turn(), identity_pending=True)
            assert any(b.belief.token == "seed-mill-0" for o in issued.objects for b in o.beliefs)
            assert not any(
                b.belief.token == "seed-kiln-0" for o in issued.objects for b in o.beliefs
            )
            proposal = copy.deepcopy(saved["proposal"])
            assert opts["validate_atomic_joint"](proposal) is None
            return proposal

        def review_core_goal_participation(self, *args, **kwargs):
            self.reviews += 1
            raise AssertionError("Independent Goal review must not run")

        def review_atomic_joint_proposal(self, *args, **kwargs):
            pytest.fail("Disjoint Kiln A State requested an extra author correction")

    model = Model(CodexCliConfig())
    app = _app(connection_factory, model, case.config)

    class Runner(native.SharedIdentityBatchRunner):
        def _admit_atomic_native(self, session, proposal, **kwargs):
            # A late authorized dependency acquisition exercises the surviving final
            # guard independently of the retired reviewer producer.
            if (
                kwargs.get("batch") is not None
                and not kwargs.get("preview", False)
                and not session.searches
            ):
                session.search(InlineSearchQuestions(questions=tuple(saved["questions"])))
                # Search's bounded State projection can return a single entry.
                # Acquire both saved-case entries through the exact State-page API.
                issued = session.lookup(
                    IdentityBatchLookup.model_validate_json(
                        json.dumps(
                            {
                                "sources": [
                                    {
                                        "source": "S1",
                                        "names": ["Kiln A"],
                                        "questions": [
                                            "When is Kiln A QA scheduled?",
                                            "What is the protected commissioning outcome?",
                                        ],
                                    }
                                ],
                            }
                        )
                    )
                )
                assert {
                    match["belief"]
                    for item in issued["sources"]
                    for question in item["state_questions"]
                    for match in question["matches"]
                } == {"seed-kiln-0", "seed-kiln-1"}
                session.turn()
                if interrupted:
                    raise RuntimeError("after late source acquisition")
            return super()._admit_atomic_native(session, proposal, **kwargs)

    runner = Runner(app, model, case.config)
    if interrupted:
        with pytest.raises(RuntimeError, match="after late source acquisition"):
            runner.run(case.principal, case.source_ids, route_event_ids=case.route_event_ids)
        runner = Runner(app, model, case.config)
    result = runner.run(case.principal, case.source_ids, route_event_ids=case.route_event_ids)
    assert result.acknowledged
    assert (model.authors, model.reviews) == (1, 0)
    replay = cold_replay_case(connection_factory, case)
    assert replay["canonical_unchanged"] and replay["provider_calls"] == 0
    after = read_case(connection_factory, case)
    for name in (
        "evidence.items",
        "semantic_runs.object_local_state_entry_versions",
        "semantic_runs.goal_versions",
    ):
        old_rows = [json.dumps(x, sort_keys=True) for x in case.baseline[name]]
        new_rows = {json.dumps(x, sort_keys=True) for x in after[name]}
        assert set(old_rows) <= new_rows

    # QA enters through late acquisition. Commissioning and the relevant Mill
    # entry already appeared in the author's bounded context.
    request, output, seen = captures[-1]
    late = {
        b.belief.token
        for owner in request.objects
        for b in owner.beliefs
        if b.belief.token not in seen
    }
    assert late == {"seed-kiln-0"}
    assert {"seed-kiln-1", "seed-mill-0"} <= seen.keys()
    assert native._new_unreviewed_state(request, output, seen) == []

    # Exercise the guard with both Kiln entries unseen as in the captured case.
    # Removing one entry from the delivered set changes no proposal dependency.
    seen = {token: value for token, value in seen.items() if token != "seed-kiln-1"}
    unseen = [
        (owner, b) for owner in request.objects for b in owner.beliefs if b.belief.token not in seen
    ]
    assert {b.belief.token for _, b in unseen} == {"seed-kiln-0", "seed-kiln-1"}
    assert native._new_unreviewed_state(request, output, seen) == []
    for _, unreviewed in unseen:
        required = request.model_copy(
            update={
                "required_state_review_entry_handles": (unreviewed.belief,),
            }
        )
        assert any(
            item["belief"]["token"] == unreviewed.belief.token
            for item in native._new_unreviewed_state(required, output, seen)
        )
    owner, belief = unseen[0]
    scope = native._proposal_state_review_objects(request, output)
    assert scope and owner.object not in scope

    def changed_request(replacement):
        return request.model_copy(
            update={
                "objects": tuple(
                    o.model_copy(
                        update={
                            "beliefs": tuple(
                                replacement if b.belief == belief.belief else b for b in o.beliefs
                            )
                        }
                    )
                    if o.object == owner.object
                    else o
                    for o in request.objects
                )
            }
        )

    # A cross-owner dependency on any changed subject/participant cannot be ignored.
    for linked in scope:
        linked_request = changed_request(
            belief.model_copy(
                update={
                    "contextual_object_handles": (linked,),
                }
            )
        )
        assert native._new_unreviewed_state(linked_request, output, seen)
    # A merged/alias owner representing a proposal subject is never disjoint.
    assert native._new_unreviewed_state(
        request.model_copy(
            update={
                "objects": tuple(
                    o.model_copy(update={"representative_object_handle": next(iter(scope))})
                    if o.object == owner.object
                    else o
                    for o in request.objects
                )
            }
        ),
        output,
        seen,
    )
    # Goal-only participant references and inquiry-only focus remain dependencies.
    goal_only = output.model_copy(
        update={
            "objects": (),
            "open_investigations": (),
            "investigation_decisions": (),
            "investigation_assessment": None,
        }
    )
    assert goal_only.goal_updates
    for participant in goal_only.goal_updates[0].contextual_objects:
        assert native._new_unreviewed_state(
            changed_request(
                belief.model_copy(
                    update={
                        "contextual_object_handles": (participant,),
                    }
                )
            ),
            goal_only,
            seen,
        )
    inquiry_only = output.model_copy(update={"objects": (), "goal_updates": ()})
    assert inquiry_only.investigation_decisions
    inquiry_scope = native._proposal_state_review_objects(request, inquiry_only)
    assert inquiry_scope
    for focus in inquiry_scope:
        assert native._new_unreviewed_state(
            changed_request(
                belief.model_copy(
                    update={
                        "grounded_object_handles": (focus,),
                    }
                )
            ),
            inquiry_only,
            seen,
        )
    assert (
        native._proposal_state_review_objects(
            request.model_copy(
                update={
                    "activated_investigations": (),
                }
            ),
            inquiry_only,
        )
        is None
    )
    # Changing this owner, an explicit required read, and unscoped decisions retain review.
    assert native._new_unreviewed_state(
        request,
        output.model_copy(
            update={
                "objects": (
                    *output.objects,
                    output.objects[0].model_copy(update={"object": owner.object}),
                ),
            }
        ),
        seen,
    )
    assert native._new_unreviewed_state(
        request.model_copy(
            update={
                "required_state_review_entry_handles": (belief.belief,),
            }
        ),
        output,
        seen,
    )
    assert native._new_unreviewed_state(
        request,
        output.model_copy(
            update={
                "objects": (),
                "goal_updates": (),
                "open_investigations": (),
                "investigation_decisions": (),
                "investigation_assessment": None,
            }
        ),
        seen,
    )


def test_saved_live_case_detects_restored_blanket_context_guard(
    connection_factory,
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(native, "_proposal_state_review_objects", lambda *args: None)
    with pytest.raises(pytest.fail.Exception, match="Disjoint Kiln A State"):
        test_late_source_acquisition_publishes_without_disjoint_author_repair(
            connection_factory,
            tmp_path,
            monkeypatch,
            False,
        )
    with connection_factory() as connection:
        completed = connection.execute(
            "SELECT count(*) FROM workflow_assimilation.batches WHERE status='complete'"
        ).fetchone()
    assert completed == (0,)
