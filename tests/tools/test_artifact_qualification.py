import json
from pathlib import Path

import pytest

from fyralis.app.work_artifacts import WorkArtifactService
from fyralis.connectors.operations.local_formats import read_table
from fyralis.foundation import AccessLabel, FrozenClock
from fyralis.tools import PostgresActionExecutor, ToolDispatcher, ToolInvocation
from fyralis.tools.artifact_qualification import (
    ArtifactQualificationService,
    qualification_bindings,
)
from fyralis.tools.tabular import TabularFixture
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_dispatch import NOW, P, setup
from tests.tools.test_tabular import spec


@pytest.fixture(scope="module")
def database(action_database):
    with action_database() as c:
        c.execute(Path("migrations/tool_execution/008_artifact_qualifications.sql").read_text())
    return action_database


def test_native_wrong_candidate_corrected_activation_invocation_restart_withdrawal(
    database, tmp_path
):
    store = WorkArtifactService(
        {"local": (tmp_path, AccessLabel(tenant_id=P.tenant_id))}, authorize=lambda p, r: p == P
    )
    cases = (
        TabularFixture([{"id": "x", "value": "1"}], [{"id": "x", "actual": "1"}], "consistent"),
        TabularFixture([{"id": "x", "value": "2"}], [{"id": "x", "actual": "1"}], "mismatch"),
        TabularFixture([{"id": "x", "value": ""}], [{"id": "x", "actual": "1"}], "unknown"),
    )

    def host():
        service = ArtifactQualificationService(
            database,
            artifacts=store,
            profiles={"comparison": cases},
            authorize=lambda p, r, a: p == P,
            decode_table=read_table,
        )
        bindings = qualification_bindings("jira", service)
        _, state, _ = setup()
        grants = {
            b.ref: state["grant"].model_copy(
                update={"tool": b.ref, "effect": b.effect, "resource_ids": frozenset({"local"})}
            )
            for b in bindings
        }
        dispatcher = ToolDispatcher(
            connections=lambda _: state["connection"],
            grants=lambda p, t: grants.get(t),
            effects=PostgresActionExecutor(database),
            clock=FrozenClock(NOW),
        )
        for binding in bindings:
            dispatcher.register(binding)
        return service, dispatcher, bindings

    _service, d, bindings = host()

    def call(name, command, **payload):
        binding = next(b for b in bindings if b.ref.tool_id == name)
        invocation = ToolInvocation(
            command_id=command, tool=binding.ref, arguments_json=json.dumps(payload)
        )
        return d.invoke(P, invocation), invocation

    bad = store.put(
        P,
        "bad",
        "local",
        "candidate-bad",
        spec("greater_or_equal").model_dump_json().encode(),
        "application/json",
    )
    result, _ = call(
        "qualified.qualify",
        "bad-qualify",
        candidate=bad.model_dump(mode="json"),
        profile_id="comparison",
    )
    assert result.status == "rejected" and result.feedback.code == "qualification_failed"
    candidate = store.put(
        P, "good", "local", "candidate", spec().model_dump_json().encode(), "application/json"
    )
    result, _ = call(
        "qualified.qualify",
        "good-qualify",
        candidate=candidate.model_dump(mode="json"),
        profile_id="comparison",
    )
    assert result.status == "completed", result
    qualification = json.loads(result.data_json)
    identifier = qualification["qualification_id"]
    active, _ = call(
        "qualified.control",
        "activate",
        resource_id="local",
        qualification_id=identifier,
        expected_revision=1,
        action="activate",
    )
    assert json.loads(active.data_json)["active"]
    left = store.put(P, "left", "local", "left", b"id,value\nx,1.1\n", "text/csv")
    right = store.put(P, "right", "local", "right", b"id,actual\nx,1.1\n", "text/csv")
    output, invocation = call(
        "qualified.invoke",
        "run",
        resource_id="local",
        qualification_id=identifier,
        left=left.model_dump(mode="json"),
        right=right.model_dump(mode="json"),
        output_id="report",
    )
    assert output.status == "completed", output
    assert json.loads(json.loads(output.data_json)["summary_json"])["status"] == "consistent"
    report = json.loads(output.data_json)["artifacts"][0]
    checked, _ = call(
        "qualified.verify",
        "verify-output",
        request=json.loads(invocation.arguments_json),
        report=report,
    )
    assert checked.status == "completed" and json.loads(checked.data_json)["valid"], checked
    from fyralis.tools import ArtifactRef

    actual = ArtifactRef.model_validate(report)
    forged = store.put(
        P,
        "forged",
        "local",
        "forged",
        b'{"status":"consistent"}',
        "application/json",
        sources=store.manifest(P, actual).sources,
    )
    bad_check, _ = call(
        "qualified.verify",
        "verify-forged",
        request={**json.loads(invocation.arguments_json), "output_id": "forged"},
        report=forged.model_dump(mode="json"),
    )
    assert bad_check.status == "completed"
    assert not json.loads(bad_check.data_json)["checks"]["artifact_readback"]
    _service, d, bindings = host()
    assert d.invoke(P, invocation).data_json == output.data_json
    revoked, _ = call(
        "qualified.control",
        "withdraw",
        resource_id="local",
        qualification_id=identifier,
        expected_revision=2,
        action="withdraw",
    )
    assert not json.loads(revoked.data_json)["active"]
    _service, d, bindings = host()
    d.reauthorize(P, invocation, result=output)
    assert not d.result_is_current(P, invocation, output)
    failed, _ = call(
        "qualified.invoke",
        "new-run",
        resource_id="local",
        qualification_id=identifier,
        left=left.model_dump(mode="json"),
        right=right.model_dump(mode="json"),
        output_id="report2",
    )
    assert failed.status == "rejected" and failed.feedback.code == "qualification_inactive"
    assert store.head(P, "local", "report2") is None
