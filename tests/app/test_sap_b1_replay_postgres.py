"""Regression coverage for delayed SAP item authority and canonical replay."""

from dataclasses import replace

import pytest

from fyralis.app.authorization import (
    AuthorizationCoordinator,
    ItemLifecycleAuthorizationV1,
    ScopeAuthorizationV1,
)
from fyralis.foundation import FrozenClock
from fyralis.ingestion import deserialize_normalized_envelope
from tests.support.sap_b1_native import NOW, QueueConsumer, prepare_canonical_fixture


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
