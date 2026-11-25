"""Verified immutable inputs may be prepared once; permission checks stay fresh."""

import json
from unittest.mock import patch

import pytest
from psycopg import sql
from psycopg.rows import dict_row

from fyralis.semantic_loop.capability_store import PostgresCapabilityStore
from fyralis.semantic_loop.scientific_learning import LearningHypothesisRequest
from tests.semantic_loop.test_learning_authorization_batching import published_graph  # noqa: F401


def test_verified_receipt_reuses_typed_inputs_but_rechecks_native_sources(published_graph):  # noqa: F811
    loop, _frontier, request, model, _originals = published_graph
    loop.capabilities = PostgresCapabilityStore(loop._connect, loop._authorize_capability_basis)
    references = model.contexts[-1].capability_writes
    with (
        patch.object(
            LearningHypothesisRequest,
            "model_validate_json",
            wraps=LearningHypothesisRequest.model_validate_json,
        ) as parse,
        patch.object(
            loop._retrieval, "expose_historical", wraps=loop._retrieval.expose_historical
        ) as sources,
    ):
        first = loop.capabilities.get_many(request.principal, references, review=False)
        first_parses = parse.call_count
        assert first_parses > 0 and sources.call_count > 0
        with patch.object(
            loop.capabilities, "_basis_digest", wraps=loop.capabilities._basis_digest
        ) as digest:
            second = loop.capabilities.get_many(request.principal, references, review=False)
            assert digest.call_count == 0
        assert second == first
        assert parse.call_count == first_parses
        assert sources.call_count >= 2


def test_native_cold_reads_wide_once_and_warm_dependency_headers_batch_once(published_graph):  # noqa: F811
    loop, _frontier, request, model, _originals = published_graph
    loop.capabilities = PostgresCapabilityStore(loop._connect, loop._authorize_capability_basis)
    refs = model.contexts[-1].capability_writes
    with patch.object(loop.capabilities, "_connect", wraps=loop.capabilities._connect) as connect:
        expected = loop.capabilities.get_many(request.principal, refs, review=False)
        publications = len(loop.capabilities._receipts)
        assert publications >= 2
        assert connect.call_count == publications
        connect.reset_mock()
        assert loop.capabilities.get_many(request.principal, refs, review=False) == expected
        assert connect.call_count == 1


def test_actual_receipt_changes_invalidate_prepared_inputs_then_restore(
    published_graph,  # noqa: F811
    connection_factory,
):
    loop, _frontier, request, model, _originals = published_graph
    reference = model.contexts[-1].capability_writes[0]
    expected = loop.capabilities.get(request.principal, reference, review=False)
    scope = loop.capabilities._scope(request.principal)
    with connection_factory() as connection, connection.cursor(row_factory=dict_row) as cursor:
        row = cursor.execute(
            "SELECT p.* FROM semantic_runs.capability_versions v JOIN "
            "semantic_runs.capability_publications p USING(tenant_id,scope_digest,publication_id) "
            "WHERE v.tenant_id=%s AND v.scope_digest=%s AND capability_id=%s AND version=%s",
            (*scope, reference.capability_id, reference.version),
        ).fetchone()
    predicate = (*scope, row["publication_id"])
    for field, changed in (
        ("request", {}),
        ("context", {}),
        ("records", []),
        ("records", {}),
        ("records", [{**row["records"][0], "version": "not-an-integer"}]),
        ("records", [{**row["records"][0], "version": 10**100}]),
        ("records", [{**row["records"][0], "version": 1.5}]),
        ("conversation_prefix", {}),
    ):
        query = sql.SQL(
            "UPDATE semantic_runs.capability_publications SET {}=%s::jsonb "
            "WHERE tenant_id=%s AND scope_digest=%s AND publication_id=%s"
        ).format(sql.Identifier(field))
        with connection_factory() as connection:
            connection.execute(query, (json.dumps(changed), *predicate))
        try:
            with pytest.raises(PermissionError, match="receipt changed"):
                loop.capabilities.get(request.principal, reference, review=False)
        finally:
            with connection_factory() as connection:
                connection.execute(query, (json.dumps(row[field]), *predicate))
        assert loop.capabilities.get(request.principal, reference, review=False) == expected

    with connection_factory() as connection:
        connection.execute(
            "UPDATE semantic_runs.capability_versions SET record='{}'::jsonb "
            "WHERE tenant_id=%s AND scope_digest=%s AND capability_id=%s AND version=%s",
            (*scope, reference.capability_id, reference.version),
        )
    try:
        with pytest.raises(PermissionError, match="receipt changed"):
            loop.capabilities.get(request.principal, reference, review=False)
    finally:
        with connection_factory() as connection:
            connection.execute(
                "UPDATE semantic_runs.capability_versions SET record=%s::jsonb "
                "WHERE tenant_id=%s AND scope_digest=%s AND capability_id=%s AND version=%s",
                (
                    expected.record.model_dump_json(),
                    *scope,
                    reference.capability_id,
                    reference.version,
                ),
            )
    assert loop.capabilities.get(request.principal, reference, review=False) == expected


def test_prepared_inputs_preserve_principal_cutoff_and_private_record(published_graph):  # noqa: F811
    loop, _frontier, request, model, _originals = published_graph
    reference = model.contexts[-1].capability_writes[0]
    expected = loop.capabilities.get(request.principal, reference, review=False)
    for changes in (
        {"principal_id": "another-reader"},
        {"policy_version": 2},
        {"compartments": frozenset({"another-scope"})},
        {"tenant_id": "another-tenant"},
    ):
        with pytest.raises(PermissionError):
            loop.capabilities.get(
                request.principal.model_copy(update=changes), reference, review=False
            )
    with pytest.raises(PermissionError, match="snapshot"):
        loop.capabilities.get(request.principal, reference, cutoff=0, review=False)
    name = expected.record.definition.name
    expected.record.definition.__dict__["name"] = "external mutation"
    actual = loop.capabilities.get(request.principal, reference, review=False)
    assert actual.record.definition.name == name
    assert all(
        entry.record.definition.name != "external mutation"
        for entry in loop.capabilities._receipts.values()
    )


def test_caught_prepared_authorization_fault_clears_all_boundary_state(published_graph):  # noqa: F811
    loop, _frontier, request, model, _originals = published_graph
    references = model.contexts[-1].capability_writes
    expected = loop.capabilities.get_many(request.principal, references, review=False)
    with loop.capabilities.authorization_boundary() as checked:
        checked.add("earlier-authority")
        with (
            patch.object(
                loop,
                "_check_learning_state_versions",
                side_effect=RuntimeError("fresh check failed"),
            ),
            pytest.raises(RuntimeError, match="fresh check failed"),
        ):
            loop.capabilities.get_many(request.principal, references, review=False)
        assert checked == set()
        assert loop.capabilities._records.get() == {}
        assert loop.capabilities._stamps.get() == {}
        assert loop.capabilities._reviews.get() == {}
        assert loop.capabilities.get_many(request.principal, references, review=False) == expected
    assert loop.capabilities._stamps.get() is None
    assert loop.capabilities._reviews.get() is None


def test_fresh_requested_version_membership_and_metadata_survive_private_reuse(
    published_graph,  # noqa: F811
    connection_factory,
):
    loop, _frontier, request, model, _originals = published_graph
    refs = tuple(context.capability_writes[0] for context in model.contexts)
    expected = loop.capabilities.get_many(request.principal, refs, review=False)
    scope = loop.capabilities._scope(request.principal)
    version_key = (*scope, refs[1].capability_id, refs[1].version)
    with connection_factory() as connection:
        publication, record = connection.execute(
            "SELECT publication_id,record FROM semantic_runs.capability_versions "
            "WHERE tenant_id=%s AND scope_digest=%s AND capability_id=%s AND version=%s",
            version_key,
        ).fetchone()
        sibling_publication = connection.execute(
            "SELECT publication_id FROM semantic_runs.capability_versions "
            "WHERE tenant_id=%s AND scope_digest=%s AND capability_id=%s AND version=%s",
            (*scope, refs[0].capability_id, refs[0].version),
        ).fetchone()[0]
    assert publication != sibling_publication
    with connection_factory() as connection:
        connection.execute(
            "UPDATE semantic_runs.capability_versions SET publication_id=%s "
            "WHERE tenant_id=%s AND scope_digest=%s AND capability_id=%s AND version=%s",
            (sibling_publication, *version_key),
        )
    try:
        with pytest.raises(PermissionError, match="receipt changed"):
            loop.capabilities.get(request.principal, refs[1], review=False)
    finally:
        with connection_factory() as connection:
            connection.execute(
                "UPDATE semantic_runs.capability_versions SET publication_id=%s "
                "WHERE tenant_id=%s AND scope_digest=%s AND capability_id=%s AND version=%s",
                (publication, *version_key),
            )
    assert loop.capabilities.get_many(request.principal, refs, review=False) == expected
    with connection_factory() as connection:
        connection.execute(
            "DELETE FROM semantic_runs.capability_versions WHERE tenant_id=%s AND scope_digest=%s "
            "AND capability_id=%s AND version=%s",
            version_key,
        )
    try:
        with pytest.raises(PermissionError, match="absent"):
            loop.capabilities.get(request.principal, refs[1], review=False)
    finally:
        with connection_factory() as connection:
            connection.execute(
                "INSERT INTO semantic_runs.capability_versions "
                "(tenant_id,scope_digest,capability_id,version,publication_id,record) "
                "VALUES(%s,%s,%s,%s,%s,%s::jsonb)",
                (*version_key, publication, json.dumps(record)),
            )
    assert loop.capabilities.get_many(request.principal, refs, review=False) == expected
    with connection_factory() as connection:
        cutoff, digest = connection.execute(
            "SELECT basis_cutoff,basis_digest FROM semantic_runs.capability_publications "
            "WHERE tenant_id=%s AND scope_digest=%s AND publication_id=%s",
            (*scope, publication),
        ).fetchone()
    for field, changed, original in (
        ("basis_cutoff", cutoff + 1, cutoff),
        ("basis_digest", "0" * 64, digest),
    ):
        query = sql.SQL(
            "UPDATE semantic_runs.capability_publications SET {}=%s "
            "WHERE tenant_id=%s AND scope_digest=%s AND publication_id=%s"
        ).format(sql.Identifier(field))
        with connection_factory() as connection:
            connection.execute(query, (changed, *scope, publication))
        try:
            with pytest.raises(PermissionError):
                loop.capabilities.get(request.principal, refs[1], cutoff=cutoff, review=False)
        finally:
            with connection_factory() as connection:
                connection.execute(query, (original, *scope, publication))
        assert loop.capabilities.get_many(request.principal, refs, review=False) == expected


@pytest.mark.parametrize("fail", [False, True])
def test_legacy_mutating_callback_never_retains_private_inputs(published_graph, fail):  # noqa: F811
    loop, _frontier, request, model, _originals = published_graph
    reference = model.contexts[0].capability_writes[0]
    original = loop._authorize_capability_basis
    seen = []

    def legacy(principal, request_json, context_json, prefix):
        original(principal, request_json, context_json, prefix)
        seen.append(context_json["working_explanation"])
        context_json["working_explanation"] = "callback mutation"
        if fail:
            raise RuntimeError("callback failed")

    loop.capabilities = PostgresCapabilityStore(loop._connect, legacy)
    for _ in range(2):
        if fail:
            with pytest.raises(RuntimeError, match="callback failed"):
                loop.capabilities.get(request.principal, reference, review=False)
        else:
            loop.capabilities.get(request.principal, reference, review=False)
        assert not loop.capabilities._receipts
    assert len(seen) == 2 and seen[0] == seen[1] != "callback mutation"
