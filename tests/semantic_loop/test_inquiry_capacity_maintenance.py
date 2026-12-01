"""Capacity must not hide relevant questions or force unrelated history reads."""

from datetime import timedelta
from functools import partial
from unittest.mock import patch

from fyralis.foundation import EvidenceId, FrozenClock, ObjectId, RunId
from fyralis.semantic_loop import SemanticExecutionConfig, learning_compat
from fyralis.semantic_loop.scientific_learning import LearningDiscoveryOutput
from tests.semantic_loop.test_coherent_company_loop import _append_completed_cases
from tests.semantic_loop.test_investigations import _open_effect
from tests.semantic_loop.test_learning_local_settlement import SettlementModel, _case
from tests.semantic_loop.test_learning_publication_pending import full_pool, restart
from tests.support.observed_states import _seed_connected_observed_states
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


def test_default_capacity_and_learning_publication_above_old_limit(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    assert SemanticExecutionConfig().max_open_investigations_per_tenant == 1_000
    assert (
        SemanticExecutionConfig(max_open_investigations_per_tenant=100).model_dump()[
            "max_open_investigations_per_tenant"
        ]
        == 100
    )
    model = ScientificModel(investigate=True)
    loop, frontier, request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    full_pool(loop, request, object_registry, evidence_ledger, connection_factory, count=100)
    done = loop.run_pass_with_tools(frontier, request)
    assert done.status == "completed" and done.outcomes[0].disposition == "investigation"
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.investigations WHERE status='open'"
        ).fetchone() == (101,)
    fresh_model = ScientificModel()
    replay = restart(loop, fresh_model).run_pass_with_tools(frontier, request)
    assert replay.replayed and replay.outcomes == done.outcomes
    assert not fresh_model.discovery_requests and not fresh_model.hypothesis_requests


def test_relevant_inquiry_after_100_unrelated_cases_is_issued_and_settled(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    model = SettlementModel("resolve_investigation", mcp=True)
    loop, frontier, request, inquiry_id = _case(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    full_pool(loop, request, object_registry, evidence_ledger, connection_factory, count=100)
    # Make the relevant inquiry later than the unrelated cases, exposing the old SQL cutoff.
    with connection_factory() as connection:
        connection.execute(
            "UPDATE semantic_runs.investigations SET created_at=%s WHERE investigation_id=%s",
            (instant + timedelta(seconds=1), inquiry_id),
        )
    done = loop.run_pass_with_tools(frontier, request)
    discovery = model.discovery_requests[0]
    # Capacity is not a global orientation dump: only the relevant question is
    # issued, even when100unrelated open inquiries precede it in storage.
    assert len(discovery.open_investigation_questions) == 1
    assert [item.investigation_id for item in discovery.resumable_investigations] == [inquiry_id]
    assert done.outcomes[0].disposition == "inquiry_resolved"
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.investigations"
        ).fetchone() == (101,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.investigations WHERE status='open'"
        ).fetchone() == (100,)


class NoQuestionModel(ScientificModel):
    def discover_learning(self, request):
        self.discovery_requests.append(request)
        return LearningDiscoveryOutput()


def test_relevant_shortlist_rotates_from_durable_issuance_after_restart(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    model = NoQuestionModel()
    loop, frontier, request, inquiry_id = _case(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    with connection_factory() as connection:
        focus, evidence_id = connection.execute(
            "SELECT focus_object_ids[1], seed.evidence_id FROM semantic_runs.investigations "
            "JOIN semantic_runs.investigation_seed_evidence seed "
            "USING (tenant_id,investigation_id) "
            "WHERE investigation_id=%s",
            (inquiry_id,),
        ).fetchone()
    receipt = loop._investigations.apply_effects(
        tenant,
        RunId("local-settlement-intake"),
        tuple(
            _open_effect(
                effect_ordinal=i,
                question=f"What explains research case {i} in Atlas?",
                resolution_need=f"Compare Atlas observations for distinct case {i}.",
                seed_evidence_ids=(EvidenceId(evidence_id),),
                focus_object_ids=(ObjectId(focus),),
            )
            for i in range(2, 33)
        ),
        (),
        principal=request.principal,
        snapshot=request.snapshot,
        max_open=1_000,
        inactivity_window=10_000,
    )
    expected = {inquiry_id, *receipt.opened_investigation_ids}
    frontier = frontier.model_copy(update={"min_meaningful_transitions": 1})
    learning_compat.run_frontier_once(loop, frontier)
    first_ids = {q.investigation_id for q in model.discovery_requests[-1].resumable_investigations}
    assert len(first_ids) == 16
    assert learning_compat.run_frontier_once(loop, frontier).replayed
    seen = set(first_ids)
    for i in (1,):
        later = instant + timedelta(days=i)
        project = object_registry.get(tenant, ObjectId(focus), request.principal)
        _append_completed_cases(
            connection_factory,
            later,
            evidence_ledger,
            object_registry,
            tenant,
            request.principal,
            (project,),
            loop._object_states,
            index_start=100 + i,
        )
        fresh_model = NoQuestionModel()
        loop = restart(loop, fresh_model)
        loop._clock = FrozenClock(later)
        learning_compat.run_frontier_once(
            loop, frontier.model_copy(update={"learning_run_id": RunId(f"fair-review-{i}")})
        )
        issued = {
            q.investigation_id for q in fresh_model.discovery_requests[-1].resumable_investigations
        }
        assert len(issued) == 16
        if i == 1:
            assert not first_ids & issued
        seen |= issued
    assert seen == expected
    # Issuing a review opportunity is not a semantic lifecycle decision.
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.investigations WHERE status='open'"
        ).fetchone() == (32,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.learning_seeds"
        ).fetchone() == (0,)


def test_native_complete_record_can_settle_without_selecting_whole_owner_history(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    model = SettlementModel("resolve_investigation", mcp=True)
    with patch(
        "tests.support.semantic_loop_scientific_learning._seed_connected_observed_states",
        partial(_seed_connected_observed_states, owner_count=25),
    ):
        loop, frontier, request, inquiry_id = _case(
            connection_factory, instant, evidence_ledger, object_registry, tenant, model
        )
    done = loop.run_pass_with_tools(frontier, request)
    assert done.status == "completed" and done.outcomes[0].disposition == "inquiry_resolved"
    assert done.outcomes[0].investigation_ids == (inquiry_id,)
    assert model.context.complete_reads_enabled
    assert any(history.context_truncated for history in model.context.trajectories)
    assert model.context.history_read_receipts == ()
    fresh_model = ScientificModel()
    replay = restart(loop, fresh_model).run_pass_with_tools(frontier, request)
    assert replay.replayed and replay.outcomes == done.outcomes
    assert not fresh_model.discovery_requests and not fresh_model.hypothesis_requests
