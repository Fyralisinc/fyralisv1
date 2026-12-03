from unittest.mock import patch

import pytest

from fyralis.semantic_loop import learning_compat
from fyralis.semantic_loop.errors import SemanticRunConflict
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


def test_ordinary_learning_uses_shared_operations_and_publishes_once(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
):
    model = ScientificModel(
        search_first=True,
        write=True,
        contextualize_non_support=True,
        neutralize_first_non_support=True,
    )
    loop, frontier_request, seed_request = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=True,
    )
    frontier = learning_compat.run_frontier_once(loop, frontier_request)
    with (
        patch.object(loop, "prepare_question", wraps=loop.prepare_question) as prepare,
        patch.object(loop, "search_question", wraps=loop.search_question) as search,
        patch.object(loop, "submit_question", wraps=loop.submit_question) as submit,
    ):
        outcome = learning_compat.run_next_seed(loop, seed_request)
        assert outcome.disposition == "learned_belief"
        assert outcome.state_write is not None
        assert (prepare.call_count, search.call_count, submit.call_count) == (1, 1, 1)
        assert outcome.search_count == 1 and outcome.provider_calls == 2
        expanded = model.hypothesis_requests[-1]
        assert expanded.search_rounds and expanded.owner_candidates
        # The allowance is explicit; exhaustion rejects before retrieval/journaling.
        with pytest.raises(SemanticRunConflict, match="Search allowance"):
            loop.search_question(
                seed_request,
                frontier.seed_ids[0],
                expanded.model_copy(update={"search_round_limit": 1}),
                ("another question",),
                (),
                attempt_number=2,
            )
        prepare.reset_mock()
        search.reset_mock()
        submit.reset_mock()
        replay = learning_compat.run_next_seed(
            loop, seed_request.model_copy(update={"seed_id": frontier.seed_ids[0]})
        )
        assert replay.replayed
        assert (prepare.call_count, search.call_count, submit.call_count) == (0, 0, 0)
        assert len(model.hypothesis_requests) == 2
    with connection_factory() as connection:
        count = connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
            "WHERE tenant_id=%s AND formation_mode='synthesized'",
            (str(tenant),),
        ).fetchone()
    assert count == (1,)


def test_shared_submission_resumes_after_writer_acknowledgement_is_lost(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
):
    model = ScientificModel(
        write=True, contextualize_non_support=True, neutralize_first_non_support=True
    )
    loop, frontier_request, seed_request = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=True,
    )
    frontier = learning_compat.run_frontier_once(loop, frontier_request)
    apply = loop._state_writer.apply
    invocations = 0

    def lose_first_ack(transition):
        nonlocal invocations
        invocations += 1
        result = apply(transition)
        if invocations == 1:
            raise RuntimeError("lost acknowledgement after committed State write")
        return result

    with patch.object(loop._state_writer, "apply", side_effect=lose_first_ack):
        with pytest.raises(RuntimeError, match="lost acknowledgement"):
            learning_compat.run_next_seed(loop, seed_request)
        with connection_factory() as connection:
            pending = connection.execute(
                "SELECT status,state_transition IS NOT NULL FROM semantic_runs.learning_seeds "
                "WHERE tenant_id=%s AND seed_id=%s",
                (str(tenant), frontier.seed_ids[0]),
            ).fetchone()
        assert pending == ("testing", True)
        with patch.object(loop, "submit_question", wraps=loop.submit_question) as submit:
            outcome = learning_compat.run_next_seed(
                loop, seed_request.model_copy(update={"seed_id": frontier.seed_ids[0]})
            )
            assert submit.call_count == 1
        assert outcome.disposition == "learned_belief"
        assert invocations == 2
        assert len(model.hypothesis_requests) == 1
    with connection_factory() as connection:
        count = connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
            "WHERE tenant_id=%s AND formation_mode='synthesized'",
            (str(tenant),),
        ).fetchone()
    assert count == (1,)


def test_shared_search_rejects_another_seed_before_storage(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
):
    model = ScientificModel()
    loop, frontier_request, seed_request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    frontier = learning_compat.run_frontier_once(loop, frontier_request)
    learning_compat.run_next_seed(loop, seed_request)
    context = model.hypothesis_requests[0]
    with (
        patch.object(loop, "_execute_search", side_effect=AssertionError("must not retrieve")),
        pytest.raises(SemanticRunConflict, match="changed its seed"),
    ):
        loop.search_question(
            seed_request,
            frontier.seed_ids[0],
            context.model_copy(update={"seed_id": "different"}),
            ("rollback",),
            (),
            attempt_number=1,
        )
