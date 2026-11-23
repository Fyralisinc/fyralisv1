from datetime import UTC, datetime

from fyralis.answering import QuestionAnsweringService
from fyralis.app import compose_runtime
from fyralis.connectors import PostgresDocumentCheckpoints
from fyralis.foundation import FrozenClock
from fyralis.providers import CodexCliConfig, CodexCliProvider, ScriptedProvider
from fyralis.semantic_loop import (
    STATE_ONLY_PROMPT_VERSION,
    STATE_ONLY_PROTOCOL_VERSION,
    PostgresLearningStateWriter,
    PostgresObjectLocalStateStore,
    PostgresScientificLearningLoop,
    ReconciliationSemanticModel,
    RunCapability,
    SemanticExecutionConfig,
)
from fyralis.workflows import AssimilationWorker, DocumentRouteCoordinator, ReconciliationWorker
from fyralis_evaluation.phase0 import compose_phase0


def test_explicitly_empty_capabilities_do_not_enable_default_writes() -> None:
    def unused_connection():
        raise AssertionError("composition must not contact PostgreSQL")

    application = compose_runtime(
        unused_connection, ScriptedProvider(()), normal_write_capabilities=frozenset()
    )
    assert application.assimilation._capabilities == frozenset()


def test_phase0_fakes_compose_without_runtime_dependencies() -> None:
    application = compose_phase0()
    assert application.connector.poll(None) == ((), None)
    assert application.canonical_reader.current  # public fake port exists
    assert application.reference_memory.propositions == ()


def test_runtime_composition_is_provider_free_until_a_caller_runs_it() -> None:
    def unused_connection():
        raise AssertionError("composition must not open PostgreSQL or call a provider")

    provider = ScriptedProvider(())
    application = compose_runtime(
        unused_connection,
        provider,
        clock=FrozenClock(datetime(2026, 8, 11, tzinfo=UTC)),
        semantic_config=SemanticExecutionConfig(
            provider_id="phase9-scripted",
            model_version="oracle-v1",
            max_search_rounds=1,
        ),
    )

    assert isinstance(application.assimilation, AssimilationWorker)
    assert isinstance(application.document_checkpoints, PostgresDocumentCheckpoints)
    assert isinstance(application.document_routes, DocumentRouteCoordinator)
    assert isinstance(application.reconciliation, ReconciliationWorker)
    assert isinstance(application.answering, QuestionAnsweringService)
    assert isinstance(application.object_states, PostgresObjectLocalStateStore)
    assert isinstance(application.learning, PostgresLearningStateWriter)
    assert application.scientific_learning_loop is None
    assert application.assimilation._config.prompt_version == STATE_ONLY_PROMPT_VERSION
    assert application.assimilation._config.protocol_version == STATE_ONLY_PROTOCOL_VERSION
    assert provider.requests == []


def test_runtime_composition_defaults_to_the_current_state_only_path() -> None:
    def unused_connection():
        raise AssertionError("composition must not open PostgreSQL or call a provider")

    application = compose_runtime(unused_connection, ScriptedProvider(()))
    expected_capabilities = frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE})

    assert application.assimilation._capabilities == expected_capabilities
    assert application.reconciliation._capabilities == expected_capabilities
    assert application.assimilation._config.prompt_version == STATE_ONLY_PROMPT_VERSION
    assert application.assimilation._config.protocol_version == STATE_ONLY_PROTOCOL_VERSION
    assert application.reconciliation._config == application.assimilation._config
    assert application.semantic_loop._evidence_hydrator is application.retrieval


def test_runtime_composition_selects_one_declarative_reconciler_without_contacting_it() -> None:
    def unused_connection():
        raise AssertionError("composition must not open PostgreSQL or call a provider")

    provider = CodexCliProvider(CodexCliConfig())
    application = compose_runtime(
        unused_connection,
        provider,
        belief_reconciliation_model=provider,
    )

    selected = application.semantic_loop._model
    assert isinstance(selected, ReconciliationSemanticModel)
    assert selected._reconciler is provider
    assert selected._fallback is provider
    assert application.semantic_loop._evidence_hydrator is application.retrieval


def test_current_composition_rejects_retired_proposition_writes():
    import pytest

    def unused_connection():
        raise AssertionError("retired selection must fail before connecting")

    with pytest.raises(ValueError, match="Proposition writes are retired"):
        compose_runtime(
            unused_connection,
            ScriptedProvider(()),
            normal_write_capabilities=frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
        )


def test_runtime_composition_wires_scientific_learning_without_contacting_it() -> None:
    def unused_connection():
        raise AssertionError("composition must not open PostgreSQL or call a provider")

    provider = ScriptedProvider(())
    application = compose_runtime(
        unused_connection,
        provider,
        scientific_learning_model=provider,
    )

    assert isinstance(application.scientific_learning_loop, PostgresScientificLearningLoop)
    assert provider.learning_discovery_requests == []
    assert provider.learning_hypothesis_requests == []


def test_runtime_composition_reuses_authoritative_instances_across_every_path() -> None:
    def unused_connection():
        raise AssertionError("composition must not open PostgreSQL or call a provider")

    provider = ScriptedProvider(())
    application = compose_runtime(
        unused_connection,
        provider,
        scientific_learning_model=provider,
    )

    assert application.semantic_loop._retriever is application.retrieval
    assert application.semantic_loop._exposure_resolver is application.retrieval
    assert application.semantic_loop._memory_writer is application.memory
    assert application.semantic_loop._journal is application.journal
    assert application.semantic_loop._investigation_store is application.investigations
    assert application.semantic_loop._object_state_store is application.object_states

    assert application.assimilation._outbox is application.evidence
    assert application.assimilation._bootstrapper is application.retrieval
    assert application.assimilation._semantic_runner is application.semantic_loop
    assert application.assimilation._jobs is application.assimilation_jobs
    assert application.assimilation._batches is application.assimilation_batches

    assert application.reconciliation._evidence_reader is application.evidence
    assert application.reconciliation._object_reader is application.objects
    assert application.reconciliation._bootstrapper is application.retrieval
    assert application.reconciliation._semantic_runner is application.semantic_loop
    assert application.reconciliation._store is application.reconciliation_store

    assert application.answering._bootstrapper is application.retrieval
    assert application.answering._semantic_runner is application.semantic_loop
    assert application.answering._coverage_reader is application.reconciliation_store
    assert application.answering._evidence_reader is application.evidence
    assert application.answering._document_catalog is application.evidence

    assert application.scientific_learning_loop is not None
    assert application.scientific_learning_loop._retrieval is application.retrieval
    assert application.scientific_learning_loop._object_states is application.object_states
    assert application.scientific_learning_loop._state_writer is application.learning
    assert application.scientific_learning_loop._investigations is application.investigations


def test_runtime_composition_exposes_fixed_count_batch_size_without_contacting_dependencies() -> (
    None
):
    def unused_connection():
        raise AssertionError("composition must not open PostgreSQL or call a provider")

    application = compose_runtime(
        unused_connection,
        ScriptedProvider(()),
        assimilation_batch_size=7,
    )

    assert application.assimilation.batch_policy_id == "fixed-count-v1:7"
    assert application.assimilation.batch_target_size == 7


def test_native_search_composition_preserves_current_pair_and_reconciliation():
    import pytest

    from fyralis.semantic_loop import (
        INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
        INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    )

    def unused_connection():
        raise AssertionError("composition must not contact PostgreSQL")

    provider = CodexCliProvider(CodexCliConfig())
    config = SemanticExecutionConfig(
        prompt_version=INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
        protocol_version=INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    )
    app = compose_runtime(
        unused_connection, provider, semantic_config=config, belief_reconciliation_model=provider
    )
    assert app.assimilation._config == config
    assert isinstance(app.semantic_loop._model, ReconciliationSemanticModel)
    assert app.semantic_loop._search_replay_resolver is app.retrieval
    with pytest.raises(ValueError, match="must be selected together"):
        compose_runtime(
            unused_connection,
            provider,
            semantic_config=config.model_copy(
                update={"protocol_version": STATE_ONLY_PROTOCOL_VERSION}
            ),
        )


def test_leases_cover_long_provider_calls_and_repairs_before_connecting():
    from datetime import timedelta

    import pytest

    def unused_connection():
        raise AssertionError("invalid leases must fail before connecting")

    provider = CodexCliProvider(CodexCliConfig(timeout_seconds=480))
    from fyralis.providers import BudgetedModelAdapter

    app = compose_runtime(unused_connection, BudgetedModelAdapter(provider, physical_call_limit=5))
    # Two Search calls, finalization, one protocol correction and one semantic repair.
    assert app.journal._lease_seconds == 5 * 480 + 60
    assert app.workflow_lease_duration.total_seconds() == 5 * 480 + 120
    for settings in (
        {"semantic_lease_duration": timedelta(minutes=15)},
        {"workflow_lease_duration": timedelta(minutes=5)},
        {"semantic_lease_duration": timedelta(0)},
    ):
        with pytest.raises(ValueError, match="leases must cover"):
            compose_runtime(unused_connection, provider, **settings)


def test_shared_learning_lease_covers_combined_contact_without_multiplying_retries():
    from datetime import timedelta

    import pytest

    from fyralis.providers import BudgetedModelAdapter

    def unused_connection():
        raise AssertionError("lease validation must not open a database")

    provider = CodexCliProvider(CodexCliConfig(timeout_seconds=120))
    adapter = BudgetedModelAdapter(provider, physical_call_limit=5)
    assert adapter.call_timeout_seconds == 120
    assert provider.learning_goal_timeout_seconds == 1000
    app = compose_runtime(unused_connection, adapter, scientific_learning_model=provider)
    assert app.journal._lease_seconds == 1060
    assert app.workflow_lease_duration.total_seconds() == 1120
    with pytest.raises(ValueError, match="leases must cover"):
        compose_runtime(
            unused_connection,
            adapter,
            scientific_learning_model=provider,
            semantic_lease_duration=timedelta(seconds=1000),
        )
    ordinary = compose_runtime(unused_connection, adapter)
    assert ordinary.journal._lease_seconds == 900


def test_configured_lease_excludes_competitor_across_multiple_long_calls(
    connection_factory,
    instant,
    tenant,
):
    from datetime import timedelta

    from fyralis.workflows import PostgresAssimilationBatches

    provider = CodexCliProvider(CodexCliConfig(timeout_seconds=480))
    app = compose_runtime(connection_factory, provider, clock=FrozenClock(instant))
    until = instant + app.workflow_lease_duration
    assert app.assimilation_batches.claim_tenant(tenant, "first", until)
    # Advance a competing worker beyond the old five-minute lease and several model calls.
    for elapsed in (481, 961, 1921):
        competitor = PostgresAssimilationBatches(
            connection_factory, clock=FrozenClock(instant + timedelta(seconds=elapsed))
        )
        assert not competitor.claim_tenant(tenant, "second", until)
    app.assimilation_batches.release_tenant(tenant, "first")
    assert competitor.claim_tenant(tenant, "second", until)
