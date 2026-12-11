from collections import Counter

import pytest

from fyralis.app.authorization import AuthorizationCoordinator
from fyralis.app.erp_synthetic_authority import current_erp_synthetic_authority_v1
from fyralis.app.erp_synthetic_ingestion_capability import erp_synthetic_evidence_registration_v1
from fyralis.app.evidence_coordinator import (
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
    StaticEvidenceCapabilityRegistry,
)
from fyralis.connectors.erp_synthetic.normalization import normalize_erp_synthetic_raw_page_v1
from fyralis.connectors.runtime import (
    InMemoryNormalizationBroker,
    RawDeliveryV1,
    deliver_raw_message_v1,
)
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from tests.support.erp_synthetic import NOW, QueueConsumer, captured_inputs, register


def canonical_fixture(connect, *, only_first=False):
    installations = register(connect)
    objects, inputs = captured_inputs()
    broker = InMemoryNormalizationBroker()
    for entry, delivery in inputs:
        if only_first and not (
            entry["company_id"] == "synthetic_company_a"
            and entry["resource_kind"] == "parties"
            and entry["sequence"] == 0
        ):
            continue
        deliver_raw_message_v1(
            delivery,
            objects=objects,
            broker=broker,
            offsets=QueueConsumer([]),
            normalizer=normalize_erp_synthetic_raw_page_v1,
        )
    deliveries = [
        RawDeliveryV1(stream_name=o.stream_name, partition=0, offset=i, message=o.payload)
        for i, o in enumerate(broker.messages)
        if o.kind.value != "dlq"
    ]
    consumer = QueueConsumer(deliveries)
    worker = EvidenceCoordinatorWorker(
        consumer,
        StaticEvidenceCapabilityRegistry(
            (
                erp_synthetic_evidence_registration_v1(
                    connect, installations, authority_connect=connect, clock=lambda: NOW
                ),
            )
        ),
        PostgresPipelineDeliveryStore(connect, clock=lambda: NOW),
        "erp-phase2-component",
    )
    outcomes = worker.run_bounded(max_messages=len(deliveries))
    return installations, outcomes, consumer


def test_corpus_reaches_existing_canonical_owner_and_shared_transition_heads(connection_factory):
    _installations, outcomes, consumer = canonical_fixture(connection_factory)
    assert Counter(o.outcome for o in outcomes) == {
        "EVIDENCE_STORED_PENDING_GROUNDING": 18,
        "AUTHORITY_TRANSITION_COMPLETE": 6,
        "CONTROL_COMPLETE": 2,
    }
    assert len(consumer.commits) == 26
    with connection_factory() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.source_items").fetchone() == (16,)
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (18,)
        assert connection.execute(
            "SELECT count(*) FROM ingestion.normalized_delivery_receipts WHERE validated_authority->>'authority_digest' IS NOT NULL"
        ).fetchone() == (18,)
        assert connection.execute(
            "SELECT count(*) FROM ingestion.item_lifecycle_heads WHERE lifecycle_state IN ('deleted','retracted')"
        ).fetchone() == (4,)
        assert connection.execute(
            "SELECT count(*) FROM ingestion.scope_authorization_heads WHERE access_state='revoked'"
        ).fetchone() == (2,)
        assert connection.execute(
            "SELECT count(*) FROM evidence.items WHERE source_item_key LIKE '%/invoices/invoices-0001' AND revision_key='2' AND content LIKE '%150%'"
        ).fetchone() == (2,)


@pytest.mark.parametrize("mutation", ["missing", "paused", "disabled", "generation", "digest"])
def test_current_authority_reload_denies_mutation_and_corrected_state_completes(
    connection_factory, mutation
):
    installations = register(connection_factory)
    current = installations[0]
    assert current_erp_synthetic_authority_v1(connection_factory, current).installation.active
    with connection_factory() as connection:
        if mutation == "missing":
            connection.execute(
                "DELETE FROM connector_runtime.ingestion_resources WHERE tenant_id=%s",
                (current.tenant_id,),
            )
            connection.execute(
                "DELETE FROM connector_runtime.ingestion_installations WHERE tenant_id=%s",
                (current.tenant_id,),
            )
        else:
            updates = {
                "paused": "paused=true",
                "disabled": "enabled=false",
                "generation": "installation_generation=2",
                "digest": "authority_digest=repeat('f',64)",
            }
            connection.execute(
                "UPDATE connector_runtime.ingestion_installations SET "
                + updates[mutation]
                + " WHERE tenant_id=%s",
                (current.tenant_id,),
            )
    with pytest.raises(PermissionError):
        current_erp_synthetic_authority_v1(connection_factory, current)
    if mutation == "missing":
        register(connection_factory)
    else:
        with connection_factory() as connection:
            connection.execute(
                "UPDATE connector_runtime.ingestion_installations SET paused=false,enabled=true,installation_generation=1,authority_digest=%s WHERE tenant_id=%s",
                (current.authority_digest, current.tenant_id),
            )
    assert current_erp_synthetic_authority_v1(connection_factory, current).installation.active


def completed_grounding_fixture(connect, outcome):
    """Seed the prior stage to isolate actual release; no synthetic grounding claim."""
    from fyralis.evidence import EvidenceLedger
    from fyralis.ingestion.erp_synthetic import ERP_REFERENCE_NAMESPACE, ERP_RELATIONSHIP
    from fyralis.objects import (
        ObjectKind,
        ObjectRegistry,
        RegisterObjectRequest,
        SourceReferenceInput,
    )

    current = next(item for item in register(connect) if item.tenant_id == outcome.tenant_id)
    with connect() as connection:
        source_item = connection.execute(
            "SELECT source_item_key FROM evidence.items WHERE tenant_id=%s AND evidence_id=%s",
            (current.tenant_id, outcome.evidence_id),
        ).fetchone()[0]
    resource_kind = source_item.split("/")[1]
    registry = ObjectRegistry(connect, EvidenceLedger(connect), clock=FrozenClock(NOW))
    primary = registry.register(
        RegisterObjectRequest(
            tenant_id=current.tenant_id,
            kind=ObjectKind.OTHER,
            canonical_name=f"Fabricated {resource_kind} resource",
            source_reference=SourceReferenceInput(
                source_instance_id=current.source_instance_id,
                namespace=ERP_REFERENCE_NAMESPACE,
                value=f"{current.tenant_id}/{resource_kind}",
            ),
        ),
        f"synthetic-release-fixture:{current.tenant_id}:{resource_kind}",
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
            resolved_count,started_at,completed_at) VALUES (%s,%s,1,'synthetic-fixture','synthetic-fixture','synthetic-fixture',
            'erp_synthetic-unconfigured-v1',0,'GROUNDING_COMPLETE_PENDING_AUTHORIZATION',1,%s,%s)""",
            (current.tenant_id, outcome.grounding_work_id, NOW, NOW),
        )
        connection.execute(
            """INSERT INTO ingestion.grounding_reference_decisions (tenant_id,grounding_work_id,attempt_number,
            reference_role,relationship,expected_object_kind,source_instance_id,reference_namespace,reference_value,
            resolution_kind,object_id,resolver_version,decided_at) VALUES (%s,%s,1,'primary',%s,'other',%s,%s,%s,
            'resolved',%s,'synthetic-fixture',%s)""",
            (
                current.tenant_id,
                outcome.grounding_work_id,
                ERP_RELATIONSHIP,
                current.source_instance_id,
                ERP_REFERENCE_NAMESPACE,
                f"{current.tenant_id}/{resource_kind}",
                primary.object_id,
                NOW,
            ),
        )
    return current


@pytest.mark.parametrize(
    "mutation",
    [
        "missing",
        "paused",
        "disabled",
        "generation",
        "digest",
        "missing_witness_digest",
        "resource_scope",
        "revoked",
    ],
)
def test_actual_release_reloads_authority_after_canonical_custody(connection_factory, mutation):
    _installations, outcomes, _ = canonical_fixture(connection_factory, only_first=True)
    outcome = outcomes[0]
    current = completed_grounding_fixture(connection_factory, outcome)
    principal = PrincipalContext(
        tenant_id=current.tenant_id,
        principal_id=PrincipalId("synthetic-release-reader"),
        compartments=frozenset({f"erp_synthetic.company:{current.tenant_id}"}),
        policy_version=1,
    )
    owner = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))
    ready = owner.evaluate(
        tenant_id=current.tenant_id,
        grounding_work_id=outcome.grounding_work_id,
        principal=principal,
    )
    assert ready.decision == "READY_FOR_THINK"
    assert owner.route_is_currently_authorized(
        tenant_id=current.tenant_id, route_event_id=ready.route_event_id, principal=principal
    )
    with connection_factory() as connection:
        if mutation == "missing":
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
                "UPDATE connector_runtime.ingestion_resources SET enabled=false WHERE tenant_id=%s AND resource_id='parties'",
                (current.tenant_id,),
            )
        elif mutation == "missing_witness_digest":
            connection.execute(
                "UPDATE ingestion.normalized_delivery_receipts SET validated_authority=validated_authority-'authority_digest' WHERE tenant_id=%s",
                (current.tenant_id,),
            )
        elif mutation != "revoked":
            updates = {
                "paused": "paused=true",
                "disabled": "enabled=false",
                "generation": "installation_generation=2",
                "digest": "authority_digest=repeat('f',64)",
            }
            connection.execute(
                "UPDATE connector_runtime.ingestion_installations SET "
                + updates[mutation]
                + " WHERE tenant_id=%s",
                (current.tenant_id,),
            )
    if mutation == "revoked":
        from fyralis.app.authorization import ScopeAuthorizationV1

        owner.record_scope_access(
            ScopeAuthorizationV1(
                tenant_id=current.tenant_id,
                source_instance_id=current.source_instance_id,
                scope_kind="item",
                reference_namespace="source.item.key",
                reference_value=f"{current.tenant_id}/parties/parties-0001",
                authority_version=3,
                access_state="revoked",
                required_compartments=frozenset(),
            )
        )
    assert not owner.route_is_currently_authorized(
        tenant_id=current.tenant_id, route_event_id=ready.route_event_id, principal=principal
    )
    denied = owner.evaluate(
        tenant_id=current.tenant_id,
        grounding_work_id=outcome.grounding_work_id,
        principal=principal,
    )
    assert denied.decision == "ACCESS_PARKED"


def test_corpus_revocation_blocks_affected_item_and_preserves_unaffected_release(
    connection_factory,
):
    _installations, outcomes, _consumer = canonical_fixture(connection_factory)
    with connection_factory() as connection:
        rows = dict(
            connection.execute(
                "SELECT evidence_id,source_item_key FROM evidence.items WHERE tenant_id='synthetic_company_a' AND source_item_key LIKE '%/parties/%'"
            ).fetchall()
        )
    selected = {
        rows[o.evidence_id]: o
        for o in outcomes
        if hasattr(o, "evidence_id") and o.evidence_id in rows
    }
    owner = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))
    for item, expected in (("parties-0001", "ACCESS_PARKED"), ("parties-0002", "READY_FOR_THINK")):
        outcome = selected[f"synthetic_company_a/parties/{item}"]
        current = completed_grounding_fixture(connection_factory, outcome)
        principal = PrincipalContext(
            tenant_id=current.tenant_id,
            principal_id=PrincipalId("synthetic-unaffected-reader"),
            compartments=frozenset({f"erp_synthetic.company:{current.tenant_id}"}),
            policy_version=1,
        )
        decision = owner.evaluate(
            tenant_id=current.tenant_id,
            grounding_work_id=outcome.grounding_work_id,
            principal=principal,
        )
        assert decision.decision == expected
        assert owner.route_is_currently_authorized(
            tenant_id=current.tenant_id, route_event_id=decision.route_event_id, principal=principal
        ) == (expected == "READY_FOR_THINK")


@pytest.mark.parametrize(
    "mutation",
    [
        "paused",
        "digest",
        "generation",
        "resource_scope",
        "missing_runtime",
        "missing_witness",
        "missing_resource",
    ],
)
def test_native_reads_claims_and_ack_reload_before_python_reprojection(
    connection_factory, mutation
):
    from datetime import timedelta

    from psycopg.types.json import Jsonb

    from fyralis.evidence import EvidenceLedger, OutboxClaimConflict

    _installations, outcomes, _consumer = canonical_fixture(connection_factory, only_first=True)
    outcome = outcomes[0]
    current = completed_grounding_fixture(connection_factory, outcome)
    principal = PrincipalContext(
        tenant_id=current.tenant_id,
        principal_id=PrincipalId("synthetic-native-reader"),
        compartments=frozenset({f"erp_synthetic.company:{current.tenant_id}"}),
        policy_version=1,
    )
    owner = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))
    ready = owner.evaluate(
        tenant_id=current.tenant_id,
        grounding_work_id=outcome.grounding_work_id,
        principal=principal,
    )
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
                "DELETE FROM connector_runtime.ingestion_resources WHERE tenant_id=%s AND resource_id='parties'",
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
                "UPDATE connector_runtime.ingestion_resources SET enabled=false WHERE tenant_id=%s AND resource_id='parties'",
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
            "UPDATE connector_runtime.ingestion_resources SET enabled=true WHERE tenant_id=%s AND resource_id='parties'",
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
    from fyralis.evidence import EvidenceLedger

    _installations, outcomes, _consumer = canonical_fixture(connection_factory, only_first=True)
    outcome = outcomes[0]
    principal = PrincipalContext(
        tenant_id=outcome.tenant_id,
        principal_id=PrincipalId("synthetic-pending-reader"),
        compartments=frozenset({f"erp_synthetic.company:{outcome.tenant_id}"}),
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


def test_resource_withdrawal_fences_only_affected_read_and_atomic_batch_ack(connection_factory):
    from datetime import timedelta

    from fyralis.evidence import EvidenceLedger, OutboxClaimConflict

    _installations, outcomes, _consumer = canonical_fixture(connection_factory)
    with connection_factory() as connection:
        items = dict(
            connection.execute(
                "SELECT evidence_id,source_item_key FROM evidence.items WHERE tenant_id='synthetic_company_a'"
            ).fetchall()
        )
    selected = {
        items[o.evidence_id]: o
        for o in outcomes
        if hasattr(o, "evidence_id") and o.evidence_id in items
    }
    affected = selected["synthetic_company_a/parties/parties-0002"]
    unaffected = selected["synthetic_company_a/products/products-0001"]
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    owner = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))
    principal = PrincipalContext(
        tenant_id=affected.tenant_id,
        principal_id=PrincipalId("synthetic-batch-reader"),
        compartments=frozenset({f"erp_synthetic.company:{affected.tenant_id}"}),
        policy_version=1,
    )
    events = []
    for outcome in (affected, unaffected):
        current = completed_grounding_fixture(connection_factory, outcome)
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
                current.tenant_id, tuple(events), "batch-held", NOW + timedelta(minutes=1)
            )
        )
        == 2
    )
    with connection_factory() as connection:
        connection.execute(
            "UPDATE connector_runtime.ingestion_resources SET enabled=false WHERE tenant_id=%s AND resource_id='parties'",
            (current.tenant_id,),
        )
    assert ledger.get(current.tenant_id, affected.evidence_id, principal) is None
    assert ledger.get(current.tenant_id, unaffected.evidence_id, principal) is not None
    with pytest.raises(OutboxClaimConflict):
        ledger.acknowledge_outbox_batch(current.tenant_id, tuple(events), "batch-held")
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM evidence.route_outbox WHERE event_id=ANY(%s) AND status='published'",
            (events,),
        ).fetchone() == (0,)
    ledger.acknowledge_outbox(current.tenant_id, events[1], "batch-held")
    assert ledger.outbox_batch_published(current.tenant_id, (events[1],))
    assert not ledger.outbox_batch_published(current.tenant_id, (events[0],))


def test_synthetic_guard_forward_migration_preserves_old_body_and_invoker(
    empty_postgres_database_url,
):
    from dataclasses import replace
    from pathlib import Path

    import psycopg

    from fyralis.app.migrations import apply_migrations, load_migration_bundle

    root = Path(__file__).parents[2] / "migrations"
    full_bundle = load_migration_bundle(root)
    relative = "connector_runtime/058_erp_synthetic_current_authority.sql"
    # Preserve this historical migration witness at its exact artifact-order boundary.
    # Later source branches have their own forward/body-preservation witnesses.
    bundle = replace(
        full_bundle,
        components=tuple(
            replace(
                c,
                migrations=(
                    c.migrations[: c.migrations.index(relative) + 1]
                    if relative in c.migrations
                    else c.migrations[
                        : c.migrations.index(
                            "security/032_consolidated_tenant_policy_convergence.sql"
                        )
                    ]
                    if c.name == "security"
                    else c.migrations
                ),
            )
            for c in full_bundle.components
        ),
    )
    prior = replace(
        bundle,
        components=tuple(
            replace(c, migrations=tuple(p for p in c.migrations if p != relative))
            for c in bundle.components
        ),
    )
    with psycopg.connect(empty_postgres_database_url) as connection:
        apply_migrations(connection, prior)
        before = connection.execute(
            "SELECT oid,prosecdef,prosrc FROM pg_proc WHERE oid='evidence.current_native_source_authority_valid(text,text)'::regprocedure"
        ).fetchone()
        assert before[1] is False
        apply_migrations(connection, bundle)
        after = connection.execute(
            "SELECT oid,prosecdef,prosrc FROM pg_proc WHERE oid='evidence.current_native_source_authority_valid(text,text)'::regprocedure"
        ).fetchone()
        assert after[:2] == before[:2]
        start = after[2].index("    -- ERP_SYNTHETIC_CURRENT_AUTHORITY_V1_BEGIN\n")
        end = after[2].index("    -- ERP_SYNTHETIC_CURRENT_AUTHORITY_V1_END\n") + len(
            "    -- ERP_SYNTHETIC_CURRENT_AUTHORITY_V1_END\n"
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
        # Later security convergence requires later connector tables. Apply it only
        # after the historical prefix/body witness, with the complete current artifact.
        apply_migrations(connection, full_bundle)
        assert connection.execute(
            "SELECT count(*) FROM fyralis_migrations.applied_migrations"
        ).fetchone() == (sum(len(c.migrations) for c in full_bundle.components),)
        current = connection.execute(
            "SELECT oid,prosecdef,prosrc FROM pg_proc WHERE oid='evidence.current_native_source_authority_valid(text,text)'::regprocedure"
        ).fetchone()
        assert current[:2] == before[:2]
        assert after[2][start:end] in current[2]
