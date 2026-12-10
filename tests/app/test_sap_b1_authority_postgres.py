"""SAP canonical/authority PostgreSQL gates; completed primary is an explicit fixture."""

from dataclasses import replace
from datetime import timedelta

import pytest

from fyralis.app.authorization import (
    AuthorizationCoordinator,
    ItemLifecycleAuthorizationV1,
    ScopeAuthorizationV1,
)
from fyralis.app.sap_b1_authority import current_sap_b1_authority_v1
from fyralis.evidence import EvidenceLedger, OutboxClaimConflict
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from fyralis.ingestion import deserialize_normalized_envelope
from fyralis.ingestion.sap_b1 import sap_compartments
from tests.support.sap_b1_native import (
    NOW,
    QueueConsumer,
    canonical_fixture,
    prepare_canonical_fixture,
    register,
)


def test_exact_historical_sap_item_snapshot_replay_preserves_revocation(connection_factory):
    access = ScopeAuthorizationV1(
        tenant_id="sap-item-replay-test",
        source_instance_id="sap-source",
        scope_kind="item",
        reference_namespace="source.item.key",
        reference_value="source/IncomingPayments/1",
        authority_version=1,
        access_state="allowed",
        required_compartments=frozenset({"sap-company"}),
    )
    lifecycle = ItemLifecycleAuthorizationV1(
        tenant_id=access.tenant_id,
        source_instance_id=access.source_instance_id,
        source_item_key=access.reference_value,
        authority_version=access.authority_version,
        lifecycle_state="active",
    )
    owner = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))
    owner.record_item_snapshot(access, lifecycle, replay_exact_history=True)
    owner.record_scope_access(access.model_copy(update={"authority_version": 2}))
    owner.record_scope_access(
        access.model_copy(update={"authority_version": 4, "access_state": "revoked"})
    )
    owner.record_item_lifecycle(
        lifecycle.model_copy(update={"authority_version": 4, "lifecycle_state": "deleted"})
    )

    def histories_and_heads():
        with connection_factory() as connection:
            return tuple(
                connection.execute(
                    f"SELECT * FROM ingestion.{table} WHERE tenant_id = %s "
                    "ORDER BY authority_version",
                    (access.tenant_id,),
                ).fetchall()
                for table in (
                    "scope_authorization_heads",
                    "item_lifecycle_heads",
                    "scope_authorization_transitions",
                    "item_lifecycle_transitions",
                )
            )

    before = histories_and_heads()
    owner.record_item_snapshot(access, lifecycle, replay_exact_history=True)
    with pytest.raises(ValueError, match="authority version is stale"):
        owner.record_item_snapshot(access, lifecycle)
    with pytest.raises(ValueError, match="authority version is stale"):
        owner.record_item_snapshot(
            access.model_copy(update={"required_compartments": frozenset()}),
            lifecycle,
            replay_exact_history=True,
        )
    for stale_version in (2, 3):
        with pytest.raises(ValueError, match="authority version is stale"):
            owner.record_item_snapshot(
                access.model_copy(update={"authority_version": stale_version}),
                lifecycle.model_copy(update={"authority_version": stale_version}),
                replay_exact_history=True,
            )
    assert histories_and_heads() == before

    owner.record_item_lifecycle(
        lifecycle.model_copy(update={"authority_version": 6, "lifecycle_state": "deleted"})
    )
    before = histories_and_heads()
    with pytest.raises(ValueError, match="authority version is stale"):
        owner.record_item_snapshot(
            access.model_copy(update={"authority_version": 5}),
            lifecycle.model_copy(update={"authority_version": 5}),
            replay_exact_history=True,
        )
    assert histories_and_heads() == before


def test_native_sap_consumer_commits_exact_replay_after_revocation(connection_factory):
    installations, worker, consumer = prepare_canonical_fixture(
        connection_factory, resources=("Items", "BusinessPartners")
    )
    first, following = consumer.deliveries
    outcome = worker.process_one()
    assert outcome.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    installation = installations[0]
    snapshot = deserialize_normalized_envelope(first.message).root.payload
    assert snapshot.revision_order is not None
    successor_version = snapshot.revision_order + 1
    owner = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))
    owner.record_scope_access(
        ScopeAuthorizationV1(
            tenant_id=installation.tenant_id,
            source_instance_id=installation.source_instance_id,
            scope_kind="item",
            reference_namespace="source.item.key",
            reference_value=snapshot.source_item_key,
            authority_version=successor_version,
            access_state="revoked",
            required_compartments=frozenset(),
        )
    )
    owner.record_item_lifecycle(
        ItemLifecycleAuthorizationV1(
            tenant_id=installation.tenant_id,
            source_instance_id=installation.source_instance_id,
            source_item_key=snapshot.source_item_key,
            authority_version=successor_version,
            lifecycle_state="deleted",
        )
    )

    consumer = QueueConsumer(
        [
            first.model_copy(update={"offset": following.offset}),
            following.model_copy(update={"offset": following.offset + 1}),
        ]
    )
    restarted = replace(worker, consumer=consumer)
    replayed, next_outcome = restarted.run_bounded(max_messages=2)
    assert replayed.evidence_id == outcome.evidence_id
    assert next_outcome.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    assert next_outcome.evidence_id != outcome.evidence_id
    assert [commit.offset for commit in consumer.commits] == [1, 2]
    with connection_factory() as connection:
        assert connection.execute(
            """SELECT access.authority_version, access.access_state, lifecycle.authority_version,
                      lifecycle.lifecycle_state
                 FROM ingestion.scope_authorization_heads AS access
                 JOIN ingestion.item_lifecycle_heads AS lifecycle
                   ON lifecycle.tenant_id = access.tenant_id
                  AND lifecycle.source_instance_id = access.source_instance_id
                  AND lifecycle.source_item_key = access.reference_value
                WHERE access.tenant_id = %s AND access.scope_kind = 'item'
                  AND access.reference_value = %s""",
            (installation.tenant_id, snapshot.source_item_key),
        ).fetchall() == [(successor_version, "revoked", successor_version, "deleted")]


def completed_grounding_fixture(connect, outcome, *, current=None):
    """Seed completed primary resolution to isolate release; no production grounding claim."""
    from fyralis.ingestion.sap_b1 import SAP_REFERENCE_NAMESPACE, SAP_RELATIONSHIP
    from fyralis.objects import (
        ObjectKind,
        ObjectRegistry,
        RegisterObjectRequest,
        SourceReferenceInput,
    )

    if current is None:
        current = next(item for item in register(connect) if item.tenant_id == outcome.tenant_id)
    if current.tenant_id != outcome.tenant_id:
        raise ValueError("completed primary fixture installation tenant differs")
    with connect() as connection:
        source_item = connection.execute(
            "SELECT source_item_key FROM evidence.items WHERE tenant_id=%s AND evidence_id=%s AND source_instance_id=%s",
            (current.tenant_id, outcome.evidence_id, current.source_instance_id),
        ).fetchone()[0]
    resource_kind = source_item.split("/")[1]
    registry = ObjectRegistry(connect, EvidenceLedger(connect), clock=FrozenClock(NOW))
    primary = registry.register(
        RegisterObjectRequest(
            tenant_id=current.tenant_id,
            kind=ObjectKind.OTHER,
            canonical_name=f"Fabricated {resource_kind} resource {current.source_instance_id}",
            source_reference=SourceReferenceInput(
                source_instance_id=current.source_instance_id,
                namespace=SAP_REFERENCE_NAMESPACE,
                value="/".join(source_item.split("/")[:2]),
            ),
        ),
        f"sap-explicit-release-fixture:{current.tenant_id}:{current.source_instance_id}:{resource_kind}",
    ).object
    with connect() as connection:
        connection.execute(
            """UPDATE ingestion.grounding_readiness_work SET current_state='GROUNDING_COMPLETE_PENDING_AUTHORIZATION',
            attempt_number=1 WHERE grounding_work_id=%s""",
            (outcome.grounding_work_id,),
        )
        connection.execute(
            """INSERT INTO ingestion.grounding_attempts (tenant_id,grounding_work_id,attempt_number,worker_id,
            extractor_version,resolver_version,source_grounding_policy_version,object_registry_version,decision,
            resolved_count,started_at,completed_at) VALUES (%s,%s,1,'sap-explicit-fixture','sap-explicit-fixture','sap-explicit-fixture',
            'sap_b1-unconfigured-v1',0,'GROUNDING_COMPLETE_PENDING_AUTHORIZATION',1,%s,%s)""",
            (current.tenant_id, outcome.grounding_work_id, NOW, NOW),
        )
        connection.execute(
            """INSERT INTO ingestion.grounding_reference_decisions (tenant_id,grounding_work_id,attempt_number,
            reference_role,relationship,expected_object_kind,source_instance_id,reference_namespace,reference_value,
            resolution_kind,object_id,resolver_version,decided_at) VALUES (%s,%s,1,'primary',%s,'other',%s,%s,%s,
            'resolved',%s,'sap-explicit-fixture',%s)""",
            (
                current.tenant_id,
                outcome.grounding_work_id,
                SAP_RELATIONSHIP,
                current.source_instance_id,
                SAP_REFERENCE_NAMESPACE,
                "/".join(source_item.split("/")[:2]),
                primary.object_id,
                NOW,
            ),
        )
    return current


@pytest.mark.parametrize(
    "mutation",
    [
        "paused",
        "digest",
        "generation",
        "resource_scope",
        "scope_access",
        "missing_runtime",
        "missing_witness",
        "missing_resource",
    ],
)
def test_native_reads_claims_and_ack_reload_before_python_reprojection(
    connection_factory, mutation
):

    from psycopg.types.json import Jsonb

    from fyralis.evidence import EvidenceLedger

    _installations, outcomes, _consumer = canonical_fixture(connection_factory)
    outcome = outcomes[0]
    current = completed_grounding_fixture(connection_factory, outcome)
    principal = PrincipalContext(
        tenant_id=current.tenant_id,
        principal_id=PrincipalId("sap-native-reader"),
        compartments=sap_compartments(str(current.source_instance_id)),
        policy_version=1,
    )
    owner = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))
    ready = owner.evaluate(
        tenant_id=current.tenant_id,
        grounding_work_id=outcome.grounding_work_id,
        principal=principal,
    )
    assert ready.decision == "READY_FOR_THINK"
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    assert ledger.get(current.tenant_id, ready.evidence_id, principal) is not None
    assert len(ledger.get_many(current.tenant_id, (ready.evidence_id,), principal)) == 1
    assert len(ledger.through_sequence(current.tenant_id, 100, principal)) == 1
    assert (
        len(
            ledger.claim_outbox_events(
                current.tenant_id,
                (ready.route_event_id,),
                "held-before-revocation",
                NOW + timedelta(minutes=1),
            )
        )
        == 1
    )
    # Route/evidence tenant binding is mandatory even for a correctly held event.
    for tenant, event_id in (
        (current.tenant_id, "missing-route-event"),
        ("fabricated-foreign-company", ready.route_event_id),
    ):
        with pytest.raises(OutboxClaimConflict):
            ledger.acknowledge_outbox(tenant, event_id, "held-before-revocation")
        with pytest.raises(OutboxClaimConflict):
            ledger.acknowledge_outbox_batch(tenant, (event_id,), "held-before-revocation")
    with connection_factory() as connection:
        witness = connection.execute(
            "SELECT validated_authority FROM ingestion.normalized_delivery_receipts WHERE evidence_id=%s",
            (ready.evidence_id,),
        ).fetchone()[0]
        if mutation == "paused":
            connection.execute(
                "UPDATE connector_runtime.ingestion_installations SET paused=true WHERE tenant_id=%s",
                (current.tenant_id,),
            )
        elif mutation == "digest":
            connection.execute(
                "UPDATE connector_runtime.ingestion_installations SET authority_digest=repeat('f',64) WHERE tenant_id=%s",
                (current.tenant_id,),
            )
        elif mutation == "generation":
            connection.execute(
                "UPDATE connector_runtime.ingestion_installations SET installation_generation=2 WHERE tenant_id=%s",
                (current.tenant_id,),
            )
        elif mutation in {"missing_runtime", "missing_resource"}:
            connection.execute(
                "DELETE FROM connector_runtime.ingestion_resources WHERE tenant_id=%s AND resource_id='Items'",
                (current.tenant_id,),
            )
            if mutation == "missing_runtime":
                connection.execute(
                    "DELETE FROM connector_runtime.ingestion_resources WHERE tenant_id=%s",
                    (current.tenant_id,),
                )
                connection.execute(
                    "DELETE FROM connector_runtime.ingestion_installations WHERE tenant_id=%s",
                    (current.tenant_id,),
                )
        elif mutation == "resource_scope":
            connection.execute(
                "UPDATE connector_runtime.ingestion_resources SET enabled=false WHERE tenant_id=%s AND resource_id='Items'",
                (current.tenant_id,),
            )
        elif mutation == "scope_access":
            connection.execute(
                "UPDATE ingestion.scope_authorization_heads SET access_state='revoked' WHERE tenant_id=%s AND scope_kind='item'",
                (current.tenant_id,),
            )
        else:
            connection.execute(
                "UPDATE ingestion.normalized_delivery_receipts SET validated_authority=NULL WHERE evidence_id=%s",
                (ready.evidence_id,),
            )
        # No Python evaluator/projector runs after this mutation: the retained heads remain READY.
        assert connection.execute(
            "SELECT authorized FROM evidence.evidence_authorization_heads WHERE evidence_id=%s",
            (ready.evidence_id,),
        ).fetchone() == (True,)
    assert ledger.get(current.tenant_id, ready.evidence_id, principal) is None
    assert ledger.get_many(current.tenant_id, (ready.evidence_id,), principal) == ()
    assert ledger.through_sequence(current.tenant_id, 100, principal) == ()
    assert ledger.source_locators(current.tenant_id, (ready.evidence_id,), principal) == {}
    with pytest.raises(OutboxClaimConflict):
        ledger.acknowledge_outbox(current.tenant_id, ready.route_event_id, "held-before-revocation")
    with pytest.raises(OutboxClaimConflict):
        ledger.acknowledge_outbox_batch(
            current.tenant_id, (ready.route_event_id,), "held-before-revocation"
        )
    ledger.release_outbox_batch(
        current.tenant_id, (ready.route_event_id,), "held-before-revocation"
    )
    assert (
        ledger.claim_outbox(current.tenant_id, "after-revocation", 1, NOW + timedelta(minutes=1))
        == ()
    )
    assert (
        ledger.claim_outbox_events(
            current.tenant_id,
            (ready.route_event_id,),
            "after-revocation",
            NOW + timedelta(minutes=1),
        )
        == ()
    )
    with connection_factory() as connection:
        if mutation == "missing_runtime":
            pass
        else:
            connection.execute(
                "UPDATE connector_runtime.ingestion_installations SET paused=false,enabled=true,installation_generation=1,authority_digest=%s WHERE tenant_id=%s",
                (current.authority_digest, current.tenant_id),
            )
        connection.execute(
            "UPDATE ingestion.normalized_delivery_receipts SET validated_authority=%s WHERE evidence_id=%s",
            (Jsonb(witness), ready.evidence_id),
        )
        connection.execute(
            "UPDATE connector_runtime.ingestion_resources SET enabled=true WHERE tenant_id=%s AND resource_id='Items'",
            (current.tenant_id,),
        )
    if mutation == "scope_access":
        with connection_factory() as connection:
            connection.execute(
                "UPDATE ingestion.scope_authorization_heads SET access_state='allowed' WHERE tenant_id=%s AND scope_kind='item'",
                (current.tenant_id,),
            )
    register(connection_factory)
    assert ledger.get(current.tenant_id, ready.evidence_id, principal) is not None
    assert len(ledger.get_many(current.tenant_id, (ready.evidence_id,), principal)) == 1
    assert len(ledger.through_sequence(current.tenant_id, 100, principal)) == 1
    assert (
        len(
            ledger.claim_outbox_events(
                current.tenant_id, (ready.route_event_id,), "corrected", NOW + timedelta(minutes=1)
            )
        )
        == 1
    )
    ledger.acknowledge_outbox(current.tenant_id, ready.route_event_id, "corrected")


def test_native_guard_rejects_pending_custody_then_allows_explicit_completed_authority_fixture(
    connection_factory,
):

    _installations, outcomes, _consumer = canonical_fixture(connection_factory)
    outcome = outcomes[0]
    principal = PrincipalContext(
        tenant_id=outcome.tenant_id,
        principal_id=PrincipalId("sap-pending-reader"),
        compartments=sap_compartments(str(_installations[0].source_instance_id)),
        policy_version=1,
    )
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    assert ledger.get(outcome.tenant_id, outcome.evidence_id, principal) is None
    assert ledger.get_for_grounding(outcome.tenant_id, outcome.evidence_id, principal) is not None
    current = completed_grounding_fixture(connection_factory, outcome)
    assert (
        AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))
        .evaluate(
            tenant_id=current.tenant_id,
            grounding_work_id=outcome.grounding_work_id,
            principal=principal,
        )
        .decision
        == "READY_FOR_THINK"
    )
    assert ledger.get(current.tenant_id, outcome.evidence_id, principal) is not None


def test_native_canonical_receipt_is_sap_and_has_exact_independent_record(connection_factory):
    import json

    from tests.support.sap_b1_simulator import COMPANIES, fixture_records

    installations, outcomes, consumer = canonical_fixture(connection_factory)
    current, outcome = installations[0], outcomes[0]
    assert current.source_type == "sap_b1"
    assert len(consumer.commits) == 1
    assert (
        current_sap_b1_authority_v1(connection_factory, current).installation.source_type
        == "sap_b1"
    )
    with connection_factory() as connection:
        row = connection.execute(
            "SELECT item.content,receipt.outcome,receipt.validated_authority->>'source_type' FROM evidence.items item JOIN ingestion.normalized_delivery_receipts receipt USING(tenant_id,evidence_id) WHERE item.evidence_id=%s",
            (outcome.evidence_id,),
        ).fetchone()
        assert json.loads(row[0]) == fixture_records(COMPANIES[0], "Items")[0]
        assert row[1:] == ("EVIDENCE_STORED_PENDING_GROUNDING", "sap_b1")


def test_sap_cannot_use_synthetic_budget_correction(connection_factory):
    from fyralis.connectors.runtime import (
        AcquisitionLaneV1,
        AcquisitionResourceV1,
        AcquisitionStateConflict,
        PostgresAcquisitionState,
    )

    current = register(connection_factory)[0]
    resource = AcquisitionResourceV1(
        tenant_id=current.tenant_id,
        source_instance_id=current.source_instance_id,
        connector_installation_id=current.connector_installation_id,
        installation_generation=1,
        resource_id="Items",
        lane=AcquisitionLaneV1.LIVE,
    )
    with pytest.raises(AcquisitionStateConflict):
        PostgresAcquisitionState(connection_factory).reset_erp_provider_attempt_budget(
            current, resource, operator_id="fixture", reason="must remain SAP typed", now=NOW
        )


def test_sap_guard_forward_migration_preserves_old_body_and_invoker(
    empty_postgres_database_url,
):
    from dataclasses import replace
    from pathlib import Path

    import psycopg

    from fyralis.app.migrations import apply_migrations, load_migration_bundle

    root = Path(__file__).parents[2] / "migrations"
    bundle = load_migration_bundle(root)
    relative = "connector_runtime/059_sap_b1_current_authority.sql"
    # The consolidated security migration references connector tables added after
    # the SAP migration. Keep both components at compatible historical prefixes.
    first_excluded = {
        "connector_runtime": relative,
        "security": "security/032_consolidated_tenant_policy_convergence.sql",
    }
    prior = replace(
        bundle,
        components=tuple(
            replace(
                c,
                migrations=(
                    c.migrations[: c.migrations.index(first_excluded[c.name])]
                    if c.name in first_excluded
                    else c.migrations
                ),
            )
            for c in bundle.components
        ),
    )
    with psycopg.connect(empty_postgres_database_url) as connection:
        apply_migrations(connection, prior)
        before = connection.execute(
            "SELECT oid,prosecdef,prosrc FROM pg_proc WHERE oid='evidence.current_native_source_authority_valid(text,text)'::regprocedure"
        ).fetchone()
        assert before[1] is False
        assert "ERP_SYNTHETIC_CURRENT_AUTHORITY_V1_BEGIN" in before[2]
        apply_migrations(connection, bundle)
        after = connection.execute(
            "SELECT oid,prosecdef,prosrc FROM pg_proc WHERE oid='evidence.current_native_source_authority_valid(text,text)'::regprocedure"
        ).fetchone()
        assert after[:2] == before[:2]
        start = after[2].index("    -- SAP_B1_CURRENT_AUTHORITY_V1_BEGIN\n")
        end = after[2].index("    -- SAP_B1_CURRENT_AUTHORITY_V1_END\n") + len(
            "    -- SAP_B1_CURRENT_AUTHORITY_V1_END\n"
        )
        assert after[2][:start] + after[2][end:] == before[2]
        connection.execute((root / relative).read_text())
        connection.execute((root / relative).read_text())
        assert (
            connection.execute(
                "SELECT oid,prosecdef,prosrc FROM pg_proc WHERE oid='evidence.current_native_source_authority_valid(text,text)'::regprocedure"
            ).fetchone()
            == after
        )


def test_resource_withdrawal_preserves_unaffected_read_and_atomic_batch_ack(connection_factory):
    installations, outcomes, _consumer = canonical_fixture(
        connection_factory, resources=("Items", "BusinessPartners")
    )
    current = installations[0]
    with connection_factory() as connection:
        items = dict(
            connection.execute(
                "SELECT evidence_id,source_item_key FROM evidence.items WHERE tenant_id=%s",
                (current.tenant_id,),
            ).fetchall()
        )
    selected = {items[outcome.evidence_id].split("/")[1]: outcome for outcome in outcomes}
    affected, unaffected = selected["Items"], selected["BusinessPartners"]
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    owner = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))
    principal = PrincipalContext(
        tenant_id=current.tenant_id,
        principal_id=PrincipalId("sap-unaffected-reader"),
        compartments=sap_compartments(str(current.source_instance_id)),
        policy_version=1,
    )
    events = []
    for outcome in (affected, unaffected):
        completed_grounding_fixture(connection_factory, outcome)
        ready = owner.evaluate(
            tenant_id=current.tenant_id,
            grounding_work_id=outcome.grounding_work_id,
            principal=principal,
        )
        assert ready.decision == "READY_FOR_THINK"
        events.append(ready.route_event_id)
    assert (
        len(
            ledger.claim_outbox_events(
                current.tenant_id, tuple(events), "sap-batch-held", NOW + timedelta(minutes=1)
            )
        )
        == 2
    )
    with connection_factory() as connection:
        connection.execute(
            "UPDATE connector_runtime.ingestion_resources SET enabled=false WHERE tenant_id=%s AND resource_id='Items'",
            (current.tenant_id,),
        )
    # Do not reevaluate: every denial/positive below reloads native authority itself.
    assert ledger.get(current.tenant_id, affected.evidence_id, principal) is None
    assert ledger.get(current.tenant_id, unaffected.evidence_id, principal) is not None
    assert (
        len(
            ledger.get_many(
                current.tenant_id, (affected.evidence_id, unaffected.evidence_id), principal
            )
        )
        == 1
    )
    assert len(ledger.through_sequence(current.tenant_id, 100, principal)) == 1
    with pytest.raises(OutboxClaimConflict):
        ledger.acknowledge_outbox_batch(current.tenant_id, tuple(events), "sap-batch-held")
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM evidence.route_outbox WHERE event_id=ANY(%s) AND status='published'",
            (events,),
        ).fetchone() == (0,)
    ledger.release_outbox_batch(current.tenant_id, tuple(events), "sap-batch-held")
    claimed = ledger.claim_outbox(
        current.tenant_id, "sap-generic-unaffected", 10, NOW + timedelta(minutes=1)
    )
    assert len(claimed) == 1
    ledger.acknowledge_outbox(current.tenant_id, events[1], "sap-generic-unaffected")
    assert ledger.outbox_batch_published(current.tenant_id, (events[1],))
    assert not ledger.outbox_batch_published(current.tenant_id, (events[0],))
    with connection_factory() as connection:
        connection.execute(
            "UPDATE connector_runtime.ingestion_resources SET enabled=true WHERE tenant_id=%s AND resource_id='Items'",
            (current.tenant_id,),
        )
    assert ledger.get(current.tenant_id, affected.evidence_id, principal) is not None
    assert (
        len(
            ledger.claim_outbox_events(
                current.tenant_id,
                (events[0],),
                "sap-explicit-corrected",
                NOW + timedelta(minutes=1),
            )
        )
        == 1
    )
    ledger.acknowledge_outbox(current.tenant_id, events[0], "sap-explicit-corrected")
    assert ledger.outbox_batch_published(current.tenant_id, tuple(events))


def test_native_support_commands_construct_all_four_lowercase_wire_resources():
    from tests.support.sap_b1_native import capture_command, installation
    from tests.support.sap_b1_simulator import RESOURCE_KEYS

    current = installation()
    assert current.source_type == "sap_b1"
    for resource in RESOURCE_KEYS:
        command = capture_command(current, resource)
        assert command.resource_kind == resource.lower()
        assert command.resource_id == resource
        assert command.stream_name == "fyralis.v1.raw.sap_b1"
        assert command.installation_generation == current.installation_generation
