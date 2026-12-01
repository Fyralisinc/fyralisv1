"""Exact fresh-process company lifecycle readback with no inference or durable writes."""

import json
import sys
from datetime import datetime
from pathlib import Path

import psycopg

from fyralis.app import compose_runtime
from fyralis.app.capability_requests import CapabilityOperationGrant
from fyralis.foundation import FrozenClock, PrincipalContext
from fyralis.semantic_loop import CapabilityReference
from scripts.qualify_learning_saved_flow import SQL_PROOF, ReplayCursor, fingerprints
from tests.support.app_shared_identity_batch import CONFIG


class NoCalls:
    def __getattr__(self, name):
        def forbidden(*args, **kwargs):
            raise AssertionError("No model/company dispatch on cold recovery: " + name)

        return forbidden


def main(path):
    data = json.loads(Path(path).read_text())

    def connect():
        return psycopg.connect(data["dsn"], cursor_factory=ReplayCursor)

    origin = PrincipalContext.model_validate_json(json.dumps(data["origin"]))
    planner = PrincipalContext.model_validate_json(json.dumps(data["planner"]))
    grants = {
        name: CapabilityOperationGrant.model_validate_json(json.dumps(grant))
        for name, grant in data["grants"].items()
    }
    app = compose_runtime(
        connect,
        NoCalls(),
        scientific_learning_model=NoCalls(),
        semantic_config=CONFIG,
        clock=FrozenClock(datetime.fromisoformat(data["instant"])),
        capability_operation_learning_principal=origin,
        capability_operation_authorizer=lambda p, o: (
            grants.get(str(p.principal_id)) if str(o) == data["provider"] else None
        ),
        goal_gap_authorizer=lambda p, g: True,
        goal_gap_reader_authorizer=lambda p, g: True,
    )
    before = fingerprints(connect)
    request = app.capability_requests.get(planner, data["request"]["request_id"])
    assert request.model_dump(mode="json") == data["request"]
    history = app.capability_requests.history(planner, request.request_id)
    assert [row.model_dump(mode="json") for row in history] == data["request_history"]
    capabilities = app.capabilities.get_many(
        origin,
        tuple(
            CapabilityReference(capability_id=row["capability_id"], version=row["version"])
            for row in data["capabilities"]
        ),
    )
    assert [view.record.model_dump(mode="json") for view in capabilities] == data["capabilities"]
    current = app.goal_gaps.get(origin, data["goal_id"]).current_gap
    assert current.model_dump(mode="json") == data["goal_gap"]
    assert (
        app.goal_gaps.history(origin, data["goal_id"]).model_dump(mode="json")
        == (data["goal_history"])
    )
    assert fingerprints(connect) == before
    assert SQL_PROOF.get("write_attempts", 0) == 0
    print(
        json.dumps(
            {
                "passed": True,
                "providers": 0,
                "writes": SQL_PROOF.get("write_attempts", 0),
                "unchanged_scopes": len(before),
                "sql": dict(SQL_PROOF),
            }
        )
    )


if __name__ == "__main__":
    main(sys.argv[1])
