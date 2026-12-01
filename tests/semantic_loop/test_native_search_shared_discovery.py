"""Native Goal Search shares State work through publication and authorized replay."""

import hashlib
import json
import os
import subprocess
import sys
from contextlib import closing
from unittest.mock import patch

import psycopg
import pytest

from fyralis.answering import (
    PostgresGoalGapStore,
    QuestionCoverageChanged,
    QuestionNotAnswered,
    QuestionRequest,
)
from fyralis.app.goal_reasoning import GoalReasoningSession, goal_update_steps
from fyralis.foundation import RunId
from fyralis.retrieval import RetrievalError
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    InlineSearchQuestions,
    SearchCall,
    SemanticExecutionConfig,
    SemanticRunConflict,
    SemanticTurnResponse,
)
from tests.goals.test_goal_next_maintenance import maintained as maintained
from tests.goals.test_unified_goal_reasoning import (
    postgres_database_url as postgres_database_url,
)
from tests.retrieval.conftest import register_object
from tests.support.semantic_loop_state_discovery import seed


def test_native_goal_multi_question_search_publication_and_fresh_replay(
    maintained,
    monkeypatch,
    record_property,
):
    app, model, reader, goal = maintained
    owners, originals = [], []
    for ordinal, name in enumerate(("Aster", "Birch", "Cedar", "Dogwood")):
        owner = register_object(app.objects, reader.tenant_id, name, f"batch-{ordinal}")
        owners.append(owner)
        originals.append(
            seed(
                app.connect,
                app.evidence,
                app.objects,
                reader.tenant_id,
                owner,
                f"{name} is waiting for its receiving reviewer.",
            )
        )
    questions = tuple(
        owner.canonical_name
        + " receiving reviewer"
        + (" and certificate readiness" if ordinal == 0 else "")
        for ordinal, owner in enumerate(owners)
    )
    queries, batches, hydration = [], [], []

    class CountingCursor(psycopg.Cursor):
        def execute(self, query, params=None, **kwargs):
            if "WITH query_inputs AS MATERIALIZED" in str(query):
                queries.append((str(query), params))
            return super().execute(query, params, **kwargs)

    connect = app.database_scope._connect

    def counted_connect():
        connection = connect()
        connection.cursor_factory = CountingCursor
        return connection

    monkeypatch.setattr(app.database_scope, "_connect", counted_connect)
    native_many = app.object_states.search_many
    hydrate = app.semantic_loop._hydrate_discovered_state

    def record_batch(*args, **kwargs):
        result = native_many(*args, **kwargs)
        batches.append((args, kwargs, result))
        return result

    def record_hydration(request, context, discovered):
        hydration.append(discovered)
        return hydrate(request, context, discovered)

    monkeypatch.setattr(app.object_states, "search_many", record_batch)
    monkeypatch.setattr(app.semantic_loop, "_hydrate_discovered_state", record_hydration)
    queued = app.goal_gaps.request_refresh(reader, goal.goal_id, "native-shared-discovery")

    def program():
        return goal_update_steps(app.goal_gaps, app.goal_next, reader, (queued.refresh_id,))

    proof = []
    with closing(GoalReasoningSession(app.answering, app.semantic_loop, program())) as session:
        for phase in ("gap", "next"):
            assert session.turn is not None
            turn = session.turn.current_turn()
            assert bool(turn.goal_next_context) == (phase == "next")
            before_batches, before_hydration = len(batches), len(hydration)
            queries.clear()
            session.accept(SemanticTurnResponse(calls=(SearchCall(questions=questions),)))
            assert session.turn.current_turn().remaining_search_rounds == 0
            assert len(queries) == 1  # Actual native SQL, below search_many and its helpers.
            assert len(batches) == before_batches + 1
            args, limits, result = batches[-1]
            assert args[3] == questions
            assert limits["seed_object_ids"]  # Preserve the Goal's independent root nomination.
            assert limits["max_objects"] == 128
            assert limits["max_entries"] == 256
            assert limits["max_characters"] == 100_000
            assert tuple(hydration[before_hydration:]) == result  # Original query order.
            # Independent scalar reads retain each question's relevance and full allowance.
            expected = tuple(
                app.object_states.search(*args[:3], question, **limits) for question in questions
            )
            assert result == expected
            for discovery, owner in zip(result, owners, strict=True):
                assert discovery.targets[0].object_id == owner.object_id
            current = session.turn.current_turn()
            assert all(
                any(
                    owner.canonical_name in entry.statement
                    for state in current.object_local_states
                    for entry in state.entries
                )
                for owner in owners
            )
            # The exhausted exploratory budget still permits issued exact original reads;
            # neither native scalar nor batch State discovery may run for that path.
            original = next(
                entry.supporting_evidence_handles[0]
                for state in current.object_local_states
                for entry in state.entries
                if owners[-1].canonical_name in entry.statement
            )
            with (
                patch.object(
                    app.object_states, "search", side_effect=AssertionError("rediscovery")
                ),
                patch.object(
                    app.object_states, "search_many", side_effect=AssertionError("rediscovery")
                ),
            ):
                exact = session.turn.read_evidence(
                    InlineSearchQuestions(questions=(str(original),))
                )
                assert exact.remaining_search_rounds == 0
            session.accept(model.deliberate(session.turn.current_turn()))
            proof.append({"phase": phase, "questions": len(questions), "candidate_queries": 1})
        assert session.completed and session.turn is None
        result = session.result[0]
        assert result["gap"]["status"] == result["next"]["status"] == "completed"

    assessment = PostgresGoalGapStore(app.connect).get_assessment(
        reader,
        app.goal_gaps.get(reader, goal.goal_id).current_gap.assessment_id,
    )
    # Search support belongs to the full release even when the answer cites only the certificate.
    assert {item.evidence_id for item in originals} <= set(assessment.released.receipt.evidence_ids)
    saved = app.goal_next.read(reader, goal.goal_id, result["next"]["run_id"])
    calls = len(model.requests)
    with (
        patch.object(app.object_states, "search", side_effect=AssertionError("replay reranked")),
        patch.object(
            app.object_states, "search_many", side_effect=AssertionError("replay reranked")
        ),
        closing(GoalReasoningSession(app.answering, app.semantic_loop, program())) as replay,
    ):
        assert replay.completed and replay.turn is None
        assert replay.result[0]["next"]["answer"] == saved.answer.model_dump(mode="json")
    assert len(model.requests) == calls

    with app.connect() as connection:
        descriptor = connection.execute(
            "SELECT authority_notes FROM evidence.source_descriptors "
            "WHERE tenant_id=%s AND source_instance_id=%s AND descriptor_version=1",
            (reader.tenant_id, originals[-1].candidate.source_instance_id),
        ).fetchone()[0]
        connection.execute(
            "UPDATE evidence.source_descriptors SET authority_notes=%s "
            "WHERE tenant_id=%s AND source_instance_id=%s AND descriptor_version=1",
            (descriptor + " changed", reader.tenant_id, originals[-1].candidate.source_instance_id),
        )
    with pytest.raises(QuestionNotAnswered, match="source descriptor changed"):
        app.answering.reauthorize(reader, assessment.released)
    with app.connect() as connection:
        connection.execute(
            "UPDATE evidence.source_descriptors SET authority_notes=%s "
            "WHERE tenant_id=%s AND source_instance_id=%s AND descriptor_version=1",
            (descriptor, reader.tenant_id, originals[-1].candidate.source_instance_id),
        )
    app.answering.reauthorize(reader, assessment.released)

    # A source change after publication must be seen at the next authorization boundary,
    # including an uncited source discovered only by one of the batched questions.
    with app.connect() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (reader.tenant_id, originals[-1].evidence_id),
        )
    with pytest.raises(QuestionCoverageChanged):
        app.answering.reauthorize(reader, assessment.released)
    with pytest.raises((QuestionNotAnswered, SemanticRunConflict, RetrievalError)):
        app.answering.reauthorize(reader, assessment.released, require_current_coverage=False)
    with pytest.raises((PermissionError, SemanticRunConflict)):
        app.goal_next.read(reader, goal.goal_id, saved.run_id)
    with app.connect() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments='{}' "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (reader.tenant_id, originals[-1].evidence_id),
        )
    app.answering.reauthorize(reader, assessment.released)
    assert app.goal_next.read(reader, goal.goal_id, saved.run_id).answer == saved.answer
    assert len(model.requests) == calls

    with app.connect() as connection:
        dsn = connection.info.dsn
    script = """
import hashlib,sys,psycopg
from fyralis.app import compose_runtime
from fyralis.answering import PostgresGoalGapStore
from fyralis.foundation import PrincipalContext
from tests.goals.test_goal_next_core import gap_config
class NoModel:
 def deliberate(self,*args,**kwargs):raise AssertionError('Provider forbidden in cold replay')
def connect():return psycopg.connect(sys.argv[1],options='-c default_transaction_read_only=on')
p=PrincipalContext.model_validate_json(sys.argv[2])
app=compose_runtime(connect,NoModel(),goal_gap_config=gap_config(),
 goal_gap_authorizer=lambda *a:True,goal_next_authorizer=lambda *a:True)
gap=PostgresGoalGapStore(app.connect).get_assessment(p,sys.argv[5])
app.answering.reauthorize(p,gap.released)
saved=app.goal_next.read(p,sys.argv[3],sys.argv[4]);assert saved.status=='completed'
print(hashlib.sha256(saved.answer.model_dump_json().encode()).hexdigest())
"""
    cold = subprocess.run(
        [
            sys.executable,
            "-c",
            script,
            dsn,
            reader.model_dump_json(),
            goal.goal_id,
            saved.run_id,
            assessment.assessment_id,
        ],
        capture_output=True,
        text=True,
        timeout=60,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert cold.returncode == 0, cold.stderr
    assert (
        cold.stdout.strip() == hashlib.sha256(saved.answer.model_dump_json().encode()).hexdigest()
    )
    record_property("native_shared_discovery", json.dumps(proof))


@pytest.mark.parametrize("originals_only", [False, True])
def test_native_product_multi_question_search_keeps_embedding_policy_and_replays(
    maintained,
    monkeypatch,
    originals_only,
):
    app, _model, reader, _goal = maintained
    owners = [
        register_object(app.objects, reader.tenant_id, name, "product-" + name)
        for name in ("Beta", "Gamma")
    ]
    for owner in owners:
        seed(
            app.connect,
            app.evidence,
            app.objects,
            reader.tenant_id,
            owner,
            f"{owner.canonical_name} requires security clearance before launch.",
        )
    queries, batches = [], []

    class ForbiddenEmbedding:
        def embed(self, texts):
            raise AssertionError("Product Search must not call an embedding transport")

    class CountingCursor(psycopg.Cursor):
        def execute(self, query, params=None, **kwargs):
            if "WITH query_inputs AS MATERIALIZED" in str(query):
                queries.append(str(query))
            return super().execute(query, params, **kwargs)

    connect = app.database_scope._connect

    def counted_connect():
        connection = connect()
        connection.cursor_factory = CountingCursor
        return connection

    monkeypatch.setattr(app.database_scope, "_connect", counted_connect)
    monkeypatch.setattr(app.object_states, "_embedding_transport", ForbiddenEmbedding())
    native_many = app.object_states.search_many

    def record_batch(*args, **kwargs):
        results = native_many(*args, **kwargs)
        batches.append((args, kwargs, results))
        return results

    monkeypatch.setattr(app.object_states, "search_many", record_batch)
    questions = tuple(owner.canonical_name + " security clearance" for owner in owners)

    class ProductModel:
        calls = 0

        def deliberate(self, turn):
            self.calls += 1
            if self.calls == 1:
                queries.clear()
                return SemanticTurnResponse(calls=(SearchCall(questions=questions),))
            assert len(queries) == (0 if originals_only else 1)
            segments = []
            if originals_only:
                assert not batches  # Explicit original-only Search adds no derived State.
                for owner in owners:
                    source = next(
                        item
                        for context in (
                            *(search.results for search in turn.search_results),
                            turn.context,
                        )
                        for item in context.visible_evidence
                        if owner.canonical_name in item.content
                    )
                    segments.append(
                        AnswerSegment(
                            text=owner.canonical_name
                            + " requires security clearance before launch.",
                            factual=True,
                            citation_handles=(source.handle,),
                        )
                    )
            else:
                assert len(batches) == 1
                args, limits, results = batches[0]
                assert args[3] == questions
                assert limits["embedding_discovery"] is False
                assert {
                    key: limits[key]
                    for key in (
                        "max_objects",
                        "max_entries",
                        "max_characters",
                    )
                } == {"max_objects": 20, "max_entries": 64, "max_characters": 40_000}
                assert results == tuple(
                    app.object_states.search(*args[:3], question, **limits)
                    for question in questions
                )
                for owner in owners:
                    entry = next(
                        entry
                        for state in turn.object_local_states
                        for entry in state.entries
                        if owner.canonical_name in entry.statement
                    )
                    segments.append(
                        AnswerSegment(
                            text=entry.statement,
                            factual=True,
                            citation_handles=entry.supporting_evidence_handles,
                            state_entry_version_ids=(entry.entry_version_id,),
                        )
                    )
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=tuple(segments),
                        coverage_statement="The two clearance requirements.",
                    ),
                )
            )

    model = ProductModel()
    monkeypatch.setattr(app.semantic_loop, "_model", model)
    request = QuestionRequest(
        tenant_id=reader.tenant_id,
        principal=reader,
        question_run_id=RunId("native-product-batch-" + str(originals_only)),
        question=(
            "What do the original source records say about Beta and Gamma?"
            if originals_only
            else "What is Alpha's status?"
        ),
        config=SemanticExecutionConfig(product_question=True),
    )
    request = request.model_copy(update={"snapshot": app.answering.freeze_product_request(request)})
    released = app.answering.ask_with_receipt(request)
    assert len(released.answer.segments) == 2
    assert released.answer.searches == 1 and model.calls == 2
    app.answering.reauthorize(reader, released)
    replay = app.answering.ask_with_receipt(request)
    assert replay.answer.replayed and model.calls == 2
    assert replay.answer.segments == released.answer.segments
    assert len(batches) == (0 if originals_only else 1)
