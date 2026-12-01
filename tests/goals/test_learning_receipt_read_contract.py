"""Acknowledged research is readable without retrying its pending publication."""

import json
import subprocess
import sys
from unittest.mock import patch

import pytest
from psycopg import sql

from fyralis.app.goal_reasoning import GoalReasoningCoordinator
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, RunId
from fyralis.objects import ObjectRegistry
from fyralis.semantic_loop import SemanticExecutionConfig, SemanticRunConflict
from fyralis.semantic_loop.scientific_learning import PostgresScientificLearningLoop
from tests.goals.test_goal_next_maintenance import maintained as maintained
from tests.semantic_loop.test_learning_publication_pending import full_pool
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime

_READ_TABLES = (
    "evidence.items",
    "semantic_runs.investigations",
    "semantic_runs.object_local_state_effects",
    "semantic_runs.object_local_state_entry_versions",
    "semantic_runs.capability_versions",
    "semantic_runs.capability_publications",
    "semantic_runs.attempts",
    "semantic_runs.learning_conversations",
    "semantic_runs.learning_passes",
    "semantic_runs.learning_seeds",
)


def _fingerprints(connect):
    with connect() as connection:
        return {
            name: connection.execute(
                sql.SQL(
                    "SELECT count(*),md5(COALESCE(string_agg(d,'' ORDER BY d),'')) "
                    "FROM (SELECT md5(to_jsonb(t)::text) d FROM {} t) rows"
                ).format(sql.Identifier(*name.split(".")))
            ).fetchone()
            for name in _READ_TABLES
        }


@pytest.fixture
def acknowledged_pending_research(connection_factory, instant, tenant):
    evidence_ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    object_registry = ObjectRegistry(
        connection_factory, evidence_ledger, clock=FrozenClock(instant)
    )
    model = ScientificModel(investigate=True)
    original, frontier, seed = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    loop = PostgresScientificLearningLoop(
        connection_factory,
        model,
        original._object_states,
        original._state_writer,
        original._investigations,
        clock=original._clock,
        retrieval=original._retrieval,
        config=SemanticExecutionConfig(max_open_investigations_per_tenant=1),
    )
    free_slot = full_pool(loop, seed, object_registry, evidence_ledger, connection_factory, count=1)
    snapshot = loop._retrieval.freeze_snapshot(
        tenant, seed.principal, RunId("receipt-read-contract-snapshot")
    )
    seed = type(seed).model_validate_json(
        json.dumps({**seed.model_dump(mode="json"), "snapshot": snapshot.model_dump(mode="json")})
    )
    pending = loop.run_pass_with_tools(frontier, seed)
    assert pending.status == "publication_pending"
    assert len(pending.outcomes) == 1
    assert pending.outcomes[0].publication_block == "capacity"
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT status,terminal_outcome FROM semantic_runs.learning_seeds"
        ).fetchone() == ("testing", None)
        assert connection.execute(
            "SELECT status FROM semantic_runs.attempts WHERE semantic_run_id=%s",
            (pending.outcomes[0].seed_id,),
        ).fetchall() == [("completed",)]
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.investigations WHERE status='open'"
        ).fetchone() == (1,)
    return connection_factory, model, loop, frontier, seed, pending, free_slot


def test_observed_input_reads_acknowledged_pending_research_without_publication_attempts(
    acknowledged_pending_research,
):
    connect, model, loop, frontier, seed, _, _ = acknowledged_pending_research
    before = _fingerprints(connect)
    with (
        patch.object(
            loop._investigations,
            "apply_effects",
            side_effect=AssertionError("Learning input read retried Inquiry publication"),
        ) as inquiry_write,
        patch.object(
            loop.capabilities,
            "publish",
            side_effect=AssertionError("Learning input read retried capability publication"),
        ) as capability_write,
        patch.object(
            loop._state_writer,
            "apply",
            side_effect=AssertionError("Learning input read retried State publication"),
        ) as state_write,
        patch.object(
            model,
            "run_learning_pass_with_tools",
            side_effect=AssertionError("Learning input read restarted model reasoning"),
        ) as model_call,
    ):
        reference = loop.observed_input(frontier, seed)
        repeated = loop.observed_input(frontier, seed)
        assert reference.purpose == "observed_context" and repeated == reference
        loop.authorize_observed_input(seed.principal, reference)
        assert (inquiry_write.call_count, capability_write.call_count, state_write.call_count) == (
            0,
            0,
            0,
        )
        assert model_call.call_count == 0
    assert _fingerprints(connect) == before


def test_pending_input_reauthorizes_uncited_source_and_preserves_completed_purpose(
    acknowledged_pending_research,
):
    connect, _, loop, frontier, seed, pending, _ = acknowledged_pending_research
    reference = loop.observed_input(frontier, seed)
    with pytest.raises(ValueError, match="Complete the selected Learning questions"):
        loop.completed_input(frontier, seed)
    with pytest.raises(PermissionError, match="does not establish completed research"):
        loop.authorize_completed_input(seed.principal, reference)

    seed_id = pending.outcomes[0].seed_id
    _, issued = loop._load_learning_conversation(seed, seed_id)
    with connect() as connection:
        output = connection.execute(
            "SELECT response_json FROM semantic_runs.attempts "
            "WHERE semantic_run_id=%s AND attempt_number=1",
            (seed_id,),
        ).fetchone()[0]
    cited_entries = {
        observation["entry_version_id"]
        for case in output["assessment"]["cases"]
        for observation in case["observations"]
    } | {
        observation["entry_version_id"]
        for observation in output["capability_review"]["observations"]
    }
    entries = {
        item.entry_version_id: item for history in issued.trajectories for item in history.entries
    }
    cited_sources = {source for key in cited_entries for source in entries[key].source_lineage_ids}
    uncited = sorted(
        {source for item in entries.values() for source in item.source_lineage_ids} - cited_sources
    )
    assert uncited, "The control must revoke observed material outside the cited support"
    evidence_id = uncited[0]
    before = _fingerprints(connect)
    with (
        patch.object(
            loop._investigations, "apply_effects", wraps=loop._investigations.apply_effects
        ) as inquiry_write,
        patch.object(
            loop.capabilities, "publish", wraps=loop.capabilities.publish
        ) as capability_write,
        patch.object(loop._state_writer, "apply", wraps=loop._state_writer.apply) as state_write,
    ):
        loop.authorize_observed_input(seed.principal, reference)
        with connect() as connection:
            old_compartments = connection.execute(
                "SELECT access_compartments FROM evidence.items "
                "WHERE tenant_id=%s AND evidence_id=%s",
                (str(seed.tenant_id), evidence_id),
            ).fetchone()[0]
            connection.execute(
                "UPDATE evidence.items SET access_compartments=%s "
                "WHERE tenant_id=%s AND evidence_id=%s",
                (["receipt-contract-withdrawn"], str(seed.tenant_id), evidence_id),
            )
        try:
            with pytest.raises(SemanticRunConflict, match="no longer authorized"):
                loop.authorize_observed_input(seed.principal, reference)
        finally:
            with connect() as connection:
                connection.execute(
                    "UPDATE evidence.items SET access_compartments=%s "
                    "WHERE tenant_id=%s AND evidence_id=%s",
                    (old_compartments, str(seed.tenant_id), evidence_id),
                )
        loop.authorize_observed_input(seed.principal, reference)
        assert (inquiry_write.call_count, capability_write.call_count, state_write.call_count) == (
            0,
            0,
            0,
        )
    assert _fingerprints(connect) == before


def _restart(loop, model):
    return PostgresScientificLearningLoop(
        loop._connect,
        model,
        loop._object_states,
        loop._state_writer,
        loop._investigations,
        clock=loop._clock,
        retrieval=loop._retrieval,
        config=loop._config,
    )


def test_completed_pass_summary_cannot_turn_pending_seed_into_completed_research(
    acknowledged_pending_research,
):
    connect, _, loop, frontier, seed, _, _ = acknowledged_pending_research
    reference = loop.observed_input(frontier, seed)
    before = _fingerprints(connect)
    with connect() as connection:
        connection.execute("UPDATE semantic_runs.learning_passes SET status='completed'")
    try:
        with pytest.raises(ValueError, match="Complete the selected Learning questions"):
            loop.completed_input(frontier, seed)
        with pytest.raises(PermissionError, match="question is unsealed"):
            loop.authorize_completed_input(
                seed.principal, reference.model_copy(update={"purpose": "completed_research"})
            )
    finally:
        with connect() as connection:
            connection.execute(
                "UPDATE semantic_runs.learning_passes SET status='publication_pending'"
            )
    assert _fingerprints(connect) == before


@pytest.mark.parametrize("interruption", [None, "inquiry_commit", "seed_completion"])
def test_input_reads_do_not_recover_but_explicit_command_recovers_and_cold_replays(
    acknowledged_pending_research, interruption
):
    connect, _, loop, frontier, seed, pending, free_slot = acknowledged_pending_research
    observed = loop.observed_input(frontier, seed)
    free_slot()
    fresh_model = ScientificModel(investigate=True)
    fresh = _restart(loop, fresh_model)
    before = _fingerprints(connect)
    with patch.object(
        fresh._investigations,
        "apply_effects",
        side_effect=AssertionError("read retried publication"),
    ):
        assert fresh.observed_input(frontier, seed) == observed
        with pytest.raises(ValueError, match="Complete the selected Learning questions"):
            fresh.completed_input(frontier, seed)
    assert _fingerprints(connect) == before
    if interruption:
        complete = fresh._complete_seed

        def lose_acknowledgement(*args, **kwargs):
            if interruption == "seed_completion":
                complete(*args, **kwargs)
            raise RuntimeError("lost publication acknowledgement")

        with (
            patch.object(fresh, "_complete_seed", side_effect=lose_acknowledgement),
            pytest.raises(RuntimeError, match="lost publication acknowledgement"),
        ):
            fresh.run_pass_with_tools(frontier, seed)
        # Reading after a commit/lost acknowledgement must not claim the recovery command.
        before = _fingerprints(connect)
        with patch.object(
            fresh._investigations,
            "apply_effects",
            side_effect=AssertionError("lost-ack read retried publication"),
        ):
            assert fresh.observed_input(frontier, seed) == observed
        assert _fingerprints(connect) == before
    published = fresh.run_pass_with_tools(frontier, seed)
    assert published.status == "completed" and published.replayed
    assert published.outcomes[0].disposition == "investigation"
    assert published.outcomes[0].reason == pending.outcomes[0].reason
    assert len(published.outcomes[0].investigation_ids) == 1
    assert not fresh_model.discovery_requests and not fresh_model.hypothesis_requests
    cold = _restart(fresh, ScientificModel(investigate=True))
    before = _fingerprints(connect)
    with (
        patch.object(
            cold._investigations, "apply_effects", side_effect=AssertionError("cold write")
        ),
        patch.object(cold.capabilities, "publish", side_effect=AssertionError("cold capability")),
        patch.object(cold._state_writer, "apply", side_effect=AssertionError("cold State")),
        patch.object(cold._model, "run_learning_pass_with_tools", None),
    ):
        assert cold.observed_input(frontier, seed) == observed
        completed = cold.completed_input(frontier, seed)
        cold.authorize_completed_input(seed.principal, completed)
        replay = cold.run_pass_with_tools(frontier, seed)
    assert replay.replayed and replay.outcomes == published.outcomes
    assert _fingerprints(connect) == before
    with connect() as connection:
        dsn = connection.info.dsn
    # A separate interpreter creates all stores afresh with an object that has no model methods.
    child = subprocess.run(
        [
            sys.executable,
            "-c",
            """
import json,sys
import psycopg
from fyralis.app import compose_runtime
from fyralis.semantic_loop.scientific_learning import (
    ScientificLearningFrontierRequest, ScientificLearningSeedRequest,
)
p=json.load(sys.stdin)
app=compose_runtime(lambda: psycopg.connect(p['dsn']), object(),
                    scientific_learning_model=object())
loop=app.scientific_learning_loop
def forbidden(*args, **kwargs):
    raise AssertionError('cold receipt query attempted publication')
loop._investigations.apply_effects=forbidden
loop.capabilities.publish=forbidden
loop._state_writer.apply=forbidden
frontier=ScientificLearningFrontierRequest.model_validate_json(p['frontier'])
seed=ScientificLearningSeedRequest.model_validate_json(p['seed'])
observed=loop.observed_input(frontier,seed)
completed=loop.completed_input(frontier,seed)
loop.authorize_observed_input(seed.principal,observed)
loop.authorize_completed_input(seed.principal,completed)
replay=loop.run_pass_with_tools(frontier,seed)
assert observed.context_digest==p['observed_digest']
assert completed.context_digest==p['completed_digest']
assert replay.replayed and replay.status=='completed'
print(json.dumps(replay.model_dump(mode='json')))
""",
        ],
        input=json.dumps(
            {
                "dsn": dsn,
                "frontier": frontier.model_dump_json(),
                "seed": seed.model_dump_json(),
                "observed_digest": observed.context_digest,
                "completed_digest": completed.context_digest,
            }
        ),
        text=True,
        capture_output=True,
        timeout=30,
        check=True,
    )
    assert json.loads(child.stdout)["outcomes"] == replay.model_dump(mode="json")["outcomes"]
    assert _fingerprints(connect) == before
    with connect() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.investigations WHERE status='open'"
        ).fetchone() == (1,)


@pytest.mark.parametrize("pending", [False, True])
def test_shared_goal_before_start_reads_receipts_then_gap_and_eligible_next_complete(
    maintained, instant, pending
):
    app, answer_model, reader, goal = maintained

    class Shared(ScientificModel):
        input_reads = 0

        def run_learning_pass_with_tools(
            self, request, select, prepare, *, resume_seed_ids=None, goal_reasoning=None
        ):
            super().run_learning_pass_with_tools(
                request, select, prepare, resume_seed_ids=resume_seed_ids
            )
            original = goal_reasoning.before_start

            def read_prerequisites():
                before = _fingerprints(app.connect)
                with (
                    patch.object(loop, "_finish_native_pass", side_effect=AssertionError("finish")),
                    patch.object(
                        loop._investigations, "apply_effects", side_effect=AssertionError("Inquiry")
                    ),
                    patch.object(loop.capabilities, "publish", side_effect=AssertionError("cap")),
                    patch.object(loop._state_writer, "apply", side_effect=AssertionError("State")),
                ):
                    reference = original()
                assert reference.purpose == (
                    "observed_context" if pending else "completed_research"
                )
                assert _fingerprints(app.connect) == before
                self.input_reads += 1
                return reference

            goal_reasoning.before_start = read_prerequisites
            goal_reasoning.start()
            while goal_reasoning.turn is not None:
                goal_reasoning.accept(answer_model.deliberate(goal_reasoning.turn.current_turn()))

    model = Shared(investigate=pending)
    original, frontier, seed = _runtime(
        app.connect,
        instant,
        app.evidence,
        app.objects,
        reader.tenant_id,
        model,
        fallback_owner=True,
    )
    loop = PostgresScientificLearningLoop(
        app.connect,
        model,
        original._object_states,
        original._state_writer,
        original._investigations,
        clock=original._clock,
        retrieval=original._retrieval,
        config=SemanticExecutionConfig(max_open_investigations_per_tenant=1),
    )
    if pending:
        full_pool(loop, seed, app.objects, app.evidence, app.connect, count=1)
        seed = seed.model_copy(
            update={
                "snapshot": app.retrieval.freeze_snapshot(
                    reader.tenant_id, reader, RunId("shared-receipt-input-snapshot")
                )
            }
        )
    coordinator = GoalReasoningCoordinator(
        model, app.answering, app.semantic_loop, app.goal_gaps, app.goal_next
    )
    app.goal_gaps.request_refresh(reader, goal.goal_id, "receipt-only-shared-prerequisite")
    session = coordinator.pending(reader, limit=1, goal_ids=(goal.goal_id,))
    try:
        result = loop.run_pass_with_tools(frontier, seed, goal_reasoning=session)
        assert result.status == ("publication_pending" if pending else "completed")
        assert session.completed and model.input_reads == 1
        assert session.result[0]["gap"]["status"] == "completed"
        assert session.result[0]["next"]["status"] == "completed"
    finally:
        session.close()
