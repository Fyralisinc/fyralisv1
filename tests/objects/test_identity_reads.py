import pytest

from fyralis.connectors import normalize_document
from fyralis.evidence import DocumentBlock, DocumentBlockKind
from fyralis.foundation import HandleKind, ObjectId, RunHandle, RunId, TenantId
from fyralis.objects import (
    IdentityService,
    IdentityValidationError,
    ObjectAccessDenied,
    ObjectRegistry,
)
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateConflict,
    PostgresObjectLocalStateStore,
)
from tests.support.objects_identity_service import NewProject
from tests.support.objects_postgres_registry import _commit_evidence, _principal
from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence


def test_hidden_identity_cannot_be_read_through_state_or_grounding(
    connection_factory, evidence_ledger, object_registry, tenant
):
    e = _commit_evidence(
        evidence_ledger, tenant, "Start Lantern.", "private", compartments=frozenset({"private"})
    )
    private = _principal(tenant, "private")
    service = IdentityService(connection_factory, evidence_ledger, object_registry, NewProject())
    result = service.resolve(tenant, private, e.evidence_id, "private:1")
    obj = result.created_object_ids[0]
    public = _principal(tenant)
    requested = (obj, obj, ObjectId("absent"))
    assert object_registry.visible_ids(tenant, requested, private) == frozenset({obj})
    assert object_registry.visible_ids(tenant, requested, public) == frozenset()
    assert not object_registry.visible_ids(TenantId("another-tenant"), requested, private)
    snapshot = (
        PostgresRetrieval(connection_factory)
        .bootstrap(
            tenant,
            public,
            BootstrapRequest(
                mode=BootstrapMode.ANSWER, scope_id=RunId("public"), question="Lantern"
            ),
        )
        .snapshot
    )
    with pytest.raises(ObjectLocalStateConflict):
        PostgresObjectLocalStateStore(connection_factory).load(tenant, public, snapshot, (obj,))
    lexical = PostgresObjectLocalStateStore(connection_factory).search(
        tenant,
        public,
        snapshot,
        "Lantern",
        seed_object_ids=(),
        max_objects=4,
        max_entries=4,
        max_characters=2048,
    )
    assert lexical.targets == ()
    handle = RunHandle(kind=HandleKind.OBJECT, token=str(obj))
    with pytest.raises(ObjectAccessDenied):
        object_registry.ground(tenant, "Lantern", (handle,))
    with pytest.raises(ObjectAccessDenied):
        object_registry.ground(tenant, "Lantern", (handle,), principal=public)
    assert object_registry.ground(tenant, "Lantern", (handle,), principal=private).is_complete


def test_document_acl_cannot_flow_to_public_context(connection_factory, tenant):
    ledger = _ledger(connection_factory, tenant)
    occurrence = _occurrence(
        tenant,
        _entitlement("object-test"),
        blocks=(
            DocumentBlock(
                kind=DocumentBlockKind.PARAGRAPH, text="Start Lantern.", native_block_id="identity"
            ),
        ),
    )
    normalized = normalize_document(occurrence)
    ledger.append_document_revision(normalized, "private-doc")
    # Obtain the actual section IDs from the source manifest, not evaluator-issued identities.
    manifest = ledger.document_manifest(
        tenant, occurrence.source_instance_id, occurrence.document_key, _principal(tenant)
    )
    assert manifest is not None
    source_id = manifest.sections[0].evidence_id
    public = _commit_evidence(ledger, tenant, "What about Lantern?", "public")
    registry = ObjectRegistry(connection_factory, ledger)
    model = NewProject()
    service = IdentityService(connection_factory, ledger, registry, model)
    with pytest.raises(IdentityValidationError):
        service.resolve(
            tenant, _principal(tenant), public.evidence_id, "context-leak", context_ids=(source_id,)
        )
    assert model.calls == 0


def test_document_revocation_hides_binding_and_discovery_cache(connection_factory, tenant):
    from datetime import UTC, datetime

    from fyralis.objects import BindEvidenceRequest, Mention
    from fyralis.semantic_loop.state_discovery import discover_state

    ledger = _ledger(connection_factory, tenant)
    occurrence = _occurrence(
        tenant,
        _entitlement("object-test"),
        blocks=(
            DocumentBlock(
                kind=DocumentBlockKind.PARAGRAPH, text="Start Lantern.", native_block_id="identity"
            ),
        ),
    )
    ledger.append_document_revision(normalize_document(occurrence), "identity-doc")
    viewer = _principal(tenant)
    manifest = ledger.document_manifest(
        tenant, occurrence.source_instance_id, occurrence.document_key, viewer
    )
    source = manifest.sections[0].evidence_id
    registry = ObjectRegistry(connection_factory, ledger)
    result = IdentityService(connection_factory, ledger, registry, NewProject()).resolve(
        tenant, viewer, source, "doc-identity"
    )
    request = BindEvidenceRequest(
        tenant_id=tenant,
        evidence_id=source,
        mention=Mention(text="Lantern", start=6, end=13),
        resolver_version="test",
        principal=viewer,
    )
    assert registry.current_binding(request) is not None
    assert registry.visible_ids(tenant, result.created_object_ids, viewer) == frozenset(
        result.created_object_ids
    )
    snapshot = (
        PostgresRetrieval(connection_factory)
        .bootstrap(
            tenant,
            viewer,
            BootstrapRequest(
                mode=BootstrapMode.ANSWER, scope_id=RunId("identity-cache"), question="Lantern"
            ),
        )
        .snapshot
    )

    class Vectors:
        dimensions = 512
        model_digest = "identity-cache-test"
        calls = 0

        def embed(self, texts):
            self.calls += 1
            return tuple((1.0,) + (0.0,) * 511 for _ in texts)

    vectors = Vectors()
    options = dict(seed_object_ids=(), max_objects=4, max_entries=4, max_characters=5000)
    empty = discover_state(
        connection_factory, vectors, tenant, viewer, snapshot, "Lantern", **options
    )
    assert empty.discovered_entries == ()
    # Cache stores orientation, so identity metadata must be reauthorized on every replay.
    from psycopg.types.json import Jsonb

    from fyralis.objects import ObjectKind
    from fyralis.semantic_loop.object_states import ObjectLocalStateContextObject

    cached = empty.model_copy(
        update={
            "context_objects": (
                ObjectLocalStateContextObject(
                    object_id=result.created_object_ids[0],
                    object_kind=ObjectKind.PROJECT,
                    canonical_name="Lantern",
                ),
            )
        }
    )
    with connection_factory() as c:
        c.execute(
            "UPDATE retrieval.state_discovery_results SET result_json=%s",
            (Jsonb(cached.model_dump(mode="json")),),
        )
    ledger.append_document_entitlement(
        tenant,
        occurrence.source_instance_id,
        occurrence.document_key,
        _entitlement("other-reader", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
        "revoke",
    )
    assert registry.get_binding(tenant, result.binding_ids[0], viewer) is None
    assert registry.visible_ids(tenant, result.created_object_ids, viewer) == frozenset()
    before = vectors.calls
    with pytest.raises(ObjectLocalStateConflict, match="identity unavailable"):
        discover_state(connection_factory, vectors, tenant, viewer, snapshot, "Lantern", **options)
    assert vectors.calls == before
