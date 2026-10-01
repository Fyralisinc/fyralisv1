"""Cold discovery work is shared; ranking and authorization are not weakened."""

import pytest

from fyralis.semantic_loop import PostgresObjectLocalStateStore, state_discovery
from tests.retrieval.conftest import commit_evidence, principal, register_object
from tests.support.semantic_loop_state_discovery import MeaningVectors, answer_snapshot, seed


def test_one_corpus_preserves_distinct_question_seed_budget_and_history_results(
    connection_factory, evidence_ledger, object_registry, tenant, monkeypatch
):
    viewer = principal(tenant)
    owners = [
        register_object(object_registry, tenant, f"Project {i}", f"project-{i}") for i in range(3)
    ]
    for i, owner in enumerate(owners):
        seed(
            connection_factory,
            evidence_ledger,
            object_registry,
            tenant,
            owner,
            "Waiting for the receiving reviewer." if i < 2 else "Finance audit finished.",
        )
    seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        owners[0],
        "Assignment ended.",
        version=2,
        close=True,
    )
    snapshot = answer_snapshot(connection_factory, tenant, viewer)
    model = MeaningVectors()
    store = PostgresObjectLocalStateStore(connection_factory, embedding_transport=model)
    cases = [
        ("handoff bottleneck", (), 2),
        ("finance status", (), 1),
        ("who receives the transfer?", (owners[2].object_id,), 3),
    ]
    expected = [
        store.search(tenant, viewer, snapshot, q, seed_object_ids=seeds, max_entries=n)
        for q, seeds, n in cases
    ]
    with connection_factory() as c:
        c.execute(
            "DELETE FROM retrieval.state_discovery_results WHERE tenant_id=%s", (str(tenant),)
        )
    original = state_discovery._load_corpus
    loads = []

    def counted(*args, **kwargs):
        loads.append(args[4])
        return original(*args, **kwargs)

    monkeypatch.setattr(state_discovery, "_load_corpus", counted)
    with state_discovery.discovery_operation():
        actual = [
            store.search(tenant, viewer, snapshot, q, seed_object_ids=seeds, max_entries=n)
            for q, seeds, n in cases
        ]
    assert actual == expected
    assert len(loads) == 1
    assert actual[0].discovered_entries
    assert any(not hit.is_current for hit in actual[0].discovered_entries)
    # A new operation never carries the old authorized corpus, even at the same snapshot.
    with state_discovery.discovery_operation():
        store.search(tenant, viewer, snapshot, "a different financial question")
    assert len(loads) == 2


def test_corpus_is_scoped_to_reader_snapshot_database_and_failure(monkeypatch):
    from types import SimpleNamespace

    class Value:
        def __init__(self, value):
            self.value = value

        def model_dump(self, **kwargs):
            return self.value

    calls = []

    def load(*args):
        calls.append(args)
        return object()

    monkeypatch.setattr(state_discovery, "_load_corpus", load)

    def connect():
        return None

    def other_connect():
        return None

    transport = SimpleNamespace(model_digest="m1")
    base = (connect, transport, "tenant", Value({"reader": "a"}), Value({"snapshot": 1}))
    with pytest.raises(RuntimeError), state_discovery.discovery_operation():
        first = state_discovery._corpus(*base)
        assert state_discovery._corpus(*base) is first
        for args in (
            (other_connect, *base[1:]),
            (*base[:2], "other-tenant", *base[3:]),
            (*base[:3], Value({"reader": "b"}), base[4]),
            (*base[:4], Value({"snapshot": 2})),
            (connect, SimpleNamespace(model_digest="m2"), *base[2:]),
        ):
            assert state_discovery._corpus(*args) is not first
        raise RuntimeError("interrupted")
    assert len(calls) == 6
    assert state_discovery._operation.get() is None
    with state_discovery.discovery_operation():
        assert state_discovery._corpus(*base) is not first
    assert len(calls) == 7


def test_shared_corpus_rechecks_revoked_alias_before_each_result(
    connection_factory, evidence_ledger, object_registry, tenant
):
    from fyralis.objects import AddAliasRequest
    from fyralis.semantic_loop.object_states import ObjectLocalStateConflict

    owner = register_object(object_registry, tenant, "Harbor", "operation-alias")
    object_registry.add_alias(
        AddAliasRequest(tenant_id=tenant, object_id=owner.object_id, alias="Harbor Ops"),
        "operation-alias-add",
    )
    seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        owner,
        "Waiting for the receiving reviewer.",
    )
    viewer = principal(tenant)
    snapshot = answer_snapshot(connection_factory, tenant, viewer)
    store = PostgresObjectLocalStateStore(connection_factory, embedding_transport=MeaningVectors())
    with state_discovery.discovery_operation():
        first = store.search(tenant, viewer, snapshot, "handoff bottleneck")
        assert first.targets[0].aliases == ("Harbor Ops",)
        private = commit_evidence(
            evidence_ledger,
            tenant,
            source="private-alias",
            item="1",
            content="Private alias support",
            compartments=frozenset({"secret"}),
        )
        with connection_factory() as c:
            c.execute(
                "INSERT INTO objects.identity_alias_support VALUES (%s,%s,%s,%s)",
                (str(tenant), str(owner.object_id), "harbor ops", [str(private.evidence_id)]),
            )
        with pytest.raises(ObjectLocalStateConflict, match="alias unavailable"):
            store.search(tenant, viewer, snapshot, "who receives the transfer?")


def test_shared_corpus_rechecks_support_revocation_before_each_result(
    connection_factory, evidence_ledger, object_registry, tenant, monkeypatch
):
    from fyralis.semantic_loop import object_states
    from fyralis.semantic_loop.object_states import ObjectLocalStateConflict

    owner = register_object(object_registry, tenant, "Harbor", "operation-support")
    support = seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        owner,
        "Waiting for the receiving reviewer.",
    )
    viewer = principal(tenant)
    snapshot = answer_snapshot(connection_factory, tenant, viewer)
    store = PostgresObjectLocalStateStore(connection_factory, embedding_transport=MeaningVectors())
    authorize = object_states._visible_evidence_ids
    with state_discovery.discovery_operation():
        assert store.search(tenant, viewer, snapshot, "handoff bottleneck").targets

        def denied(*args, **kwargs):
            return authorize(*args, **kwargs) - {str(support.evidence_id)}

        monkeypatch.setattr(object_states, "_visible_evidence_ids", denied)
        with pytest.raises(ObjectLocalStateConflict):
            store.search(tenant, viewer, snapshot, "who receives the transfer?")
