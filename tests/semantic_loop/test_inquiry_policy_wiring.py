"""One inquiry admission policy, visible capacity and preserved facts at exhaustion."""

from unittest.mock import patch

import pytest

from fyralis.app import compose_runtime
from fyralis.foundation import RunId, TenantId
from fyralis.providers import ScriptedProvider
from fyralis.providers.learning_material import material_context
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import (
    STATE_ONLY_PROMPT_VERSION,
    STATE_ONLY_PROTOCOL_VERSION,
    InvestigateCall,
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticRunRequest,
    SemanticTurnResponse,
    StateEntryAdd,
    UpdateObjectStateCall,
    learning_compat,
    reconciliation_request,
)
from fyralis.semantic_loop.investigations import InvestigationStoreConflict
from fyralis.semantic_loop.scientific_learning import (
    PostgresScientificLearningLoop,
    batch_learning_hypothesis_requests,
)
from tests.retrieval.conftest import bind_objects, commit_evidence
from tests.semantic_loop.test_learning_local_settlement import SettlementModel, _case, _output
from tests.semantic_loop.test_learning_publication_pending import full_pool
from tests.support.semantic_loop_native_learning_effect import capability_review
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


def _policy():
    return SemanticExecutionConfig(
        max_open_investigations_per_tenant=1,
        investigation_inactivity_window=23,
        max_activated_investigations_per_run=0,
        max_search_rounds=0,
        max_protocol_corrections=0,
        max_semantic_repairs=0,
        prompt_version=STATE_ONLY_PROMPT_VERSION,
        protocol_version=STATE_ONLY_PROTOCOL_VERSION,
    )


def _configured(loop, model):
    return PostgresScientificLearningLoop(
        loop._connect,
        model,
        loop._object_states,
        loop._state_writer,
        loop._investigations,
        clock=loop._clock,
        config=_policy(),
    )


def test_composition_uses_the_same_inquiry_policy_for_all_learning_and_gap_paths():
    def unused_connection():
        raise AssertionError("composition must not contact a provider or database")

    app = compose_runtime(
        unused_connection,
        ScriptedProvider(()),
        scientific_learning_model=ScientificModel(),
        semantic_config=_policy(),
        # A specialized Goal prompt must not reinstate its default tenant policy.
        goal_gap_config=SemanticExecutionConfig(prompt_version="goal-specific"),
    )
    loop = app.scientific_learning_loop
    assert loop is app.capability_inquiries._loop
    for config in (
        app.assimilation._config,
        app.reconciliation._config,
        app.goal_gaps._config,
        app.goal_next._config,
        loop._config,
    ):
        assert config.max_open_investigations_per_tenant == 1
        assert config.investigation_inactivity_window == 23
    assert app.goal_gaps._config.prompt_version == "goal-specific"


@pytest.mark.parametrize("reuse", [False, True])
def test_intake_at_cap_completes_first_pass_and_preserves_state_and_unknown(
    connection_factory, instant, evidence_ledger, object_registry, tenant, reuse
):
    base, _, seed = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, ScientificModel()
    )
    full_pool(base, seed, object_registry, evidence_ledger, connection_factory, count=1)
    with connection_factory() as connection:
        inquiry_id, question, need, focus = connection.execute(
            "SELECT investigation_id,question,resolution_need,focus_object_ids[1] "
            "FROM semantic_runs.investigations"
        ).fetchone()
    viewer = seed.principal
    owner = object_registry.get(tenant, focus, viewer)
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="capacity-policy-intake",
        item="capacity",
        content="Capacity fixture output is ten units; current availability remains unconfirmed.",
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
    )
    bind_objects(object_registry, evidence, (owner,), viewer)

    class Model:
        calls = 0

        def deliberate(self, turn):
            self.calls += 1
            assert turn.remaining_new_investigations == 0
            assert reconciliation_request(turn).remaining_new_investigations == 0
            target = next(
                o.handle
                for o in turn.context.resolved_objects
                if o.canonical_name == owner.canonical_name
            )
            opening = (
                (
                    InvestigateCall(
                        question=question,
                        materiality="The recorded outcome is still required.",
                        resolution_need=need,
                        focus_objects=(target,),
                        seed_evidence_handles=turn.context.trigger.evidence_handles,
                        reuse_investigation_id=inquiry_id,
                    ),
                )
                if reuse
                else ()
            )
            return SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=target,
                        add=(
                            StateEntryAdd(
                                dimension="Output and current availability",
                                statement=evidence.candidate.content,
                                basis_evidence_handles=turn.context.trigger.evidence_handles,
                            ),
                        ),
                    ),
                    *opening,
                )
            )

    model = Model()
    app = compose_runtime(connection_factory, model, semantic_config=_policy())
    context = app.retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("intake-at-cap"),
            trigger_evidence_id=evidence.evidence_id,
        ),
    )
    request = SemanticRunRequest(
        tenant_id=tenant,
        principal=viewer,
        semantic_run_id=context.snapshot.scope_id,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.OBJECT_STATE}),
        context=context,
        config=_policy(),
        prior_inquiry_lookup_ids=(inquiry_id,) if reuse else (),
    )
    done = app.semantic_loop.run(request)
    assert done.disposition == SemanticDisposition.COMPLETED_WITH_WRITES, done
    assert model.calls == 1 and done.repairs == 0
    assert app.semantic_loop.run(request).replayed and model.calls == 1
    state = app.object_states.load_version(tenant, viewer, owner.object_id, 1)
    assert state.active_entries[0].statement == evidence.candidate.content
    assert "unconfirmed" in state.active_entries[0].statement
    assert app.investigations.open_count(tenant, viewer) == 1
    with pytest.raises(InvestigationStoreConflict, match="Principal and tenant"):
        app.investigations.open_count(TenantId("different-tenant"), viewer)


@pytest.mark.parametrize("native", [False, True])
def test_learning_nondefault_cap_preserves_acknowledged_question_without_research_replay(
    connection_factory, instant, evidence_ledger, object_registry, tenant, native
):
    model = ScientificModel(investigate=True)
    base, frontier, seed = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    loop = _configured(base, model)
    full_pool(loop, seed, object_registry, evidence_ledger, connection_factory, count=1)
    with patch.object(
        loop._investigations, "apply_effects", wraps=loop._investigations.apply_effects
    ) as apply:
        if native:
            result = loop.run_pass_with_tools(frontier, seed)
            outcome = result.outcomes[0]
        else:
            selected = learning_compat.run_frontier_once(loop, frontier)
            outcome = learning_compat.run_next_seed(
                loop, seed.model_copy(update={"seed_id": selected.seed_ids[0]})
            )
        assert outcome.disposition == "publication_pending"
        assert apply.call_args.kwargs["max_open"] == 1
        assert apply.call_args.kwargs["inactivity_window"] == 23
    issued = model.hypothesis_requests[0]
    assert issued.remaining_new_investigations == 0
    assert material_context(issued).remaining_new_investigations == 0
    assert (
        batch_learning_hypothesis_requests((issued,))
        .individual_requests()[0]
        .remaining_new_investigations
        == 0
    )
    with connection_factory() as connection:
        saved = connection.execute(
            "SELECT response_json FROM semantic_runs.attempts WHERE semantic_run_id=%s "
            "AND response_json IS NOT NULL ORDER BY attempt_number DESC LIMIT 1",
            (outcome.seed_id,),
        ).fetchone()[0]
        assert saved["proposal"]["resolution_test"]
        assert "insufficient" in saved["reason"]
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.investigations WHERE status='open'"
        ).fetchone() == (1,)
    fresh_model = ScientificModel(investigate=True)
    fresh = _configured(loop, fresh_model)
    if native:
        assert fresh.run_pass_with_tools(frontier, seed).outcomes == result.outcomes
    else:
        replay = learning_compat.run_next_seed(
            fresh, seed.model_copy(update={"seed_id": outcome.seed_id})
        )
        assert replay.disposition == "publication_pending"
    assert not fresh_model.discovery_requests and not fresh_model.hypothesis_requests


def test_learning_decision_uses_shared_nondefault_policy_and_can_settle_at_cap(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    class Model(SettlementModel):
        def run_learning_pass_with_tools(self, request, select, prepare, **kwargs):
            question = prepare(select(self.discover_learning(request))[0])
            self.context = question.current()
            question.explain("The cited local condition is answered without a new general claim.")
            output = _output(question.current(), self.decision).model_copy(
                update={"capability_review": capability_review(question.current())}
            )
            question.submit(output)

    model = Model("resolve_investigation")
    base, frontier, seed, inquiry_id = _case(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    loop = _configured(base, model)
    with patch.object(
        loop._investigations, "apply_effects", wraps=loop._investigations.apply_effects
    ) as apply:
        result = loop.run_pass_with_tools(frontier, seed)
        assert result.outcomes[0].disposition == "inquiry_resolved"
        assert result.outcomes[0].investigation_ids == (inquiry_id,)
        assert apply.call_args.kwargs["max_open"] == 1
        assert apply.call_args.kwargs["inactivity_window"] == 23
    assert model.context.remaining_new_investigations == 0
    assert loop._investigations.open_count(tenant, seed.principal) == 0


def test_learning_at_cap_can_publish_supported_state_with_its_uncertainty_first_pass(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    model = ScientificModel(write=True)
    base, frontier, seed = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    loop = _configured(base, model)
    full_pool(loop, seed, object_registry, evidence_ledger, connection_factory, count=1)
    done = loop.run_pass_with_tools(frontier, seed)
    assert done.status == "completed" and len(model.hypothesis_requests) == 1
    outcome = done.outcomes[0]
    assert outcome.disposition == "learned_belief"
    assert model.hypothesis_requests[0].remaining_new_investigations == 0
    update = outcome.state_write.object_state_receipt.updates[0]
    state = loop._object_states.load_version(
        tenant, seed.principal, update.object_id, update.state_version
    )
    learned = next(entry for entry in state.active_entries if entry.formation_mode == "synthesized")
    assert "associated with readiness waits" in learned.statement
    assert "not established as causal" in learned.statement
    assert loop._investigations.open_count(tenant, seed.principal) == 1
    fresh_model = ScientificModel(write=True)
    assert _configured(loop, fresh_model).run_pass_with_tools(frontier, seed).replayed
    assert not fresh_model.discovery_requests and not fresh_model.hypothesis_requests


def test_partial_capacity_native_preview_rejects_overflow_and_first_pass_uses_limit(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    base, _, seed = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, ScientificModel()
    )
    full_pool(base, seed, object_registry, evidence_ledger, connection_factory, count=1)
    with connection_factory() as connection:
        inquiry_id, focus = connection.execute(
            "SELECT investigation_id,focus_object_ids[1] FROM semantic_runs.investigations"
        ).fetchone()
    viewer = seed.principal
    owner = object_registry.get(tenant, focus, viewer)
    text = (
        "Capacity fixture output is ten units; tomorrow's allocation and packing-line "
        "maintenance completion remain unconfirmed."
    )
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="partial-capacity",
        item="current-unknowns",
        content=text,
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
    )
    bind_objects(object_registry, evidence, (owner,), viewer)
    config = _policy().model_copy(update={"max_open_investigations_per_tenant": 2})

    class Model:
        calls = 0

        @staticmethod
        def response(turn, count):
            target = next(
                item.handle
                for item in turn.context.resolved_objects
                if item.canonical_name == owner.canonical_name
            )
            questions = (
                (
                    "What allocation remains for tomorrow's second shift?",
                    "A signed second-shift allocation record.",
                ),
                (
                    "When will packing-line maintenance finish?",
                    "The maintenance supervisor's verified completion time.",
                ),
            )
            return SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=target,
                        add=(
                            StateEntryAdd(
                                dimension="Output and unresolved operating conditions",
                                statement=text,
                                basis_evidence_handles=turn.context.trigger.evidence_handles,
                            ),
                        ),
                    ),
                    *(
                        InvestigateCall(
                            question=question,
                            materiality="Determines which output can be promised.",
                            resolution_need=need,
                            focus_objects=(target,),
                            seed_evidence_handles=turn.context.trigger.evidence_handles,
                            novelty_reason="This operating condition differs from the numbered "
                            "historical outcome already reviewed.",
                        )
                        for question, need in questions[:count]
                    ),
                )
            )

        def deliberate(self, turn):
            self.calls += 1
            assert turn.remaining_new_investigations == 1
            return self.response(turn, turn.remaining_new_investigations)

    model = Model()
    app = compose_runtime(connection_factory, model, semantic_config=config)
    context = app.retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("partial-capacity-native"),
            trigger_evidence_id=evidence.evidence_id,
        ),
    )
    request = SemanticRunRequest(
        tenant_id=tenant,
        principal=viewer,
        semantic_run_id=context.snapshot.scope_id,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.OBJECT_STATE}),
        context=context,
        config=config,
        prior_inquiry_lookup_ids=(inquiry_id,),
    )
    turn = app.semantic_loop.preview_identity_turn(request)
    assert reconciliation_request(turn).remaining_new_investigations == 1
    # This is the actual canonical preview used by atomic/native staging, not schema arithmetic.
    rejected = app.semantic_loop.validate_identity_proposal(request, model.response(turn, 2))
    assert any("investigation_backlog_exhausted" in issue for issue in rejected), rejected
    assert app.object_states.load_version(tenant, viewer, owner.object_id, 1) is None
    assert app.investigations.open_count(tenant, viewer) == 1
    done = app.semantic_loop.run(request)
    assert done.disposition == SemanticDisposition.COMPLETED_WITH_WRITES, done
    assert done.repairs == 0 and model.calls == 1
    state = app.object_states.load_version(tenant, viewer, owner.object_id, 1)
    assert state.active_entries[0].statement == text
    assert "allocation and packing-line maintenance" in state.active_entries[0].statement
    assert app.investigations.open_count(tenant, viewer) == 2
    assert app.semantic_loop.run(request).replayed and model.calls == 1
