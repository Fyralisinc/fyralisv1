"""Explicit replacement clears current failure accounting, never its durable history."""

from datetime import timedelta

import pytest

from fyralis.app.source_reassessment import stage_source_reassessment
from fyralis.evidence import EvidenceLedger, SemanticRoute
from fyralis.foundation import FrozenClock
from fyralis.memory import MemoryLedger
from fyralis.objects import ObjectRegistry
from fyralis.semantic_loop import (
    NoChange,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticRunOutcome,
)
from fyralis.workflows import PostgresAssimilationBatches, PostgresAssimilationJobs
from tests.retrieval.conftest import commit_evidence
from tests.workflows.test_workflow_coverage import _principal, _store


def begin_processing(store, event, viewer, config, kind):
    if kind == "job":
        return store.begin_or_load(event, viewer, config, 2)
    return store.begin_or_load(
        (event,), viewer, config, 2, policy_id="coverage-recovery-v1", target_size=1
    )


def processing_id(record, kind):
    return record.event_id if kind == "job" else record.batch_id


def complete_processing(store, record, kind):
    return store.record_outcome(
        record.tenant_id,
        processing_id(record, kind),
        SemanticRunOutcome(
            tenant_id=record.tenant_id,
            semantic_run_id=record.current_attempt.semantic_run_id,
            mode=RunMode.ASSIMILATE,
            disposition=SemanticDisposition.COMPLETED_NO_CHANGE,
            semantic_calls=0,
            searches=0,
            repairs=0,
            no_change=NoChange(reason="Controlled processing-store terminal, not model proof."),
        ),
    )


@pytest.mark.parametrize(
    "original_kind,replacement_kind,private",
    [(a, b, False) for a in ("job", "batch") for b in ("job", "batch")]
    + [("batch", "batch", True)],
)
def test_explicit_recovery_preserves_failure_and_unrelated_pending_work(
    connection_factory, instant, tenant, original_kind, replacement_kind, private
):
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    coverage = _store(connection_factory, ledger, memory, registry, instant)
    viewer = _principal(tenant, "legal")
    public = _principal(tenant)
    config = SemanticExecutionConfig()
    stores = {
        "job": PostgresAssimilationJobs(connection_factory, clock=FrozenClock(instant)),
        "batch": PostgresAssimilationBatches(connection_factory, clock=FrozenClock(instant)),
    }
    source = commit_evidence(
        ledger,
        tenant,
        source="recovery",
        item="failed-source",
        content="A retained original needs explicit recovery.",
        compartments=frozenset({"legal"}) if private else frozenset(),
    )
    (original,) = ledger.claim_outbox(
        tenant,
        "original",
        1,
        instant + timedelta(minutes=1),
        semantic_route=SemanticRoute.ASSIMILATE,
    )
    store = stores[original_kind]
    record = begin_processing(store, original, viewer, config, original_kind)
    failed = store.record_exhausted(
        tenant,
        processing_id(record, original_kind),
        record.current_attempt.semantic_run_id,
        "controlled_original_failure",
    )
    ledger.acknowledge_outbox(tenant, original.event_id, "original")
    original_coverage = coverage.coverage(tenant, viewer)
    assert original_coverage and not original_coverage[0].complete
    public_before = coverage.coverage(tenant, public)
    if private:
        assert public_before == ()

    routes = stage_source_reassessment(
        connection_factory, viewer, original_event_ids=(original.event_id,), command_id="repair"
    )
    assert (
        stage_source_reassessment(
            connection_factory, viewer, original_event_ids=(original.event_id,), command_id="repair"
        )
        == routes
    )
    (replacement,) = ledger.claim_outbox_events(
        tenant, routes, "repair", instant + timedelta(minutes=1)
    )
    store = stores[replacement_kind]
    retry = begin_processing(store, replacement, viewer, config, replacement_kind)
    store.record_retryable_error(
        tenant,
        processing_id(retry, replacement_kind),
        retry.current_attempt.semantic_run_id,
        "controlled_retryable_error",
    )
    assert coverage.coverage(tenant, viewer)
    retry = begin_processing(store, replacement, viewer, config, replacement_kind)
    assert retry.current_attempt.attempt_number == 2
    complete_processing(store, retry, replacement_kind)
    # Successful work must also finish the native route acknowledgement.
    assert coverage.coverage(tenant, viewer)
    ledger.acknowledge_outbox(tenant, replacement.event_id, "repair")
    assert coverage.coverage(tenant, viewer) == ()
    assert coverage.legacy_coverage(tenant, viewer) == original_coverage
    original_store = stores[original_kind]
    retained = (
        original_store.get_job(tenant, original.event_id)
        if original_kind == "job"
        else original_store.get_batch(tenant, record.batch_id)
    )
    assert retained == failed

    # A second failed child on the same Evidence is independent unfinished work.
    later_routes = stage_source_reassessment(
        connection_factory, viewer, original_event_ids=(original.event_id,), command_id="later"
    )
    (later,) = ledger.claim_outbox_events(
        tenant, later_routes, "later", instant + timedelta(minutes=1)
    )
    later_record = begin_processing(store, later, viewer, config, replacement_kind)
    store.record_exhausted(
        tenant,
        processing_id(later_record, replacement_kind),
        later_record.current_attempt.semantic_run_id,
        "later_failed_child",
    )
    ledger.acknowledge_outbox(tenant, later.event_id, "later")
    assert coverage.coverage(tenant, viewer)
    if private:
        assert coverage.coverage(tenant, public) == public_before
        assert coverage.legacy_coverage(tenant, public) == public_before
    assert source.evidence_id == original.evidence_id == replacement.evidence_id


def test_native_shared_runner_completes_explicit_recovery_and_idle_replay(
    connection_factory, tenant
):
    from tests.support.app_joint_identity_state import setup

    app, ids, viewer, model, runner = setup(connection_factory, tenant)
    from datetime import UTC, datetime

    (original,) = app.evidence.claim_identity_sources(
        tenant, ids, "failed-original", datetime.now(UTC) + timedelta(minutes=1)
    )
    record = app.assimilation_batches.begin_or_load(
        (original,), viewer, runner.config, 2, policy_id="failed-original", target_size=1
    )
    failed = app.assimilation_batches.record_exhausted(
        tenant, record.batch_id, record.current_attempt.semantic_run_id, "original_failed"
    )
    app.evidence.acknowledge_outbox(tenant, original.event_id, "failed-original")
    assert app.reconciliation_store.coverage(tenant, viewer)
    routes = stage_source_reassessment(
        connection_factory, viewer, original_event_ids=(original.event_id,), command_id="native"
    )
    result = runner.run(viewer, ids, route_event_ids=routes)
    assert result.acknowledged and result.batch.status.value == "complete"
    assert result.batch.terminal_outcome.object_state_receipt is not None
    assert app.reconciliation_store.coverage(tenant, viewer) == ()
    assert app.assimilation_batches.get_batch(tenant, record.batch_id) == failed
    assert runner.run(viewer, ids, route_event_ids=routes).replayed
    assert model.calls == 1
