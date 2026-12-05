import pytest
from psycopg.types.json import Jsonb

from fyralis.app.workflow_authoring_store import (
    AuthoringConflict,
    AuthoringFrame,
    PostgresWorkflowAuthoringStore,
)
from fyralis.execution.preparation_contracts import (
    AskPreparationContext,
    CapabilityBindingRef,
    PreparationCommand,
)
from fyralis.foundation import PrincipalContext, PrincipalId


def test_method_journal_reopens_legacy_and_compact_revisions(
    connection_factory, tenant, instant, record_property
):
    principal = PrincipalContext(
        tenant_id=tenant, principal_id=PrincipalId("teacher"), policy_version=1
    )
    command = PreparationCommand(
        command_id="original",
        instruction="Prepare the handoff document.",
        outcome="A document",
        context=AskPreparationContext(question_run_id="ask"),
        values={"text": "original " * 350},
    )
    origin = AuthoringFrame(
        authoring_id="method",
        revision=1,
        phase="drafting",
        command=command,
        policy_digest="policy",
        actor_object_id="teacher",
        provider_object_id="company",
        instruction_evidence_id="instruction",
        updated_at=instant,
    )
    corrected = origin.model_copy(
        update={
            "revision": 2,
            "command": command.model_copy(update={"values": {"text": "corrected"}}),
        }
    )
    method = CapabilityBindingRef(capability_id="handoff", capability_version=2, binding_version=3)
    activated = origin.model_copy(update={"revision": 3, "phase": "reusable", "method": method})
    store = PostgresWorkflowAuthoringStore(connection_factory)
    for frame in (origin, corrected):
        store.append(
            principal,
            frame,
            expected_revision=frame.revision - 1,
            command_id=str(frame.revision),
            digest=str(frame.revision),
        )
    with connection_factory() as conn:
        # Mix a pre-compaction revision with records written by the current store.
        legacy = corrected.model_dump(mode="json")
        conn.execute(
            "UPDATE tool_execution.workflow_authoring_events SET event_json=%s WHERE revision=2",
            (Jsonb(legacy),),
        )
    store.append(principal, activated, expected_revision=2, command_id="3", digest="3")
    with connection_factory() as conn:
        rows = conn.execute(
            "SELECT event_json FROM tool_execution.workflow_authoring_events ORDER BY revision"
        ).fetchall()
        full_bytes, stored_bytes = conn.execute(
            "SELECT octet_length(%s::jsonb::text), octet_length(event_json::text) "
            "FROM tool_execution.workflow_authoring_events WHERE revision=3",
            (Jsonb(activated.model_dump(mode="json")),),
        ).fetchone()
    assert [row[0] for row in rows[:2]] == [origin.model_dump(mode="json"), legacy]
    assert "command" not in rows[2][0]
    assert stored_bytes < full_bytes
    record_property("full_json_bytes", full_bytes)
    record_property("compact_json_bytes", stored_bytes)
    reopened = PostgresWorkflowAuthoringStore(connection_factory)
    assert reopened.read(principal, "method", revision=1) == origin
    assert reopened.read(principal, "method", revision=2) == corrected
    assert reopened.read(principal, "method") == activated
    assert reopened.command(principal, "method", "2", "2") == corrected
    assert reopened.command(principal, "method", "3", "3") == activated
    assert reopened.command_digest(principal, "method", "3") == "3"
    assert (
        reopened.append(principal, activated, expected_revision=2, command_id="3", digest="3")
        == activated
    )
    assert reopened.activations(principal, method) == (("teacher", activated),)
    assert reopened.capability_activations(principal, "handoff", 2) == (("teacher", activated),)
    # A corrected command differs from its origin and must survive the compact append, too.
    continued = corrected.model_copy(update={"revision": 4})
    reopened.append(principal, continued, expected_revision=3, command_id="4", digest="4")
    assert reopened.read(principal, "method") == continued

    from scripts.compact_database_history import compact_history

    with connection_factory() as conn:
        assert compact_history(conn, str(tenant), limit=1)["method_events"] == 1
        assert compact_history(conn, str(tenant), limit=1)["method_events"] == 0
        compacted = conn.execute(
            "SELECT event_json FROM tool_execution.workflow_authoring_events WHERE revision=2"
        ).fetchone()[0]
        assert "origin_fields_digest" in compacted
        assert compacted["command"] == legacy["command"]
    cold = PostgresWorkflowAuthoringStore(connection_factory)
    assert cold.command(principal, "method", "2", "2") == corrected
    assert cold.capability_activations(principal, "handoff", 2) == (("teacher", activated),)
    assert cold.read(principal, "method") == continued
    with connection_factory() as conn:
        conn.execute(
            "UPDATE tool_execution.workflow_authoring_events SET event_json=%s WHERE revision=2",
            (Jsonb(legacy),),
        )
        conn.execute(
            "UPDATE tool_execution.workflow_authoring_events SET event_json=event_json || %s "
            "WHERE revision=1",
            (Jsonb({"policy_digest": "different"}),),
        )
    with pytest.raises(AuthoringConflict):
        reopened.read(principal, "method")
    assert reopened.read(principal, "method", revision=2) == corrected
