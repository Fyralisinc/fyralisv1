"""Context deltas must equal fresh preparation and retain publication/recovery guards."""

import json

import pytest

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner, _BatchSession
from fyralis.providers import IdentityWireBatchDecisions
from fyralis.semantic_loop import InlineSearchQuestions, RunCapability, reconciliation_request
from tests.app.test_atomic_joint_validator import SOURCE, AtomicProposalModel
from tests.support.app_shared_identity_batch import CONFIG, staged


@pytest.mark.parametrize("goals_first", [False, True])
@pytest.mark.parametrize("resolved", [False, True])
def test_search_and_goal_interleavings_equal_fresh_preparation(
    connection_factory, tenant, monkeypatch, goals_first, resolved
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE, "Project Lantern needs recovery testing."),
        write_capabilities=frozenset(
            {RunCapability.SEARCH, RunCapability.OBJECT_STATE, RunCapability.GOAL}
        ),
    )
    assert (
        SharedIdentityBatchRunner(app, AtomicProposalModel(), CONFIG)
        .run(viewer, ids[:1])
        .acknowledged
    )
    prepare = app.semantic_loop._preview_identity_state
    reads = []
    sessions = []
    prepare_session = _BatchSession._prepare_current_context

    def capture(session):
        sessions.append(session)
        return prepare_session(session)

    monkeypatch.setattr(_BatchSession, "_prepare_current_context", capture)

    def counted(request):
        reads.append(request)
        return prepare(request)

    monkeypatch.setattr(app.semantic_loop, "_preview_identity_state", counted)

    class Check(AtomicProposalModel):
        supports_goal_lookup = True
        supports_batched_identity_context = True

        def propose_atomic_joint_batch(
            self, request, sources, search, lookup, current, **callbacks
        ):
            session = sessions[-1]
            assert any(o.entries for o in request.object_local_states)
            if resolved:
                proposal = super().propose_atomic_joint_batch(
                    request, sources, search, lookup, current, **callbacks
                )
                row = proposal["identity_batch"]["sources"][0]["decisions"]["proposals"][0]
                row.update(
                    action="match",
                    targets=[sources[0]["candidate_links"][0]["selector"]],
                    local_id=None,
                    name=None,
                    kind=None,
                )
                _, request = callbacks["resolve_and_read"](
                    IdentityWireBatchDecisions.model_validate_json(
                        json.dumps(proposal["identity_batch"])
                    )
                )
            before = len(reads)
            owner = request.object_state_target_handles[0]
            query = {"owner": owner.model_dump(mode="json"), "limit": 1}

            class Rollback(Exception):
                pass

            def compare(turn):
                try:
                    with app.database_scope.publication(repeatable_read=True):
                        shadow = session
                        if resolved:
                            shadow = session._preview_copy()
                            shadow.apply(
                                IdentityWireBatchDecisions.model_validate_json(
                                    json.dumps(session.provisional_identity)
                                )
                            )
                        fresh = app.semantic_loop.prepare_identity_context(shadow.request())
                        assert turn == fresh.turn
                        raise Rollback()
                except Rollback:
                    pass

            if goals_first:
                compare(callbacks["lookup_goals"](query).turn)
            for question in (
                "What is Project Lantern's delivery milestone?",
                "What recovery testing is required?",
            ):
                search(InlineSearchQuestions(questions=(question,)))
                turn = current()
                compare(turn)
                compare(callbacks["lookup_goals"](query).turn)
            assert len(reads) == before + 4 + goals_first  # The parity oracles only.
            raise RuntimeError("offline sequence complete")

    with pytest.raises(RuntimeError, match="offline sequence complete"):
        SharedIdentityBatchRunner(app, Check(), CONFIG).run(viewer, ids[1:])


def test_replacing_tentative_identity_discards_its_goal_lookup_scope(connection_factory, tenant):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset(
            {RunCapability.SEARCH, RunCapability.OBJECT_STATE, RunCapability.GOAL}
        ),
    )

    class Check(AtomicProposalModel):
        supports_goal_lookup = True
        supports_batched_identity_context = True

        def propose_atomic_joint_batch(
            self, request, sources, search, lookup, current, **callbacks
        ):
            proposal = super().propose_atomic_joint_batch(
                request, sources, search, lookup, current, **callbacks
            )
            identity = IdentityWireBatchDecisions.model_validate_json(
                json.dumps(proposal["identity_batch"])
            )
            _, turn = callbacks["resolve_and_read"](identity)
            created = next(
                item.object
                for item in reconciliation_request(turn, identity_pending=True).objects
                if item.canonical_name == "Project Lantern"
            )
            callbacks["lookup_goals"]({"objects": [created.model_dump(mode="json")], "limit": 10})
            _, unchanged = callbacks["resolve_and_read"](identity)
            assert unchanged is not None
            _, replacement = callbacks["resolve_and_read"](
                IdentityWireBatchDecisions(sources=(), finish=True)
            )
            assert replacement is not None
            raise RuntimeError("replacement prepared")

    with pytest.raises(RuntimeError, match="replacement prepared"):
        SharedIdentityBatchRunner(app, Check(), CONFIG).run(viewer, ids)
