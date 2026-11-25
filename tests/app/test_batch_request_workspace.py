"""The batch reuses exact reads only behind a fresh canonical/access revision."""

import pytest

import fyralis.retrieval.postgres as retrieval_postgres
from fyralis.foundation import HandleKind
from fyralis.retrieval import RetrievalHandleError, make_run_handle
from tests.app.test_created_identity_context import _creation_scenario
from tests.app.test_shared_context_reuse import session_for


def _count_requests(session, monkeypatch):
    original = session.request
    calls = []

    def request(**kwargs):
        calls.append(True)
        return original(**kwargs)

    monkeypatch.setattr(session, "request", request)
    return calls


def test_unchanged_batch_recipe_reuses_exact_request_after_fresh_stamp(
    connection_factory,
    tenant,
    monkeypatch,
):
    app, request, *_ = _creation_scenario(connection_factory, tenant)
    session = session_for(app, request)
    reads = _count_requests(session, monkeypatch)
    stamps = []
    original = app.database_scope.canonical_read_stamp

    def stamp(tenant_id):
        value = original(tenant_id)
        stamps.append(value)
        return value

    monkeypatch.setattr(app.database_scope, "canonical_read_stamp", stamp)
    first = session.turn()
    for _ in range(3):
        assert session.turn() == first
    assert len(reads) == 1
    assert len(stamps) == 4 and len(set(stamps)) == 1
    # Independent fresh read/preparation remains an exact successful oracle.
    assert first == app.semantic_loop.preview_identity_turn(
        session.request(),
        retain_issued_state_entries=True,
    )


@pytest.mark.parametrize("change", ["recipe", "same_count", "context_recipe"])
def test_changed_recipe_or_database_revision_performs_fresh_successful_read(
    connection_factory,
    tenant,
    monkeypatch,
    change,
):
    app, request, *_ = _creation_scenario(connection_factory, tenant)
    session = session_for(app, request)
    reads = _count_requests(session, monkeypatch)
    first = session.turn()
    assert len(reads) == 1
    if change == "recipe":
        # Lookup history is mutable, and must not modify the previous recipe key.
        session.lookups.setdefault("S1", []).append("Atlas")
    elif change == "context_recipe":
        # A caller may explicitly invalidate the bootstrap recipe without a DB edit.
        session._bootstrap_context = None
    else:
        with connection_factory() as connection:
            connection.execute(
                "UPDATE semantic_runs.object_local_state_entry_versions "
                "SET statement=statement WHERE tenant_id=%s",
                (str(tenant),),
            )
    refreshed = session.turn()
    assert len(reads) == 2
    assert refreshed == first
    assert session.turn() == refreshed
    assert len(reads) == 2


def test_failed_turn_does_not_advance_the_request_recipe(
    connection_factory,
    tenant,
    monkeypatch,
):
    app, request, *_ = _creation_scenario(connection_factory, tenant)
    session = session_for(app, request)
    first = session.turn()
    preparation, inputs = session._context_preparation, session._prepared_request_inputs
    with monkeypatch.context() as patch:

        def fail(*args, **kwargs):
            raise RuntimeError("derived view failed")

        patch.setattr(app.semantic_loop, "advance_identity_context", fail)
        with pytest.raises(RuntimeError, match="derived view failed"):
            session.turn()
    assert session._context_preparation is preparation
    assert session._prepared_request_inputs == inputs
    assert session.turn() == first


def test_original_hydration_extends_only_new_ids_in_exact_sequence_order(
    connection_factory,
    tenant,
    monkeypatch,
):
    app, request, _, _, source, support = _creation_scenario(connection_factory, tenant)
    selected = []
    original = retrieval_postgres._load_candidate_state

    def load(*args, **kwargs):
        selected.append(kwargs["evidence_ids"])
        return original(*args, **kwargs)

    with app.database_scope.publication(repeatable_read=True):
        with monkeypatch.context() as patch:
            patch.setattr(retrieval_postgres, "_load_candidate_state", load)
            _, first = app.retrieval._prepare_evidence_hydration(
                tenant,
                request.principal,
                request.context.snapshot,
                (support.evidence_id,),
            )
            extended, second = app.retrieval._prepare_evidence_hydration(
                tenant,
                request.principal,
                request.context.snapshot,
                (support.evidence_id, source.evidence_id),
                previous=first,
            )
            repeated, third = app.retrieval._prepare_evidence_hydration(
                tenant,
                request.principal,
                request.context.snapshot,
                (source.evidence_id, support.evidence_id),
                previous=second,
            )
        assert selected == [frozenset({support.evidence_id}), frozenset({source.evidence_id})]
        assert tuple(first.state.evidence) == (support.evidence_id,)
        assert first.state is not second.state and second.state is third.state
        assert (
            extended
            == repeated
            == app.retrieval.hydrate_evidence(
                tenant,
                request.principal,
                request.context.snapshot,
                (source.evidence_id, support.evidence_id),
            )
        )
        assert [item.handle for item in extended.evidence] == [
            app.retrieval.hydrate_evidence(
                tenant,
                request.principal,
                request.context.snapshot,
                (item,),
            )
            .evidence[0]
            .handle
            for item in (source.evidence_id, support.evidence_id)
        ]


def test_batch_original_preparation_is_guarded_by_fresh_revision_and_restored_on_failure(
    connection_factory,
    tenant,
    monkeypatch,
):
    app, request, _, _, _, support = _creation_scenario(connection_factory, tenant)
    session = session_for(app, request)
    session.document_read_evidence_ids.add(str(support.evidence_id))
    first = session.turn()
    old_documents = session._document_preparation
    assert old_documents is not None
    observed = []
    prepare = app.retrieval._prepare_evidence_hydration

    def record(*args, **kwargs):
        observed.append(kwargs.get("previous"))
        return prepare(*args, **kwargs)

    monkeypatch.setattr(app.retrieval, "_prepare_evidence_hydration", record)
    session.lookups.setdefault("S1", []).append("Atlas")
    assert session.turn() == first
    assert observed == [old_documents[1]]
    # The same-value row update must discard stored authorization, not only text.
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET content=content WHERE tenant_id=%s",
            (str(tenant),),
        )
    assert session.turn() == first
    assert observed[-1] is None
    checkpoint = session._document_preparation
    session.lookups["S1"].append("Baseline")
    with monkeypatch.context() as patch:

        def fail(*args, **kwargs):
            raise RuntimeError("hydration rollback")

        patch.setattr(app.semantic_loop, "advance_identity_context", fail)
        with pytest.raises(RuntimeError, match="hydration rollback"):
            session.turn()
    assert session._document_preparation is checkpoint
    assert session.turn() == first


def test_new_original_reuses_checked_bootstrap_but_revocation_is_freshly_denied(
    connection_factory,
    tenant,
    monkeypatch,
):
    app, request, _, _, source, support = _creation_scenario(connection_factory, tenant)
    session = session_for(app, request)
    in_request = [False]
    exposes = []
    bootstraps = []
    original_request = session.request
    expose, bootstrap = app.retrieval.expose, app.retrieval.bootstrap

    def record_request(**kwargs):
        assert not in_request[0]
        in_request[0] = True
        try:
            return original_request(**kwargs)
        finally:
            in_request[0] = False

    def record_expose(*args, **kwargs):
        if in_request[0]:
            exposes.append(args[2])
        return expose(*args, **kwargs)

    def record_bootstrap(*args, **kwargs):
        if in_request[0]:
            bootstraps.append(args[2])
        return bootstrap(*args, **kwargs)

    monkeypatch.setattr(session, "request", record_request)
    monkeypatch.setattr(app.retrieval, "expose", record_expose)
    monkeypatch.setattr(app.retrieval, "bootstrap", record_bootstrap)
    first = session.turn()
    assert len(exposes) == 1 and not bootstraps
    cached = session._bootstrap_context
    session.document_read_evidence_ids.add(str(support.evidence_id))
    grown = session.turn()
    assert session._bootstrap_context is cached
    assert len(exposes) == 1 and not bootstraps
    assert any(
        item.content == "Atlas retains baseline control." for item in grown.context.visible_evidence
    )
    assert session.turn() == grown
    assert len(exposes) == 1
    # A direct caller lacks a freshly checked stamp and cannot reuse authority.
    direct = session.request()
    assert len(exposes) == 2 and direct.context == grown.context
    old_preparation = session._context_preparation
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(source.evidence_id)),
        )
    with pytest.raises(RetrievalHandleError, match="unresolvable issued handle"):
        session.turn()
    assert len(exposes) == 3
    assert session._context_preparation is old_preparation
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(source.evidence_id)),
        )
    assert session.turn() == grown
    assert len(exposes) == 4
    assert session.turn() == grown
    assert len(exposes) == 4
    assert first.context.snapshot == grown.context.snapshot


def test_original_content_acquisition_loads_each_new_body_once_and_repeat_loads_none(
    connection_factory,
    tenant,
    monkeypatch,
):
    app, request, _, _, _, support = _creation_scenario(connection_factory, tenant)
    session = session_for(app, request)
    first = session.turn()
    support_handle = make_run_handle(
        tenant,
        first.context.snapshot,
        HandleKind.EVIDENCE,
        str(support.evidence_id),
    ).token
    assert support_handle in {handle.token for handle in session._issued_source_references}
    selected = []
    original = retrieval_postgres._load_candidate_state

    def record(*args, **kwargs):
        selected.append(kwargs.get("evidence_ids"))
        return original(*args, **kwargs)

    monkeypatch.setattr(retrieval_postgres, "_load_candidate_state", record)
    result = session.read_evidence_contents((support_handle,))
    assert result == {support_handle: "Atlas retains baseline control."}
    assert selected == [frozenset({support.evidence_id})]
    first_preparation = session._context_preparation
    assert session.read_evidence_contents((support_handle,)) == result
    assert selected == [frozenset({support.evidence_id})]
    assert session._context_preparation[1].request == first_preparation[1].request
    assert session.turn() == session._delivered_turn
    assert selected == [frozenset({support.evidence_id})]
