import pytest

from fyralis.app import compose_runtime
from fyralis.foundation import ObjectId, RunId
from fyralis.providers import OpenAIEmbeddingTransport, ScriptedProvider
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import RunCapability, RunMode, SemanticRunRequest
from fyralis.semantic_loop.object_states import ObjectLocalStateConflict
from fyralis.semantic_loop.state_embeddings import cached_state_vectors
from fyralis.semantic_loop.state_entry_routing import route_active_state_entries
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.semantic_loop.test_state_entry_routing import _candidate, _signal
from tests.support.semantic_loop_state_discovery import MeaningVectors, seed


class ParaphraseVectors(MeaningVectors):
    """Controlled meanings, not a claim about a real embedding model's quality."""

    def vector(self, text):
        relevant = "independent assurance" in text or "security signed off" in text.casefold()
        key = 0 if relevant else 1
        return tuple(1.0 if i == key else 0.0 for i in range(512))


def test_similarity_replaces_word_overlap_and_is_per_signal():
    paraphrase = _candidate(
        "paraphrase",
        dimension="deployment readiness",
        statement="Release requires independent assurance.",
    )
    distractor = _candidate(
        "distractor", dimension="security clothing", statement="Security uniforms are blue."
    )
    result = route_active_state_entries(
        (distractor, paraphrase),
        signals=(_signal(text="Security signed off."),),
        semantic_similarities={"one": {"paraphrase-v1": 0.95, "distractor-v1": 0.0}},
        max_entries=1,
        max_characters=1000,
    )
    assert result.detailed_entry_version_ids == ("paraphrase-v1",)
    assert {m.pathway for d in result.decisions for m in d.matches} == {"object", "semantic"}


def test_one_strong_semantic_hit_cannot_outvote_multiple_distinct_paths():
    strong = _candidate("single", owner="elsewhere")
    agreed = _candidate("agreed", grounded=("dependency",))
    signal = _signal().model_copy(
        update={"object_ids": (ObjectId("project"), ObjectId("dependency"))}
    )
    result = route_active_state_entries(
        (strong, agreed),
        signals=(signal,),
        semantic_similarities={"one": {"single-v1": 0.99, "agreed-v1": 0.65}},
        max_entries=1,
        max_characters=1000,
    )
    assert result.detailed_entry_version_ids == ("agreed-v1",)
    assert len(result.decisions[0].matches) == 3


def test_invalid_or_cross_signal_scores_reject():
    for scores in (
        {"unknown": {"one-v1": 0.8}},
        {"one": {"unknown-v1": 0.8}},
        {"one": {"one-v1": float("nan")}},
    ):
        with pytest.raises(ValueError):
            route_active_state_entries(
                (_candidate("one"),),
                signals=(_signal(),),
                semantic_similarities=scores,
                max_entries=1,
                max_characters=1000,
            )


def test_cached_vectors_batch_deduplicate_and_reuse_queries(connection_factory, tenant):
    model = ParaphraseVectors()
    texts = (
        "Security signed off.",
        "Release requires independent assurance.",
        "Security signed off.",
    )
    first = cached_state_vectors(connection_factory, model, tenant, texts)
    assert len(model.calls) == 1
    assert model.calls[0] == texts[:2]
    assert first[0] == first[2]
    assert cached_state_vectors(connection_factory, model, tenant, texts) == first
    assert len(model.calls) == 1


def test_provider_failure_does_not_fall_back_to_word_overlap(connection_factory, tenant):
    class Broken(MeaningVectors):
        def embed(self, texts):
            raise RuntimeError("private provider failure details")

    with pytest.raises(ObjectLocalStateConflict, match="provider unavailable") as error:
        cached_state_vectors(connection_factory, Broken(), tenant, ("Private text",))
    assert "private" not in str(error.value).lower()


def test_http_status_survives_real_state_cache_boundary(connection_factory, tenant, monkeypatch):
    from urllib.error import HTTPError

    calls = []

    def fail(*args, **kwargs):
        calls.append(1)
        raise HTTPError("private-url", 503, "private-key-and-source", {}, None)

    monkeypatch.setattr("fyralis.providers.openai_embeddings.urlopen", fail)
    monkeypatch.setattr("fyralis.providers.openai_embeddings.time.sleep", lambda _: None)
    with pytest.raises(ObjectLocalStateConflict, match="OpenAI embeddings HTTP 503") as caught:
        cached_state_vectors(
            connection_factory,
            OpenAIEmbeddingTransport("private-key", max_attempts=3),
            tenant,
            ("Private text",),
        )
    assert len(calls) == 3
    assert "private" not in str(caught.value).lower()


def test_transient_embedding_recovery_is_cached_without_another_request(
    connection_factory, tenant, monkeypatch
):
    import io
    import json
    from unittest.mock import Mock
    from urllib.error import URLError

    body = {"model": "text-embedding-3-small", "data": [{"index": 0, "embedding": [1.0] * 512}]}
    http = Mock(side_effect=[URLError("private details"), io.BytesIO(json.dumps(body).encode())])
    monkeypatch.setattr("fyralis.providers.openai_embeddings.urlopen", http)
    monkeypatch.setattr("fyralis.providers.openai_embeddings.time.sleep", lambda _: None)
    events = []
    transport = OpenAIEmbeddingTransport("key", max_attempts=3, diagnostic_sink=events.append)
    first = cached_state_vectors(connection_factory, transport, tenant, ("same text",))
    assert cached_state_vectors(connection_factory, transport, tenant, ("same text",)) == first
    assert http.call_count == 2
    assert [e["succeeded"] for e in events if e["event"] == "embedding_attempt_completed"] == [
        False,
        True,
    ]


def test_real_preparation_selects_paraphrase_and_reuses_embedding_cache(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
    monkeypatch,
):
    owner = register_object(object_registry, tenant, "Cedar", "embedding-ranking-owner")
    seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        owner,
        "Release requires independent assurance.",
        entry_id="assurance",
    )
    uniforms = register_object(object_registry, tenant, "Uniforms", "embedding-ranking-distractor")
    seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        uniforms,
        "Security uniforms are blue.",
        entry_id="clothing",
    )
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        source="incoming",
        item="one",
        content="Cedar and Uniforms: security signed off.",
    )
    viewer = principal(tenant)
    bind_objects(object_registry, trigger, (owner, uniforms), viewer)
    embeddings = ParaphraseVectors()
    app = compose_runtime(
        connection_factory, ScriptedProvider(()), state_embedding_transport=embeddings
    )
    assert ":state-ranking-embedding-v2:" in app.config.retrieval_version
    assert app.config.retrieval_version.endswith(embeddings.model_digest)
    context = app.retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("semantic-ranking"),
            trigger_evidence_id=trigger.evidence_id,
        ),
    )
    request = SemanticRunRequest(
        tenant_id=tenant,
        principal=viewer,
        semantic_run_id=context.snapshot.scope_id,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.OBJECT_STATE}),
        context=context,
    )
    monkeypatch.setattr("fyralis.semantic_loop.runtime._OBJECT_STATE_DETAILED_ENTRY_BUDGET", 1)
    _, first = app.semantic_loop.prepare_identity_turn(request)
    entries = [entry for state in first.object_local_states for entry in state.entries]
    assert len(entries) == 1
    assert entries[0].statement == "Release requires independent assurance."
    count = len(embeddings.calls)
    _, second = app.semantic_loop.prepare_identity_turn(request)
    assert second.object_local_states == first.object_local_states
    assert len(embeddings.calls) == count
