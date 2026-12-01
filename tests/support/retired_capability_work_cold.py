"""Provider-free saved Work reader under retired operational bindings/tools."""

import json
import sys
from pathlib import Path

import psycopg

from fyralis.app import compose_runtime
from fyralis.app.capability_execution import CapabilityExecutionService
from fyralis.app.demonstrations import DemonstrationService
from fyralis.execution import PostgresWorkStore, WorkRunner, WorkService
from fyralis.foundation import AccessLabel, FrozenClock, PrincipalContext
from fyralis.tools import ToolResource
from scripts.qualify_learning_saved_flow import SQL_PROOF, ReplayCursor, fingerprints
from tests.execution.test_demonstrations import NoCalls
from tests.tools.test_dispatch import NOW, REF, setup


def main(path):
    data = json.loads(Path(path).read_text())
    principal = PrincipalContext.model_validate_json(json.dumps(data["principal"]))

    def connect():
        connection = psycopg.connect(dbname=data["database"], cursor_factory=ReplayCursor)
        assert connection.execute(
            "SELECT oid FROM pg_database WHERE datname=current_database()"
        ).fetchone() == (data["oid"],)
        connection.commit()
        return connection

    runtime = compose_runtime(connect, NoCalls())
    dispatcher, state, _ = setup()
    state["connection"] = state["connection"].model_copy(update={"tenant_id": principal.tenant_id})
    state["grant"] = state["grant"].model_copy(
        update={
            "tenant_id": principal.tenant_id,
            "principal_id": principal.principal_id,
        }
    )
    state["resources"] = (
        ToolResource(
            connection_id="jira",
            resource_id="F-1",
            role="input",
            label=AccessLabel(tenant_id=principal.tenant_id),
        ),
    )
    if data["retire"] in {"tool", "prepared_tool"}:
        dispatcher.withdraw(REF)
    work = WorkService(
        PostgresWorkStore(connect),
        WorkRunner(dispatcher, NoCalls(), clock=FrozenClock(NOW)),
        authorize=lambda *_: True,
    )
    demos = DemonstrationService(
        connect,
        retrieval=runtime.retrieval,
        evidence=runtime.evidence,
        authorize=lambda *_: None,
    )
    execution = CapabilityExecutionService(
        connect,
        capabilities=runtime.capabilities,
        work=work,
        tools=dispatcher,
        authorize=lambda *_: True,
        read_demonstration=demos.read,
        demonstration_basis=demos.basis,
        authorize_demonstration_basis=demos.authorize_basis,
        demonstration_basis_is_current=demos.basis_is_current,
    )
    work.authorize_input = execution.authorize_input
    work.input_is_current = execution.input_is_current
    before = fingerprints(connect)
    result = work.read_saved(principal, data["work_id"])
    assert result.model_dump(mode="json") == data["frame"]
    assert not execution.input_is_current(principal, result.inputs[0])
    assert fingerprints(connect) == before
    assert SQL_PROOF.get("write_attempts", 0) == 0
    assert not state["calls"]
    print(
        json.dumps(
            {
                "passed": True,
                "provider_calls": 0,
                "tool_calls": 0,
                "unchanged_scopes": len(before),
                "sql": dict(SQL_PROOF),
            }
        )
    )


if __name__ == "__main__":
    main(sys.argv[1])
