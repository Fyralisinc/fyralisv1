"""Compact preparation must keep the existing identity authority and replay boundaries."""

import pytest

from fyralis.objects import (
    IdentityService,
    IdentityValidationError,
    ObjectKind,
    RegisterObjectRequest,
)
from tests.support.objects_identity_service import NewProject
from tests.support.objects_postgres_registry import _commit_evidence, _principal


def test_compact_creation_requires_scoped_lookup_and_replays_without_model(
    connection_factory, evidence_ledger, object_registry, tenant
):
    source = _commit_evidence(evidence_ledger, tenant, "Start Lantern.", "new")
    viewer = _principal(tenant)
    model = NewProject()
    service = IdentityService(connection_factory, evidence_ledger, object_registry, model)
    prepared = service.prepare(tenant, viewer, source.evidence_id, "compact", compact=True)
    assert not prepared.context.candidate_coverage_complete
    assert not prepared.context.checked_candidate_names
    output = NewProject().identify(prepared.context)
    with pytest.raises(IdentityValidationError, match="look up"):
        service.apply_prepared(tenant, viewer, source.evidence_id, "compact", output)
    checked = service.lookup_prepared_objects(
        tenant, viewer, source.evidence_id, "compact", ("Lantern",)
    )
    assert checked.checked_candidate_names == ("lantern",)
    accepted = service.apply_prepared(tenant, viewer, source.evidence_id, "compact", output)
    assert accepted.created_object_ids
    assert service.apply_prepared(tenant, viewer, source.evidence_id, "compact", output) == accepted
    assert (
        service.prepare(tenant, viewer, source.evidence_id, "compact", compact=True).result
        == accepted
    )
    assert model.calls == 0
    with pytest.raises(IdentityValidationError, match="changed"):
        service.prepare(tenant, viewer, source.evidence_id, "compact")


def test_indexed_candidates_are_relevant_and_lookup_returns_all_namesakes(
    connection_factory, evidence_ledger, object_registry, tenant
):
    viewer = _principal(tenant)
    for index in range(80):
        object_registry.register(
            RegisterObjectRequest(
                tenant_id=tenant, canonical_name=f"Irrelevant {index}", kind=ObjectKind.PROJECT
            ),
            f"seed:{index}",
        )
    for index in range(2):
        object_registry.register(
            RegisterObjectRequest(
                tenant_id=tenant, canonical_name="Lantern", kind=ObjectKind.PROJECT
            ),
            f"lantern:{index}",
        )
    source = _commit_evidence(evidence_ledger, tenant, "Start Lantern.", "new")
    service = IdentityService(connection_factory, evidence_ledger, object_registry, NewProject())
    prepared = service.prepare(tenant, viewer, source.evidence_id, "compact", compact=True)
    assert [c.name for c in prepared.context.candidates] == ["Lantern", "Lantern"]
    assert all(not c.evidence for c in prepared.context.candidates)
    checked = service.lookup_prepared_objects(
        tenant, viewer, source.evidence_id, "compact", ("Lantern",)
    )
    assert len(checked.candidates) == 2
    assert checked.checked_candidate_names == ("lantern",)
    # Source Search preserves the compact protocol and the actual collision receipt.
    extended = service.extend_prepared_context(tenant, viewer, source.evidence_id, "compact", ())
    assert extended == checked


def test_compact_lookup_cannot_absorb_other_writes_or_cross_principals(
    connection_factory, evidence_ledger, object_registry, tenant
):
    viewer = _principal(tenant)
    source = _commit_evidence(evidence_ledger, tenant, "Start Lantern.", "new")
    service = IdentityService(connection_factory, evidence_ledger, object_registry, NewProject())
    service.prepare(tenant, viewer, source.evidence_id, "compact", compact=True)
    object_registry.register(
        RegisterObjectRequest(tenant_id=tenant, canonical_name="Other", kind=ObjectKind.PROJECT),
        "concurrent",
    )
    with pytest.raises(IdentityValidationError, match="registry changed"):
        service.lookup_prepared_objects(tenant, viewer, source.evidence_id, "compact", ("Lantern",))
    with pytest.raises(IdentityValidationError, match="request changed"):
        service.lookup_prepared_objects(
            tenant, viewer, source.evidence_id + "wrong", "compact", ("Lantern",)
        )


def test_shared_source_tools_apply_real_identity_and_restart_call_free(
    connection_factory, evidence_ledger, object_registry, tenant
):
    from fyralis.app.shared_identity import SharedIdentitySource
    from fyralis.objects import IdentityModelOutput
    from fyralis.objects.discovery import IdentityMention, IdentityModelProposal

    source = _commit_evidence(evidence_ledger, tenant, "Start Lantern.", "new")
    viewer = _principal(tenant)
    model = NewProject()
    service = IdentityService(connection_factory, evidence_ledger, object_registry, model)
    session = SharedIdentitySource(service, viewer, source.evidence_id, "shared")
    decisions = IdentityModelOutput(
        proposals=(
            IdentityModelProposal(
                mention=IdentityMention(text="Lantern", quote="Start Lantern."),
                action="create",
                local_id="N1",
                name="Lantern",
                kind=ObjectKind.PROJECT,
                reason="Explicit project introduction",
            ),
        )
    )
    with pytest.raises(IdentityValidationError, match="look up"):
        session.apply(decisions)
    checked = session.lookup(("Lantern",))
    assert checked["checked_candidate_names"] == ["lantern"]
    result = session.apply(decisions)
    assert result["local_to_object_ids"]["N1"]
    restarted = SharedIdentitySource(service, viewer, source.evidence_id, "shared")
    assert restarted.apply(decisions) == result
    assert model.calls == 0


@pytest.mark.parametrize("count", [66, 129])
def test_namesake_paging_preserves_name_scoped_completion(
    connection_factory, evidence_ledger, object_registry, tenant, count
):
    viewer = _principal(tenant)
    for index in range(count):
        object_registry.register(
            RegisterObjectRequest(
                tenant_id=tenant, canonical_name="Lantern", kind=ObjectKind.PROJECT
            ),
            f"namesake:{index}",
        )
    source = _commit_evidence(evidence_ledger, tenant, "Lantern and the new Quartz project.", "new")
    service = IdentityService(connection_factory, evidence_ledger, object_registry, NewProject())
    prepared = service.prepare(tenant, viewer, source.evidence_id, "compact", compact=True)
    assert len(prepared.context.candidates) == 64
    partial = service.lookup_prepared_objects(
        tenant, viewer, source.evidence_id, "compact", ("Lantern",)
    )
    assert ("lantern" in partial.checked_candidate_names) == (count <= 128)
    assert len(partial.candidates) == min(count, 128)
    checked = service.lookup_prepared_objects(
        tenant, viewer, source.evidence_id, "compact", ("Quartz",)
    )
    assert checked.checked_candidate_names == (
        ("lantern", "quartz") if count <= 128 else ("quartz",)
    )
    assert len(checked.candidates) == min(count, 128)
    assert not checked.candidate_coverage_complete


def test_compact_candidates_do_not_expose_private_identity(
    connection_factory, evidence_ledger, object_registry, tenant
):
    public = _principal(tenant)
    private = _principal(tenant, "private")
    secret = _commit_evidence(
        evidence_ledger, tenant, "Start Lantern.", "secret", compartments=frozenset({"private"})
    )
    service = IdentityService(connection_factory, evidence_ledger, object_registry, NewProject())
    service.resolve(tenant, private, secret.evidence_id, "secret")
    source = _commit_evidence(evidence_ledger, tenant, "Lantern?", "public")
    prepared = service.prepare(tenant, public, source.evidence_id, "compact", compact=True)
    assert not prepared.context.candidates
    checked = service.lookup_prepared_objects(
        tenant, public, source.evidence_id, "compact", ("Lantern",)
    )
    assert not checked.candidates
    assert checked.checked_candidate_names == ("lantern",)


def test_first_name_retrieves_full_name_as_candidate_without_inventing_an_alias(
    connection_factory, evidence_ledger, object_registry, tenant
):
    viewer = _principal(tenant)
    person = object_registry.register(
        RegisterObjectRequest(
            tenant_id=tenant, canonical_name="Luis Ortega", kind=ObjectKind.PERSON
        ),
        "luis",
    ).object
    source = _commit_evidence(evidence_ledger, tenant, "Luis owns recovery.", "update")
    service = IdentityService(connection_factory, evidence_ledger, object_registry, NewProject())
    prepared = service.prepare(tenant, viewer, source.evidence_id, "compact", compact=True)
    assert [c.object_id for c in prepared.context.candidates] == [person.object_id]
    assert "Luis" not in prepared.context.candidates[0].aliases


def test_large_registry_lookup_uses_label_index_before_object_hydration(
    connection_factory, evidence_ledger, object_registry, tenant
):
    import json

    import psycopg

    viewer = _principal(tenant)
    person = object_registry.register(
        RegisterObjectRequest(
            tenant_id=tenant, canonical_name="Luis Ortega", kind=ObjectKind.PERSON
        ),
        "luis",
    ).object
    # Load-only distractors in a disposable DB. No semantic/admission proof is inferred from them.
    with connection_factory() as connection:
        connection.execute(
            "INSERT INTO objects.objects "
            "(tenant_id,object_id,object_kind,canonical_name,normalized_name,object_version,"
            "created_at,created_registry_version) "
            "SELECT tenant_id,'load-' || n,object_kind,'Unused ' || n,'unused ' || n,"
            "object_version,created_at,created_registry_version "
            "FROM objects.objects CROSS JOIN generate_series(1,10000) n "
            "WHERE tenant_id=%s AND object_id=%s",
            (tenant, person.object_id),
        )
        connection.execute("ANALYZE objects.objects")
    queries = []

    class Capture(psycopg.Cursor):
        def execute(self, query, params=None, **kwargs):
            if isinstance(query, str) and query.startswith("SELECT o.object_id"):
                queries.append((query, params))
            return super().execute(query, params, **kwargs)

    def connect():
        connection = connection_factory()
        connection.cursor_factory = Capture
        return connection

    source = _commit_evidence(evidence_ledger, tenant, "Luis owns recovery.", "update")
    service = IdentityService(connect, evidence_ledger, object_registry, NewProject())
    prepared = service.prepare(tenant, viewer, source.evidence_id, "compact", compact=True)
    assert [c.object_id for c in prepared.context.candidates] == [person.object_id]
    assert len(queries) == 1
    query, params = queries[0]
    with connection_factory() as connection:
        plan = connection.execute(
            "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + query, params
        ).fetchone()[0]
    assert "objects_identity_label_search_idx" in json.dumps(plan)
    assert "LIMIT 65" in query
    print("indexed candidate lookup:", json.dumps(plan))
