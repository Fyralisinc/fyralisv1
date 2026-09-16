import hashlib
from collections.abc import Callable
from pathlib import Path

from psycopg import Connection

from fyralis.semantic_loop import (
    RunCapability,
)
from fyralis_evaluation.companyyear import (
    CompanyYearCorpusExecutor,
    CorpusExecutionConfig,
    _worker_principal_from_state,
)
from fyralis_evaluation.companyyear_bundle import CorpusExecutionJournal, iter_execution_events
from tests.support.evaluation_companyyear_learning_lifecycle import (
    AutomaticLifecycleModel,
    _automatic_lifecycle_corpus,
)


def test_explicit_learning_checkpoints_write_and_revise_without_inline_ingestion_calls(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    tmp_path: Path,
) -> None:
    corpus, company = _automatic_lifecycle_corpus(tmp_path)
    model = AutomaticLifecycleModel()
    journal_path = tmp_path / "automatic-lifecycle-events.jsonl"
    state_path = tmp_path / "automatic-lifecycle-state.json"
    executor = CompanyYearCorpusExecutor.compose(
        connection_factory,
        config=CorpusExecutionConfig(assimilation_batch_size=3),
        normal_write_capabilities=frozenset({RunCapability.OBJECT_STATE}),
        scientific_learning_model=model,
    )
    execution = {
        "runtime_digest": "e" * 64,
        "database_identity": hashlib.sha256(postgres_database_url.encode()).hexdigest(),
        "state_path": state_path,
        "execution_id": "automatic-companyyear-lifecycle-proof",
        "journal_path": journal_path,
    }

    partial = executor.execute_runtime(tmp_path, corpus, company, (), max_records=3, **execution)
    assert partial.next_ordinal == 4
    assert not model.discovery_requests and not model.hypothesis_requests

    def checkpoint(state):
        with connection_factory() as c:
            owner = c.execute(
                "SELECT object_id FROM objects.objects "
                "WHERE tenant_id=%s AND object_kind='organization'",
                (str(state.tenant_id),),
            ).fetchone()
        executor.run_learning_checkpoint(
            state,
            _worker_principal_from_state(state),
            CorpusExecutionJournal(journal_path, state.execution_id),
            fallback_owner_object_id=owner[0],
            through_ordinal=state.next_ordinal - 1,
        )

    checkpoint(partial)
    calls_before_recovery = (len(model.discovery_requests), len(model.hypothesis_requests))
    recovered = executor.execute_runtime(tmp_path, corpus, company, (), max_records=0, **execution)
    assert recovered.next_ordinal == 4
    assert (len(model.discovery_requests), len(model.hypothesis_requests)) == calls_before_recovery
    with connection_factory() as connection:
        counts = connection.execute(
            "SELECT count(*) FROM workflow_assimilation.batch_members WHERE tenant_id=%s",
            (str(recovered.tenant_id),),
        ).fetchone()
        assert counts == (3,)
    completed = executor.execute_runtime(tmp_path, corpus, company, (), **execution)
    checkpoint(completed)
    calls_after_completion = (
        len(model.discovery_requests),
        len(model.hypothesis_requests),
    )
    replayed = executor.execute_runtime(tmp_path, corpus, company, (), **execution)

    assert completed.completed_at is not None
    assert replayed.next_ordinal == completed.next_ordinal == 7
    assert calls_after_completion == (2, 2)
    assert (len(model.discovery_requests), len(model.hypothesis_requests)) == calls_after_completion
    assert not model.discovery_requests[0].active_synthesized_entries
    assert len(model.discovery_requests[1].active_synthesized_entries) == 1
    target = model.discovery_requests[1].active_synthesized_entries[0]
    assert model.hypothesis_requests[1].target_entry_version_id == target.entry_version_id

    events = tuple(iter_execution_events(journal_path))
    checkpoints = tuple(
        item for item in events if item.event_type == "automatic_learning_checkpoint"
    )
    assert [item.ordinal for item in checkpoints] == [3, 6]
    assert all(item.status == "completed" for item in checkpoints)
    assert all(item.details["frontier"]["disposition"] == "queued" for item in checkpoints)
    assert all(
        item.details["seed_outcomes"][0]["disposition"] == "learned_belief" for item in checkpoints
    )
    event_types = [item.event_type for item in events]
    for checkpoint in checkpoints:
        checkpoint_index = events.index(checkpoint)
        assert "worker_drain" in event_types[:checkpoint_index]

    with connection_factory() as connection:
        synthesized = connection.execute(
            """
            SELECT entry_id, entry_version_id, entry_version, predecessor_version_id,
                   object_id, statement
            FROM semantic_runs.object_local_state_entry_versions
            WHERE tenant_id=%s AND formation_mode='synthesized'
            ORDER BY entry_version
            """,
            (str(completed.tenant_id),),
        ).fetchall()
        active = connection.execute(
            """
            SELECT active_entry_version_ids
            FROM semantic_runs.object_local_state_effects
            WHERE tenant_id=%s AND object_id=%s
            ORDER BY state_version DESC LIMIT 1
            """,
            (str(completed.tenant_id), synthesized[0][4]),
        ).fetchone()
        owner = connection.execute(
            """
            SELECT object_kind FROM objects.objects
            WHERE tenant_id=%s AND object_id=%s
            """,
            (str(completed.tenant_id), synthesized[0][4]),
        ).fetchone()
        investigations = connection.execute(
            "SELECT count(*) FROM semantic_runs.investigations WHERE tenant_id=%s",
            (str(completed.tenant_id),),
        ).fetchone()

    assert len(synthesized) == 2
    assert synthesized[0][0] == synthesized[1][0]
    assert int(synthesized[1][2]) == int(synthesized[0][2]) + 1
    assert synthesized[1][3] == synthesized[0][1]
    assert synthesized[0][4] == synthesized[1][4]
    assert "narrows the earlier expectation" in str(synthesized[1][5])
    assert active is not None
    assert active == ([synthesized[1][1]],)
    assert owner == ("organization",)
    assert investigations == (0,)
