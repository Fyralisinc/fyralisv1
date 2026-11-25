"""Canonical IDs are resolver hints, never read authority or original-body delivery."""

import pytest

import fyralis.retrieval.postgres as storage
from fyralis.foundation import HandleKind, RunId
from fyralis.retrieval import BootstrapMode, BootstrapRequest, RetrievalHandleError
from tests.retrieval.conftest import commit_evidence, principal


def test_exact_handle_resolution_does_not_hydrate_and_rejects_missing_or_revoked_sources(
    connection_factory,
    retrieval,
    evidence_ledger,
    tenant,
    monkeypatch,
):
    source = commit_evidence(
        evidence_ledger,
        tenant,
        source="resolver",
        item="one",
        content="Preserve the exact original body.",
    )
    viewer = principal(tenant)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("resolver"),
            trigger_evidence_id=source.evidence_id,
        ),
    )
    handle = context.trigger.evidence_handle
    original = storage._load_candidate_state

    def forbidden(*args, **kwargs):
        raise AssertionError("resolving a handle must not load the original body")

    monkeypatch.setattr(storage, "_load_candidate_state", forbidden)
    assert retrieval._resolve_evidence_handles(
        tenant,
        viewer,
        context.snapshot,
        (handle,),
    ) == (source.evidence_id,)
    missing = storage._handle(tenant, context.snapshot, HandleKind.EVIDENCE, "missing")
    with pytest.raises(RetrievalHandleError, match="unresolvable issued handle"):
        retrieval._resolve_evidence_handles(tenant, viewer, context.snapshot, (missing,))
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), source.evidence_id),
        )
    with pytest.raises(RetrievalHandleError, match="unresolvable issued handle"):
        retrieval._resolve_evidence_handles(tenant, viewer, context.snapshot, (handle,))
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments='{}' "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), source.evidence_id),
        )
    assert retrieval._resolve_evidence_handles(
        tenant,
        viewer,
        context.snapshot,
        (handle,),
    ) == (source.evidence_id,)
    monkeypatch.setattr(storage, "_load_candidate_state", original)
    hydrated = retrieval.hydrate_evidence_handles(tenant, viewer, context.snapshot, (handle,))
    assert hydrated.evidence[0].content == source.candidate.content


def test_known_exposure_and_prepared_originals_hint_exact_ids_without_retaining_authority(
    connection_factory,
    retrieval,
    evidence_ledger,
    object_registry,
    tenant,
):
    from psycopg.rows import dict_row

    from tests.retrieval.conftest import bind_objects, register_object

    viewer = principal(tenant)
    owner = register_object(object_registry, tenant, "Atlas", "known-hint-owner")
    sources = tuple(
        commit_evidence(
            evidence_ledger,
            tenant,
            source=f"known-{n}",
            item="one",
            content=f"Atlas retains original {n}.",
        )
        for n in range(2)
    )
    for source in sources:
        bind_objects(object_registry, source, (owner,), viewer)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("known-hints"),
            trigger_evidence_id=sources[0].evidence_id,
        ),
    )
    expected = retrieval.expose(tenant, viewer, context)
    _, prepared = retrieval._prepare_evidence_hydration(
        tenant,
        viewer,
        context.snapshot,
        tuple(s.evidence_id for s in sources),
    )
    hint = prepared.exposure_hint()
    assert {item.evidence_id for item in hint.evidence} == {s.evidence_id for s in sources}
    assert retrieval.expose(tenant, viewer, context, _known_exposure=hint) == expected
    handle = context.trigger.evidence_handle
    queries = []

    class Cursor:
        def __init__(self, cursor):
            self.cursor = cursor

        def execute(self, query, params):
            queries.append((query, params))
            return self.cursor.execute(query, params)

        def fetchall(self):
            return self.cursor.fetchall()

    with connection_factory() as c, c.cursor(row_factory=dict_row) as cursor:
        ids = storage._resolve_context_handles(
            Cursor(cursor),
            tenant,
            viewer,
            context.snapshot,
            (handle,),
            HandleKind.EVIDENCE,
            _known_ids=tuple(str(s.evidence_id) for s in sources),
        )
        assert ids == (sources[0].evidence_id,)
        assert "AND item.evidence_id = ANY(%s::text[])" in queries[-1][0]
        assert queries[-1][1][1] == [sources[0].evidence_id]
        assert "item.access_compartments <@" in queries[-1][0]
        assert "evidence.document_evidence_visible_at" in queries[-1][0]
        other = storage._handle(
            tenant, context.snapshot, HandleKind.EVIDENCE, str(sources[1].evidence_id)
        )
        both = storage._resolve_context_handles(
            Cursor(cursor),
            tenant,
            viewer,
            context.snapshot,
            (handle, other),
            HandleKind.EVIDENCE,
            _known_ids=(str(sources[0].evidence_id),),
        )
        assert set(both) == {s.evidence_id for s in sources}
        assert "AND item.evidence_id = ANY(%s::text[])" not in queries[-1][0]
    forged = expected.model_copy(
        update={
            "evidence": tuple(
                item.model_copy(
                    update={
                        "evidence_id": sources[1].evidence_id,
                    }
                )
                for item in expected.evidence
            )
        }
    )
    assert retrieval.expose(tenant, viewer, context, _known_exposure=forged) == expected
    mismatched = hint.model_copy(
        update={
            "snapshot": hint.snapshot.model_copy(
                update={
                    "scope_id": RunId("other-scope"),
                }
            )
        }
    )
    assert retrieval.expose(tenant, viewer, context, _known_exposure=mismatched) == expected
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), sources[0].evidence_id),
        )
    with pytest.raises(RetrievalHandleError, match="unresolvable issued handle"):
        retrieval._resolve_evidence_handles(
            tenant,
            viewer,
            context.snapshot,
            (handle,),
            _known_exposure=hint,
        )
    with pytest.raises(RetrievalHandleError, match="unresolvable issued handle"):
        retrieval.expose(tenant, viewer, context, _known_exposure=hint)
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments='{}' "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), sources[0].evidence_id),
        )
    assert retrieval.expose(tenant, viewer, context, _known_exposure=hint) == expected


def test_known_proposition_ids_keep_exact_hash_and_permission_guards(
    connection_factory,
    retrieval,
    evidence_ledger,
    object_registry,
    memory_ledger,
    tenant,
):
    from psycopg.rows import dict_row

    from tests.retrieval.conftest import bind_objects, register_object, remember

    viewer = principal(tenant)
    owner = register_object(object_registry, tenant, "Atlas", "known-proposition-owner")
    source = commit_evidence(
        evidence_ledger,
        tenant,
        source="known-proposition",
        item="one",
        content="Atlas confirmed the capacity boundary.",
    )
    bind_objects(object_registry, source, (owner,), viewer)
    remember(
        memory_ledger,
        object_registry,
        tenant,
        viewer,
        meaning="Atlas confirmed the capacity boundary.",
        objects=(owner,),
        evidence=(source,),
        run="known-proposition",
    )
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("known-proposition"),
            trigger_evidence_id=source.evidence_id,
        ),
    )
    expected = retrieval.expose(tenant, viewer, context)
    assert len(expected.propositions) == 1
    assert retrieval.expose(tenant, viewer, context, _known_exposure=expected) == expected
    queries = []

    class Cursor:
        def __init__(self, cursor):
            self.cursor = cursor

        def execute(self, query, params):
            queries.append((query, params))
            return self.cursor.execute(query, params)

        def fetchall(self):
            return self.cursor.fetchall()

    with connection_factory() as c, c.cursor(row_factory=dict_row) as cursor:
        ids = storage._resolve_context_handles(
            Cursor(cursor),
            tenant,
            viewer,
            context.snapshot,
            tuple(p.handle for p in expected.propositions),
            HandleKind.PROPOSITION,
            _known_ids=tuple(str(p.proposition_id) for p in expected.propositions),
        )
    assert ids == tuple(str(p.proposition_id) for p in expected.propositions)
    assert "AND proposition_id = ANY(%s::text[])" in queries[0][0]
    assert "created_semantic_version <=" in queries[0][0]
    assert "access_compartments <@" in queries[0][0]
    assert "sha256(convert_to(" in queries[0][0]
