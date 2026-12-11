import hashlib

from fyralis.app import compose_runtime
from fyralis.foundation import RunId
from fyralis.objects import AddAliasRequest
from fyralis.providers import ScriptedProvider
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import PostgresObjectLocalStateStore, state_discovery
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.support.semantic_loop_state_discovery import MeaningVectors, answer_snapshot, seed


def test_state_semantic_discovery_history_reuse_and_no_evidence_embeddings(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
):
    owner = register_object(object_registry, tenant, "Harbor", "harbor")
    object_registry.add_alias(
        AddAliasRequest(tenant_id=tenant, object_id=owner.object_id, alias="Harbor Ops"),
        "harbor-original-alias",
    )
    person = register_object(object_registry, tenant, "Luis", "luis")
    first = seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        owner,
        "Waiting for the receiving reviewer.",
        participants=(person,),
    )
    model = MeaningVectors()
    store = PostgresObjectLocalStateStore(connection_factory, embedding_transport=model)
    viewer = principal(tenant)
    snap = answer_snapshot(connection_factory, tenant, viewer)
    found = store.search(
        tenant, viewer, snap, "handoff bottleneck", seed_object_ids=(person.object_id,)
    )
    assert found.targets[0].object_id == owner.object_id
    assert found.targets[0].aliases == ("Harbor Ops",)
    alias_update = object_registry.add_alias(
        AddAliasRequest(tenant_id=tenant, object_id=owner.object_id, alias="Future Harbor"),
        "harbor-later-alias",
    )
    assert found.discovered_entries[0].is_current
    assert found.discovered_entries[0].semantic_query_digests == (
        hashlib.sha256(b"handoff bottleneck").hexdigest(),
    )
    assert model.calls[-1] == ("handoff bottleneck",)
    count = len(model.calls)
    assert (
        store.search(
            tenant, viewer, snap, "handoff bottleneck", seed_object_ids=(person.object_id,)
        )
        == found
    )
    assert len(model.calls) == count
    equivalent = snap.model_copy(update={"scope_id": RunId("other-caller")})
    assert (
        store.search(
            tenant, viewer, equivalent, "handoff bottleneck", seed_object_ids=(person.object_id,)
        )
        == found
    )
    assert len(model.calls) == count
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM retrieval.state_discovery_results"
        ).fetchone() == (1,)
    # A second independent need embeds its own query, reusing unchanged State vectors.
    second = store.search(tenant, viewer, snap, "who receives the transfer?")
    assert second.targets[0].aliases == ("Harbor Ops",)
    assert second.discovered_entries[0].semantic_query_digests == ()
    from fyralis.semantic_loop.runtime import _merge_state_discovery

    assert _merge_state_discovery(found, second).discovered_entries[0].semantic_query_digests == (
        hashlib.sha256(b"handoff bottleneck").hexdigest(),
    )
    assert len(model.calls) == count + 1
    assert model.calls[-1] == ("who receives the transfer?",)
    third = store.search(tenant, viewer, snap, "handoff bottleneck followup")
    assert third.discovered_entries[0].semantic_query_digests == (
        hashlib.sha256(b"handoff bottleneck followup").hexdigest(),
    )
    assert set(
        _merge_state_discovery(found, third).discovered_entries[0].semantic_query_digests
    ) == {
        hashlib.sha256(b"handoff bottleneck").hexdigest(),
        hashlib.sha256(b"handoff bottleneck followup").hexdigest(),
    }
    with connection_factory() as connection:
        connection.execute(
            "UPDATE retrieval.state_discovery_results SET created_at=now()-interval '31 days'"
        )
    before_refresh = len(model.calls)
    refreshed = store.search(
        tenant, viewer, snap, "handoff bottleneck", seed_object_ids=(person.object_id,)
    )
    # Pilot uses the current owner version for optimistic writes, even on a frozen read.
    current_target = found.targets[0].model_copy(
        update={"object_version": alias_update.object.object_version}
    )
    assert refreshed == found.model_copy(update={"targets": (current_target,)})
    assert model.calls[before_refresh:] == [("handoff bottleneck",)]
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FILTER (WHERE created_at <= now()-interval '30 days'), count(*) "
            "FROM retrieval.state_discovery_results"
        ).fetchone() == (1, 2)
        assert (
            connection.execute(
                "UPDATE retrieval.state_discovery_results SET created_at=now()-interval '29 days' "
                "WHERE created_at <= now()-interval '30 days'"
            ).rowcount
            == 1
        )
        assert state_discovery.expire_discovery_results(connection, tenant, limit=1) == 0
    assert (
        store.search(
            tenant, viewer, equivalent, "handoff bottleneck", seed_object_ids=(person.object_id,)
        )
        == refreshed
    )
    assert len(model.calls) == before_refresh + 1
    seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        owner,
        "Assignment ended.",
        participants=(person,),
        version=2,
        close=True,
    )
    closed = store.search(
        tenant, viewer, answer_snapshot(connection_factory, tenant, viewer), "handoff bottleneck"
    )
    assert closed.discovered_entries and not closed.discovered_entries[0].is_current
    assert first.evidence_id in closed.discovered_entries[0].entry.full_support_evidence_ids
    assert closed.targets[0].current.active_entries == ()
    assert all("SOURCE ONLY:" not in text for batch in model.calls for text in batch)
    with connection_factory() as connection:
        assert (
            connection.execute("SELECT count(*) FROM retrieval.evidence_embeddings").fetchone()[0]
            == 0
        )
        assert (
            connection.execute("SELECT count(*) FROM retrieval.proposition_embeddings").fetchone()[
                0
            ]
            == 0
        )
        assert (
            connection.execute("SELECT count(*) FROM retrieval.state_text_embeddings").fetchone()[0]
            == 1
        )
    assert (
        store.search(
            tenant, viewer, snap, "handoff bottleneck", seed_object_ids=(person.object_id,)
        )
        == refreshed
    )


def test_composition_uses_state_transport_without_raw_evidence_backend(connection_factory):
    application = compose_runtime(
        connection_factory, ScriptedProvider(()), state_embedding_transport=MeaningVectors()
    )
    assert application.object_states.semantic_search_enabled
    assert application.retrieval._candidate_backend is None
    assert application.semantic_loop._evidence_hydrator is application.retrieval


def test_private_and_future_states_cannot_displace_or_be_embedded(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
    monkeypatch,
):
    from fyralis.semantic_loop import state_discovery

    monkeypatch.setattr(state_discovery, "DISCOVERY_PAGE_SIZE", 1)
    monkeypatch.setattr(state_discovery, "MAX_DISCOVERY_CANDIDATES", 2)
    owner = register_object(object_registry, tenant, "Public", "public")
    seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        owner,
        "Waiting for the receiving reviewer.",
    )
    viewer = principal(tenant)
    snap = answer_snapshot(connection_factory, tenant, viewer)
    hidden = register_object(object_registry, tenant, "Secret", "secret")
    seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        hidden,
        "SECRET waiting for the receiving reviewer.",
        viewer=principal(tenant, "restricted"),
    )
    future = register_object(object_registry, tenant, "Future", "future")
    seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        future,
        "FUTURE waiting for the receiving reviewer.",
    )
    model = MeaningVectors()
    store = PostgresObjectLocalStateStore(connection_factory, embedding_transport=model)
    result = store.search(tenant, viewer, snap, "handoff bottleneck", max_entries=1)
    assert result.targets[0].object_id == owner.object_id
    now = store.search(
        tenant, viewer, answer_snapshot(connection_factory, tenant, viewer), "handoff bottleneck"
    )
    assert hidden.object_id not in {hit.object_id for hit in now.discovered_entries}
    assert all("SECRET" not in text for batch in model.calls for text in batch)
    first_index_batch = model.calls[0]
    assert all("FUTURE" not in text for text in first_index_batch)


def test_followup_questions_discover_closed_state_sources_and_replay_without_embedding(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
):
    from fyralis.answering import QuestionRequest
    from fyralis.answering.product_requests import PostgresProductRequests
    from fyralis.semantic_loop import (
        AnswerCall,
        AnswerSegment,
        SearchCall,
        SemanticTurnResponse,
    )

    owner = register_object(object_registry, tenant, "Harbor", "qa-harbor")
    first = seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        owner,
        "Waiting for the receiving reviewer.",
    )
    seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        owner,
        "Assignment ended.",
        version=2,
        close=True,
    )
    for i in range(5):
        other = register_object(object_registry, tenant, f"Other{i}", f"other-{i}")
        seed(
            connection_factory,
            evidence_ledger,
            object_registry,
            tenant,
            other,
            "initial priorities involve planning.",
        )

    class AskThenAnswer:
        def __init__(self):
            self.requests = []

        def deliberate(self, request):
            self.requests.append(request)
            if len(self.requests) == 1:
                # This branch can already hydrate the source through QA comparison context.
                # The follow-up still must independently embed both questions and recover history.
                return SemanticTurnResponse(
                    calls=(
                        SearchCall(questions=("handoff bottleneck", "who accepted the transfer?")),
                    )
                )
            sources = request.context.visible_evidence
            old = next(e for e in sources if "receiving reviewer" in e.content)
            assert any("Assignment ended" in e.content for e in sources)
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text="Harbor previously awaited a receiving reviewer.",
                                factual=True,
                                citation_handles=(old.handle,),
                            ),
                        ),
                        coverage_statement="bounded historical finding",
                    ),
                )
            )

    from datetime import UTC, datetime

    from fyralis.foundation import FrozenClock

    model = AskThenAnswer()
    embeddings = MeaningVectors()
    application = compose_runtime(
        connection_factory,
        model,
        state_embedding_transport=embeddings,
        clock=FrozenClock(datetime.now(UTC)),
    )
    request = QuestionRequest(
        tenant_id=tenant,
        question_run_id=RunId("qa-state-discovery"),
        principal=principal(tenant),
        question="initial priorities",
    )
    store = PostgresProductRequests(connection_factory)
    request_id = str(request.question_run_id)
    store.submit(request, hashlib.sha256(request.model_dump_json().encode()).hexdigest(), None)
    store.run(application.answering, request.principal, request_id)
    saved = store.read(request.principal, request_id)
    assert saved["status"] == "completed" and saved["release_receipt"]
    answer = store.answer(application.answering, request.principal, saved)
    assert answer.segments[0].citations[0].evidence_id == first.evidence_id
    assert ("initial priorities",) in embeddings.calls
    assert ("handoff bottleneck",) in embeddings.calls
    assert ("who accepted the transfer?",) in embeddings.calls
    count = len(embeddings.calls)
    with connection_factory() as connection:
        assert (
            connection.execute(
                "UPDATE retrieval.state_discovery_results SET created_at=now()-interval '31 days'"
            ).rowcount
            == 3
        )
        assert state_discovery.expire_discovery_results(connection, tenant, limit=3) == 3
        assert state_discovery.expire_discovery_results(connection, tenant, limit=3) == 0
    reopened = compose_runtime(
        connection_factory,
        model,
        state_embedding_transport=embeddings,
        clock=FrozenClock(datetime.now(UTC)),
    )
    cold_store = PostgresProductRequests(connection_factory)
    cold_store.run(reopened.answering, request.principal, request_id)
    old = cold_store.read(request.principal, request_id)
    assert old["release_receipt"] == saved["release_receipt"]
    assert cold_store.answer(reopened.answering, request.principal, old) == answer
    assert len(embeddings.calls) == count
    assert len(model.requests) == 2


def test_assimilation_retrieves_semantic_neighbors_with_support_only_authority(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
):
    from fyralis.semantic_loop import (
        NoChangeCall,
        RunCapability,
        RunMode,
        SemanticRunRequest,
        SemanticTurnResponse,
    )

    project = register_object(object_registry, tenant, "Harbor", "assim-harbor")
    person = register_object(object_registry, tenant, "Luis", "assim-luis")
    seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        project,
        "Waiting for the receiving reviewer.",
    )
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        source="standup",
        item="today",
        content="Luis reports a handoff bottleneck.",
    )
    viewer = principal(tenant)
    bind_objects(object_registry, trigger, (person,), viewer)

    class InspectAssimilation:
        def deliberate(self, request):
            matches = [
                context
                for context in request.object_local_states
                if any("receiving reviewer" in e.statement for e in context.entries)
            ]
            assert matches and matches[0].write_scope == "visible_support_only"
            return SemanticTurnResponse(calls=(NoChangeCall(reason="No new durable claim."),))

    embeddings = MeaningVectors()
    application = compose_runtime(
        connection_factory, InspectAssimilation(), state_embedding_transport=embeddings
    )
    context = application.retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("assim-discovery"),
            trigger_evidence_id=trigger.evidence_id,
        ),
    )
    outcome = application.semantic_loop.run(
        SemanticRunRequest(
            tenant_id=tenant,
            principal=viewer,
            semantic_run_id=RunId("assim-discovery"),
            config=application.assimilation._config,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE}),
            context=context,
        )
    )
    assert outcome.error_code is None
    assert (trigger.candidate.content,) in embeddings.calls


def test_learning_embeds_independent_questions_and_loads_closed_lineage(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
):
    from fyralis.semantic_loop.scientific_learning import ScientificLearningSeedRequest

    project = register_object(object_registry, tenant, "Harbor", "learning-harbor")
    seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        project,
        "Waiting for the receiving reviewer.",
    )
    seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        project,
        "Assignment ended.",
        version=2,
        close=True,
    )
    embeddings = MeaningVectors()
    application = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        scientific_learning_model=ScriptedProvider(()),
        state_embedding_transport=embeddings,
    )
    loop = application.scientific_learning_loop
    request = ScientificLearningSeedRequest(
        tenant_id=tenant,
        principal=principal(tenant),
        learning_scope="test",
        snapshot=answer_snapshot(connection_factory, tenant, principal(tenant)),
    )
    # A run row supplies the Search journal FK without authoring a learned belief.
    from fyralis.semantic_loop import RunCapability, RunMode, SemanticRunRequest

    context = application.retrieval.bootstrap(
        tenant,
        principal(tenant),
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("learning-discovery"),
            question="test",
        ),
    )
    application.journal.begin_or_load(
        SemanticRunRequest(
            tenant_id=tenant,
            principal=principal(tenant),
            semantic_run_id=RunId("learning-discovery"),
            mode=RunMode.QUESTION,
            capabilities=frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
            context=context,
        )
    )
    with connection_factory() as connection:
        connection.execute(
            "INSERT INTO semantic_runs.attempts "
            "(tenant_id,semantic_run_id,attempt_number,attempt_id,"
            "request_digest,status,started_at) "
            "VALUES (%s,%s,1,%s,%s,'inflight',now())",
            (str(tenant), "learning-discovery", "learning-search-attempt", "0" * 64),
        )
    result = loop._execute_search(
        request, "learning-discovery", 1, 1, ("handoff bottleneck", "receiving reviewer"), ()
    )
    assert result.trajectories
    assert ("handoff bottleneck",) in embeddings.calls
    assert ("receiving reviewer",) in embeddings.calls


def test_equal_lexical_votes_preserve_semantic_ranking(
    connection_factory, evidence_ledger, object_registry, tenant
):
    owners = [
        register_object(object_registry, tenant, f"Project {i}", f"project-{i}") for i in range(4)
    ]
    # Make the semantic winner last by ID, so lexical ID order cannot help it.
    owners.sort(key=lambda owner: str(owner.object_id))
    for i, owner in enumerate(owners):
        seed(
            connection_factory,
            evidence_ledger,
            object_registry,
            tenant,
            owner,
            "Waiting for the receiving reviewer." if i == 3 else "Annual audit scheduled.",
        )
    store = PostgresObjectLocalStateStore(connection_factory, embedding_transport=MeaningVectors())
    viewer = principal(tenant)
    found = store.search(
        tenant,
        viewer,
        answer_snapshot(connection_factory, tenant, viewer),
        "handoff bottleneck responsibility",
        max_entries=1,
    )
    assert found.discovered_entries[0].object_id == owners[-1].object_id


def test_discovery_pages_authorized_candidates_and_stops_before_embedding(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
    monkeypatch,
):
    import pytest

    from fyralis.semantic_loop import state_discovery
    from fyralis.semantic_loop.object_states import ObjectLocalStateConflict

    monkeypatch.setattr(state_discovery, "DISCOVERY_PAGE_SIZE", 1)
    monkeypatch.setattr(state_discovery, "MAX_DISCOVERY_CANDIDATES", 2)
    for ordinal in range(3):
        owner = register_object(object_registry, tenant, f"Owner {ordinal}", f"owner-{ordinal}")
        seed(
            connection_factory,
            evidence_ledger,
            object_registry,
            tenant,
            owner,
            "Waiting for review.",
        )
    model = MeaningVectors()
    store = PostgresObjectLocalStateStore(connection_factory, embedding_transport=model)
    viewer = principal(tenant)
    with pytest.raises(ObjectLocalStateConflict, match="authorized-candidate work bound"):
        store.search(tenant, viewer, answer_snapshot(connection_factory, tenant, viewer), "review")
    assert model.calls == []


def test_native_routing_credits_semantic_hit_only_to_its_discovering_trigger(
    connection_factory, evidence_ledger, object_registry, tenant, monkeypatch
):
    from fyralis.semantic_loop import RunCapability, RunMode, SemanticRunRequest
    from fyralis.semantic_loop import runtime as semantic_runtime

    owner = register_object(object_registry, tenant, "Harbor", "handoff-owner")
    seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        owner,
        "Waiting for the receiving reviewer.",
    )
    viewer = principal(tenant)
    records = tuple(
        commit_evidence(evidence_ledger, tenant, source="routing", item=str(index), content=text)
        for index, text in enumerate(("Harbor handoff bottleneck", "Harbor finance audit"))
    )
    for record in records:
        bind_objects(object_registry, record, (owner,), viewer)
    app = compose_runtime(
        connection_factory, ScriptedProvider(()), state_embedding_transport=MeaningVectors()
    )
    context = app.retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("two-independent-needs"),
            trigger_evidence_ids=tuple(record.evidence_id for record in records),
        ),
    )
    request = SemanticRunRequest(
        tenant_id=tenant,
        principal=viewer,
        semantic_run_id=context.snapshot.scope_id,
        mode=RunMode.ASSIMILATE,
        context=context,
        capabilities=frozenset({RunCapability.OBJECT_STATE}),
    )
    route = semantic_runtime._score_active_state_entries
    mappings = []

    def traced(*args, **kwargs):
        mappings.append(kwargs["semantic_entries_by_signal"])
        return route(*args, **kwargs)

    monkeypatch.setattr(semantic_runtime, "_score_active_state_entries", traced)
    turn = app.semantic_loop.preview_identity_turn(request)
    assert turn.object_local_states and mappings
    attributed = mappings[-1]
    assert len(attributed[str(records[0].evidence_id)]) == 1
    assert attributed[str(records[1].evidence_id)] == ()
    assert any(
        entry.statement == "Waiting for the receiving reviewer."
        for state in turn.object_local_states
        for entry in state.entries
    )


def test_product_discovery_rank_merge_keeps_each_distinct_choice_without_duplicate_slots():
    from fyralis.semantic_loop.object_states import ObjectLocalStateSnapshot
    from fyralis.semantic_loop.runtime import _merge_state_discovery

    empty = ObjectLocalStateSnapshot(access_scope_digest="0" * 64)
    found_only = empty.model_copy(update={"entry_priority": ("new-A", "new-B")})
    assert _merge_state_discovery(None, found_only) is found_only
    cases = (
        ((), (), ()),
        ((), ("new-A", "new-B"), ("new-A", "new-B")),
        (("old-A", "old-B"), (), ("old-A", "old-B")),
        (
            ("old-A", "old-B", "old-C"),
            ("new-A", "new-B"),
            ("old-A", "new-A", "old-B", "new-B", "old-C"),
        ),
        # A shared first entry must not use Search's first distinct choice slot.
        (("A", "B", "C"), ("A", "D", "C", "E"), ("A", "D", "B", "C", "E")),
        (("A", "B", "C"), ("B", "D", "A"), ("A", "B", "C", "D")),
        (("A", "A", "B"), ("A", "A", "D"), ("A", "D", "B")),
        (("A", "A", "A"), ("A", "A"), ("A",)),
        ((), ("A", "A", "B"), ("A", "B")),
        (("A", "A", "B"), (), ("A", "B")),
    )
    for prior_rank, search_rank, expected in cases:
        base = empty.model_copy(update={"entry_priority": prior_rank})
        found = empty.model_copy(update={"entry_priority": search_rank})
        merged = _merge_state_discovery(base, found)
        assert merged.entry_priority == expected, (prior_rank, search_rank)
        assert len(merged.entry_priority) == len(set(merged.entry_priority))
        assert set(merged.entry_priority) == set(prior_rank) | set(search_rank)
        assert merged.model_copy(update={"entry_priority": ()}) == empty
        assert base.entry_priority == prior_rank and found.entry_priority == search_rank
        if prior_rank and search_rank:
            first_distinct_search = next(
                (version for version in search_rank if version != prior_rank[0]),
                None,
            )
            if first_distinct_search is not None:
                assert merged.entry_priority[:2] == (prior_rank[0], first_distinct_search)
