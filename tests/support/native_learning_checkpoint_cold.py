"""Fresh-process, provider-free exact checkpoint/completion reader for the native gate."""

import json
import sys
from datetime import datetime
from pathlib import Path

import psycopg

from fyralis.app import compose_runtime
from fyralis.app.goal_reasoning import GoalReasoningSession, goal_update_steps
from fyralis.foundation import FrozenClock, PrincipalContext
from fyralis.semantic_loop import (
    CapabilityReference,
    PostgresInvestigationStore,
    PostgresObjectLocalStateStore,
)
from fyralis.semantic_loop.learning import PostgresLearningStateWriter
from fyralis.semantic_loop.scientific_learning import (
    PostgresScientificLearningLoop,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
)
from fyralis_evaluation.goals.gap_cases import gap_config
from scripts.qualify_learning_saved_flow import SQL_PROOF, ReplayCursor, fingerprints


class NoModel:
    def __getattr__(self, name):
        def forbidden(*args, **kwargs):
            raise AssertionError("No cold provider: " + name)

        return forbidden


def main(path):
    data = json.loads(Path(path).read_text())

    def connect():
        return psycopg.connect(dbname=data["database"], cursor_factory=ReplayCursor)

    clock = FrozenClock(datetime.fromisoformat(data["instant"]))
    states = PostgresObjectLocalStateStore(connect, clock=clock)
    loop = PostgresScientificLearningLoop(
        connect,
        NoModel(),
        states,
        PostgresLearningStateWriter(connect, states, clock=clock),
        PostgresInvestigationStore(connect, clock=clock),
        clock=clock,
    )
    before = fingerprints(connect)
    result = loop.run_pass_with_tools(
        ScientificLearningFrontierRequest.model_validate_json(json.dumps(data["frontier"])),
        ScientificLearningSeedRequest.model_validate_json(json.dumps(data["seed"])),
    )
    assert result.replayed
    assert result.model_dump(mode="json") == {**data["outcome"], "replayed": True}
    with connect() as connection:
        checkpoint, context = connection.execute(
            "SELECT pass.budget_checkpoints,conversation.issued_context FROM "
            "semantic_runs.learning_passes pass JOIN semantic_runs.learning_seeds seed "
            "USING(tenant_id,learning_run_id) JOIN semantic_runs.learning_conversations "
            "conversation USING(tenant_id,seed_id) WHERE pass.learning_run_id=%s",
            (data["frontier"]["learning_run_id"],),
        ).fetchone()
    assert checkpoint == [data["checkpoint"]]
    assert context["working_explanation"] == data["account"]
    reader = PrincipalContext.model_validate_json(json.dumps(data["principal"]))
    app = compose_runtime(
        connect,
        NoModel(),
        goal_gap_config=gap_config(),
        goal_gap_authorizer=lambda p, g: True,
        goal_graph_reader_authorizer=lambda p, g: True,
        goal_next_authorizer=lambda p, g: True,
        goal_gap_worker_authorizer=lambda p: True,
    )
    if result.status == "budget_paused":
        assert (
            app.goal_gaps.inspect_refresh(reader, data["goal_id"], data["refresh_id"]).status
            == "pending"
        )
    else:
        references = tuple(
            CapabilityReference(capability_id=row["capability_id"], version=row["version"])
            for row in data["capabilities"]
        )
        assert [
            v.record.model_dump(mode="json") for v in loop.capabilities.get_many(reader, references)
        ] == data["capabilities"]
        session = GoalReasoningSession(
            app.answering,
            app.semantic_loop,
            goal_update_steps(app.goal_gaps, app.goal_next, reader, (data["refresh_id"],)),
        )
        assert session.completed and session.turn is None
        session.close()
        gap = app.goal_gaps._store.get_assessment(reader, data["assessment_id"])
        assert gap.released.answer.model_dump(mode="json") == data["gap_answer"]
        assert (
            app.goal_next.read(reader, data["goal_id"], data["next_id"]).answer.model_dump(
                mode="json"
            )
            == data["next_answer"]
        )
    assert fingerprints(connect) == before
    assert SQL_PROOF.get("write_attempts", 0) == 0
    print(
        json.dumps(
            {
                "passed": True,
                "status": result.status,
                "providers": 0,
                "unchanged_scopes": len(before),
                "sql": dict(SQL_PROOF),
            }
        )
    )


if __name__ == "__main__":
    main(sys.argv[1])
