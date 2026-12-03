"""Bounded lexical membership work preserves current native identity authority."""

from fyralis.foundation import SourceInstanceId
from fyralis.objects import ObjectKind, SourceReferenceInput
from fyralis.objects.native_identity import NativeIdentityClaim, admit_native_identity
from fyralis.semantic_loop import PostgresObjectLocalStateStore
from tests.retrieval.conftest import commit_evidence, principal, register_object
from tests.support.semantic_loop_state_discovery import answer_snapshot, seed


def test_lexical_membership_query_preserves_native_rename_revocation_and_restoration(
    connection_factory, evidence_ledger, object_registry, tenant, record_property
):
    with connection_factory() as connection:
        record_property(
            "owned_test_database",
            connection.execute(
                "SELECT current_database(), oid FROM pg_database WHERE datname=current_database()"
            ).fetchone(),
        )
    public = principal(tenant)
    private = principal(tenant, "private")
    reference = SourceReferenceInput(
        source_instance_id=SourceInstanceId("native-label"),
        namespace="project.id",
        value="one",
    )
    old = commit_evidence(
        evidence_ledger,
        tenant,
        source="native-label",
        item="old",
        content="Private strategy",
        compartments=private.compartments,
    )
    admitted = admit_native_identity(
        object_registry,
        old,
        private,
        NativeIdentityClaim(
            kind=ObjectKind.PROJECT,
            canonical_name="Private strategy",
            source_reference=reference,
        ),
        "native-label-private",
        source_proof=old.candidate,
    )
    renamed = commit_evidence(
        evidence_ledger,
        tenant,
        source="native-label",
        item="new",
        content="Public summary",
    )
    admit_native_identity(
        object_registry,
        renamed,
        public,
        NativeIdentityClaim(
            kind=ObjectKind.PROJECT,
            canonical_name="Public summary",
            source_reference=reference,
        ),
        "native-label-public",
        source_proof=renamed.candidate,
    )
    native = object_registry.get(tenant, admitted.object.object_id, public)
    assert native is not None and native.canonical_name == "Public summary"
    legacy = register_object(object_registry, tenant, "Legacy project", "legacy-label")
    for owner in (native, legacy):
        seed(
            connection_factory,
            evidence_ledger,
            object_registry,
            tenant,
            owner,
            "Waiting for the receiving reviewer.",
        )
    snapshot = answer_snapshot(connection_factory, tenant, public)
    store = PostgresObjectLocalStateStore(connection_factory)
    found = store.search(tenant, public, snapshot, "Public summary")
    assert [target.object_id for target in found.targets] == [native.object_id]
    assert found.targets[0].canonical_name == "Public summary"
    assert "Private strategy" not in found.model_dump_json()
    assert not store.search(tenant, public, snapshot, "Private strategy").targets
    legacy_view = store.search(tenant, public, snapshot, "Legacy project")
    assert [target.object_id for target in legacy_view.targets] == [legacy.object_id]
    assert legacy_view.targets[0].canonical_name == "Legacy project"
    # Historical name projection still uses the same issued Evidence cutoff.
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT objects.native_identity_display_name(%s,%s,%s,%s,%s)",
            (
                str(tenant),
                str(native.object_id),
                str(public.principal_id),
                [],
                old.evidence_sequence,
            ),
        ).fetchone() == (None,)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(renamed.evidence_id)),
        )
    assert not store.search(tenant, public, snapshot, "Public summary").targets
    assert not store.search(tenant, public, snapshot, "Private strategy").targets
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments='{}' "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(renamed.evidence_id)),
        )
    assert store.search(tenant, public, snapshot, "Public summary") == found
