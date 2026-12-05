"""Fresh inquiry reads batch primitives without sharing authorization across boundaries."""

import json
from datetime import timedelta
from unittest.mock import patch

import pytest
from psycopg.rows import dict_row

from fyralis.connectors import normalize_document
from fyralis.foundation import FrozenClock, PrincipalId, RunId, SourceInstanceId
from fyralis.objects import MergeObjectsRequest
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import (
    InvestigationStoreConflict,
    PostgresInvestigationStore,
    PostgresRunJournal,
)
from fyralis.semantic_loop.inquiry_lookup import (
    InvestigationLookupPage,
    rank_open_inquiries,
)
from fyralis.semantic_loop.investigations import _lookup_item, _row_inputs_visible
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.semantic_loop.test_investigations import _open_effect, _run
from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence


class _CountCursor:
    def __init__(self, cursor, queries):
        self.cursor, self.queries = cursor, queries

    def __enter__(self):
        self.cursor.__enter__()
        return self

    def __exit__(self, *args):
        return self.cursor.__exit__(*args)

    def execute(self, query, *args, **kwargs):
        self.queries.append(str(query))
        self.cursor.execute(query, *args, **kwargs)
        return self

    def __getattr__(self, name):
        return getattr(self.cursor, name)


class _CountConnection:
    def __init__(self, connection, queries):
        self.connection, self.queries = connection, queries

    def __enter__(self):
        self.connection.__enter__()
        return self

    def __exit__(self, *args):
        return self.connection.__exit__(*args)

    def cursor(self, *args, **kwargs):
        return _CountCursor(self.connection.cursor(*args, **kwargs), self.queries)

    def __getattr__(self, name):
        return getattr(self.connection, name)


def _old_ranking(connect, tenant, viewer, snapshot, focus):
    """The pre-change row predicate remains the independent mutation/Learning primitive."""
    with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """SELECT inquiry.*, ARRAY(SELECT evidence_id
               FROM semantic_runs.investigation_seed_evidence seed
               WHERE seed.tenant_id=inquiry.tenant_id
                 AND seed.investigation_id=inquiry.investigation_id) AS seed_evidence_ids
               FROM semantic_runs.investigations inquiry
               WHERE tenant_id=%s AND status='open' AND frontier_contract_version=2
                 AND (access_compartments || state_access_compartments)<@%s::text[]
                 AND created_evidence_sequence<=%s AND last_evaluated_evidence_sequence<=%s""",
            (
                str(tenant),
                sorted(viewer.compartments),
                snapshot.evidence_cutoff_sequence,
                snapshot.evidence_cutoff_sequence,
            ),
        )
        candidates = tuple(
            _lookup_item(
                {
                    **row,
                    "access_compartments": (
                        row["access_compartments"] + row["state_access_compartments"]
                    ),
                }
            )
            for row in cursor.fetchall()
            if _row_inputs_visible(cursor, tenant, viewer, row, snapshot)
        )
    return rank_open_inquiries(candidates, "", "", focus)


def _assert_primitives(queries, *, frozen=True, focus=True):
    # Candidate support is batched once. A frozen lookup checks both authority epochs
    # in the same statement, so current visibility cannot race historical visibility.
    assert len(queries) <= (6 if frozen else 5), queries
    (visibility,) = [
        query for query in queries if "evidence.current_document_evidence_visible_ids(" in query
    ]
    assert "evidence_id=readable.evidence_id" in visibility
    assert ("epoch.same_document_epoch" in visibility) == frozen
    assert ("evidence_sequence<=%s" in visibility) == frozen
    assert ("evidence.document_evidence_visible_at(" in visibility) == frozen
    assert sum("WITH RECURSIVE paths" in q for q in queries) == (2 if focus else 1)


def _old_filter(cursor, tenant, viewer, rows, snapshot, *, include_focus=False):
    from fyralis.semantic_loop.investigations import _input_objects_visible

    return [
        row
        for row in rows
        if _row_inputs_visible(cursor, tenant, viewer, row, snapshot)
        and (
            not include_focus
            or _input_objects_visible(
                cursor, tenant, viewer, tuple(row["focus_object_ids"]), snapshot
            )
        )
    ]


def test_lookup_104_inputs_preserves_exact_pages_and_bounds_each_fresh_read(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
    record_property,
):
    viewer = principal(tenant)
    private_viewer = principal(tenant, "private")
    owner = register_object(object_registry, tenant, "Atlas", "visibility-owner")
    other = register_object(object_registry, tenant, "Harbor", "visibility-other")
    seed, state, extra, identity = (
        commit_evidence(
            evidence_ledger,
            tenant,
            source="visibility",
            item=label,
            content=f"Atlas and Harbor certificate approval {label} remains unknown.",
        )
        for label in ("seed", "state", "extra", "identity")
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
        "visibility-open",
    )
    store = PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant))
    openings = tuple(
        _open_effect(
            question=f"Which Atlas certificate approval establishes milestone {i:03}?",
            resolution_need=f"Dated approval for milestone {i:03}.",
            seed_evidence_ids=(seed.evidence_id,),
            focus_object_ids=(owner.object_id,),
            effect_ordinal=i + 1,
        ).model_copy(
            update={
                "input_evidence_ids": tuple(sorted((seed.evidence_id, extra.evidence_id))),
                "input_object_ids": tuple(sorted((owner.object_id, other.object_id)))
                if i == 0
                else (owner.object_id,),
            }
        )
        for i in range(105)
    )
    receipt = store.apply_effects(
        tenant,
        RunId("visibility-open"),
        openings,
        (),
        max_open=200,
        inactivity_window=1000,
        principal=viewer,
        snapshot=context.snapshot,
    )
    identifiers = receipt.opened_investigation_ids
    with connection_factory() as connection:
        connection.execute(
            "UPDATE semantic_runs.investigations SET state_evidence_ids=%s WHERE tenant_id=%s",
            ([str(state.evidence_id)], str(tenant)),
        )
        connection.execute(
            "UPDATE semantic_runs.investigations SET state_access_compartments=ARRAY['private'] "
            "WHERE investigation_id=%s",
            (identifiers[-1],),
        )
    queries = []
    counted = PostgresInvestigationStore(
        lambda: _CountConnection(connection_factory(), queries), clock=FrozenClock(instant)
    )
    focus = (owner.object_id,)
    expected = _old_ranking(connection_factory, tenant, viewer, context.snapshot, focus)
    assert len(expected) == 104

    def lookup(*, snapshot=context.snapshot, reader=viewer, offset=0, limit=50):
        queries.clear()
        result = counted.search_open(
            tenant,
            reader,
            "",
            "",
            focus,
            evidence_cutoff_sequence=context.snapshot.evidence_cutoff_sequence,
            snapshot=snapshot,
            offset=offset,
            limit=limit,
        )
        _assert_primitives(queries, frozen=snapshot is not None)
        return result

    baseline = lookup()
    work = {"authorized_candidates": 104, "private_candidates": 1, "lookup_page_sql": len(queries)}
    for offset in (0, 50, 100, 104, 200):
        assert lookup(offset=offset) == InvestigationLookupPage(
            items=expected[offset : offset + 50],
            total=104,
            next_offset=offset + 50 if offset + 50 < 104 else None,
        )
    assert lookup(reader=private_viewer).total == 105
    assert identifiers[-1] not in baseline.model_dump_json()
    assert "milestone 104" not in baseline.model_dump_json()

    def question_read(registry):
        return registry.read_for_question(
            tenant,
            viewer,
            "Atlas certificate approval",
            focus,
            evidence_cutoff_sequence=context.snapshot.evidence_cutoff_sequence,
            max_results=20,
            include_ids=True,
            snapshot=context.snapshot,
        )

    _run(
        PostgresRetrieval(connection_factory),
        PostgresRunJournal(connection_factory),
        tenant,
        viewer,
        seed,
        "visibility-activate",
    )

    def activate(registry):
        return registry.activate(
            tenant,
            viewer,
            RunId("visibility-activate"),
            (seed.evidence_id,),
            evidence_cutoff_sequence=context.snapshot.evidence_cutoff_sequence,
            max_results=20,
            inactivity_window=1000,
            snapshot=context.snapshot,
        )

    with patch("fyralis.semantic_loop.investigations._visible_inquiry_rows", _old_filter):
        expected_question = question_read(store)
        expected_current = store.read_current(viewer, identifiers)
        expected_activation = activate(store)
    queries.clear()
    assert question_read(counted) == expected_question
    _assert_primitives(queries)
    work["question_read_sql"] = len(queries)
    queries.clear()
    assert counted.read_current(viewer, identifiers) == expected_current
    assert len(queries) == 3  # exact rows, current Evidence, input+focus identity union
    work["current_read_sql"] = len(queries)
    queries.clear()
    assert activate(counted) == expected_activation
    assert len(queries) <= 11
    scalar = [q for q in queries if "SELECT item.evidence_id FROM evidence.items" in q]
    batched = [q for q in queries if "evidence.current_document_evidence_visible_ids(" in q]
    assert (len(scalar), len(batched)) == (2, 1), queries
    assert "epoch.same_document_epoch" in batched[0]
    assert sum("WITH RECURSIVE paths" in q for q in queries) == 1
    work["activation_sql"] = len(queries)

    # Every support category is checked anew on the next page, without contaminating
    # unrelated rows. Restoration returns byte-identical authorized output.
    for support in (seed, state, extra):
        with connection_factory() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] "
                "WHERE evidence_id=%s",
                (str(support.evidence_id),),
            )
        assert lookup(offset=50).total == 0
        with connection_factory() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments='{}' WHERE evidence_id=%s",
                (str(support.evidence_id),),
            )
        assert lookup() == baseline

    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] WHERE evidence_id=%s",
            (str(identity.evidence_id),),
        )
    without_one = lookup()
    assert without_one.total == 103
    assert identifiers[0] not in {item.investigation_id for item in without_one.items}
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments='{}' WHERE evidence_id=%s",
            (str(identity.evidence_id),),
        )
    assert lookup() == baseline

    for field, missing, original in (
        ("input_evidence_ids", ["missing-evidence"], list(openings[0].input_evidence_ids)),
        ("state_evidence_ids", ["missing-evidence"], [str(state.evidence_id)]),
        ("input_object_ids", ["missing-object"], list(openings[0].input_object_ids)),
        ("state_access_compartments", ["withdrawn"], []),
    ):
        with connection_factory() as connection:
            connection.execute(
                f"UPDATE semantic_runs.investigations SET {field}=%s WHERE investigation_id=%s",
                (missing, identifiers[0]),
            )
        assert lookup().total == 103
        with connection_factory() as connection:
            connection.execute(
                f"UPDATE semantic_runs.investigations SET {field}=%s WHERE investigation_id=%s",
                (original, identifiers[0]),
            )
        assert lookup() == baseline
    assert (
        lookup(snapshot=context.snapshot.model_copy(update={"evidence_cutoff_sequence": 0})).total
        == 0
    )
    assert (
        lookup(snapshot=context.snapshot.model_copy(update={"object_cutoff_version": 0})).total == 0
    )
    assert lookup(snapshot=None).items == baseline.items

    # Admission receives the full same ranking once; a target on its third page is
    # reusable. Publication retains its separate transaction/authority checks.
    target = expected[-1].investigation_id
    reuse = openings[0].model_copy(
        update={
            "reviewed_investigation_ids": (target,),
            "reuse_investigation_id": target,
        }
    )
    queries.clear()
    counted.validate_opening(
        tenant,
        viewer,
        reuse,
        evidence_cutoff_sequence=context.snapshot.evidence_cutoff_sequence,
        snapshot=context.snapshot,
    )
    _assert_primitives(queries)
    work["opening_validation_sql"] = len(queries)
    _run(
        PostgresRetrieval(connection_factory),
        PostgresRunJournal(connection_factory),
        tenant,
        viewer,
        seed,
        "visibility-reuse",
    )
    applied = store.apply_effects(
        tenant,
        RunId("visibility-reuse"),
        (reuse,),
        (),
        max_open=200,
        inactivity_window=1000,
        principal=viewer,
        snapshot=context.snapshot,
    )
    assert applied.deduplicated_investigation_ids == (target,)
    cold = PostgresInvestigationStore(connection_factory)
    assert (
        cold.apply_effects(
            tenant,
            RunId("visibility-reuse"),
            (reuse,),
            (),
            max_open=200,
            inactivity_window=1000,
            principal=viewer,
            snapshot=context.snapshot,
        )
        == applied
    )
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] WHERE evidence_id=%s",
            (str(seed.evidence_id),),
        )
    with pytest.raises(InvestigationStoreConflict, match="unavailable"):
        cold.apply_effects(
            tenant,
            RunId("visibility-reuse"),
            (reuse,),
            (),
            max_open=200,
            inactivity_window=1000,
            principal=viewer,
            snapshot=context.snapshot,
        )
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments='{}' WHERE evidence_id=%s",
            (str(seed.evidence_id),),
        )
    assert (
        cold.apply_effects(
            tenant,
            RunId("visibility-reuse"),
            (reuse,),
            (),
            max_open=200,
            inactivity_window=1000,
            principal=viewer,
            snapshot=context.snapshot,
        )
        == applied
    )
    record_property("inquiry_visibility_primitive_work", json.dumps(work, sort_keys=True))
    with pytest.raises(InvestigationStoreConflict, match="Principal"):
        counted.search_open(
            tenant,
            viewer.model_copy(update={"tenant_id": "other"}),
            "",
            "",
            focus,
            evidence_cutoff_sequence=1,
        )


def test_lookup_document_current_and_frozen_grants_filter_only_their_rows(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
):
    viewer = principal(tenant)
    owner = register_object(object_registry, tenant, "Quasar", "visibility-document-owner")
    ledger = _ledger(connection_factory, tenant)
    entitlement = _entitlement(str(viewer.principal_id))
    document = ledger.append_document_revision(
        normalize_document(_occurrence(tenant, entitlement)), "visibility-document-r1"
    ).inserted_evidence[0]
    public = commit_evidence(
        evidence_ledger, tenant, source="public", item="seed", content="Quasar approval is pending."
    )
    bind_objects(object_registry, public, (owner,), viewer)
    context = _run(
        PostgresRetrieval(connection_factory),
        PostgresRunJournal(connection_factory),
        tenant,
        viewer,
        public,
        "visibility-document-open",
    )
    store = PostgresInvestigationStore(connection_factory)
    effects = tuple(
        _open_effect(
            question=f"Who approves Quasar budget {i}?",
            resolution_need=f"Approval record {i}.",
            seed_evidence_ids=(source.evidence_id,),
            focus_object_ids=(owner.object_id,),
            effect_ordinal=i + 1,
        ).model_copy(update={"input_object_ids": (owner.object_id,)})
        for i, source in enumerate((document, public))
    )
    receipt = store.apply_effects(
        tenant,
        RunId("visibility-document-open"),
        effects,
        (),
        max_open=10,
        inactivity_window=1000,
        principal=viewer,
        snapshot=context.snapshot,
    )

    def lookup(reader=viewer, snapshot=context.snapshot):
        return store.search_open(
            tenant,
            reader,
            "",
            "",
            (owner.object_id,),
            evidence_cutoff_sequence=context.snapshot.evidence_cutoff_sequence,
            snapshot=snapshot,
        )

    baseline = lookup()
    assert baseline.total == 2
    for minute, allowed, expected in (
        (1, (), 1),
        (2, (str(viewer.principal_id),), 2),
        (3, ("new-reader",), 1),
    ):
        ledger.append_document_entitlement(
            tenant,
            SourceInstanceId("knowledge-docs"),
            "annual-plan",
            _entitlement(*allowed, observed_at=entitlement.observed_at + timedelta(minutes=minute)),
            f"visibility-document-acl-{minute}",
        )
        page = lookup()
        assert page.total == expected
        if expected == 1:
            assert [item.investigation_id for item in page.items] == [
                receipt.opened_investigation_ids[1]
            ]
        else:
            assert page == baseline
    new_reader = viewer.model_copy(update={"principal_id": PrincipalId("new-reader")})
    assert lookup(new_reader, snapshot=None).total == 2
    assert lookup(new_reader).total == 1  # Current entitlement cannot rewrite the frozen grant.


def test_readers_preserve_focus_distinction_and_merged_identity_cutoff(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
):
    viewer = principal(tenant)
    old = register_object(object_registry, tenant, "Old Atlas", "visibility-old")
    current = register_object(object_registry, tenant, "Atlas", "visibility-current")
    identity = commit_evidence(
        evidence_ledger,
        tenant,
        source="visibility-family",
        item="identity",
        content="Atlas is the current project identity.",
    )
    seed = commit_evidence(
        evidence_ledger,
        tenant,
        source="visibility-family",
        item="seed",
        content="Old Atlas certificate approval remains unknown.",
    )
    bind_objects(object_registry, seed, (old,), viewer)
    before = _run(
        PostgresRetrieval(connection_factory),
        PostgresRunJournal(connection_factory),
        tenant,
        viewer,
        seed,
        "visibility-before-merge",
    )
    object_registry.merge(
        MergeObjectsRequest(
            tenant_id=tenant,
            source_object_id=old.object_id,
            target_object_id=current.object_id,
            expected_object_registry_version=object_registry.object_registry_version(tenant),
        ),
        "visibility-merge",
    )
    context = _run(
        PostgresRetrieval(connection_factory),
        PostgresRunJournal(connection_factory),
        tenant,
        viewer,
        seed,
        "visibility-family-open",
    )
    store = PostgresInvestigationStore(connection_factory)
    effect = _open_effect(
        question="Which Atlas certificate approval is missing?",
        resolution_need="Dated Atlas certificate approval.",
        seed_evidence_ids=(seed.evidence_id,),
        focus_object_ids=(old.object_id,),
    )
    # The legacy row has no input_object_ids: lookup/question/activation historically
    # check only that array; current projections additionally check focus identities.
    receipt = store.apply_effects(
        tenant,
        RunId("visibility-family-open"),
        (effect,),
        (),
        max_open=10,
        inactivity_window=1000,
        principal=viewer,
        snapshot=context.snapshot,
    )
    identifier = receipt.opened_investigation_ids[0]
    with connection_factory() as connection:
        connection.execute(
            "INSERT INTO objects.identity_definition_support VALUES (%s,%s,%s)",
            (str(tenant), str(current.object_id), [str(identity.evidence_id)]),
        )

    def lookup(snapshot=context.snapshot):
        return store.search_open(
            tenant,
            viewer,
            "",
            "",
            (current.object_id,),
            evidence_cutoff_sequence=context.snapshot.evidence_cutoff_sequence,
            snapshot=snapshot,
        )

    assert lookup().total == lookup(before.snapshot).total == 1
    assert store.read_current(viewer, (identifier,))[0].status == "open"
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] WHERE evidence_id=%s",
            (str(identity.evidence_id),),
        )
    assert lookup().total == 1
    assert (
        store.read_for_question(
            tenant,
            viewer,
            "Atlas certificate approval",
            (),
            evidence_cutoff_sequence=context.snapshot.evidence_cutoff_sequence,
            max_results=10,
            snapshot=context.snapshot,
        )
        .question_read_receipts[0]
        .investigation_id
        == identifier
    )
    assert store.read_current(viewer, (identifier,))[0].status == "unavailable"
    with connection_factory() as connection:
        connection.execute(
            "UPDATE semantic_runs.investigations SET input_object_ids=%s WHERE investigation_id=%s",
            ([str(old.object_id)], identifier),
        )
    assert lookup().total == 0  # The exact origin's now-required merged lineage is private.
    assert lookup(before.snapshot).total == 1  # The later merge is outside this Object cutoff.
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments='{}' WHERE evidence_id=%s",
            (str(identity.evidence_id),),
        )
    assert lookup().total == 1
    assert store.read_current(viewer, (identifier,))[0].status == "open"
