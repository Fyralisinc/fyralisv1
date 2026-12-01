"""One operation reuses facts, while every source/name keeps its own candidate page."""

from collections import Counter

import psycopg
import pytest

from fyralis.objects import AddAliasRequest, IdentityService, IdentityValidationError
from tests.support.app_identity_ingestion import NoModel
from tests.support.objects_postgres_registry import _commit_evidence, _principal, _register


def test_batch_lookup_matches_serial_pages_and_bounds_repeated_reads(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
    monkeypatch,
):
    viewer = _principal(tenant)
    owners = tuple(
        _register(object_registry, tenant, "Atlas", f"atlas-{index}").object for index in range(66)
    )
    other = _register(object_registry, tenant, "Mosaic", "mosaic").object
    sources = tuple(
        _commit_evidence(
            evidence_ledger, tenant, f"Atlas Mosaic update {index}", f"batch-source-{index}"
        )
        for index in range(12)
    )
    # Seventeen separate pages, including repeated names/sources and an excluded-ID page.
    lookups = tuple(
        (source.evidence_id, ("Atlas" if index % 2 == 0 else "Mosaic",), ())
        for index, source in enumerate(sources)
    ) + tuple(
        (sources[index].evidence_id, ("Atlas",), (owners[0].object_id,) if index == 4 else ())
        for index in range(5)
    )
    cutoff = sources[-1].evidence_sequence
    service = IdentityService(connection_factory, evidence_ledger, object_registry, NoModel())
    expected = tuple(
        service.preview_compact(
            tenant,
            viewer,
            source,
            names=names,
            exclude_candidate_ids=excluded,
            as_of_sequence=cutoff,
        )
        for source, names, excluded in lookups
    )
    assert len(expected) == 17
    assert len(expected[0].candidates) == 64 and not expected[0].checked_candidate_names
    assert expected[1].candidates[0].object_id == other.object_id
    assert owners[0].object_id not in {candidate.object_id for candidate in expected[-1].candidates}
    queries, connections, gets = [], [], Counter()

    class Capture(psycopg.Cursor):
        def execute(self, query, params=None, **kwargs):
            text = query.as_string(self) if hasattr(query, "as_string") else str(query)
            queries.append((text, params))
            return super().execute(query, params, **kwargs)

    def connect():
        value = connection_factory()
        value.cursor_factory = Capture
        connections.append(value)
        return value

    old_get = evidence_ledger.get

    def get(tenant_id, evidence_id, principal):
        gets[evidence_id] += 1
        return old_get(tenant_id, evidence_id, principal)

    monkeypatch.setattr(evidence_ledger, "get", get)
    batched = IdentityService(connect, evidence_ledger, object_registry, NoModel())
    assert batched.preview_compact_many(tenant, viewer, lookups, as_of_sequence=cutoff) == expected
    assert len(connections) == 1
    assert gets == Counter({source.evidence_id: 1 for source in sources})
    assert sum("COALESCE(max(evidence_sequence),0)" in sql for sql, _ in queries) == 1
    assert sum("SELECT last_object_version" in sql for sql, _ in queries) == 1
    # Atlas, Mosaic, and Atlas excluding one ID remain independent ordered queries.
    assert (
        sum(
            sql.startswith("SELECT o.object_id,o.canonical_name,o.object_kind")
            for sql, _ in queries
        )
        == 3
    )
    definitions = [
        args[1] for sql, args in queries if sql.startswith("SELECT object_id,unnest(evidence_ids)")
    ]
    assert len([identifier for ids in definitions for identifier in ids]) == len(
        {identifier for ids in definitions for identifier in ids}
    )  # Hydrate each Object's raw alias/reference/definition data only once.
    assert batched.preview_compact_many(tenant, viewer, (), as_of_sequence=cutoff) == ()


def test_batch_source_specific_support_and_fresh_withdrawal_restore(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
):
    viewer = _principal(tenant, "private")
    owner = _register(object_registry, tenant, "Atlas", "scoped-atlas").object
    private_proof = _commit_evidence(
        evidence_ledger,
        tenant,
        "Atlas also means Secret Atlas.",
        "private-alias-proof",
        compartments=frozenset({"private"}),
    )
    object_registry.add_alias(
        AddAliasRequest(
            tenant_id=tenant,
            object_id=owner.object_id,
            alias="Secret Atlas",
        ),
        "private-alias",
    )
    with connection_factory() as connection:
        connection.execute(
            "INSERT INTO objects.identity_alias_support VALUES (%s,%s,%s,%s)",
            (str(tenant), str(owner.object_id), "secret atlas", [str(private_proof.evidence_id)]),
        )
    public = _commit_evidence(evidence_ledger, tenant, "Atlas has an update.", "public-trigger")
    private = _commit_evidence(
        evidence_ledger,
        tenant,
        "Atlas has a private update.",
        "private-trigger",
        compartments=frozenset({"private"}),
    )
    service = IdentityService(connection_factory, evidence_ledger, object_registry, NoModel())
    lookups = (
        (public.evidence_id, ("Atlas",), ()),
        (private.evidence_id, ("Atlas",), ()),
        (public.evidence_id, ("Secret Atlas",), ()),
        (private.evidence_id, ("Secret Atlas",), ()),
    )
    cutoff = private.evidence_sequence

    def read():
        serial = tuple(
            service.preview_compact(
                tenant,
                viewer,
                source,
                names=names,
                exclude_candidate_ids=excluded,
                as_of_sequence=cutoff,
            )
            for source, names, excluded in lookups
        )
        actual = service.preview_compact_many(tenant, viewer, lookups, as_of_sequence=cutoff)
        assert actual == serial
        return actual

    before = read()
    assert before[0].candidates[0].aliases == ()
    assert before[1].candidates[0].aliases == ("Secret Atlas",)
    assert not before[2].candidates and before[3].candidates[0].aliases == ("Secret Atlas",)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(private_proof.evidence_id)),
        )
    withdrawn = read()
    assert all(not candidate.aliases for page in withdrawn for candidate in page.candidates)
    assert not withdrawn[2].candidates and not withdrawn[3].candidates
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(private_proof.evidence_id)),
        )
    assert read() == before
    # Trigger authorization is not reused across separate successful operations either.
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(private.evidence_id)),
        )
    with pytest.raises(IdentityValidationError, match="trigger not visible"):
        service.preview_compact_many(tenant, viewer, lookups, as_of_sequence=cutoff)
