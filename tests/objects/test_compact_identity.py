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


def test_truncated_namesake_lookup_does_not_block_an_unrelated_complete_lookup(
    connection_factory, evidence_ledger, object_registry, tenant
):
    viewer = _principal(tenant)
    for index in range(66):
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
    assert "lantern" in partial.checked_candidate_names
    checked = service.lookup_prepared_objects(
        tenant, viewer, source.evidence_id, "compact", ("Quartz",)
    )
    assert checked.checked_candidate_names == ("lantern", "quartz")
    assert len(checked.candidates) == 66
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
    # One indexed discovery query precedes the current representative/name projection.
    # The latter hydrates only that discovered Object, never the 10,000 distractors.
    assert len(queries) == 2
    query, params = queries[0]
    projection, projection_params = queries[1]
    assert "objects.native_identity_display_name" in projection
    assert "o.object_id=ANY(%s)" in projection
    assert projection_params[-1] == [str(person.object_id)]
    with connection_factory() as connection:
        plan = connection.execute(
            "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + query, params
        ).fetchone()[0]
    assert "objects_identity_label_search_idx" in json.dumps(plan)
    assert "ORDER BY (o.normalized_name=ANY" in query
    print("indexed candidate lookup:", json.dumps(plan))


def test_ranked_initial_candidates_and_lookup_can_expand_past_128(
    connection_factory, evidence_ledger, object_registry, tenant
):
    viewer = _principal(tenant)
    target = object_registry.register(
        RegisterObjectRequest(
            tenant_id=tenant, canonical_name="Lantern Recovery", kind=ObjectKind.PROJECT
        ),
        "specific",
    ).object
    with connection_factory() as connection:
        connection.execute(
            "INSERT INTO objects.objects "
            "(tenant_id,object_id,object_kind,canonical_name,normalized_name,object_version,"
            "created_at,created_registry_version) "
            "SELECT tenant_id,'000-distractor-' || lpad(n::text,3,'0'),object_kind,"
            "'Lantern ' || n,'lantern ' || n,object_version,created_at,created_registry_version "
            "FROM objects.objects CROSS JOIN generate_series(1,150) n "
            "WHERE tenant_id=%s AND object_id=%s",
            (tenant, target.object_id),
        )
    source = _commit_evidence(evidence_ledger, tenant, "Start Lantern Recovery.", "ranked")
    service = IdentityService(connection_factory, evidence_ledger, object_registry, NewProject())
    initial = service.prepare(tenant, viewer, source.evidence_id, "ranked", compact=True)
    assert len(initial.context.candidates) == 64
    assert target.object_id in {c.object_id for c in initial.context.candidates}
    second = service.lookup_prepared_objects(
        tenant, viewer, source.evidence_id, "ranked", ("Lantern",)
    )
    assert len(second.candidates) == 128
    assert "lantern" not in second.checked_candidate_names
    # A new service instance resumes from the durable issued candidates.
    restarted = IdentityService(connection_factory, evidence_ledger, object_registry, NewProject())
    third = restarted.lookup_prepared_objects(
        tenant, viewer, source.evidence_id, "ranked", ("Lantern",)
    )
    assert len(third.candidates) == 151
    assert third.checked_candidate_names == ("lantern",)
    assert not third.candidate_coverage_complete
    repeated = restarted.lookup_prepared_objects(
        tenant, viewer, source.evidence_id, "ranked", ("Lantern",)
    )
    assert repeated == third


@pytest.mark.parametrize("target_kind", [ObjectKind.PERSON, ObjectKind.PROJECT])
def test_same_name_other_kind_is_visible_without_paging(
    connection_factory, evidence_ledger, object_registry, tenant, target_kind
):
    target = object_registry.register(
        RegisterObjectRequest(tenant_id=tenant, canonical_name="Morgan", kind=target_kind),
        "morgan-target",
    ).object
    other_kind = ObjectKind.PROJECT if target_kind == ObjectKind.PERSON else ObjectKind.PERSON
    with connection_factory() as connection:
        connection.execute(
            "INSERT INTO objects.objects "
            "(tenant_id,object_id,object_kind,canonical_name,normalized_name,object_version,"
            "created_at,created_registry_version) "
            "SELECT tenant_id,'000-morgan-' || n,%s,canonical_name,normalized_name,"
            "object_version,created_at,created_registry_version "
            "FROM objects.objects CROSS JOIN generate_series(1,150) n "
            "WHERE tenant_id=%s AND object_id=%s",
            (other_kind.value, tenant, target.object_id),
        )
    source = _commit_evidence(evidence_ledger, tenant, "Morgan accepted the delivery.", "morgan")
    service = IdentityService(connection_factory, evidence_ledger, object_registry, NewProject())
    initial = service.prepare(tenant, _principal(tenant), source.evidence_id, "kinds", compact=True)
    assert target.object_id in {c.object_id for c in initial.context.candidates[:2]}
    assert len(initial.context.candidates) == 64
    assert not initial.context.candidate_coverage_complete
    for expected in (128, 151):
        page = service.lookup_prepared_objects(
            tenant, _principal(tenant), source.evidence_id, "kinds", ("Morgan",)
        )
        assert len(page.candidates) == expected
    assert page.checked_candidate_names == ("morgan",)
