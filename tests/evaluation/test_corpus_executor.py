import gzip
import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from psycopg import Connection

import fyralis.objects.postgres as object_postgres
from fyralis.app.companyyear import (
    CompanyYearBootstrapPreflightError,
    CompanyYearCorpusExecutor,
    CorpusExecutionConfig,
    CorpusExecutionError,
    ProviderFreeCorpusModel,
    QuestionRuntimeObservation,
    _paired_runtime_records,
    _read_models,
    _score_question,
    _stable_text_score,
    _worker_principal_from_state,
    companyyear_bootstrap_preflight,
    corpus_execution_receipt,
    runtime_checkpoint_schedule,
    score_corpus_execution,
)
from fyralis.app.companyyear_bundle import (
    CorpusExecutionJournal,
    authoritative_database_semantics,
    canary_batch_observations,
    canonical_table_counts,
    diagnostic_report,
    dump_postgres_database,
    export_tenant_state,
    iter_execution_events,
    load_model_call_records,
    tenant_table_counts,
)
from fyralis.evaluation import (
    CanaryQualityThresholds,
    EvaluationOnlyModelAdapter,
    assess_canary_quality,
)
from fyralis.evaluation.corpus import CorpusPartition, SemanticSlot
from fyralis.evaluation.long_horizon import (
    LongHorizonCheckpoint,
    LongHorizonEntity,
    LongHorizonFact,
    LongHorizonMaterializedCompany,
    LongHorizonMaterializedCorpus,
    LongHorizonOracleEvent,
    LongHorizonQuestion,
    LongHorizonSignal,
    LongHorizonSignalRole,
    LongHorizonSource,
    OracleOperation,
)
from fyralis.evaluation.native_sources import NativeSourceRecord, emit_native_record
from fyralis.evaluation.scenarios import ExpectedEffect
from fyralis.evidence import EvidenceKind, RevisionCapability
from fyralis.foundation import Contract, RunId, SourceInstanceId, TenantId
from fyralis.objects import BindEvidenceRequest
from fyralis.providers import ScriptedProvider
from fyralis.retrieval import RetrievalError
from fyralis.semantic_loop import (
    STATE_ONLY_PROMPT_VERSION,
    STATE_ONLY_PROTOCOL_VERSION,
    NoChange,
    RememberCall,
    RunCapability,
    ScientificLearningFrontierOutcome,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedOutcome,
    ScientificLearningSeedRequest,
    SemanticFinalization,
    SemanticTurnResponse,
)

ROOT = Path(__file__).resolve().parents[2]
CORPUS_DIR = ROOT / "artifacts" / "evaluation" / "phase9-long-horizon-v3"
FAILED_CORPUS_DIR = ROOT / "artifacts" / "evaluation" / "phase9-long-horizon-v2"
FAILED_LIVE_18K_DIR = (
    ROOT / "artifacts" / "evaluation" / "companyyear-executions" / "open-demo-live-18k-v1"
)
DEMO_CORPUS_DIR = ROOT / "artifacts" / "evaluation" / "company-demo-reliability-v1" / "corpus"


def _corpus() -> LongHorizonMaterializedCorpus:
    return LongHorizonMaterializedCorpus.model_validate_json(
        (CORPUS_DIR / "manifest.json").read_text(encoding="utf-8")
    )


def test_runtime_checkpoint_schedule_physically_strips_hidden_oracle() -> None:
    corpus = _corpus()
    company = next(
        item for item in corpus.companies if item.company.partition == CorpusPartition.OPEN
    )

    schedule = runtime_checkpoint_schedule(CORPUS_DIR, company)
    rendered = json.dumps([item.model_dump(mode="json") for item in schedule])

    assert schedule
    assert schedule[0].questions
    assert "required_fragments" not in rendered
    assert "forbidden_fragments" not in rendered
    assert "required_fact_keys" not in rendered
    assert "current_facts" not in rendered
    assert "operation" not in rendered


def test_checkpoint_question_uses_semantic_slots_while_retaining_exact_diagnostics() -> None:
    expected = LongHorizonQuestion(
        question_id="semantic-slot-question",
        after_ordinal=3,
        as_of=datetime(2022, 1, 3, tzinfo=UTC),
        question="When was Atlas approved?",
        required_fact_keys=("atlas-approval",),
        required_fragments=("Atlas approval 2022-01-03",),
    )
    observed = QuestionRuntimeObservation(
        question_id=expected.question_id,
        answer_text="On January 3, 2022, Atlas was approved.",
        citation_count=1,
        cited_evidence_ids=("evidence-approval",),
        semantic_calls=1,
        searches=1,
        replayed=False,
    )

    score = _score_question(expected, observed)

    assert score.required_fragments_found == 0
    assert score.semantic_slots_found == 1
    assert score.semantic_slot_count == 1
    assert score.passed is True


def test_runtime_checkpoint_schedule_includes_hidden_early_answerability_questions() -> None:
    corpus = _corpus()
    company = next(
        item for item in corpus.companies if item.company.partition == CorpusPartition.OPEN
    )

    schedule = runtime_checkpoint_schedule(CORPUS_DIR, company)
    early = tuple(item for item in schedule if item.after_ordinal <= 1_000)

    assert tuple(item.after_ordinal for item in early) == (200, 400, 600, 800, 1_000)
    assert all(len(item.questions) == 1 for item in early)
    assert all(item.questions[0].question for item in early)


def test_companyyear_declares_bounded_bootstrap_and_search_budgets() -> None:
    config = CorpusExecutionConfig()

    assert config.version == 9
    assert config.assimilation_batch_size == 10
    assert config.bootstrap_max_characters == 40_000
    assert config.semantic_config().bootstrap_max_characters == 40_000
    assert config.semantic_config().search_max_results == 4
    assert config.semantic_config().search_max_characters == 4_000
    assert (
        config.bootstrap_max_characters + config.semantic_config().search_max_characters == 44_000
    )
    assert config.model_dump(mode="json")["bootstrap_max_characters"] == 40_000

    state_only = config.semantic_config(state_only=True)
    assert state_only.prompt_version == STATE_ONLY_PROMPT_VERSION
    assert state_only.protocol_version == STATE_ONLY_PROTOCOL_VERSION
    assert state_only.max_search_rounds == 2
    assert state_only.max_questions_per_search == 2
    assert state_only.max_new_investigations_per_run == 2
    assert state_only.max_activated_investigations_per_run == 3


def test_provider_free_lexical_ties_have_a_stable_text_tiebreak() -> None:
    question = "What is the current customer count?"
    candidates = (
        "The current customer count is 200.",
        "The current customer count is 100.",
    )

    selected = {
        max(ordering, key=lambda text: _stable_text_score(question, text))
        for ordering in (candidates, tuple(reversed(candidates)))
    }

    assert selected == {"The current customer count is 200."}


def test_companyyear_can_select_state_only_normal_writes(
    connection_factory: Callable[[], Connection[Any]],
) -> None:
    capabilities = frozenset({RunCapability.OBJECT_STATE})

    executor = CompanyYearCorpusExecutor.compose(
        connection_factory,
        normal_write_capabilities=capabilities,
    )

    assert executor.application.assimilation._capabilities == capabilities
    assert executor.application.reconciliation._capabilities == capabilities


def test_companyyear_defaults_to_current_state_only_normal_writes(
    connection_factory: Callable[[], Connection[Any]],
) -> None:
    executor = CompanyYearCorpusExecutor.compose(connection_factory)
    capabilities = frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE})

    assert executor.application.assimilation._capabilities == capabilities
    assert executor.application.reconciliation._capabilities == capabilities
    assert executor.application.assimilation._config.prompt_version == STATE_ONLY_PROMPT_VERSION
    assert executor.application.assimilation._config.protocol_version == STATE_ONLY_PROTOCOL_VERSION


def test_companyyear_forwards_both_optional_learning_models(
    connection_factory: Callable[[], Connection[Any]],
) -> None:
    provider = ScriptedProvider(())

    executor = CompanyYearCorpusExecutor.compose(
        connection_factory,
        learning_model=provider,
        scientific_learning_model=provider,
    )

    assert executor.application.learning_loop is not None
    assert executor.application.scientific_learning_loop is not None
    assert provider.learning_requests == []
    assert provider.learning_discovery_requests == []
    assert provider.learning_hypothesis_requests == []


def test_state_only_companyyear_answers_incident_checkpoints_from_current_state(
    connection_factory: Callable[[], Connection[Any]],
    postgres_database_url: str,
    tmp_path: Path,
) -> None:
    corpus = LongHorizonMaterializedCorpus.model_validate_json(
        (DEMO_CORPUS_DIR / "manifest.json").read_text(encoding="utf-8")
    )
    company = next(
        item for item in corpus.companies if item.company.partition == CorpusPartition.OPEN
    )
    config = CorpusExecutionConfig(
        assimilation_batch_size=10,
        provider_id="state-backed-question-provider-free-v1",
        model_version="deterministic-incident-state-v1",
    )
    executor = CompanyYearCorpusExecutor.compose(
        connection_factory,
        config=config,
        normal_write_capabilities=frozenset({RunCapability.OBJECT_STATE}),
    )
    state = executor.execute_runtime(
        DEMO_CORPUS_DIR,
        corpus,
        company,
        runtime_checkpoint_schedule(DEMO_CORPUS_DIR, company),
        runtime_digest="7" * 64,
        database_identity=hashlib.sha256(postgres_database_url.encode()).hexdigest(),
        state_path=tmp_path / "state-backed-question-state.json",
        execution_id="state-backed-question-provider-free",
        max_records=130,
    )

    assert state.next_ordinal == 131
    observed = {
        checkpoint.after_ordinal: checkpoint.questions[0] for checkpoint in state.checkpoints
    }
    assert tuple(observed) == (20, 80, 110, 130)
    assert observed[20].answer_text == "The current incident root cause is not yet established."
    assert observed[20].citation_count == 0
    assert observed[20].searches == 1
    assert "initially attributed to network saturation" in (observed[80].answer_text or "")
    assert "2024-03-02 with tracked value 23" in (observed[80].answer_text or "")
    assert observed[80].citation_count == 1
    assert observed[80].searches == 0
    assert "without a confirmed cause" in (observed[110].answer_text or "")
    assert "network saturation" not in (observed[110].answer_text or "")
    assert observed[110].citation_count == 1
    assert observed[110].searches == 0
    assert "expired service credential rather than network saturation" in (
        observed[130].answer_text or ""
    )
    assert "2024-07-02 with tracked value 29" in (observed[130].answer_text or "")
    assert observed[130].citation_count == 1
    assert observed[130].searches == 0

    with connection_factory() as connection:
        lineage = connection.execute(
            """
            SELECT entry.entry_version, entry.operation, entry.statement,
                   entry.basis_evidence_ids
            FROM semantic_runs.object_local_state_entry_versions AS entry
            JOIN objects.objects AS object
              ON object.tenant_id = entry.tenant_id AND object.object_id = entry.object_id
            WHERE entry.tenant_id = %s
              AND object.canonical_name = 'Product 01D98D'
              AND entry.dimension = 'availability incident cause attribution'
            ORDER BY entry.entry_version
            """,
            (str(state.tenant_id),),
        ).fetchall()
        propositions = connection.execute(
            "SELECT count(*) FROM memory.propositions WHERE tenant_id = %s",
            (str(state.tenant_id),),
        ).fetchone()
    assert [(row[0], row[1]) for row in lineage] == [
        (1, "add"),
        (2, "revise"),
        (3, "revise"),
    ]
    assert len({tuple(row[3]) for row in lineage}) == 3
    assert propositions == (0,)

    replay_run = RunId("state-backed-question-replay")
    first = executor.ask_saved_question(
        state,
        "What is the current incident root cause?",
        principal_compartments=("security",),
        question_run_id=replay_run,
    )
    replay = executor.ask_saved_question(
        state,
        "What is the current incident root cause?",
        principal_compartments=("security",),
        question_run_id=replay_run,
        snapshot=first.snapshot,
    )
    public = executor.ask_saved_question(
        state,
        "What is the current incident root cause?",
        principal_compartments=(),
        question_run_id=RunId("state-backed-question-public-nonleakage"),
    )
    assert replay.replayed
    assert replay.rendered_text == first.rendered_text
    assert "expired service credential" not in public.rendered_text


def test_companyyear_diagnostics_report_frontier_lifecycle_and_compression(
    tmp_path: Path,
) -> None:
    path = tmp_path / "frontier-events.jsonl"
    journal = CorpusExecutionJournal(path, "frontier-diagnostics")
    journal.append(
        "signal_processed",
        "completed",
        event_id="frontier-signal",
        ordinal=1,
        signal_id="routine-1",
        details={"normalized": {"role": "routine", "content_characters": 42}},
    )
    response = SemanticTurnResponse(
        finalization=SemanticFinalization(
            actions=(RememberCall(statement="Durable pattern. ⟦e1⟧ ⟦e2⟧"),)
        )
    )
    journal.append(
        "runtime_trace",
        "completed",
        event_id="frontier-trace",
        ordinal=1,
        signal_id="routine-1",
        details={
            "semantic_attempts": [
                {
                    "semantic_run_id": "frontier-run",
                    "error_code": None,
                    "response_json": response.model_dump(mode="json"),
                }
            ],
            "semantic_runs": [
                {
                    "semantic_run_id": "frontier-run",
                    "search_count": 2,
                    "investigation_context": {
                        "records": [
                            {
                                "activation_routes": ["focus_resolution"],
                            }
                        ],
                        "expired_investigation_ids": [],
                    },
                    "terminal_outcome": {
                        "disposition": "completed_with_writes",
                        "memory_commit": {"commit_id": "frontier-commit"},
                        "investigation_receipt": {
                            "opened_investigation_ids": ["investigation-1"],
                            "deduplicated_investigation_ids": [],
                            "kept_open_investigation_ids": [],
                            "resolved_investigation_ids": ["investigation-1"],
                            "rejected_investigation_ids": [],
                            "expired_investigation_ids": [],
                            "open_investigation_backlog": 0,
                        },
                        "trigger_accounting": [{"disposition": "contributed_to_investigation"}],
                    },
                }
            ],
            "memory_commits": [{"commit_id": "frontier-commit", "semantic_run_id": "frontier-run"}],
            "memory_actions": [
                {"commit_id": "frontier-commit", "ordinal": 1, "edit_kind": "remember"}
            ],
            "investigations": [
                {
                    "investigation_id": "investigation-1",
                    "status": "resolved",
                    "created_evidence_sequence": 1,
                    "last_evaluated_evidence_sequence": 5,
                }
            ],
            "evidence_propositions": [{"proposition_id": "proposition-1", "role": "basis"}],
        },
    )

    frontier = diagnostic_report(path)["investigation_frontier"]

    assert isinstance(frontier, dict)
    assert frontier["investigations_opened"] == 1
    assert frontier["investigations_activated"] == 1
    assert frontier["investigation_activation_focus_resolution"] == 1
    assert frontier["investigations_resolved"] == 1
    assert frontier["searches_from_activated_investigations"] == 2
    assert frontier["memory_actions_from_activated_investigations"] == 1
    assert frontier["multi_evidence_propositions_from_investigations"] == 1
    assert frontier["routine_investigation_opened"] == 1
    assert frontier["routine_propositions"] == 1
    assert frontier["open_investigation_backlog"] == 0
    distance = frontier["resolution_evidence_distance"]
    assert isinstance(distance, dict)
    assert distance["min"] == 4.0


def test_canary_observation_counts_the_failed_live_cross_sentence_repair_shape(
    tmp_path: Path,
) -> None:
    path = tmp_path / "state-repair-events.jsonl"
    journal = CorpusExecutionJournal(path, "state-repair-observation")
    journal.append(
        "signal_processed",
        "completed",
        event_id="state-repair-signal",
        ordinal=1,
        signal_id="routine-1",
        details={"normalized": {"role": "routine", "content_characters": 42}},
    )
    journal.append(
        "runtime_trace",
        "completed",
        event_id="state-repair-trace",
        ordinal=1,
        signal_id="routine-1",
        details={
            "assimilation_batches": [
                {
                    "batch_status": "complete",
                    "batch_id": "state-repair-batch",
                    "semantic_run_id": "state-repair-run",
                }
            ],
            "object_state_quality": {
                "state_effect_count": 1,
                "state_perspective_required_count": 1,
                "state_unqualified_perspective_count": 0,
                "state_multi_status_context_count": 0,
                "state_unresolved_multi_status_count": 0,
                "state_noise_copy_count": 0,
                "state_redundant_write_count": 0,
                "state_active_dimension_loss_count": 0,
            },
            "semantic_attempts": [
                {
                    "attempt_number": 1,
                    "error_code": "semantic_repair[1]|call_1:unresolved_reference[Its]",
                    "response_json": {
                        "calls": [
                            {
                                "tool": "update_object_state",
                                "object": {"kind": "object", "token": "atlas"},
                                "summary": "Atlas is blocked. Its owner is tentative.",
                            }
                        ]
                    },
                },
                {
                    "attempt_number": 2,
                    "error_code": None,
                    "response_json": {
                        "calls": [
                            {
                                "tool": "update_object_state",
                                "object": {"kind": "object", "token": "atlas"},
                                "summary": "Atlas is blocked with tentative ownership.",
                            }
                        ]
                    },
                },
            ],
        },
    )

    observations = canary_batch_observations(path)

    assert len(observations) == 1
    assert observations[0].semantic_repair_count == 1
    assert observations[0].repair_topology_drift_count == 0
    assert observations[0].state_effect_count == 1
    assert observations[0].state_perspective_required_count == 1
    assert observations[0].state_unqualified_perspective_count == 0


def test_preserved_live_18k_failure_would_stop_after_two_repaired_batches() -> None:
    observations = canary_batch_observations(
        FAILED_LIVE_18K_DIR / "events.jsonl",
        model_call_records=load_model_call_records(FAILED_LIVE_18K_DIR / "model-calls.jsonl"),
    )

    assert len(observations) == 7
    assert tuple(item.semantic_repair_count for item in observations) == (1,) * 7
    assert all(item.repair_topology_drift_count == 0 for item in observations)

    assessment = assess_canary_quality(
        observations,
        CanaryQualityThresholds(),
        next_ordinal=71,
    )

    assert assessment.stop is not None
    assert assessment.stop.reason == "consecutive_repaired_batches"
    assert assessment.stop.window_start == 1
    assert assessment.stop.window_end == 20
    assert assessment.stop.last_completed_batch == observations[1].batch_id


def test_failed_v2_preflight_preserves_identity_conflict_diagnostic() -> None:
    corpus = LongHorizonMaterializedCorpus.model_validate_json(
        (FAILED_CORPUS_DIR / "manifest.json").read_text(encoding="utf-8")
    )

    for company in corpus.companies:
        with pytest.raises(CompanyYearBootstrapPreflightError) as caught:
            companyyear_bootstrap_preflight(
                FAILED_CORPUS_DIR,
                company,
                runtime_checkpoint_schedule(FAILED_CORPUS_DIR, company),
                batch_size=20,
                configured_max_characters=40_000,
            )
        preflight = caught.value.preflight

        assert preflight.trigger_count == 50_675
        assert len(preflight.long_document_batches) == 48
        assert all(item.long_document_count == 1 for item in preflight.long_document_batches)
        assert preflight.maximum_required_characters < 40_000
        assert preflight.evidence_identity_conflict_count == 43
        assert len(preflight.evidence_identity_conflict_samples) == 10
        assert not preflight.executable
        assert not preflight.fits(40_000)


def test_current_companyyear_preflight_has_unique_executable_evidence_identities() -> None:
    corpus = _corpus()

    for company in corpus.companies:
        preflight = companyyear_bootstrap_preflight(
            CORPUS_DIR,
            company,
            runtime_checkpoint_schedule(CORPUS_DIR, company),
            batch_size=20,
            configured_max_characters=40_000,
        )

        assert preflight.trigger_count == 50_718
        assert len(preflight.long_document_batches) == 48
        assert all(item.long_document_count == 1 for item in preflight.long_document_batches)
        assert preflight.maximum_required_characters < 40_000
        assert preflight.evidence_identity_conflict_count == 0
        assert preflight.evidence_identity_conflict_samples == ()
        assert preflight.executable
        assert preflight.fits(40_000)


def test_bootstrap_preflight_counts_only_actual_assimilation_and_exact_dependencies(
    tmp_path: Path,
) -> None:
    _, company = _tiny_revision_corpus(tmp_path, content_padding=" supporting detail" * 20)
    source = _read_models(tmp_path / company.sources.path, LongHorizonSource)[0]
    entities = _read_models(tmp_path / company.entities.path, LongHorizonEntity)
    entity_by_id = {item.entity_id: item for item in entities}
    native, signal = next(_paired_runtime_records(tmp_path, company))
    candidate = signal.evidence_candidate(TenantId("preflight-cost-proof"), native)
    bound_entities = tuple(entity_by_id[item] for item in signal.entity_ids)
    entity_characters = sum(
        len(entity.canonical_name)
        + len("person" if entity.entity_type == "person" else "project")
        + len(entity.entity_id)
        + sum(len(alias) for alias in entity.aliases)
        for entity in bound_entities
    )
    expected = (
        len(candidate.content)
        + len(candidate.source_locator)
        + len(source.provider_name)
        + len(source.semantic_role)
        + len(source.authority_notes)
        + len(source.freshness_notes)
        + entity_characters
    )

    preflight = companyyear_bootstrap_preflight(
        tmp_path,
        company,
        runtime_checkpoint_schedule(tmp_path, company),
        batch_size=20,
        configured_max_characters=expected,
    )

    assert preflight.batch_count == 1
    assert preflight.trigger_count == 1
    assert preflight.maximum_required_characters == expected
    assert preflight.recommended_max_characters == expected
    assert preflight.long_document_batches == ()
    with pytest.raises(CorpusExecutionError, match=r"configured .* cap is too small"):
        companyyear_bootstrap_preflight(
            tmp_path,
            company,
            runtime_checkpoint_schedule(tmp_path, company),
            batch_size=20,
            configured_max_characters=expected - 1,
        )
    with pytest.raises(ValueError, match="must be between 256 and 100000"):
        companyyear_bootstrap_preflight(
            tmp_path,
            company,
            (),
            batch_size=20,
            configured_max_characters=100_001,
        )


def test_bootstrap_preflight_rejects_conflicting_native_author_mapping(tmp_path: Path) -> None:
    _, company = _tiny_revision_corpus(tmp_path)
    signal_path = tmp_path / company.signals.path
    signals = _read_models(signal_path, LongHorizonSignal)
    conflicting = signals[1].model_copy(
        update={
            "author_id": "person-other",
            "entity_ids": ("person-other", "project-001"),
        }
    )
    _write_models(signal_path, (signals[0], conflicting))

    with pytest.raises(
        CorpusExecutionError,
        match="provider-native author reference maps to multiple CompanyYear entities",
    ):
        companyyear_bootstrap_preflight(
            tmp_path,
            company,
            runtime_checkpoint_schedule(tmp_path, company),
            batch_size=20,
        )


def test_native_runtime_execution_is_resumable_and_provider_free(
    connection_factory: Callable[[], Connection[Any]],
    postgres_database_url: str,
    tmp_path: Path,
) -> None:
    corpus = _corpus()
    company = next(
        item for item in corpus.companies if item.company.partition == CorpusPartition.OPEN
    )
    state_path = tmp_path / "state.json"
    config = CorpusExecutionConfig(assimilation_batch_size=1)
    executor = CompanyYearCorpusExecutor.compose(connection_factory, config=config)
    database_identity = hashlib.sha256(postgres_database_url.encode()).hexdigest()
    runtime_digest = "a" * 64

    first = executor.execute_runtime(
        CORPUS_DIR,
        corpus,
        company,
        (),
        runtime_digest=runtime_digest,
        database_identity=database_identity,
        state_path=state_path,
        execution_id="resume-proof",
        max_records=1,
    )
    resumed = executor.execute_runtime(
        CORPUS_DIR,
        corpus,
        company,
        (),
        runtime_digest=runtime_digest,
        database_identity=database_identity,
        state_path=state_path,
        execution_id="resume-proof",
        max_records=1,
    )
    scores = score_corpus_execution(executor, CORPUS_DIR, company, resumed)
    receipt = corpus_execution_receipt(resumed, config, scores)
    state_text = state_path.read_text(encoding="utf-8")

    assert first.next_ordinal == 2
    assert resumed.next_ordinal == 3
    assert resumed.counters.native_records_read == 2
    assert resumed.counters.evidence_insertions == 2
    assert resumed.counters.assimilation_workflows == 2
    assert resumed.counters.searches == 2
    assert resumed.counters.semantic_calls == 4
    assert receipt.external_model_calls == 0
    assert not receipt.live_llm_tests_run
    assert not receipt.system_quality_claim
    assert scores == ()
    assert "required_fragments" not in state_text
    assert "current_facts" not in state_text


def test_companyyear_ingestion_and_replay_do_not_invoke_learning(
    connection_factory: Callable[[], Connection[Any]],
    postgres_database_url: str,
    tmp_path: Path,
) -> None:
    corpus, company = _tiny_revision_corpus(tmp_path)
    journal_path = tmp_path / "automatic-learning-events.jsonl"
    state_path = tmp_path / "automatic-learning-state.json"
    provider = ScriptedProvider(())
    executor = CompanyYearCorpusExecutor.compose(
        connection_factory,
        config=CorpusExecutionConfig(assimilation_batch_size=1),
        scientific_learning_model=provider,
    )
    execution = {
        "runtime_digest": "b" * 64,
        "database_identity": hashlib.sha256(postgres_database_url.encode()).hexdigest(),
        "state_path": state_path,
        "execution_id": "automatic-learning-proof",
        "journal_path": journal_path,
    }

    completed = executor.execute_runtime(tmp_path, corpus, company, (), **execution)
    replayed = executor.execute_runtime(tmp_path, corpus, company, (), **execution)
    events = tuple(iter_execution_events(journal_path))
    learning = tuple(item for item in events if item.event_type == "automatic_learning_checkpoint")

    assert completed.completed_at is not None
    assert replayed.next_ordinal == completed.next_ordinal
    assert learning == ()
    assert all(item.status == "completed" for item in learning)
    assert all(item.details["frontier"]["disposition"] == "no_work" for item in learning)
    assert provider.learning_discovery_requests == []
    assert provider.learning_hypothesis_requests == []


def test_learning_provider_failure_cannot_interrupt_ingestion(
    connection_factory: Callable[[], Connection[Any]],
    postgres_database_url: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    corpus, company = _tiny_revision_corpus(tmp_path)
    journal_path = tmp_path / "automatic-learning-failure-events.jsonl"
    state_path = tmp_path / "automatic-learning-failure-state.json"
    executor = CompanyYearCorpusExecutor.compose(
        connection_factory,
        config=CorpusExecutionConfig(assimilation_batch_size=1),
        scientific_learning_model=ScriptedProvider(()),
    )
    loop = executor.application.scientific_learning_loop
    assert loop is not None

    def fail_frontier(_request: object) -> object:
        raise RuntimeError("injected automatic Learning failure")

    monkeypatch.setattr(loop, "run_frontier_once", fail_frontier)
    executor.execute_runtime(
        tmp_path,
        corpus,
        company,
        (),
        runtime_digest="d" * 64,
        database_identity=hashlib.sha256(postgres_database_url.encode()).hexdigest(),
        state_path=state_path,
        execution_id="automatic-learning-failure-proof",
        max_records=1,
        journal_path=journal_path,
    )

    saved = json.loads(state_path.read_text(encoding="utf-8"))
    counts = tenant_table_counts(connection_factory, TenantId(saved["tenant_id"]))
    events = tuple(iter_execution_events(journal_path))

    assert saved["next_ordinal"] == 2
    assert counts["evidence.items"] == 1
    assert not any(item.event_type == "automatic_learning_checkpoint" for item in events)
    assert not any(item.event_type == "run_failed" for item in events)
    assert not any(item.event_type == "signal_failed" for item in events)


def test_explicit_checkpoint_processes_every_seed_with_frozen_snapshot(
    connection_factory: Callable[[], Connection[Any]],
    postgres_database_url: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    corpus, company = _tiny_revision_corpus(tmp_path)
    journal_path = tmp_path / "automatic-learning-seed-events.jsonl"
    executor = CompanyYearCorpusExecutor.compose(
        connection_factory,
        config=CorpusExecutionConfig(assimilation_batch_size=2),
        scientific_learning_model=ScriptedProvider(()),
    )
    loop = executor.application.scientific_learning_loop
    assert loop is not None
    frontier_requests: list[ScientificLearningFrontierRequest] = []
    seed_requests: list[ScientificLearningSeedRequest] = []

    def discover(request: ScientificLearningFrontierRequest) -> ScientificLearningFrontierOutcome:
        frontier_requests.append(request)
        return ScientificLearningFrontierOutcome(
            tenant_id=request.tenant_id,
            learning_run_id=request.learning_run_id,
            disposition="queued",
            from_learning_sequence=0,
            through_learning_sequence=2,
            seed_ids=("automatic-seed-1", "automatic-seed-2"),
            provider_calls=1,
            completed_at=datetime(2026, 1, 2, 12, 0, tzinfo=UTC),
        )

    def test_seed(request: ScientificLearningSeedRequest) -> ScientificLearningSeedOutcome:
        seed_requests.append(request)
        assert request.seed_id is not None
        return ScientificLearningSeedOutcome(
            tenant_id=request.tenant_id,
            seed_id=request.seed_id,
            disposition="no_candidate",
            provider_calls=1,
            search_count=0,
            reason="The deterministic control rejected this candidate.",
            completed_at=datetime(2026, 1, 2, 12, 0, tzinfo=UTC),
        )

    monkeypatch.setattr(loop, "run_frontier_once", discover)
    monkeypatch.setattr(loop, "run_next_seed", test_seed)
    state = executor.execute_runtime(
        tmp_path,
        corpus,
        company,
        (),
        runtime_digest="9" * 64,
        database_identity=hashlib.sha256(postgres_database_url.encode()).hexdigest(),
        state_path=tmp_path / "automatic-learning-seed-state.json",
        execution_id="automatic-learning-seed-proof",
        journal_path=journal_path,
    )
    replayed = executor.execute_runtime(
        tmp_path,
        corpus,
        company,
        (),
        runtime_digest="9" * 64,
        database_identity=hashlib.sha256(postgres_database_url.encode()).hexdigest(),
        state_path=tmp_path / "automatic-learning-seed-state.json",
        execution_id="automatic-learning-seed-proof",
        journal_path=journal_path,
    )
    with connection_factory() as connection:
        owner = connection.execute(
            "SELECT object_id FROM objects.objects WHERE tenant_id=%s "
            "AND object_kind='organization'",
            (str(state.tenant_id),),
        ).fetchone()
    assert owner is not None
    for checkpoint_state in (state, replayed):
        executor.run_learning_checkpoint(
            checkpoint_state,
            _worker_principal_from_state(checkpoint_state),
            CorpusExecutionJournal(journal_path, state.execution_id),
            fallback_owner_object_id=owner[0],
            through_ordinal=state.next_ordinal - 1,
        )
    events = tuple(iter_execution_events(journal_path))
    checkpoint = next(item for item in events if item.event_type == "automatic_learning_checkpoint")

    assert state.completed_at is not None
    assert replayed.next_ordinal == state.next_ordinal
    assert len(frontier_requests) == 2
    assert [request.seed_id for request in seed_requests] == [
        "automatic-seed-1",
        "automatic-seed-2",
        "automatic-seed-1",
        "automatic-seed-2",
    ]
    fallback_owner_ids = {request.fallback_owner_object_id for request in seed_requests}
    assert None not in fallback_owner_ids and len(fallback_owner_ids) == 1
    with connection_factory() as connection:
        fallback_owner = connection.execute(
            """
            SELECT canonical_name, object_kind FROM objects.objects
            WHERE tenant_id=%s AND object_id=%s
            """,
            (str(state.tenant_id), str(next(iter(fallback_owner_ids)))),
        ).fetchone()
    assert fallback_owner is not None
    assert fallback_owner[0].startswith("CompanyYear ")
    assert fallback_owner[1] == "organization"
    assert len({request.snapshot.model_dump_json() for request in seed_requests}) == 1
    assert len(checkpoint.details["seed_outcomes"]) == 2
    assert sum(item.event_type == "automatic_learning_snapshot" for item in events) == 1


def test_signal_replay_recovers_all_committed_bindings_before_cursor_save(
    connection_factory: Callable[[], Connection[Any]],
    postgres_database_url: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    corpus, company = _tiny_revision_corpus(tmp_path)
    state_path = tmp_path / "complete-binding-crash-state.json"
    journal_path = tmp_path / "complete-binding-crash-events.jsonl"
    config = CorpusExecutionConfig(
        assimilation_batch_size=10,
        model_version="provider-free-evidence-only-v1",
    )
    executor = CompanyYearCorpusExecutor.compose(
        connection_factory,
        config=config,
        model=ProviderFreeCorpusModel(memory_writes=False),
    )
    original_ingest = executor._ingest_one

    def crash_after_signal_commit(*args: Any, **kwargs: Any) -> Any:
        original_ingest(*args, **kwargs)
        raise RuntimeError("injected after complete signal commit")

    monkeypatch.setattr(executor, "_ingest_one", crash_after_signal_commit)
    execution = {
        "runtime_digest": "6" * 64,
        "database_identity": hashlib.sha256(postgres_database_url.encode()).hexdigest(),
        "state_path": state_path,
        "execution_id": "complete-binding-crash-proof",
        "journal_path": journal_path,
    }
    with pytest.raises(RuntimeError, match="injected after complete signal commit"):
        executor.execute_runtime(tmp_path, corpus, company, (), **execution)

    failed_state = json.loads(state_path.read_text(encoding="utf-8"))
    tenant_id = TenantId(failed_state["tenant_id"])
    failed_counts = tenant_table_counts(connection_factory, tenant_id)
    assert failed_state["next_ordinal"] == 1
    assert failed_counts["evidence.items"] == 1
    assert failed_counts["objects.evidence_binding_decisions"] == 2

    original_digest = object_postgres.object_command_digest

    def drift_legacy_bind_digest(request: Contract) -> str:
        digest = original_digest(request)
        if isinstance(request, BindEvidenceRequest):
            return ("0" if digest[0] != "0" else "1") + digest[1:]
        return digest

    monkeypatch.setattr(object_postgres, "object_command_digest", drift_legacy_bind_digest)
    resumed_executor = CompanyYearCorpusExecutor.compose(
        connection_factory,
        config=config,
        model=ProviderFreeCorpusModel(memory_writes=False),
    )
    resumed = resumed_executor.execute_runtime(tmp_path, corpus, company, (), **execution)
    counts = tenant_table_counts(connection_factory, tenant_id)
    events = tuple(iter_execution_events(journal_path))
    processed = [item for item in events if item.event_type == "signal_processed"]

    assert resumed.completed_at is not None
    assert resumed.next_ordinal == 3
    assert resumed.counters.native_records_read == 2
    assert resumed.counters.evidence_insertions == 2
    assert resumed.counters.bindings_created == 4
    assert counts["evidence.items"] == 2
    assert counts["objects.evidence_binding_decisions"] == 4
    assert counts["objects.current_evidence_bindings"] == 4
    assert [item.ordinal for item in processed] == [1, 2]
    assert all(binding["receipt_replayed"] for binding in processed[0].details["bindings"])


def test_signal_replay_recovers_partial_binding_commit_without_duplicates(
    connection_factory: Callable[[], Connection[Any]],
    postgres_database_url: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    corpus, company = _tiny_revision_corpus(tmp_path)
    state_path = tmp_path / "partial-binding-crash-state.json"
    journal_path = tmp_path / "partial-binding-crash-events.jsonl"
    config = CorpusExecutionConfig(
        assimilation_batch_size=10,
        model_version="provider-free-evidence-only-v1",
    )
    executor = CompanyYearCorpusExecutor.compose(
        connection_factory,
        config=config,
        model=ProviderFreeCorpusModel(memory_writes=False),
    )
    original_bind = executor.application.objects.bind
    calls = 0

    def crash_after_first_binding(request: BindEvidenceRequest, command_id: str) -> Any:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("injected after partial binding commit")
        return original_bind(request, command_id)

    monkeypatch.setattr(executor.application.objects, "bind", crash_after_first_binding)
    execution = {
        "runtime_digest": "7" * 64,
        "database_identity": hashlib.sha256(postgres_database_url.encode()).hexdigest(),
        "state_path": state_path,
        "execution_id": "partial-binding-crash-proof",
        "journal_path": journal_path,
    }
    with pytest.raises(RuntimeError, match="injected after partial binding commit"):
        executor.execute_runtime(tmp_path, corpus, company, (), **execution)

    failed_state = json.loads(state_path.read_text(encoding="utf-8"))
    tenant_id = TenantId(failed_state["tenant_id"])
    failed_counts = tenant_table_counts(connection_factory, tenant_id)
    assert failed_state["next_ordinal"] == 1
    assert failed_counts["evidence.items"] == 1
    assert failed_counts["objects.evidence_binding_decisions"] == 1

    original_digest = object_postgres.object_command_digest

    def drift_legacy_bind_digest(request: Contract) -> str:
        digest = original_digest(request)
        if isinstance(request, BindEvidenceRequest):
            return ("0" if digest[0] != "0" else "1") + digest[1:]
        return digest

    monkeypatch.setattr(object_postgres, "object_command_digest", drift_legacy_bind_digest)
    resumed_executor = CompanyYearCorpusExecutor.compose(
        connection_factory,
        config=config,
        model=ProviderFreeCorpusModel(memory_writes=False),
    )
    resumed = resumed_executor.execute_runtime(tmp_path, corpus, company, (), **execution)
    counts = tenant_table_counts(connection_factory, tenant_id)
    events = tuple(iter_execution_events(journal_path))
    processed = [item for item in events if item.event_type == "signal_processed"]
    first_bindings = processed[0].details["bindings"]

    assert resumed.completed_at is not None
    assert resumed.next_ordinal == 3
    assert resumed.counters.native_records_read == 2
    assert resumed.counters.evidence_insertions == 2
    assert resumed.counters.bindings_created == 4
    assert counts["evidence.items"] == 2
    assert counts["objects.evidence_binding_decisions"] == 4
    assert counts["objects.current_evidence_bindings"] == 4
    assert [item.ordinal for item in processed] == [1, 2]
    assert sum(bool(binding["receipt_replayed"]) for binding in first_bindings) == 1


def test_quality_gate_stops_after_a_durable_batch_and_preserves_queryable_state(
    connection_factory: Callable[[], Connection[Any]],
    postgres_database_url: str,
    tmp_path: Path,
) -> None:
    corpus = _corpus()
    company = next(
        item for item in corpus.companies if item.company.partition == CorpusPartition.OPEN
    )
    state_path = tmp_path / "quality-stop-state.json"
    journal_path = tmp_path / "quality-stop-events.jsonl"
    config = CorpusExecutionConfig(
        assimilation_batch_size=20,
        search_before_finalization=False,
        canary_quality=CanaryQualityThresholds(
            window_batches=2,
            consecutive_failed_windows=1,
            routine_retention_warning_ppm=0,
            routine_retention_hard_ppm=0,
            compression_warning_milli=1_000_000,
            compression_hard_milli=1_000_000,
            single_evidence_warning_ppm=0,
            actions_per_batch_hard=1,
        ),
    )

    class RoutineExpansionModel:
        def deliberate(self, request: Any) -> SemanticTurnResponse:
            project = next(
                item for item in request.context.resolved_objects if item.kind == "project"
            )
            return SemanticTurnResponse(
                finalization=SemanticFinalization(
                    actions=tuple(
                        RememberCall(
                            statement=(
                                f"{project.canonical_name} has routine observation {ordinal}. "
                                f"⟦{handle.token}⟧"
                            )
                        )
                        for ordinal, handle in enumerate(
                            request.context.trigger.evidence_handles,
                            start=1,
                        )
                    )
                )
            )

    executor = CompanyYearCorpusExecutor.compose(
        connection_factory,
        config=config,
        model=RoutineExpansionModel(),
        normal_write_capabilities=frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
    )
    execution = {
        "runtime_digest": "9" * 64,
        "database_identity": hashlib.sha256(postgres_database_url.encode()).hexdigest(),
        "state_path": state_path,
        "execution_id": "quality-stop-proof",
        "journal_path": journal_path,
        "max_records": 100,
    }

    stopped = executor.execute_runtime(CORPUS_DIR, corpus, company, (), **execution)
    replay = executor.execute_runtime(CORPUS_DIR, corpus, company, (), **execution)
    receipt = corpus_execution_receipt(stopped, config, ())
    portable = export_tenant_state(
        connection_factory,
        stopped.tenant_id,
        tmp_path / "quality-stop-state.jsonl.gz",
    )
    batches = canary_batch_observations(journal_path)
    events = tuple(iter_execution_events(journal_path))

    assert stopped.quality_stop is not None
    assert stopped.quality_stop.reason == "consecutive_quality_windows"
    assert stopped.completed_at is None
    assert stopped.next_ordinal == 41
    assert replay == stopped
    assert not receipt.completed
    assert receipt.quality_stop == stopped.quality_stop
    assert len(batches) == 2
    assert portable.table_rows["memory.propositions"] > 0
    assert sum(item.event_type == "quality_gate_stop" for item in events) == 1

    advisory_config = config.model_copy(
        update={
            "continue_after_semantic_failure": True,
            "enforce_quality_stops": False,
        }
    )
    advisory_executor = CompanyYearCorpusExecutor.compose(
        connection_factory,
        config=advisory_config,
        model=RoutineExpansionModel(),
    )
    advisory_state = advisory_executor.execute_runtime(
        CORPUS_DIR,
        corpus,
        company,
        (),
        runtime_digest="a" * 64,
        database_identity=hashlib.sha256(postgres_database_url.encode()).hexdigest(),
        state_path=tmp_path / "quality-advisory-state.json",
        execution_id="quality-advisory-proof",
        journal_path=tmp_path / "quality-advisory-events.jsonl",
        max_records=100,
    )

    assert advisory_state.quality_stop is None
    assert advisory_state.completed_at is None
    assert advisory_state.next_ordinal == 101


def test_prompt_limit_stops_without_a_physical_model_call(
    connection_factory: Callable[[], Connection[Any]],
    postgres_database_url: str,
    tmp_path: Path,
) -> None:
    corpus = _corpus()
    company = next(
        item for item in corpus.companies if item.company.partition == CorpusPartition.OPEN
    )

    class OversizedProvider:
        calls = 0

        def render_prompt(self, request: Any) -> str:
            del request
            return "x" * 101

        def render_payload(self, request: Any) -> dict[str, object]:
            del request
            return {"compact": True}

        def deliberate(self, request: Any) -> SemanticTurnResponse:
            del request
            self.calls += 1
            return SemanticTurnResponse(
                finalization=SemanticFinalization(no_change=NoChange(reason="unused"))
            )

    provider = OversizedProvider()
    model = EvaluationOnlyModelAdapter(
        provider,
        physical_call_limit=1,
        rendered_prompt_character_limit=100,
    )
    config = CorpusExecutionConfig(
        assimilation_batch_size=20,
        search_before_finalization=False,
        canary_quality=CanaryQualityThresholds(rendered_prompt_character_limit=100),
    )
    executor = CompanyYearCorpusExecutor.compose(
        connection_factory,
        config=config,
        model=model,
    )
    journal_path = tmp_path / "prompt-stop-events.jsonl"

    state = executor.execute_runtime(
        CORPUS_DIR,
        corpus,
        company,
        (),
        runtime_digest="8" * 64,
        database_identity=hashlib.sha256(postgres_database_url.encode()).hexdigest(),
        state_path=tmp_path / "prompt-stop-state.json",
        execution_id="prompt-stop-proof",
        journal_path=journal_path,
        max_records=100,
    )
    batch_telemetry = executor._application.assimilation_batches.telemetry(state.tenant_id)
    with connection_factory() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT count(*)
            FROM evidence.route_outbox
            WHERE tenant_id = %s AND status <> 'published'
            """,
            (str(state.tenant_id),),
        )
        unpublished_routes = cursor.fetchone()[0]
        cursor.execute(
            "SELECT count(*) FROM semantic_runs.attempts WHERE tenant_id = %s",
            (str(state.tenant_id),),
        )
        semantic_attempts = cursor.fetchone()[0]
        cursor.execute(
            """
            SELECT count(*)
            FROM semantic_runs.runs
            WHERE tenant_id = %s AND status <> 'completed'
            """,
            (str(state.tenant_id),),
        )
        active_semantic_runs = cursor.fetchone()[0]

    assert state.quality_stop is not None
    assert state.quality_stop.reason == "rendered_prompt_limit"
    assert state.next_ordinal == 21
    assert provider.calls == 0
    assert model.records == ()
    assert model.remaining_calls == 1
    assert batch_telemetry.running_batches == 0
    assert batch_telemetry.failed_batches == 1
    assert unpublished_routes == 0
    assert semantic_attempts == 0
    assert active_semantic_runs == 0
    assert any(
        item.event_type == "quality_gate_stop" for item in iter_execution_events(journal_path)
    )


def test_native_revision_questions_and_post_runtime_oracle_scoring(
    connection_factory: Callable[[], Connection[Any]],
    postgres_database_url: str,
    tmp_path: Path,
) -> None:
    corpus, company = _tiny_revision_corpus(tmp_path)
    state_path = tmp_path / "revision-state.json"
    journal_path = tmp_path / "events.jsonl"
    config = CorpusExecutionConfig(assimilation_batch_size=1)
    executor = CompanyYearCorpusExecutor.compose(
        connection_factory,
        config=config,
        normal_write_capabilities=frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
    )

    schedule = runtime_checkpoint_schedule(tmp_path, company)
    execution = {
        "runtime_digest": "b" * 64,
        "database_identity": hashlib.sha256(postgres_database_url.encode()).hexdigest(),
        "state_path": state_path,
        "execution_id": "revision-proof",
        "journal_path": journal_path,
        "max_records": 1,
    }
    first = executor.execute_runtime(
        tmp_path,
        corpus,
        company,
        schedule,
        **execution,
    )
    state = executor.execute_runtime(
        tmp_path,
        corpus,
        company,
        schedule,
        **execution,
    )
    scores = score_corpus_execution(executor, tmp_path, company, state)
    before_question = canonical_table_counts(connection_factory, state.tenant_id)
    answer = executor.ask_saved_question(
        state,
        "What is the current launch date for Project Atlas?",
    )
    answer_replay = executor.ask_saved_question(
        state,
        "What is the current launch date for Project Atlas?",
        snapshot=answer.snapshot,
    )
    after_question = canonical_table_counts(connection_factory, state.tenant_id)
    portable = export_tenant_state(
        connection_factory,
        state.tenant_id,
        tmp_path / "tenant-state.jsonl.gz",
    )
    database_snapshot = dump_postgres_database(
        postgres_database_url,
        tmp_path / "database.dump",
    )
    events = tuple(iter_execution_events(journal_path))
    report = diagnostic_report(journal_path, table_rows=portable.table_rows)
    database_semantics = authoritative_database_semantics(connection_factory, state.tenant_id)

    assert first.completed_at is None
    assert first.next_ordinal == 2
    assert state.completed_at is not None
    assert state.counters.assimilation_routes == 1
    assert state.counters.reconciliation_routes == 1
    assert state.counters.assimilation_workflows == 1
    assert state.counters.reconciliation_scopes == 1
    assert state.counters.questions == 2
    assert state.counters.question_errors == 0
    assert state.counters.searches == 4
    assert len(state.checkpoints) == 2
    assert all(item.questions[0].citation_count == 1 for item in state.checkpoints)
    assert [item.passed for item in scores] == [True, True]
    assert all(item.current_facts_matched == 1 for item in scores)
    assert all(item.stale_oracle_meanings_present == 0 for item in scores)
    assert "August 16" in answer.rendered_text
    assert answer_replay.replayed is True
    assert answer_replay.rendered_text == answer.rendered_text
    assert answer.searches == 1
    assert answer.segments[0].citations
    assert before_question == after_question
    assert portable.row_count > 0
    assert portable.table_rows["evidence.items"] == 2
    assert portable.table_rows["memory.propositions"] == 2
    assert portable.table_rows["objects.object_source_refs"] == 1
    assert portable.table_rows["semantic_runs.searches"] == 5
    assert database_snapshot.bytes > 0
    assert len(database_snapshot.sha256) == 64
    assert [item.ordinal for item in events if item.event_type == "signal_processed"] == [1, 2]
    processed = [item.details for item in events if item.event_type == "signal_processed"]
    assert [item["author_identity"]["disposition"] for item in processed] == [
        "source_reference_added",
        "source_reference_added",
    ]
    author_bindings = [
        next(binding for binding in item["bindings"] if binding["entity_id"] == "person-author")
        for item in processed
    ]
    assert all(item["resolution_basis"] == "source_reference" for item in author_bindings)
    assert all(item["resolution_kind"] == "resolved" for item in author_bindings)
    assert all(len(item["object_ids"]) == 1 for item in author_bindings)
    traces = [item.details for item in events if item.event_type == "runtime_trace"]
    assert len(traces) == 2
    assert all(item["semantic_attempts"] for item in traces)
    assert all(item["semantic_searches"] for item in traces)
    assert all(item["object_state_quality"]["state_effect_count"] == 0 for item in traces)
    assert [item["memory_actions"][0]["edit_kind"] for item in traces] == [
        "remember",
        "replace",
    ]
    assert report["event_type_counts"]["checkpoint_observed"] == 2
    assert report["source_counts"] == {"wiki": 2}
    assert report["semantic_routes"] == {"assimilate": 1, "reconcile": 1}
    assert database_semantics["memory_action_counts"] == {"remember": 1, "replace": 1}
    assert database_semantics["support_action_count"] == 0
    assert database_semantics["proposition_evidence_role_counts"] == {"basis": 2}


def test_companyyear_discovers_bindings_without_signal_entity_targets(
    connection_factory: Callable[[], Connection[Any]],
    postgres_database_url: str,
    tmp_path: Path,
) -> None:
    corpus, company = _tiny_revision_corpus(
        tmp_path,
        signal_entity_ids=("person-author",),
    )
    journal_path = tmp_path / "natural-binding-events.jsonl"
    executor = CompanyYearCorpusExecutor.compose(
        connection_factory,
        config=CorpusExecutionConfig(assimilation_batch_size=1),
    )

    state = executor.execute_runtime(
        tmp_path,
        corpus,
        company,
        (),
        runtime_digest="f" * 64,
        database_identity=hashlib.sha256(postgres_database_url.encode()).hexdigest(),
        state_path=tmp_path / "natural-binding-state.json",
        execution_id="natural-binding-proof",
        max_records=1,
        journal_path=journal_path,
    )

    processed = next(
        item
        for item in iter_execution_events(journal_path)
        if item.event_type == "signal_processed"
    )
    observed = {
        item["entity_id"]: item["resolution_kind"] for item in processed.details["bindings"]
    }
    assert state.next_ordinal == 2
    assert observed["person-author"] == "resolved"
    assert observed["project-001"] == "resolved"
    assert "person-other" not in observed


def test_provider_free_evidence_only_scale_lane_does_not_copy_records_to_memory(
    connection_factory: Callable[[], Connection[Any]],
    postgres_database_url: str,
    tmp_path: Path,
) -> None:
    corpus, company = _tiny_revision_corpus(tmp_path)
    state_path = tmp_path / "evidence-only-state.json"
    config = CorpusExecutionConfig(
        assimilation_batch_size=1,
        model_version="provider-free-evidence-only-v1",
    )
    executor = CompanyYearCorpusExecutor.compose(
        connection_factory,
        config=config,
        model=ProviderFreeCorpusModel(memory_writes=False),
        normal_write_capabilities=frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
    )

    state = executor.execute_runtime(
        tmp_path,
        corpus,
        company,
        runtime_checkpoint_schedule(tmp_path, company),
        runtime_digest="e" * 64,
        database_identity=hashlib.sha256(postgres_database_url.encode()).hexdigest(),
        state_path=state_path,
        execution_id="evidence-only-scale-proof",
    )
    counts = tenant_table_counts(connection_factory, state.tenant_id)

    assert state.completed_at is not None
    assert state.counters.semantic_calls == 6
    assert state.counters.searches == 2
    assert counts["evidence.items"] == 2
    assert counts["memory.propositions"] == 0
    assert counts["semantic_runs.object_local_state_effects"] == 0


def test_runtime_resumes_retryable_bootstrap_without_treating_it_as_terminal(
    connection_factory: Callable[[], Connection[Any]],
    postgres_database_url: str,
    tmp_path: Path,
) -> None:
    corpus, company = _tiny_revision_corpus(tmp_path)
    state_path = tmp_path / "retryable-state.json"
    config = CorpusExecutionConfig(assimilation_batch_size=1)
    executor = CompanyYearCorpusExecutor.compose(connection_factory, config=config)
    bootstrapper = executor._application.assimilation._bootstrapper
    calls = 0

    class FailFirstBootstrap:
        def bootstrap(self, *args: Any, **kwargs: Any) -> Any:
            nonlocal calls
            calls += 1
            if calls == 1:
                raise RetrievalError("synthetic transient bootstrap failure")
            return bootstrapper.bootstrap(*args, **kwargs)

    executor._application.assimilation._bootstrapper = FailFirstBootstrap()
    execution = {
        "runtime_digest": "e" * 64,
        "database_identity": hashlib.sha256(postgres_database_url.encode()).hexdigest(),
        "state_path": state_path,
        "execution_id": "retryable-bootstrap-proof",
        "max_records": 1,
    }

    first = executor.execute_runtime(tmp_path, corpus, company, (), **execution)
    resumed = executor.execute_runtime(tmp_path, corpus, company, (), **execution)

    assert first.next_ordinal == 2
    assert first.counters.assimilation_workflows == 1
    assert first.counters.semantic_calls == 0
    assert first.counters.assimilation_failures == 0
    assert resumed.next_ordinal == 3
    assert resumed.counters.assimilation_workflows == 2
    assert resumed.counters.semantic_calls == 4
    assert resumed.counters.assimilation_failures == 0
    assert calls == 2


def _tiny_revision_corpus(
    output_dir: Path,
    *,
    content_padding: str = "",
    signal_entity_ids: tuple[str, ...] | None = None,
) -> tuple[LongHorizonMaterializedCorpus, LongHorizonMaterializedCompany]:
    base = _corpus()
    base_company = next(
        item for item in base.companies if item.company.partition == CorpusPartition.OPEN
    )
    first_at = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    second_at = datetime(2026, 1, 2, 12, 0, tzinfo=UTC)
    source = LongHorizonSource(
        source_key="wiki",
        provider_name="Confluence",
        category="knowledge",
        evidence_kind=EvidenceKind.DOCUMENT,
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        semantic_role="authoritative project launch record",
        authority_notes="authoritative for the current launch date",
        freshness_notes="provider revision stream",
    )
    project = LongHorizonEntity(
        entity_id="project-001",
        entity_type="project",
        canonical_name="Project Atlas",
        aliases=("Atlas",),
    )
    author = LongHorizonEntity(
        entity_id="person-author",
        entity_type="person",
        canonical_name="Jordan Lee",
        aliases=("J. Lee",),
    )
    same_name_person = LongHorizonEntity(
        entity_id="person-other",
        entity_type="person",
        canonical_name="Jordan Lee",
        aliases=("Other Jordan",),
    )
    entities = (project, author, same_name_person)
    signals = (
        _tiny_signal(
            1,
            "signal-r1",
            "r1",
            first_at,
            f"Jordan Lee reports Project Atlas launches August 9.{content_padding}",
            entity_ids=signal_entity_ids,
        ),
        _tiny_signal(
            2,
            "signal-r2",
            "r2",
            second_at,
            f"Jordan Lee reports Project Atlas launches August 16.{content_padding}",
            predecessor="r1",
            supersedes="signal-r1",
            entity_ids=signal_entity_ids,
        ),
    )
    records_by_id: dict[str, NativeSourceRecord] = {}
    records_list: list[NativeSourceRecord] = []
    for signal in signals:
        record = emit_native_record(signal.native_intent(), records_by_id)
        records_by_id[signal.signal_id] = record
        records_list.append(record)
    records = tuple(records_list)
    first_fact = LongHorizonFact(
        fact_key="project-001:launch_date",
        subject_id="project-001",
        predicate="launch_date",
        meaning=signals[0].content,
        basis_signal_ids=(signals[0].signal_id,),
        version=1,
    )
    second_fact = first_fact.model_copy(
        update={
            "meaning": signals[1].content,
            "basis_signal_ids": (signals[1].signal_id,),
            "version": 2,
        }
    )
    oracle = (
        _tiny_oracle(signals[0], first_fact, OracleOperation.REMEMBER),
        _tiny_oracle(
            signals[1],
            second_fact,
            OracleOperation.REPLACE,
            predecessor=first_fact.meaning,
        ),
    )
    checkpoints = (
        _tiny_checkpoint("checkpoint-r1", signals[0], first_fact, "August 9", ()),
        _tiny_checkpoint(
            "checkpoint-r2",
            signals[1],
            second_fact,
            "August 16",
            ("August 9",),
        ),
    )
    paths = {
        "sources": _write_models(output_dir / "runtime/sources.jsonl.gz", (source,)),
        "entities": _write_models(output_dir / "runtime/entities.jsonl.gz", entities),
        "native_records": _write_models(output_dir / "runtime/native-records.jsonl.gz", records),
        "signals": _write_models(output_dir / "runtime/signals.jsonl.gz", signals),
        "oracle": _write_models(output_dir / "oracle/oracle.jsonl.gz", oracle),
        "checkpoints": _write_models(output_dir / "oracle/checkpoints.jsonl.gz", checkpoints),
    }
    files = {
        name: getattr(base_company, name).model_copy(
            update={"path": path, "record_count": len(records_for_name)}
        )
        for name, path, records_for_name in (
            ("sources", paths["sources"], (source,)),
            ("entities", paths["entities"], entities),
            ("native_records", paths["native_records"], records),
            ("signals", paths["signals"], signals),
            ("oracle", paths["oracle"], oracle),
            ("checkpoints", paths["checkpoints"], checkpoints),
        )
    }
    metrics = base_company.metrics.model_copy(
        update={
            "company_id": "tiny-open",
            "signal_count": 2,
            "native_record_count": 2,
            "source_channel_count": 1,
            "entity_count": 3,
            "semantic_event_count": 2,
            "checkpoint_count": 2,
            "question_count": 2,
            "revision_count": 1,
        }
    )
    company = base_company.model_copy(
        update={
            "company": base_company.company.model_copy(update={"company_id": "tiny-open"}),
            "metrics": metrics,
            **files,
        }
    )
    corpus = base.model_copy(
        update={
            "companies": (company,),
            "total_signals": 2,
            "total_native_records": 2,
            "total_semantic_events": 2,
            "total_questions": 2,
            "corpus_digest": "c" * 64,
        }
    )
    return corpus, company


def _tiny_signal(
    ordinal: int,
    signal_id: str,
    revision: str,
    instant: datetime,
    content: str,
    *,
    predecessor: str | None = None,
    supersedes: str | None = None,
    entity_ids: tuple[str, ...] | None = None,
) -> LongHorizonSignal:
    return LongHorizonSignal(
        partition=CorpusPartition.OPEN,
        company_id="tiny-open",
        ordinal=ordinal,
        signal_id=signal_id,
        occurred_at=instant,
        arrived_at=instant,
        source_key="wiki",
        source_instance_id=SourceInstanceId("tiny-open-wiki"),
        source_item_key="atlas-launch",
        source_locator=f"https://confluence.example/atlas/{revision}",
        revision_key=revision,
        predecessor_revision_key=predecessor,
        evidence_kind=EvidenceKind.DOCUMENT,
        author_id="person-author",
        role=(
            LongHorizonSignalRole.REVISION
            if predecessor is not None
            else LongHorizonSignalRole.STORY_PRIMARY
        ),
        content=content,
        entity_ids=("person-author", "project-001") if entity_ids is None else entity_ids,
        narrative_arc_id="atlas-launch",
        supersedes_signal_id=supersedes,
    )


def _tiny_oracle(
    signal: LongHorizonSignal,
    fact: LongHorizonFact,
    operation: OracleOperation,
    *,
    predecessor: str | None = None,
) -> LongHorizonOracleEvent:
    return LongHorizonOracleEvent(
        signal_id=signal.signal_id,
        signal_ordinal=signal.ordinal,
        narrative_arc_id="atlas-launch",
        expected_effects=frozenset(
            {
                ExpectedEffect.REMEMBER
                if operation == OracleOperation.REMEMBER
                else ExpectedEffect.REPLACE
            }
        ),
        operation=operation,
        fact=fact,
        predecessor_meaning=predecessor,
        slots=(SemanticSlot(label="launch date", required_fragments=(fact.meaning,)),),
    )


def _tiny_checkpoint(
    checkpoint_id: str,
    signal: LongHorizonSignal,
    fact: LongHorizonFact,
    required: str,
    forbidden: tuple[str, ...],
) -> LongHorizonCheckpoint:
    question = LongHorizonQuestion(
        question_id=f"question-{signal.revision_key}",
        after_ordinal=signal.ordinal,
        as_of=signal.arrived_at,
        question="What is the current launch date for project-001?",
        required_fact_keys=(fact.fact_key,),
        required_fragments=(required,),
        forbidden_fragments=forbidden,
    )
    return LongHorizonCheckpoint(
        checkpoint_id=checkpoint_id,
        after_ordinal=signal.ordinal,
        as_of=signal.arrived_at,
        current_facts=(fact,),
        current_fact_digest="d" * 64,
        public_fact_count=1,
        compartment_fact_counts={},
        questions=(question,),
    )


def _write_models(path: Path, records: tuple[Contract, ...]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as stream:
        for record in records:
            stream.write(record.model_dump_json() + "\n")
    return str(path.relative_to(path.parents[1]))
