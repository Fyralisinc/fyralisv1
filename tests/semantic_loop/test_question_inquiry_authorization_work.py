"""Exact inquiry replay authorizes one fresh union, preserving the scalar predicate."""

from types import SimpleNamespace

import pytest
from psycopg.rows import dict_row

from fyralis.foundation import ObjectId, RunId
from fyralis.objects import MergeObjectsRequest
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import (
    InvestigationStoreConflict,
    PostgresInvestigationStore,
    PostgresRunJournal,
)
from fyralis.semantic_loop.investigations import _input_objects_visible, _support_visible
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.semantic_loop.test_inquiry_lookup_visibility_work import _CountConnection
from tests.semantic_loop.test_investigations import _open_effect, _run


def _old_reauthorize(store, connect, tenant, viewer, receipts, snapshot, historical=False):
    """Independent pre-repair scalar authorization, including family selection."""
    if historical:
        with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            for receipt in receipts:
                cursor.execute(
                    "SELECT access_compartments,state_access_compartments "
                    "FROM semantic_runs.investigations WHERE tenant_id=%s AND investigation_id=%s",
                    (str(tenant), receipt.investigation_id),
                )
                row = cursor.fetchone()
                if (
                    row is None
                    or not set((*row["access_compartments"], *row["state_access_compartments"]))
                    <= viewer.compartments
                    or not _support_visible(cursor, tenant, viewer, receipt.evidence_ids, snapshot)
                    or not _input_objects_visible(
                        cursor, tenant, viewer, receipt.object_ids, snapshot
                    )
                ):
                    raise InvestigationStoreConflict("historical inaccessible")
        return
    for receipt in receipts:
        result = store.read_for_question(
            tenant,
            viewer,
            "",
            receipt.object_ids,
            evidence_cutoff_sequence=snapshot.evidence_cutoff_sequence,
            max_results=1,
            snapshot=snapshot,
            investigation_ids=(receipt.investigation_id,),
        )
        if receipt not in result.question_read_receipts:
            raise InvestigationStoreConflict("current changed or inaccessible")


@pytest.fixture
def scene(connection_factory, evidence_ledger, object_registry, tenant):
    viewer = principal(tenant)
    owner = register_object(object_registry, tenant, "Atlas", "question-batch-owner")
    other = register_object(object_registry, tenant, "Harbor", "question-batch-other")
    seed = commit_evidence(
        evidence_ledger,
        tenant,
        source="question-batch",
        item="seed",
        content="Atlas and Harbor scope approval remains unknown.",
    )
    support = commit_evidence(
        evidence_ledger,
        tenant,
        source="question-batch",
        item="input",
        content="Atlas scope approval has no dated confirmation.",
    )
    identity = commit_evidence(
        evidence_ledger,
        tenant,
        source="question-batch",
        item="identity",
        content="Harbor identity is currently readable.",
    )
    bind_objects(object_registry, seed, (owner, other), viewer)
    with connection_factory() as connection:
        connection.execute(
            "INSERT INTO objects.identity_definition_support VALUES (%s,%s,%s)",
            (str(tenant), str(other.object_id), [str(identity.evidence_id)]),
        )
    context = _run(
        PostgresRetrieval(connection_factory),
        PostgresRunJournal(connection_factory),
        tenant,
        viewer,
        seed,
        "question-batch-open",
    )
    store = PostgresInvestigationStore(connection_factory)
    openings = tuple(
        _open_effect(
            question=f"Which Atlas scope approval establishes milestone {i}?",
            resolution_need=f"Dated scope approval for Atlas milestone {i}.",
            seed_evidence_ids=(seed.evidence_id,),
            focus_object_ids=(owner.object_id, other.object_id) if i == 7 else (owner.object_id,),
            effect_ordinal=i + 1,
        ).model_copy(
            update={
                "input_evidence_ids": tuple(sorted((seed.evidence_id, support.evidence_id))),
                # Legacy rows permit a partially visible focus if another focus matches.
                "input_object_ids": () if i == 7 else (owner.object_id,),
            }
        )
        for i in range(8)
    )
    store.apply_effects(
        tenant,
        RunId("question-batch-open"),
        openings,
        (),
        max_open=100,
        inactivity_window=1000,
        principal=viewer,
        snapshot=context.snapshot,
    )
    read = store.read_for_question(
        tenant,
        viewer,
        "Atlas scope approval",
        (owner.object_id,),
        evidence_cutoff_sequence=context.snapshot.evidence_cutoff_sequence,
        max_results=20,
        snapshot=context.snapshot,
    )
    assert len(read.question_read_receipts) == 8
    return SimpleNamespace(
        connect=connection_factory,
        tenant=tenant,
        viewer=viewer,
        owner=owner,
        other=other,
        seed=seed,
        support=support,
        identity=identity,
        store=store,
        registry=object_registry,
        snapshot=context.snapshot,
        receipts=read.question_read_receipts,
    )


def _reauthorize(scene, receipts=None, *, historical=False, snapshot=None, counted=None):
    (counted or scene.store).reauthorize_question_reads(
        scene.tenant,
        scene.viewer,
        scene.receipts if receipts is None else receipts,
        evidence_cutoff_sequence=(snapshot or scene.snapshot).evidence_cutoff_sequence,
        snapshot=snapshot or scene.snapshot,
        historical=historical,
    )


def test_question_authorizes_ranked_candidates_until_it_can_fill_the_result(scene, monkeypatch):
    from fyralis.semantic_loop import investigations

    hidden = scene.receipts[0].investigation_id
    with scene.connect() as connection:
        connection.execute(
            "UPDATE semantic_runs.investigations "
            "SET input_evidence_ids=array_append(input_evidence_ids,%s) WHERE investigation_id=%s",
            (str(scene.identity.evidence_id), hidden),
        )
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private'] WHERE evidence_id=%s",
            (str(scene.identity.evidence_id),),
        )

    checked = []
    original = investigations._visible_inquiry_rows

    def record_candidates(cursor, tenant, viewer, rows, snapshot):
        checked.extend(row["investigation_id"] for row in rows)
        return original(cursor, tenant, viewer, rows, snapshot)

    monkeypatch.setattr(investigations, "_visible_inquiry_rows", record_candidates)
    kwargs = {
        "evidence_cutoff_sequence": scene.snapshot.evidence_cutoff_sequence,
        "max_results": 2,
        "snapshot": scene.snapshot,
    }
    result = scene.store.read_for_question(
        scene.tenant, scene.viewer, "Atlas scope approval", (scene.owner.object_id,), **kwargs
    )
    assert result.question_read_receipts == scene.receipts[1:3]
    assert checked == [receipt.investigation_id for receipt in scene.receipts[:4]]

    checked.clear()
    assert not scene.store.read_for_question(
        scene.tenant, scene.viewer, "hydraulic maintenance", (), **kwargs
    ).question_read_receipts
    assert not checked


def test_current_and_historical_exact_receipts_use_one_fresh_union(scene, record_property):
    queries = []
    counted = PostgresInvestigationStore(lambda: _CountConnection(scene.connect(), queries))
    for historical in (False, True):
        _old_reauthorize(
            counted,
            lambda: _CountConnection(scene.connect(), queries),
            scene.tenant,
            scene.viewer,
            scene.receipts,
            scene.snapshot,
            historical,
        )
        old_count = len(queries)
        queries.clear()
        _reauthorize(scene, historical=historical, counted=counted)
        assert len(queries) == 3  # one row set, shared Evidence epoch, exact Object union
        assert sum("WITH RECURSIVE paths" in q for q in queries) == 1
        assert old_count > 4 * 3
        record_property(f"inquiry_{historical}_sql", f"{old_count}->3")
        queries.clear()
    # Lifecycle/digest changes invalidate current reads, not frozen historical input.
    identifier = scene.receipts[0].investigation_id
    with scene.connect() as connection:
        connection.execute(
            "UPDATE semantic_runs.investigations SET working_state='Changed state', "
            "next_needed='A new dated approval' "
            "WHERE investigation_id=%s",
            (identifier,),
        )
    with pytest.raises(InvestigationStoreConflict):
        _old_reauthorize(
            scene.store, scene.connect, scene.tenant, scene.viewer, scene.receipts, scene.snapshot
        )
    with pytest.raises(InvestigationStoreConflict):
        _reauthorize(scene)
    _old_reauthorize(
        scene.store, scene.connect, scene.tenant, scene.viewer, scene.receipts, scene.snapshot, True
    )
    _reauthorize(scene, historical=True)
    for column, value, original in (("state_access_compartments", ["private"], []),):
        with scene.connect() as connection:
            connection.execute(
                f"UPDATE semantic_runs.investigations SET {column}=%s WHERE investigation_id=%s",
                (value, identifier),
            )
        with pytest.raises(InvestigationStoreConflict):
            _reauthorize(scene, historical=True)
        with scene.connect() as connection:
            connection.execute(
                f"UPDATE semantic_runs.investigations SET {column}=%s WHERE investigation_id=%s",
                (original, identifier),
            )
    _reauthorize(scene, historical=True)
    for historical in (False, True):
        hidden = scene.receipts[0].model_copy(update={"evidence_ids": ("missing",)})
        with pytest.raises(InvestigationStoreConflict):
            _reauthorize(scene, (hidden,), historical=historical)
    with scene.connect() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private'] WHERE evidence_id=%s",
            (str(scene.support.evidence_id),),
        )
    with pytest.raises(InvestigationStoreConflict):
        _reauthorize(scene, historical=True)
    with scene.connect() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments='{}' WHERE evidence_id=%s",
            (str(scene.support.evidence_id),),
        )
    _reauthorize(scene, historical=True)  # fresh restoration, no cached denial/grant


def test_exact_replay_preserves_partial_focus_and_frozen_merge_cutoff(scene):
    legacy = next(r for r in scene.receipts if scene.other.object_id in r.object_ids)
    with scene.connect() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private'] WHERE evidence_id=%s",
            (str(scene.identity.evidence_id),),
        )
    _old_reauthorize(
        scene.store, scene.connect, scene.tenant, scene.viewer, (legacy,), scene.snapshot
    )
    partial_focus_read = scene.store.read_for_question(
        scene.tenant,
        scene.viewer,
        "",
        legacy.object_ids,
        evidence_cutoff_sequence=scene.snapshot.evidence_cutoff_sequence,
        max_results=1,
        snapshot=scene.snapshot,
        investigation_ids=(legacy.investigation_id,),
    )
    assert partial_focus_read.question_read_receipts == (legacy,)
    _reauthorize(scene, (legacy,))  # one readable focus is sufficient, as in scalar selection
    with pytest.raises(InvestigationStoreConflict):
        _reauthorize(scene, (legacy,), historical=True)  # frozen custody needs every Object
    normal = next(r for r in scene.receipts if r.object_ids == (scene.owner.object_id,))
    forged = normal.model_copy(update={"object_ids": (ObjectId("missing"),)})
    with pytest.raises(InvestigationStoreConflict):
        _reauthorize(scene, (forged,))
    scene.registry.merge(
        MergeObjectsRequest(
            tenant_id=scene.tenant,
            source_object_id=scene.owner.object_id,
            target_object_id=scene.other.object_id,
            expected_object_registry_version=scene.registry.object_registry_version(scene.tenant),
        ),
        "question-batch-merge",
    )
    after = PostgresRetrieval(scene.connect).freeze_snapshot(
        scene.tenant, scene.viewer, RunId("question-batch-after-merge")
    )
    _old_reauthorize(
        scene.store, scene.connect, scene.tenant, scene.viewer, (normal,), scene.snapshot
    )
    frozen_read = scene.store.read_for_question(
        scene.tenant,
        scene.viewer,
        "",
        normal.object_ids,
        evidence_cutoff_sequence=scene.snapshot.evidence_cutoff_sequence,
        max_results=1,
        snapshot=scene.snapshot,
        investigation_ids=(normal.investigation_id,),
    )
    assert frozen_read.question_read_receipts == (normal,)
    _reauthorize(scene, (normal,))  # future merge cannot alter the old frozen family
    with pytest.raises(InvestigationStoreConflict):
        _old_reauthorize(scene.store, scene.connect, scene.tenant, scene.viewer, (normal,), after)
    with pytest.raises(InvestigationStoreConflict):
        _reauthorize(scene, (normal,), snapshot=after)
    with scene.connect() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments='{}' WHERE evidence_id=%s",
            (str(scene.identity.evidence_id),),
        )
    _old_reauthorize(scene.store, scene.connect, scene.tenant, scene.viewer, (normal,), after)
    _reauthorize(scene, (normal,), snapshot=after)
    with pytest.raises(InvestigationStoreConflict):
        _reauthorize(
            scene,
            (normal,),
            snapshot=after.model_copy(
                update={
                    "object_cutoff_version": 0,
                }
            ),
        )
    with pytest.raises(InvestigationStoreConflict):
        _reauthorize(
            scene,
            (normal,),
            snapshot=after.model_copy(
                update={
                    "evidence_cutoff_sequence": 0,
                }
            ),
        )


def test_historical_question_denial_translates_and_restores_without_model(scene):
    from fyralis.answering import QuestionNotAnswered
    from fyralis.app import compose_runtime
    from fyralis.retrieval import BootstrapMode, BootstrapRequest
    from fyralis.semantic_loop import RunCapability, RunMode, SemanticRunRequest
    from fyralis.semantic_loop.types import QuestionInputClosure
    from scripts.serve_company_preview import NoModel

    app = compose_runtime(scene.connect, NoModel())
    context = app.retrieval.bootstrap(
        scene.tenant,
        scene.viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=scene.snapshot.scope_id,
            question="Atlas scope approval",
            snapshot=scene.snapshot,
        ),
    ).model_copy(
        update={
            "resolved_objects": (),
            "visible_evidence": (),
            "source_context": (),
            "current_propositions": (),
            "historical_predecessors": (),
            "directly_affected_propositions": (),
            "counterevidence_candidates": (),
            "why_retrieved": (),
            "evidence_candidates": (),
        }
    )
    context = context.model_copy(
        update={
            "retrieval_coverage": context.retrieval_coverage.model_copy(
                update={"searched_sources": ()}
            )
        }
    )
    inputs = QuestionInputClosure(
        evidence_ids=(),
        object_ids=(),
        contexts=(context,),
        inquiries=scene.receipts,
        exposure=app.retrieval.expose_historical(scene.tenant, scene.viewer, context),
    )
    request = SemanticRunRequest(
        tenant_id=scene.tenant,
        principal=scene.viewer,
        mode=RunMode.QUESTION,
        semantic_run_id=scene.snapshot.scope_id,
        context=context,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
    )
    app.answering._reauthorize_inputs(request, inputs, historical=True)
    with scene.connect() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (scene.tenant, scene.support.evidence_id),
        )
    with pytest.raises(QuestionNotAnswered, match="inaccessible"):
        app.answering._reauthorize_inputs(request, inputs, historical=True)
    with scene.connect() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (scene.tenant, scene.support.evidence_id),
        )
    app.answering._reauthorize_inputs(request, inputs, historical=True)
