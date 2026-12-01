"""One actual authorized Search/replay read supplies its own exact exposure."""

import pytest

import fyralis.retrieval.postgres as storage
from fyralis.foundation import RunId
from fyralis.retrieval import (
    BootstrapMode,
    BootstrapRequest,
    RetrievalHandleError,
    SearchRequest,
    anchors_from_contexts,
)
from tests.retrieval.conftest import (
    bind_objects,
    commit_evidence,
    principal,
    register_object,
    remember,
)


@pytest.mark.parametrize("exact_source", [False, True])
def test_paired_search_and_replay_preserve_public_outputs_with_one_body_read_and_fresh_authority(
    connection_factory,
    retrieval,
    evidence_ledger,
    object_registry,
    memory_ledger,
    tenant,
    monkeypatch,
    exact_source,
):
    viewer = principal(tenant)
    owner = register_object(object_registry, tenant, "Atlas", "paired-owner")
    source = commit_evidence(
        evidence_ledger,
        tenant,
        source="paired",
        item="one",
        content="Atlas capacity remains dependent on calibration approval.",
        locator="jira://offline/PAIRED-1",
    )
    bind_objects(object_registry, source, (owner,), viewer)
    remember(
        memory_ledger,
        object_registry,
        tenant,
        viewer,
        meaning="Atlas capacity remains dependent on calibration approval.",
        objects=(owner,),
        evidence=(source,),
        run="paired-memory",
    )
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("paired-search"),
            trigger_evidence_id=source.evidence_id,
        ),
    )
    request = SearchRequest(
        questions=("Atlas capacity calibration approval",),
        snapshot=context.snapshot,
        anchors=anchors_from_contexts(context),
        source_reads=("jira://offline/PAIRED-1",) if exact_source else (),
    )
    expected, expected_pages = retrieval.search_with_source_pages(tenant, viewer, request)
    expected_payload = retrieval.make_search_replay_payload(tenant, viewer, expected)
    expected_exposure = retrieval.expose(tenant, viewer, expected.results)
    expected_replay = retrieval.hydrate_search_replay(tenant, viewer, request, expected_payload)
    replay_exposure = retrieval.expose(tenant, viewer, expected_replay.results)
    calls = []
    original = storage._load_candidate_state

    def load(*args, **kwargs):
        calls.append((kwargs.get("evidence_ids"), kwargs.get("proposition_ids")))
        return original(*args, **kwargs)

    monkeypatch.setattr(storage, "_load_candidate_state", load)
    result, pages, payload, exposure, originals = retrieval._search_with_replay_and_exposure(
        tenant,
        viewer,
        request,
    )
    assert (result, pages, payload, exposure) == (
        expected,
        expected_pages,
        expected_payload,
        expected_exposure,
    )
    assert len(calls) == 1
    assert bool(pages) == exact_source
    identifiers = tuple(item.evidence_id for item in exposure.evidence)
    assert set(originals.state.evidence) == set(identifiers)
    before = len(calls)
    hydration, reused = retrieval._prepare_evidence_hydration(
        tenant,
        viewer,
        request.snapshot,
        identifiers,
        previous=originals.select(identifiers),
    )
    assert len(calls) == before
    ordered = tuple(
        sorted(
            identifiers,
            key=lambda key: (
                originals.state.evidence[key].sequence,
                str(key),
            ),
        )
    )
    assert hydration == storage._hydrate_state_evidence(
        tenant,
        request.snapshot,
        originals.state,
        ordered,
    )
    assert reused.exposure_hint() == originals.exposure_hint()
    calls.clear()
    replay, paired_exposure = retrieval._hydrate_search_replay_with_exposure(
        tenant,
        viewer,
        request,
        payload,
    )
    assert (replay, paired_exposure) == (expected_replay, replay_exposure)
    assert len(calls) == 1
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), source.evidence_id),
        )
    with pytest.raises(RetrievalHandleError, match="incomplete or unauthorized"):
        retrieval._hydrate_search_replay_with_exposure(tenant, viewer, request, payload)
    with pytest.raises(RetrievalHandleError, match="incomplete or unauthorized"):
        retrieval.hydrate_search_replay(tenant, viewer, request, payload)
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments='{}' "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), source.evidence_id),
        )
    assert retrieval._hydrate_search_replay_with_exposure(
        tenant,
        viewer,
        request,
        payload,
    ) == (expected_replay, replay_exposure)


def test_same_authorized_raw_state_projection_preserves_exact_object_namespace(
    retrieval,
    evidence_ledger,
    object_registry,
    tenant,
):
    viewer = principal(tenant)
    owner = register_object(object_registry, tenant, "Atlas", "paired-namespace")
    source = commit_evidence(
        evidence_ledger,
        tenant,
        source="namespace",
        item="one",
        content="Atlas capacity needs approval.",
    )
    bind_objects(object_registry, source, (owner,), viewer)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("paired-namespace"),
            trigger_evidence_id=source.evidence_id,
        ),
    )
    _, prepared = retrieval._prepare_evidence_hydration(
        tenant,
        viewer,
        context.snapshot,
        (source.evidence_id,),
    )
    namespace = context.model_copy(update={"resolved_objects": ()})
    pure = storage._canonical_exposure_from_state(tenant, namespace, prepared.state)
    assert pure == retrieval.expose(tenant, viewer, namespace)
    assert pure.objects == () and pure.evidence[0].bound_object_ids == ()


def test_emitted_original_pool_selects_reorders_and_loads_only_missing_originals(
    retrieval,
    evidence_ledger,
    object_registry,
    tenant,
    monkeypatch,
):
    from fyralis.retrieval import RetrievalBudget

    viewer = principal(tenant)
    owner = register_object(object_registry, tenant, "Atlas", "raw-originals-owner")
    sources = tuple(
        commit_evidence(
            evidence_ledger,
            tenant,
            source="raw-originals",
            item=str(index),
            content=f"Atlas capacity calibration result {index} needs approval.",
        )
        for index in (1, 2)
    )
    for source in sources:
        bind_objects(object_registry, source, (owner,), viewer)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("raw-originals"),
            trigger_evidence_id=sources[0].evidence_id,
        ),
    )
    request = SearchRequest(
        questions=("Atlas capacity calibration",),
        snapshot=context.snapshot,
        anchors=anchors_from_contexts(context),
        budget=RetrievalBudget(max_results=1, max_characters=16_000),
    )
    loads = []
    original = storage._load_candidate_state

    def load(*args, **kwargs):
        loads.append(frozenset(kwargs["evidence_ids"]))
        return original(*args, **kwargs)

    monkeypatch.setattr(storage, "_load_candidate_state", load)
    result, _pages, _payload, exposure, pool = retrieval._search_with_replay_and_exposure(
        tenant,
        viewer,
        request,
    )
    emitted = tuple(item.evidence_id for item in exposure.evidence)
    assert len(loads) == 1 and len(loads[0]) == 2
    assert len(emitted) == 1 and len(result.results.visible_evidence) == 1
    assert set(pool.state.evidence) == set(emitted)  # No unselected raw corpus retention.
    missing = next(source.evidence_id for source in sources if source.evidence_id not in emitted)
    requested = (missing, *emitted)
    selected = pool.select(requested)
    assert set(selected.state.evidence) == set(emitted)
    hydration, acquired = retrieval._prepare_evidence_hydration(
        tenant,
        viewer,
        request.snapshot,
        requested,
        previous=selected,
    )
    assert loads[1:] == [frozenset((missing,))]
    merged = pool.merge(acquired)
    assert set(pool.state.evidence) == set(emitted)  # COW: previous successful pool survives.
    assert set(merged.state.evidence) == {source.evidence_id for source in sources}
    reverse, _ = retrieval._prepare_evidence_hydration(
        tenant,
        viewer,
        request.snapshot,
        tuple(reversed(requested)),
        previous=merged.select(tuple(reversed(requested))),
    )
    assert len(loads) == 2
    assert reverse == hydration  # Canonical sequence order, not requested-ID order.
    subset = merged.select(emitted)
    assert subset == pool
    assert merged.select(()).state == storage._State({}, {}, {}, {})


def test_prepared_original_merge_rejects_scope_and_record_conflicts(
    retrieval,
    evidence_ledger,
    object_registry,
    tenant,
):
    from dataclasses import replace

    viewer = principal(tenant)
    source = commit_evidence(
        evidence_ledger,
        tenant,
        source="merge-originals",
        item="one",
        content="Atlas capacity needs calibration approval.",
    )
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("merge-originals"),
            trigger_evidence_id=source.evidence_id,
        ),
    )
    _hydration, pool = retrieval._prepare_evidence_hydration(
        tenant,
        viewer,
        context.snapshot,
        (source.evidence_id,),
    )
    assert pool.merge(pool) == pool
    different_scope = replace(
        pool,
        snapshot=context.snapshot.model_copy(
            update={"scope_id": RunId("other-scope")},
        ),
    )
    with pytest.raises(RetrievalHandleError, match="scope changed"):
        pool.merge(different_scope)
    changed = replace(
        pool,
        state=replace(
            pool.state,
            evidence={
                source.evidence_id: replace(
                    pool.state.evidence[source.evidence_id], content="changed"
                ),
            },
        ),
    )
    with pytest.raises(RetrievalHandleError, match="view changed"):
        pool.merge(changed)
    assert pool.state.evidence[source.evidence_id].content != "changed"
