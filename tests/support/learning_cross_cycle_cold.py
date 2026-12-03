"""Fresh-process, provider-forbidden replay for the cross-cycle native fixture."""

import json
import sys
from datetime import datetime
from pathlib import Path

import psycopg

from fyralis.foundation import FrozenClock
from fyralis.semantic_loop import (
    CapabilityReference,
    PostgresInvestigationStore,
    PostgresObjectLocalStateStore,
)
from fyralis.semantic_loop.errors import SemanticRunConflict
from fyralis.semantic_loop.learning import PostgresLearningStateWriter
from fyralis.semantic_loop.scientific_learning import (
    PostgresScientificLearningLoop,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
)
from scripts.qualify_learning_saved_flow import SQL_PROOF, ReplayCursor, fingerprints


class NoModel:
    def __getattr__(self, name):
        def forbidden(*args, **kwargs):
            raise AssertionError("No replay inference: " + name)

        return forbidden


def main(path):
    data = json.loads(Path(path).read_text())

    def connect():
        connection = psycopg.connect(dbname=data["database"], cursor_factory=ReplayCursor)
        assert connection.execute(
            "SELECT oid FROM pg_database WHERE datname=current_database()"
        ).fetchone() == (data["oid"],)
        # Return a clean connection: Retrieval establishes repeatable-read/read-only
        # before its first query. This guard must not start the caller's transaction.
        connection.commit()
        return connection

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
    denied = False
    try:
        for item in data["cycles"]:
            seed = ScientificLearningSeedRequest.model_validate_json(json.dumps(item["seed"]))
            outcome = loop.run_pass_with_tools(
                ScientificLearningFrontierRequest.model_validate_json(json.dumps(item["frontier"])),
                seed,
            )
            assert outcome.replayed
            assert [r.model_dump(mode="json") for r in outcome.outcomes] == item["outcomes"]
    except (PermissionError, SemanticRunConflict):
        assert data.get("expect_withdrawal"), "Unexpected replay authority rejection"
        denied = True
    assert denied == data.get("expect_withdrawal", False)
    references = tuple(
        CapabilityReference(capability_id=r["capability_id"], version=r["version"])
        for r in data["records"]
    )
    if not denied:
        assert [
            v.record.model_dump(mode="json")
            for v in loop.capabilities.get_many(seed.principal, references, review=False)
        ] == data["records"]
    assert fingerprints(connect) == before
    assert SQL_PROOF.get("write_attempts", 0) == 0
    print(
        json.dumps(
            {
                "passed": True,
                "provider_calls": 0,
                "cycles": len(data["cycles"]),
                "withdrawal_rejected": denied,
                "unchanged_scopes": len(before),
                "sql": dict(SQL_PROOF),
            }
        )
    )


if __name__ == "__main__":
    main(sys.argv[1])
