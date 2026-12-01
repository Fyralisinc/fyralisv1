"""Cold discovery work is shared; ranking and authorization are not weakened."""

import pytest

from fyralis.semantic_loop import PostgresObjectLocalStateStore, state_discovery
from tests.retrieval.conftest import commit_evidence, principal, register_object
from tests.support.semantic_loop_state_discovery import MeaningVectors, answer_snapshot, seed


def test_one_corpus_preserves_distinct_question_seed_budget_and_history_results(
    connection_factory, evidence_ledger, object_registry, tenant, monkeypatch, record_property
):
    with connection_factory() as connection:
        record_property(
            "owned_test_database",
            connection.execute(
                "SELECT current_database(), oid FROM pg_database WHERE datname=current_database()"
            ).fetchone(),
        )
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
            "Waiting for the receiving reviewer." if i < 2 else "Finance audit finished. " * 20,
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
        ("handoff bottleneck", (), 2, 2, 1_000),
        ("finance status", (), 1, 1, 1_000),
        ("who receives the transfer?", (owners[2].object_id,), 3, 3, 1_000),
        ("handoff bottleneck", (), 1, 3, 1_000),
        ("handoff bottleneck", (), 3, 3, 256),
    ]
    expected = [
        store.search(
            tenant,
            viewer,
            snapshot,
            q,
            seed_object_ids=seeds,
            max_objects=objects,
            max_entries=entries,
            max_characters=characters,
        )
        for q, seeds, objects, entries, characters in cases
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
            store.search(
                tenant,
                viewer,
                snapshot,
                q,
                seed_object_ids=seeds,
                max_objects=objects,
                max_entries=entries,
                max_characters=characters,
            )
            for q, seeds, objects, entries, characters in cases
        ]
    assert actual == expected
    assert len(loads) == 1
    assert actual[0].discovered_entries
    assert any(not hit.is_current for hit in actual[0].discovered_entries)
    assert len(actual[3].targets) == 1
    assert (
        sum(
            len(hit.entry.statement) + len(hit.entry.dimension or "")
            for hit in actual[4].discovered_entries
        )
        <= 256
    )
    assert actual[4].discovery_omissions == ("result_budget",)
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
    connection_factory, evidence_ledger, object_registry, tenant, record_property
):
    with connection_factory() as connection:
        record_property(
            "owned_test_database",
            connection.execute(
                "SELECT current_database(), oid FROM pg_database WHERE datname=current_database()"
            ).fetchone(),
        )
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
        with connection_factory() as c:
            c.execute(
                "DELETE FROM objects.identity_alias_support WHERE tenant_id=%s AND object_id=%s",
                (str(tenant), str(owner.object_id)),
            )
        assert store.search(tenant, viewer, snapshot, "who receives the transfer?").targets


def test_shared_corpus_rechecks_support_revocation_before_each_result(
    connection_factory, evidence_ledger, object_registry, tenant, record_property
):
    from fyralis.semantic_loop.object_states import ObjectLocalStateConflict

    with connection_factory() as connection:
        record_property(
            "owned_test_database",
            connection.execute(
                "SELECT current_database(), oid FROM pg_database WHERE datname=current_database()"
            ).fetchone(),
        )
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
    with state_discovery.discovery_operation():
        assert store.search(tenant, viewer, snapshot, "handoff bottleneck").targets
        with connection_factory() as c:
            c.execute(
                "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] "
                "WHERE tenant_id=%s AND evidence_id=%s",
                (str(tenant), str(support.evidence_id)),
            )
        with pytest.raises(ObjectLocalStateConflict):
            store.search(tenant, viewer, snapshot, "who receives the transfer?")
        with connection_factory() as c:
            c.execute(
                "UPDATE evidence.items SET access_compartments='{}' "
                "WHERE tenant_id=%s AND evidence_id=%s",
                (str(tenant), str(support.evidence_id)),
            )
        assert store.search(tenant, viewer, snapshot, "who receives the transfer?").targets


def test_shared_corpus_and_owner_discovery_recheck_current_owner_identity(
    connection_factory, evidence_ledger, object_registry, tenant, record_property
):
    from fyralis.semantic_loop.object_states import ObjectLocalStateConflict

    with connection_factory() as connection:
        record_property(
            "owned_test_database",
            connection.execute(
                "SELECT current_database(), oid FROM pg_database WHERE datname=current_database()"
            ).fetchone(),
        )
    viewer = principal(tenant)
    owner = register_object(object_registry, tenant, "Harbor", "operation-identity")
    reference = register_object(object_registry, tenant, "Root", "operation-reference")
    seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        owner,
        "Waiting for the receiving reviewer.",
        participants=(reference,),
    )
    snapshot = answer_snapshot(connection_factory, tenant, viewer)
    store = PostgresObjectLocalStateStore(connection_factory, embedding_transport=MeaningVectors())
    with state_discovery.discovery_operation():
        assert store.search(tenant, viewer, snapshot, "handoff bottleneck").targets
        private = commit_evidence(
            evidence_ledger,
            tenant,
            source="private-definition",
            item="1",
            content="Private owner identity support",
            compartments=frozenset({"secret"}),
        )
        with connection_factory() as c:
            c.execute(
                "INSERT INTO objects.identity_definition_support VALUES (%s,%s,%s)",
                (str(tenant), str(owner.object_id), [str(private.evidence_id)]),
            )
        assert (
            store.discover_referenced_active(tenant, viewer, snapshot, (reference.object_id,)) == ()
        )
        with pytest.raises(ObjectLocalStateConflict, match="identity unavailable"):
            store.search(tenant, viewer, snapshot, "who receives the transfer?")
        with connection_factory() as c:
            c.execute(
                "DELETE FROM objects.identity_definition_support "
                "WHERE tenant_id=%s AND object_id=%s",
                (str(tenant), str(owner.object_id)),
            )
        assert store.discover_referenced_active(
            tenant, viewer, snapshot, (reference.object_id,)
        ) == (owner.object_id,)
        assert store.search(tenant, viewer, snapshot, "who receives the transfer?").targets


def test_http_status_survives_current_state_cache_and_recovers_without_retry_policy(
    connection_factory, evidence_ledger, object_registry, tenant, monkeypatch, record_property
):
    import io
    import json
    from urllib.error import HTTPError

    from fyralis.providers import OpenAIEmbeddingTransport
    from fyralis.semantic_loop.object_states import ObjectLocalStateConflict

    with connection_factory() as connection:
        record_property(
            "owned_test_database",
            connection.execute(
                "SELECT current_database(), oid FROM pg_database WHERE datname=current_database()"
            ).fetchone(),
        )
    owner = register_object(object_registry, tenant, "Harbor", "safe-embedding-status")
    seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        owner,
        "Waiting for the receiving reviewer.",
    )
    calls = []

    def http(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise HTTPError("private-url", 503, "private-key-and-source", {}, None)
        return io.BytesIO(
            json.dumps(
                {
                    "model": "text-embedding-3-small",
                    "data": [{"index": 0, "embedding": [1.0] * 512}],
                }
            ).encode()
        )

    monkeypatch.setattr("fyralis.providers.openai_embeddings.urlopen", http)
    store = PostgresObjectLocalStateStore(
        connection_factory,
        embedding_transport=OpenAIEmbeddingTransport("private-key"),
    )
    viewer = principal(tenant)
    snapshot = answer_snapshot(connection_factory, tenant, viewer)
    with state_discovery.discovery_operation():
        with pytest.raises(ObjectLocalStateConflict, match="OpenAI embeddings HTTP 503") as caught:
            store.search(tenant, viewer, snapshot, "handoff bottleneck")
        assert len(calls) == 1  # The existing transport remains one physical attempt per call.
        assert "private" not in str(caught.value).lower()
        assert caught.value.__cause__ is None
        with connection_factory() as c:
            assert c.execute("SELECT count(*) FROM retrieval.state_text_embeddings").fetchone() == (
                0,
            )
            assert c.execute(
                "SELECT count(*) FROM retrieval.state_discovery_results"
            ).fetchone() == (0,)
        recovered = store.search(tenant, viewer, snapshot, "handoff bottleneck")
        assert recovered.targets[0].object_id == owner.object_id
        assert len(calls) == 3  # One State-vector request and one independent query-vector request.
        assert store.search(tenant, viewer, snapshot, "handoff bottleneck") == recovered
        assert len(calls) == 3


def test_untrusted_embedding_failure_remains_redacted():
    from fyralis.semantic_loop.object_states import ObjectLocalStateConflict

    class Broken(MeaningVectors):
        def embed(self, texts):
            raise RuntimeError("private source text and credentials")

    with pytest.raises(ObjectLocalStateConflict, match="provider unavailable") as caught:
        state_discovery._vectors(Broken(), ("private text",))
    assert "private" not in str(caught.value).lower()
    assert caught.value.__cause__ is None
