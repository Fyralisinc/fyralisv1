"""Audited collection withdrawal uses native fences, never direct permission rewrites."""

from datetime import timedelta

import pytest

from fyralis.app import sap_b1_authority
from fyralis.app.authorization import AuthorizationCoordinator
from fyralis.app.sap_b1_authority import set_sap_b1_collection_access_v1 as set_access
from fyralis.connectors import (
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
    PostgresAcquisitionState,
)
from fyralis.evidence import EvidenceLedger, OutboxClaimConflict
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from fyralis.ingestion import sap_compartments
from tests.app.test_sap_b1_authority_postgres import completed_grounding_fixture
from tests.support.sap_b1_native import NOW, canonical_fixture, register


def test_collection_access_action_exists():
    assert callable(getattr(sap_b1_authority, "set_sap_b1_collection_access_v1", None))


def decide(connect, current, enabled, **overrides):
    arguments = dict(
        resource="Items",
        enabled=enabled,
        operator_id="lab-operator",
        reason="Manually validated SAP collection permission",
        now=NOW,
    )
    arguments.update(overrides)
    set_access(connect, current, **arguments)


def add_aliases(connect, current):
    state = PostgresAcquisitionState(connect)
    for name, lane in (
        ("Items:live", AcquisitionLaneV1.LIVE),
        ("Items:backfill", AcquisitionLaneV1.BACKFILL),
    ):
        state.register_resource(
            AcquisitionResourceV1(
                tenant_id=current.tenant_id,
                source_instance_id=current.source_instance_id,
                connector_installation_id=current.connector_installation_id,
                installation_generation=current.installation_generation,
                resource_id=name,
                lane=lane,
                range_start=NOW - timedelta(days=1) if lane == AcquisitionLaneV1.BACKFILL else None,
                range_end=NOW if lane == AcquisitionLaneV1.BACKFILL else None,
            ),
            now=NOW,
        )
    return state


def rows(connect, table):
    with connect() as connection:
        return connection.execute(
            f"SELECT to_jsonb(t) FROM {table} t ORDER BY to_jsonb(t)::text"
        ).fetchall()


def test_withdrawal_native_reads_claim_ack_and_restoration(connection_factory):
    installations, outcomes, _ = canonical_fixture(
        connection_factory, resources=("Items", "BusinessPartners")
    )
    current = installations[0]
    state = add_aliases(connection_factory, current)
    principal = PrincipalContext(
        tenant_id=current.tenant_id,
        principal_id=PrincipalId("lab-reader"),
        compartments=sap_compartments(str(current.source_instance_id)),
        policy_version=1,
    )
    authorization = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))
    ready = []
    for outcome in outcomes:
        completed_grounding_fixture(connection_factory, outcome, current=current)
        decision = authorization.evaluate(
            tenant_id=current.tenant_id,
            grounding_work_id=outcome.grounding_work_id,
            principal=principal,
        )
        assert decision.decision == "READY_FOR_THINK"
        ready.append(decision)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    target, unaffected = ready
    assert ledger.get(current.tenant_id, target.evidence_id, principal)
    assert (
        len(
            ledger.claim_outbox_events(
                current.tenant_id, (target.route_event_id,), "held", NOW + timedelta(minutes=1)
            )
        )
        == 1
    )
    lease = state.acquire_next_lease(
        current,
        owner_id="before-loss",
        now=NOW,
        ttl=timedelta(minutes=1),
        resource_id="Items:backfill",
    )
    state.reserve_sap_b1_provider_attempt(current, lease, expected_cursor_version=0, now=NOW)
    cursors = state.registered_resource_cursors(current)
    with connection_factory() as connection:
        slots = connection.execute(
            "SELECT resource_id,provider_attempts_for_cursor FROM connector_runtime.ingestion_resources ORDER BY resource_id"
        ).fetchall()
    durable = {
        table: rows(connection_factory, table)
        for table in (
            "connector_runtime.raw_capture_attempts",
            "ingestion.normalized_delivery_receipts",
        )
    }
    decide(connection_factory, current, False)
    assert ledger.get(current.tenant_id, target.evidence_id, principal) is None
    assert ledger.get_many(current.tenant_id, (target.evidence_id,), principal) == ()
    assert {
        item.evidence_id for item in ledger.through_sequence(current.tenant_id, 100, principal)
    } == {unaffected.evidence_id}
    assert ledger.get(current.tenant_id, unaffected.evidence_id, principal)
    for acknowledge in (ledger.acknowledge_outbox,):
        with pytest.raises(OutboxClaimConflict):
            acknowledge(current.tenant_id, target.route_event_id, "held")
    with pytest.raises(OutboxClaimConflict):
        ledger.acknowledge_outbox_batch(current.tenant_id, (target.route_event_id,), "held")
    ledger.release_outbox_batch(current.tenant_id, (target.route_event_id,), "held")
    assert (
        ledger.claim_outbox_events(
            current.tenant_id, (target.route_event_id,), "blocked", NOW + timedelta(minutes=1)
        )
        == ()
    )
    with pytest.raises(AcquisitionStateConflict):
        state.resource_for_lease(current, lease, now=NOW)
    with pytest.raises(AcquisitionStateConflict):
        state.acquire_next_lease(
            current,
            owner_id="blocked",
            now=NOW,
            ttl=timedelta(minutes=1),
            resource_id="Items:backfill",
        )
    decide(connection_factory, current, False)
    assert state.registered_resource_cursors(current) == cursors
    with connection_factory() as connection:
        assert (
            connection.execute(
                "SELECT resource_id,provider_attempts_for_cursor FROM connector_runtime.ingestion_resources ORDER BY resource_id"
            ).fetchall()
            == slots
        )
    assert all(rows(connection_factory, table) == before for table, before in durable.items())
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT resource_id,lane,event_kind,operator_id,reason FROM connector_runtime.ingestion_operator_events ORDER BY resource_id,lane"
        ).fetchall() == [
            (name, lane, "pause", "lab-operator", "Manually validated SAP collection permission")
            for name, lane in (
                ("Items", "live"),
                ("Items:backfill", "backfill"),
                ("Items:live", "live"),
            )
        ]
        assert (
            connection.execute(
                "SELECT enabled,lease_owner_id,lease_token_digest,lease_expires_at FROM connector_runtime.ingestion_resources WHERE resource_id LIKE 'Items%'"
            ).fetchall()
            == [(False, None, None, None)] * 3
        )
    decide(connection_factory, current, True)
    decide(connection_factory, current, True)
    assert ledger.get(current.tenant_id, target.evidence_id, principal)
    assert (
        len(
            ledger.claim_outbox_events(
                current.tenant_id, (target.route_event_id,), "restored", NOW + timedelta(minutes=1)
            )
        )
        == 1
    )
    ledger.acknowledge_outbox(current.tenant_id, target.route_event_id, "restored")
    state.acquire_next_lease(
        current,
        owner_id="restored",
        now=NOW,
        ttl=timedelta(minutes=1),
        resource_id="Items:backfill",
    )
    with pytest.raises(AcquisitionStateConflict):
        state.resource_for_lease(current, lease, now=NOW)
    assert len(rows(connection_factory, "connector_runtime.ingestion_operator_events")) == 6


@pytest.mark.parametrize(
    "change",
    [
        {"tenant_id": "foreign-company"},
        {"source_instance_id": "foreign-source"},
        {"connector_installation_id": "foreign-installation"},
        {"installation_generation": 2},
        {"authority_digest": "f" * 64},
        {"credential_reference": "secret://other"},
        {"max_concurrent_leases": 3},
        {"source_type": "other"},
    ],
)
def test_reject_wrong_exact_installation_without_effect(connection_factory, change):
    current = register(connection_factory)[0]
    before = rows(connection_factory, "connector_runtime.ingestion_resources")
    with pytest.raises((AcquisitionStateConflict, PermissionError)):
        decide(connection_factory, current.model_copy(update=change), False)
    assert rows(connection_factory, "connector_runtime.ingestion_resources") == before
    assert rows(connection_factory, "connector_runtime.ingestion_operator_events") == []
    decide(connection_factory, current, False)
    decide(connection_factory, current, True)


@pytest.mark.parametrize(
    "arguments",
    [
        {"resource": "Unknown"},
        {"resource": "Items:backfill"},
        {"resource": "Orders"},
        {"enabled": 1},
        {"operator_id": " "},
        {"reason": " "},
        {"now": NOW.replace(tzinfo=None)},
    ],
)
def test_invalid_decision_does_not_grant_scope(connection_factory, arguments):
    current = register(connection_factory)[0]
    before = rows(connection_factory, "connector_runtime.ingestion_resources")
    with pytest.raises((ValueError, TypeError, AcquisitionStateConflict)):
        decide(connection_factory, current, True, **arguments)
    assert rows(connection_factory, "connector_runtime.ingestion_resources") == before
    assert rows(connection_factory, "connector_runtime.ingestion_operator_events") == []


@pytest.mark.parametrize("paused,enabled", [(True, True), (False, False)])
def test_collection_restoration_preserves_global_state_and_missing_aliases(
    connection_factory, paused, enabled
):
    current = register(connection_factory)[0]
    with connection_factory() as connection:
        connection.execute(
            "UPDATE connector_runtime.ingestion_installations SET paused=%s,enabled=%s",
            (paused, enabled),
        )
    decide(connection_factory, current, False)
    decide(connection_factory, current, True)
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT paused,enabled FROM connector_runtime.ingestion_installations"
        ).fetchone() == (paused, enabled)
        assert connection.execute(
            "SELECT count(*) FROM connector_runtime.ingestion_resources"
        ).fetchone() == (2,)


@pytest.mark.parametrize(
    "bindings",
    [
        (),
        (("Items", "live"),),
        ((" ", AcquisitionLaneV1.LIVE),),
        (("Items", AcquisitionLaneV1.LIVE),) * 2,
        (("Items", AcquisitionLaneV1.LIVE),) * 4,
    ],
)
def test_native_resource_bindings_rejected_before_database(bindings):
    from tests.support.sap_b1_native import installation

    def forbidden_connect():
        raise AssertionError("invalid bindings reached database")

    with pytest.raises(ValueError):
        PostgresAcquisitionState(forbidden_connect).set_resource_access(
            installation(),
            resource_bindings=bindings,
            enabled=False,
            operator_id="lab-operator",
            reason="manual withdrawal",
            now=NOW,
        )


def test_resource_audit_forward_upgrade_and_reapply_preserves_old_events(
    empty_postgres_database_url,
):
    from dataclasses import replace
    from pathlib import Path

    import psycopg

    from fyralis.app.migrations import apply_migrations, load_migration_bundle

    root = Path(__file__).parents[2] / "migrations"
    relative = "connector_runtime/064_sap_b1_resource_access_audit.sql"
    current_bundle = load_migration_bundle(root)
    runtime = next(c for c in current_bundle.components if c.name == "connector_runtime")
    boundary = runtime.migrations.index(relative) + 1
    # Rehearse this specific historical upgrade, even after independent migrations follow it.
    bundle = replace(
        current_bundle,
        components=tuple(
            replace(component, migrations=component.migrations[:boundary])
            if component.name == "connector_runtime"
            else component
            for component in current_bundle.components
        ),
    )
    prior = replace(
        bundle,
        components=tuple(
            replace(component, migrations=component.migrations[:-1])
            if component.name == "connector_runtime"
            else component
            for component in bundle.components
        ),
    )
    assert (
        sum(len(c.migrations) for c in bundle.components)
        == sum(len(c.migrations) for c in prior.components) + 1
    )
    assert (
        next(c for c in bundle.components if c.name == "connector_runtime").migrations[-1]
        == relative
    )
    with psycopg.connect(empty_postgres_database_url) as connection:
        apply_migrations(connection, prior)

    def connect():
        return psycopg.connect(empty_postgres_database_url)

    current = register(connect)[0]
    state = PostgresAcquisitionState(connect)
    state.set_paused(
        current, paused=True, operator_id="prior-operator", reason="old pause", now=NOW
    )
    state.set_paused(
        current, paused=False, operator_id="prior-operator", reason="old resume", now=NOW
    )
    with connect() as connection:
        connection.execute(
            """INSERT INTO connector_runtime.ingestion_operator_events (
            tenant_id,source_instance_id,connector_installation_id,installation_generation,
            event_kind,operator_id,reason,resource_id,lane,occurred_at)
            VALUES (%s,%s,%s,1,'cursor_reset','prior-operator','old reset','Items','live',%s)""",
            (current.tenant_id, current.source_instance_id, current.connector_installation_id, NOW),
        )
    old_events = rows(connect, "connector_runtime.ingestion_operator_events")
    with connect() as connection:
        apply_migrations(connection, bundle)
        connection.execute((root / relative).read_text())
        connection.execute((root / relative).read_text())
        # The named upgrade must also continue to the complete current artifact.
        apply_migrations(connection, current_bundle)
        assert connection.execute(
            "SELECT count(*) FROM fyralis_migrations.applied_migrations"
        ).fetchone() == (sum(len(c.migrations) for c in current_bundle.components),)
    assert rows(connect, "connector_runtime.ingestion_operator_events") == old_events
    decide(connect, current, False)
    decide(connect, current, True)
    with connect() as connection:
        for kind, resource, lane in (
            ("pause", None, "live"),
            ("resume", "Items", None),
            ("cursor_reset", None, None),
        ):
            with pytest.raises(psycopg.errors.CheckViolation), connection.transaction():
                connection.execute(
                    """INSERT INTO connector_runtime.ingestion_operator_events (
                    tenant_id,source_instance_id,connector_installation_id,installation_generation,
                    event_kind,operator_id,reason,resource_id,lane,occurred_at)
                    VALUES (%s,%s,%s,1,%s,'invalid','invalid',%s,%s,%s)""",
                    (
                        current.tenant_id,
                        current.source_instance_id,
                        current.connector_installation_id,
                        kind,
                        resource,
                        lane,
                        NOW,
                    ),
                )
