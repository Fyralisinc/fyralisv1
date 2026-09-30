from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import datetime, timedelta

import pytest
from psycopg import Connection

from fyralis.app.signal_index import SignalIndexWorker
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, RunId, TenantId
from fyralis.memory import MemoryLedger
from fyralis.objects import ObjectRegistry
from fyralis.retrieval import (
    EMBEDDING_DIMENSIONS,
    BootstrapMode,
    BootstrapRequest,
    PostgresEmbeddingIndex,
    PostgresRetrieval,
)
from tests.retrieval.conftest import (
    bind_objects,
    commit_evidence,
    principal,
    register_object,
    remember,
)


class _EmbeddingTransport:
    model_id = "deterministic-signal-index-v1"
    model_digest = hashlib.sha256(b"deterministic-signal-index-v1:512").hexdigest()
    dimensions = EMBEDDING_DIMENSIONS

    def __init__(self) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.failure_call: int | None = None
        self.after_call: Callable[[int], None] | None = None

    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
        self.calls.append(texts)
        call_number = len(self.calls)
        if self.after_call is not None:
            self.after_call(call_number)
        if self.failure_call == call_number:
            raise RuntimeError("synthetic embedding outage")
        return tuple((1.0, *((0.0,) * (self.dimensions - 1))) for _ in texts)


def _seed_signal(
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
    *,
    item: str,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, f"Atlas {item}", f"register-{item}")
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source=f"signal-index-{item}",
        item=item,
        content=f"Atlas {item} reached its checkpoint.",
    )
    bind_objects(object_registry, evidence, (atlas,), viewer)
    remember(
        memory_ledger,
        object_registry,
        tenant,
        viewer,
        meaning=f"Atlas {item} reached its checkpoint.",
        objects=(atlas,),
        evidence=(evidence,),
        run=f"remember-{item}",
    )


@pytest.fixture
def signal_index(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
) -> tuple[SignalIndexWorker, _EmbeddingTransport]:
    transport = _EmbeddingTransport()
    index = PostgresEmbeddingIndex(connection_factory, transport)
    worker = SignalIndexWorker(
        connection_factory,
        index,
        clock=FrozenClock(instant),
    )
    return worker, transport


@pytest.fixture
def evidence_ledger(
    connection_factory: Callable[[], Connection[tuple[object, ...]]], instant: datetime
) -> EvidenceLedger:
    return EvidenceLedger(connection_factory, clock=FrozenClock(instant))


@pytest.fixture
def object_registry(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    instant: datetime,
) -> ObjectRegistry:
    return ObjectRegistry(connection_factory, evidence_ledger, clock=FrozenClock(instant))


@pytest.fixture
def memory_ledger(
    connection_factory: Callable[[], Connection[tuple[object, ...]]], instant: datetime
) -> MemoryLedger:
    return MemoryLedger(connection_factory, clock=FrozenClock(instant))


def test_failed_job_keeps_prior_generation_active_and_retry_reuses_checkpoints(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
    instant: datetime,
    signal_index: tuple[SignalIndexWorker, _EmbeddingTransport],
) -> None:
    worker, transport = signal_index
    _seed_signal(evidence_ledger, object_registry, memory_ledger, tenant, item="one")
    worker.enqueue(tenant, "signal-generation-v1")
    first = worker.run_one(
        tenant,
        worker_id="signal-worker-a",
        lease_until=instant + timedelta(minutes=5),
        batch_size=1,
    )
    assert first is not None and first.state == "COMPLETE"

    _seed_signal(evidence_ledger, object_registry, memory_ledger, tenant, item="two")
    job = worker.enqueue(tenant, "signal-generation-v2")
    transport.failure_call = len(transport.calls) + 2
    failed = worker.run_one(
        tenant,
        worker_id="signal-worker-a",
        lease_until=instant + timedelta(minutes=5),
        batch_size=1,
    )

    assert failed is not None and failed.job_id == job.job_id and failed.state == "FAILED"
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT generation_id FROM retrieval.embedding_generations "
            "WHERE tenant_id = %s AND status = 'active'",
            (str(tenant),),
        ).fetchone() == ("signal-generation-v1",)
        checkpoint_count = connection.execute(
            "SELECT count(*) FROM retrieval.proposition_embeddings "
            "WHERE tenant_id = %s AND generation_id = %s",
            (str(tenant), "signal-generation-v2"),
        ).fetchone()
    assert checkpoint_count == (2,)
    fallback = PostgresRetrieval(
        connection_factory,
        candidate_backend=PostgresEmbeddingIndex(connection_factory, transport),
    ).bootstrap(
        tenant,
        principal(tenant),
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("signal-index-lexical-fallback"),
            question="Atlas two checkpoint",
        ),
    )
    assert fallback.snapshot.candidate_backend is None
    assert any("Atlas two" in item.meaning for item in fallback.current_propositions)

    calls_before_retry = len(transport.calls)
    transport.failure_call = None
    worker.retry(tenant, job.job_id, requested_by="synthetic-operator")
    completed = worker.run_one(
        tenant,
        worker_id="signal-worker-b",
        lease_until=instant + timedelta(minutes=5),
        batch_size=1,
    )

    assert completed is not None and completed.state == "COMPLETE"
    assert len(transport.calls) - calls_before_retry == 1
    assert worker.health(tenant).active_generation_id == "signal-generation-v2"
    assert worker.health(tenant).evidence_lag == 0
    assert worker.health(tenant).semantic_lag == 0


def test_cancelled_job_never_activates_and_can_resume_same_frozen_cutoff(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
    instant: datetime,
    signal_index: tuple[SignalIndexWorker, _EmbeddingTransport],
) -> None:
    worker, transport = signal_index
    _seed_signal(evidence_ledger, object_registry, memory_ledger, tenant, item="cancel")
    job = worker.enqueue(tenant, "signal-generation-cancel")
    transport.after_call = lambda call: (
        worker.request_cancel(tenant, job.job_id, requested_by="synthetic-operator")
        if call == 1
        else None
    )

    cancelled = worker.run_one(
        tenant,
        worker_id="signal-worker-a",
        lease_until=instant + timedelta(minutes=5),
        batch_size=1,
    )

    assert cancelled is not None and cancelled.state == "CANCELLED"
    assert worker.health(tenant).active_generation_id is None
    _seed_signal(evidence_ledger, object_registry, memory_ledger, tenant, item="later")
    transport.after_call = None
    worker.retry(tenant, job.job_id, requested_by="synthetic-operator")
    completed = worker.run_one(
        tenant,
        worker_id="signal-worker-b",
        lease_until=instant + timedelta(minutes=5),
        batch_size=1,
    )

    assert completed is not None and completed.state == "COMPLETE"
    health = worker.health(tenant)
    assert health.active_generation_id == "signal-generation-cancel"
    assert health.evidence_lag == 1
    assert health.semantic_lag == 1
    with connection_factory() as connection:
        targets = connection.execute(
            "SELECT target_semantic_version, target_evidence_sequence "
            "FROM retrieval.embedding_generations "
            "WHERE tenant_id = %s AND generation_id = %s",
            (str(tenant), "signal-generation-cancel"),
        ).fetchone()
    assert targets == (1, 1)


def test_expired_lease_is_reclaimed_but_live_lease_is_not_double_claimed(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    tenant: TenantId,
    instant: datetime,
    signal_index: tuple[SignalIndexWorker, _EmbeddingTransport],
) -> None:
    worker, _transport = signal_index
    job = worker.enqueue(tenant, "signal-generation-lease")
    claimed = worker.claim_one(
        tenant,
        worker_id="signal-worker-a",
        lease_until=instant + timedelta(minutes=5),
    )
    assert claimed is not None and claimed.job_id == job.job_id
    assert (
        worker.claim_one(
            tenant,
            worker_id="signal-worker-b",
            lease_until=instant + timedelta(minutes=5),
        )
        is None
    )
    with connection_factory() as connection, connection.transaction():
        connection.execute(
            "UPDATE retrieval.signal_index_jobs SET lease_expires_at = %s "
            "WHERE tenant_id = %s AND job_id = %s",
            (instant - timedelta(seconds=1), str(tenant), job.job_id),
        )
    reclaimed = worker.claim_one(
        tenant,
        worker_id="signal-worker-b",
        lease_until=instant + timedelta(minutes=5),
    )
    assert reclaimed is not None and reclaimed.attempt_number == 2


def test_older_job_finishing_late_cannot_replace_newer_active_cutoff(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
    instant: datetime,
    signal_index: tuple[SignalIndexWorker, _EmbeddingTransport],
) -> None:
    worker, _transport = signal_index
    _seed_signal(evidence_ledger, object_registry, memory_ledger, tenant, item="old")
    old = worker.enqueue(tenant, "signal-generation-old")
    claimed = worker.claim_one(
        tenant,
        worker_id="slow-worker",
        lease_until=instant + timedelta(minutes=5),
    )
    assert claimed is not None and claimed.job_id == old.job_id

    _seed_signal(evidence_ledger, object_registry, memory_ledger, tenant, item="new")
    worker.enqueue(tenant, "signal-generation-new")
    newer = worker.run_one(
        tenant,
        worker_id="fast-worker",
        lease_until=instant + timedelta(minutes=5),
        batch_size=1,
    )
    assert newer is not None and newer.state == "COMPLETE"

    with connection_factory() as connection, connection.transaction():
        connection.execute(
            "UPDATE retrieval.signal_index_jobs SET lease_expires_at = %s "
            "WHERE tenant_id = %s AND job_id = %s",
            (instant - timedelta(seconds=1), str(tenant), old.job_id),
        )
    late = worker.run_one(
        tenant,
        worker_id="recovery-worker",
        lease_until=instant + timedelta(minutes=5),
        batch_size=1,
    )

    assert late is not None and late.state == "SUPERSEDED"
    assert worker.health(tenant).active_generation_id == "signal-generation-new"


def test_job_identity_is_idempotent_and_model_or_generation_collision_fails_closed(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    tenant: TenantId,
    signal_index: tuple[SignalIndexWorker, _EmbeddingTransport],
) -> None:
    worker, _transport = signal_index
    first = worker.enqueue(tenant, "signal-generation-idempotent")
    assert worker.enqueue(tenant, "signal-generation-idempotent") == first

    with connection_factory() as connection, connection.transaction():
        connection.execute(
            "UPDATE retrieval.signal_index_jobs SET model_id = %s "
            "WHERE tenant_id = %s AND job_id = %s",
            ("substituted-model", str(tenant), first.job_id),
        )
    with pytest.raises(ValueError, match="identity collision"):
        worker.enqueue(tenant, "signal-generation-idempotent")


def test_explicit_rebuild_can_replace_same_cutoff_but_is_fenced_to_selected_active(
    tenant: TenantId,
    instant: datetime,
    signal_index: tuple[SignalIndexWorker, _EmbeddingTransport],
) -> None:
    worker, _transport = signal_index
    worker.enqueue(tenant, "signal-generation-original")
    original = worker.run_one(
        tenant,
        worker_id="signal-worker-a",
        lease_until=instant + timedelta(minutes=5),
    )
    assert original is not None and original.state == "COMPLETE"

    rebuild = worker.enqueue(tenant, "signal-generation-rebuild", rebuild_active=True)
    assert rebuild.replaces_generation_id == "signal-generation-original"
    completed = worker.run_one(
        tenant,
        worker_id="signal-worker-b",
        lease_until=instant + timedelta(minutes=5),
    )

    assert completed is not None and completed.state == "COMPLETE"
    assert worker.health(tenant).active_generation_id == "signal-generation-rebuild"


def test_signal_index_tables_are_tenant_isolated_by_c9_policy(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    with connection_factory() as connection:
        policies = connection.execute(
            "SELECT tablename FROM pg_policies WHERE schemaname = 'retrieval' "
            "AND policyname = 'fyralis_tenant_isolation' "
            "AND tablename IN ('signal_index_jobs', 'signal_index_attempts') "
            "ORDER BY tablename"
        ).fetchall()
    assert policies == [("signal_index_attempts",), ("signal_index_jobs",)]
