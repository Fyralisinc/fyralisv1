"""Deterministic histories for source route settlement and recovery."""

from datetime import UTC, datetime, timedelta

import pytest

from fyralis.app import SharedIdentityBatchRunner, compose_runtime
from fyralis.connectors import normalize_document
from fyralis.evidence import DocumentOutboxClaimConflict, EvidenceLedger, OutboxClaimConflict
from fyralis.foundation import FrozenClock
from fyralis.memory import MemoryEditBatch, MemoryLedger, MemoryOutboxClaimConflict, Remember
from fyralis.objects import ObjectOutboxClaimConflict, ObjectRegistry
from fyralis.providers import ScriptedProvider
from fyralis.semantic_loop import RunCapability
from tests.app.test_atomic_joint_validator import SOURCE, AtomicProposalModel
from tests.app.test_database_transactions import host_pools as host_pools
from tests.app.test_r14_assimilation_revision_recovery import pooled_company as pooled_company
from tests.evidence.conftest import candidate, source_descriptor
from tests.evidence.test_document_store import _first_blocks, _occurrence
from tests.memory.conftest import commit_evidence, run_context
from tests.support.app_identity_ingestion import NoModel
from tests.support.app_shared_identity_batch import CONFIG
from tests.support.objects_postgres_registry import _principal, _register


def test_expired_evidence_batch_rejects_atomically_then_both_routes_settle(
    pooled_company, tenant, instant
):
    connection_factory, _ = pooled_company
    original = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    original.register_source(source_descriptor(tenant, "tickets"))
    deadline = instant + timedelta(minutes=1)
    next_deadline = deadline + timedelta(minutes=1)
    original.append(candidate(tenant, "tickets", "A", "r1", order=1), "source-A")
    [expired] = original.claim_outbox(tenant, "first", 1, deadline)
    original.append(candidate(tenant, "tickets", "B", "r1", order=1), "source-B")
    [current] = original.claim_outbox(tenant, "first", 1, next_deadline)

    restarted = EvidenceLedger(connection_factory, clock=FrozenClock(deadline))
    with pytest.raises(OutboxClaimConflict):
        restarted.acknowledge_outbox_batch(tenant, (current.event_id, expired.event_id), "first")
    assert not restarted.outbox_batch_published(tenant, (expired.event_id,))
    assert not restarted.outbox_batch_published(tenant, (current.event_id,))
    with pytest.raises(OutboxClaimConflict):
        restarted.acknowledge_outbox(tenant, expired.event_id, "first")

    [retried] = restarted.claim_outbox(tenant, "second", 2, next_deadline)
    assert (retried.event_id, retried.attempts) == (expired.event_id, 2)
    with pytest.raises(OutboxClaimConflict):
        restarted.acknowledge_outbox(tenant, retried.event_id, "first")
    restarted.acknowledge_outbox_batch(tenant, (current.event_id,), "first")
    restarted.acknowledge_outbox(tenant, retried.event_id, "second")
    assert restarted.outbox_batch_published(tenant, (expired.event_id, current.event_id))
    assert restarted.claim_outbox(tenant, "third", 2, next_deadline) == ()


def test_expired_document_lease_cannot_emit_member_routes_and_restart_can(
    pooled_company, tenant, instant
):
    connection_factory, _ = pooled_company
    original = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    original.register_source(source_descriptor(tenant, "docs"))
    revision = normalize_document(_occurrence(tenant, _first_blocks(), revision="r1"))
    receipt = original.append_document_revision(revision, "doc-r1")
    deadline = instant + timedelta(minutes=1)
    [event] = original.claim_document_outbox(tenant, "first", 1, deadline)

    restarted = EvidenceLedger(connection_factory, clock=FrozenClock(deadline))
    next_deadline = deadline + timedelta(minutes=1)
    with pytest.raises(DocumentOutboxClaimConflict):
        restarted.acknowledge_document_outbox(tenant, event.event_id, "first")
    assert restarted.claim_outbox(tenant, "assimilation", 10, next_deadline) == ()

    [retried] = restarted.claim_document_outbox(tenant, "second", 1, next_deadline)
    assert (retried.event_id, retried.attempts) == (event.event_id, 2)
    restarted.acknowledge_document_outbox(tenant, retried.event_id, "second")
    assert restarted.claim_document_outbox(tenant, "third", 1, next_deadline) == ()
    assert restarted.append_document_revision(revision, "doc-r1") == receipt
    members = restarted.claim_outbox(tenant, "assimilation", 10, next_deadline)
    assert len(members) == len(receipt.inserted_evidence) == 2
    assert {member.evidence_id for member in members} == {
        item.evidence_id for item in receipt.inserted_evidence
    }
    restarted.acknowledge_outbox_batch(
        tenant, tuple(member.event_id for member in members), "assimilation"
    )
    assert restarted.claim_outbox(tenant, "fourth", 10, next_deadline) == ()


def test_expired_object_lease_is_reclaimed_after_identity_registration(
    pooled_company, tenant, instant
):
    connection_factory, _ = pooled_company
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    original = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    receipt = _register(original, tenant, "Atlas", "register-atlas")
    deadline = instant + timedelta(minutes=1)
    [event] = original.claim_outbox(tenant, "first", 1, deadline)

    restarted = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(deadline))
    next_deadline = deadline + timedelta(minutes=1)
    with pytest.raises(ObjectOutboxClaimConflict):
        restarted.acknowledge_outbox(tenant, event.event_id, "first")
    [retried] = restarted.claim_outbox(tenant, "second", 1, next_deadline)
    assert (retried.event_id, retried.attempts) == (event.event_id, 2)
    restarted.acknowledge_outbox(tenant, retried.event_id, "second")
    assert restarted.claim_outbox(tenant, "third", 1, next_deadline) == ()
    assert _register(restarted, tenant, "Atlas", "register-atlas") == receipt


def test_expired_memory_lease_is_reclaimed_without_republishing_knowledge(
    pooled_company, tenant, instant
):
    connection_factory, _ = pooled_company
    clock = FrozenClock(instant)
    evidence = EvidenceLedger(connection_factory, clock=clock)
    objects = ObjectRegistry(connection_factory, evidence, clock=clock)
    memory = MemoryLedger(connection_factory, clock=clock)
    atlas = _register(objects, tenant, "Atlas", "register-atlas").object
    basis = commit_evidence(evidence, tenant, "basis", "Atlas is approved.")
    edit = MemoryEditBatch(
        edits=(
            Remember(
                meaning="Atlas is approved.",
                object_ids=(atlas.object_id,),
                basis_evidence_ids=(basis.evidence_id,),
            ),
        )
    )
    scope = run_context(tenant, objects, "publish-atlas")
    receipt = memory.apply(edit, scope)
    deadline = instant + timedelta(minutes=1)
    [event] = memory.claim_outbox(tenant, "first", 1, deadline)
    assert event.event_id == receipt.outbox_event_id

    restarted = MemoryLedger(connection_factory, clock=FrozenClock(deadline))
    next_deadline = deadline + timedelta(minutes=1)
    with pytest.raises(MemoryOutboxClaimConflict):
        restarted.acknowledge_outbox(tenant, event.event_id, "first")
    [retried] = restarted.claim_outbox(tenant, "second", 1, next_deadline)
    assert (retried.event_id, retried.attempts) == (event.event_id, 2)
    restarted.acknowledge_outbox(tenant, retried.event_id, "second")
    assert restarted.apply(edit, scope) == receipt
    assert restarted.claim_outbox(tenant, "third", 1, next_deadline) == ()


def test_shared_assimilation_renews_exact_source_lease_after_provider_wait(pooled_company, tenant):
    connect, locks = pooled_company

    class Clock:
        current = datetime.now(UTC)

        def now(self):
            return self.current

    clock = Clock()

    def runtime():
        return compose_runtime(
            connect,
            ScriptedProvider(()),
            identity_model=NoModel(),
            semantic_config=CONFIG,
            clock=clock,
            session_locks=locks,
            normal_write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
        )

    app = runtime()
    actor = _principal(tenant)
    app.evidence.register_source(source_descriptor(tenant, "decisions"))
    source = candidate(tenant, "decisions", "milestone", "r1", order=1, content=SOURCE)
    source = source.model_copy(
        update={"attributes": (("native_signal_type", "architecture_decisions.adr.decision"),)}
    )
    evidence = app.evidence.append_for_identity(source, "one-native-source").evidence

    def active_leases():
        with connect() as connection:
            return connection.execute(
                "SELECT tenant.lease_until, event.lease_until, event.attempts "
                "FROM workflow_assimilation.tenant_leases AS tenant "
                "JOIN evidence.route_outbox AS event "
                "ON tenant.tenant_id=event.tenant_id AND tenant.lease_owner=event.claimed_by "
                "WHERE event.tenant_id=%s AND event.evidence_id=%s",
                (str(tenant), str(evidence.evidence_id)),
            ).fetchone()

    class SlowProposal(AtomicProposalModel):
        def propose_atomic_joint_batch(self, *args, **kwargs):
            proposal = super().propose_atomic_joint_batch(*args, **kwargs)
            tenant_deadline, source_deadline, attempts = active_leases()
            assert attempts == 1
            clock.current = max(tenant_deadline, source_deadline) + timedelta(seconds=1)
            return proposal

    observed = []

    def observe(point):
        if point == "after_state_commit":
            observed.append(active_leases())

    model = SlowProposal()
    first = SharedIdentityBatchRunner(app, model, CONFIG, fault=observe).run(
        actor, (evidence.evidence_id,)
    )
    renewed = clock.now() + app.workflow_lease_duration
    assert observed == [(renewed, renewed, 1)]
    assert first.acknowledged and model.calls == 1

    no_contact = AtomicProposalModel()
    replay = SharedIdentityBatchRunner(runtime(), no_contact, CONFIG).run(
        actor, (evidence.evidence_id,)
    )
    assert replay.replayed and replay.acknowledged and no_contact.calls == 0
    assert replay.batch.batch_id == first.batch.batch_id
    with connect() as connection:
        assert connection.execute(
            "SELECT status, attempts FROM evidence.route_outbox "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(evidence.evidence_id)),
        ).fetchone() == ("published", 1)
        assert connection.execute(
            "SELECT basis_evidence_ids FROM semantic_runs.object_local_state_entry_versions "
            "WHERE tenant_id=%s AND formation_mode='observed'",
            (str(tenant),),
        ).fetchall() == [([str(evidence.evidence_id)],)]
