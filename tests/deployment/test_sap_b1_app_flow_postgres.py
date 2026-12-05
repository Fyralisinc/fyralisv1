"""Real SAP grounding and app original reads; never run semantic execution."""

from datetime import timedelta

import pytest

from fyralis.connectors.runtime import PostgresAcquisitionState
from fyralis.evidence import EvidenceLedger, OutboxClaimConflict
from fyralis.foundation import FrozenClock
from fyralis.tools import ToolInvocation
from tests.deployment.test_sap_b1_demo import demo
from tests.support.sap_b1_native import NOW, canonical_fixture


def assert_native_app_controls(connect, installation, *, clock):
    """Original read failures are actionable and corrected at the actual tool boundary."""
    rows = demo.grounding_inventory(connect, installation)
    ids = tuple(row[1] for row in rows)
    dispatcher, ref, principal = demo.app_dispatcher(
        connect, installation, issued_ids=ids, clock=clock
    )
    request = ToolInvocation(
        command_id="original-source-read",
        tool=ref,
        arguments_json='{"resource_id":"' + ids[0] + '"}',
    )
    allowed = dispatcher.invoke(principal, request)
    assert allowed.status == "completed"
    denied = dispatcher.invoke(principal.model_copy(update={"compartments": frozenset()}), request)
    assert denied.status == "rejected" and denied.feedback.message
    assert denied.data_json is None
    assert dispatcher.invoke(principal, request).data_json == allowed.data_json
    # Issuance cannot be replaced by guessing another native ID.
    other = request.model_copy(update={"arguments_json": '{"resource_id":"not-issued"}'})
    denied = dispatcher.invoke(principal, other)
    assert denied.status == "rejected" and denied.feedback.code == "unissued_evidence"
    assert dispatcher.invoke(principal, request).status == "completed"
    from fyralis.foundation import TenantId

    denied = dispatcher.invoke(
        principal.model_copy(update={"tenant_id": TenantId("another-tenant")}), request
    )
    assert denied.status == "rejected" and denied.data_json is None
    state = PostgresAcquisitionState(connect)
    events = tuple(
        decision[0]
        for decision in _query(
            connect,
            "SELECT event_id FROM evidence.route_outbox WHERE tenant_id=%s ORDER BY event_id",
            (installation.tenant_id,),
        )
    )
    ledger = EvidenceLedger(connect, clock=clock)
    claimed = ledger.claim_outbox_events(
        installation.tenant_id, events, "handoff-only", clock.now() + timedelta(minutes=1)
    )
    assert len(claimed) == len(ids)
    state.set_paused(
        installation,
        paused=True,
        operator_id="test-operator",
        reason="explicit authority withdrawal",
        now=clock.now(),
    )
    # Attempt reads/claims/ACK before any Python authorization reevaluation.
    denied = dispatcher.invoke(principal, request)
    assert denied.status == "rejected" and denied.data_json is None
    assert (
        ledger.claim_outbox_events(
            installation.tenant_id, events, "other-worker", clock.now() + timedelta(minutes=1)
        )
        == ()
    )
    with pytest.raises(OutboxClaimConflict):
        ledger.acknowledge_outbox(installation.tenant_id, events[0], "handoff-only")
    with pytest.raises(OutboxClaimConflict):
        ledger.acknowledge_outbox_batch(installation.tenant_id, events, "handoff-only")
    state.set_paused(
        installation,
        paused=False,
        operator_id="test-operator",
        reason="explicit corrected authority",
        now=clock.now(),
    )
    assert dispatcher.invoke(principal, request).data_json == allowed.data_json
    ledger.acknowledge_outbox_batch(installation.tenant_id, events, "handoff-only")
    assert _query(connect, "SELECT count(*) FROM semantic_runs.runs") == [(0,)]
    return allowed


def _query(connect, sql, parameters=None):
    with connect() as connection:
        return connection.execute(sql, parameters).fetchall()


def test_existing_native_sap_reaches_app_and_replays_without_execution(connection_factory):
    installation, _outcomes, _ = canonical_fixture(
        connection_factory, resources=("Items", "BusinessPartners")
    )
    installation = installation[0]
    clock = FrozenClock(NOW)
    # Current native production registration selects the implemented source policy.
    before = _query(
        connection_factory,
        "SELECT evidence_id, raw_lineage, outcome FROM ingestion.normalized_delivery_receipts ORDER BY evidence_id",
    )
    result = demo.ground_existing(connection_factory, installation, clock=clock)
    assert len(result["decisions"]) == 2
    assert (
        len(demo.read_existing_app(connection_factory, installation, clock=clock)["originals"]) == 2
    )
    repeated = demo.ground_existing(connection_factory, installation, clock=clock)
    assert all(batch["claimed"] == 0 for batch in repeated["batches"])
    assert [d["route_event_id"] for d in repeated["decisions"]] == [
        d["route_event_id"] for d in result["decisions"]
    ]
    assert (
        _query(
            connection_factory,
            "SELECT evidence_id, raw_lineage, outcome FROM ingestion.normalized_delivery_receipts ORDER BY evidence_id",
        )
        == before
    )
    assert_native_app_controls(connection_factory, installation, clock=clock)
