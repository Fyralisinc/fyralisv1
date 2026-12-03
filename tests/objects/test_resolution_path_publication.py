"""Actual identity lookup and binding must retain current merge-proof authority."""

import json
import os
import subprocess
import sys
from datetime import UTC, datetime

import pytest

from fyralis.connectors import normalize_document
from fyralis.evidence import (
    DocumentBlock,
    DocumentBlockKind,
    DocumentEntitlement,
    EntitlementCapability,
)
from fyralis.foundation import HandleKind, RunHandle
from fyralis.objects import (
    BindEvidenceRequest,
    ContextualBindEvidenceRequest,
    CorrectIdentityRequest,
    EvidenceNotAccessible,
    IdentityService,
    Mention,
    MergeObjectsRequest,
    ObjectAccessDenied,
    ObjectKind,
    SourceReferenceInput,
)
from fyralis.objects import postgres as registry_module
from tests.objects.test_identity_correction import pair
from tests.support.objects_identity_sequences import output
from tests.support.objects_postgres_registry import _commit_evidence, _principal, _register
from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence


def _public_entitlement(day):
    return DocumentEntitlement(
        capability=EntitlementCapability.FINE_GRAINED,
        tenant_visible=True,
        observed_at=datetime(2026, 8, day, tzinfo=UTC),
    )


def test_current_merge_proof_controls_reads_new_binding_and_saved_binding(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
    monkeypatch,
):
    viewer = _principal(tenant)
    wrong, right = pair(connection_factory, evidence_ledger, object_registry, tenant)
    origin, target = wrong.created_object_ids[0], right.created_object_ids[0]
    trigger = _commit_evidence(
        evidence_ledger,
        tenant,
        "Cedar remains blocked.",
        "path-publication-trigger",
    )
    ledger = _ledger(connection_factory, tenant)
    occurrence = _occurrence(
        tenant,
        _public_entitlement(12),
        document_key="identity-mapping",
        blocks=(
            DocumentBlock(
                kind=DocumentBlockKind.PARAGRAPH,
                text="Cedar is our abbreviation for the customer Cedar Instruments.",
                native_block_id="mapping",
            ),
        ),
    )
    ledger.append_document_revision(normalize_document(occurrence), "merge-path-source")
    manifest = ledger.document_manifest(
        tenant,
        occurrence.source_instance_id,
        occurrence.document_key,
        viewer,
    )
    proof = ledger.get(tenant, manifest.sections[0].evidence_id, viewer)
    object_registry.merge(
        CorrectIdentityRequest(
            tenant_id=tenant,
            principal=viewer,
            source_object_id=origin,
            target_object_id=target,
            expected_object_registry_version=object_registry.object_registry_version(tenant),
            evidence_id=proof.evidence_id,
            quote=proof.candidate.content,
            reason="Explicit source mapping corrects the initial kind.",
        ),
        "source-supported-merge",
    )
    request = ContextualBindEvidenceRequest(
        tenant_id=tenant,
        evidence_id=trigger.evidence_id,
        mention=Mention(text="Cedar", start=0, end=5),
        resolver_version="path-proof",
        principal=viewer,
        selected_object_ids=(origin,),
        support_evidence_ids=(trigger.evidence_id,),
        expected_registry_version=object_registry.object_registry_version(tenant),
    )
    support_calls = []
    support = registry_module._identity_correction_support

    def counted(cursor, selected_tenant, origins):
        result = support(cursor, selected_tenant, origins)
        support_calls.append((origins, result))
        return result

    monkeypatch.setattr(registry_module, "_identity_correction_support", counted)
    published = object_registry.bind(request, "binding-with-visible-path")
    assert support_calls == [((origin,), {proof.evidence_id})]
    with connection_factory() as connection:
        saved_support = connection.execute(
            "SELECT evidence_ids FROM objects.contextual_binding_support "
            "WHERE tenant_id=%s AND binding_id=%s",
            (str(tenant), published.binding.binding_id),
        ).fetchone()[0]
        assert set(saved_support) == {trigger.evidence_id, proof.evidence_id}
    assert published.binding.object_ids == (target,)
    assert object_registry.bind(request, "binding-with-visible-path") == published
    assert len(support_calls) == 1  # Exact replay reads saved closure; no path rediscovery.
    unchanged = object_registry.bind(request, "binding-with-visible-path-unchanged")
    assert unchanged.binding == published.binding
    assert len(support_calls) == 2
    resolved = object_registry.resolve(tenant, "Cedar", viewer)
    assert tuple(h.token for h in resolved.object_handles) == (target,)
    assert object_registry.ground(
        tenant,
        "Cedar Instruments",
        (RunHandle(kind=HandleKind.OBJECT, token=origin),),
        principal=viewer,
    ).is_complete

    ledger.append_document_entitlement(
        tenant,
        occurrence.source_instance_id,
        occurrence.document_key,
        _entitlement("another-reader", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
        "revoke-merge-proof",
    )
    # Both endpoint Objects remain visible; only their mapping is unavailable.
    assert object_registry.get(tenant, origin, viewer) is not None
    assert object_registry.get(tenant, target, viewer) is not None
    assert object_registry.representative(tenant, origin, viewer) is None
    assert object_registry.resolve(tenant, "Cedar", viewer).object_handles == ()
    with pytest.raises(ObjectAccessDenied, match="path is not visible"):
        object_registry.ground(
            tenant,
            "Cedar Instruments",
            (RunHandle(kind=HandleKind.OBJECT, token=origin),),
            principal=viewer,
        )
    with pytest.raises(EvidenceNotAccessible, match="path is not visible"):
        object_registry.bind(request, "new-binding-after-proof-revoked")
    assert object_registry.get_binding(tenant, published.binding.binding_id, viewer) is None
    with pytest.raises(EvidenceNotAccessible, match="support is no longer visible"):
        object_registry.bind(request, "binding-with-visible-path")
    assert len(support_calls) == 2  # Revocation/replay does not rescan identity history.
    _cold_replay(connection_factory, request, published, allowed=False)

    ledger.append_document_entitlement(
        tenant,
        occurrence.source_instance_id,
        occurrence.document_key,
        _public_entitlement(14),
        "restore-merge-proof",
    )
    restored = object_registry.get_binding(tenant, published.binding.binding_id, viewer)
    assert restored == published.binding
    assert object_registry.bind(request, "binding-with-visible-path") == published
    assert len(support_calls) == 2
    _cold_replay(connection_factory, request, published, allowed=True)


def test_native_origin_path_keeps_snapshot_and_current_intermediate_authority(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
):
    viewer = _principal(tenant)
    reference = SourceReferenceInput(
        source_instance_id="object-test-source",
        namespace="author",
        value="origin",
    )
    origin = _register(object_registry, tenant, "Origin", "origin", reference=reference).object
    target = _register(object_registry, tenant, "Target", "target").object
    trigger = _commit_evidence(
        evidence_ledger,
        tenant,
        "Origin Origin",
        "native-path-trigger",
    )
    initial = BindEvidenceRequest(
        tenant_id=tenant,
        evidence_id=trigger.evidence_id,
        mention=Mention(text="Origin", start=0, end=6),
        principal=viewer,
        source_reference=reference,
        resolver_version="native-path",
    )
    historical = object_registry.bind(initial, "pre-merge-native")
    ledger = _ledger(connection_factory, tenant)
    occurrence = _occurrence(
        tenant,
        _public_entitlement(12),
        document_key="intermediate-identity",
        blocks=(
            DocumentBlock(
                kind=DocumentBlockKind.PARAGRAPH,
                text="Middle is a project.",
                native_block_id="identity",
            ),
        ),
    )
    ledger.append_document_revision(normalize_document(occurrence), "intermediate-source")
    manifest = ledger.document_manifest(
        tenant,
        occurrence.source_instance_id,
        occurrence.document_key,
        viewer,
    )

    class CreateMiddle:
        model_version = "scripted-intermediate-identity"

        def identify(self, context):
            return output(context, "Middle", kind=ObjectKind.PROJECT)

    service = IdentityService(connection_factory, ledger, object_registry, CreateMiddle())
    result = service.resolve(tenant, viewer, manifest.sections[0].evidence_id, "middle-identity")
    middle = result.created_object_ids[0]
    for source, representative in ((origin.object_id, middle), (middle, target.object_id)):
        object_registry.merge(
            MergeObjectsRequest(
                tenant_id=tenant,
                source_object_id=source,
                target_object_id=representative,
                expected_object_registry_version=object_registry.object_registry_version(tenant),
            ),
            f"merge-{source}",
        )
    request = initial.model_copy(update={"mention": Mention(text="Origin", start=7, end=13)})
    published = object_registry.bind(request, "post-merge-native")
    assert published.binding.object_ids == (target.object_id,)
    assert (
        object_registry.resolve_source_reference(tenant, reference, viewer).object_id
        == target.object_id
    )
    assert (
        object_registry.get_binding(tenant, published.binding.binding_id, viewer)
        == published.binding
    )

    ledger.append_document_entitlement(
        tenant,
        occurrence.source_instance_id,
        occurrence.document_key,
        _entitlement("another-reader", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
        "revoke-intermediate",
    )
    assert object_registry.get(tenant, origin.object_id, viewer) is not None
    assert object_registry.get(tenant, target.object_id, viewer) is not None
    assert object_registry.resolve_source_reference(tenant, reference, viewer) is None
    assert object_registry.resolve(tenant, "Origin", viewer).object_handles == ()
    with pytest.raises(ObjectAccessDenied, match="path is not visible"):
        object_registry.ground(
            tenant,
            "Target",
            (RunHandle(kind=HandleKind.OBJECT, token=origin.object_id),),
            principal=viewer,
        )
    # Original snapshots remain immutable; later private edges cannot revoke an
    # earlier binding that never used them. The post-merge binding did use them.
    assert (
        object_registry.get_binding(tenant, historical.binding.binding_id, viewer)
        == historical.binding
    )
    assert object_registry.bind(initial, "pre-merge-native") == historical
    assert object_registry.get_binding(tenant, published.binding.binding_id, viewer) is None
    with pytest.raises(EvidenceNotAccessible, match="support is no longer visible"):
        object_registry.bind(request, "post-merge-native")
    _cold_replay(connection_factory, request, published, allowed=False, command="post-merge-native")
    ledger.append_document_entitlement(
        tenant,
        occurrence.source_instance_id,
        occurrence.document_key,
        _public_entitlement(14),
        "restore-intermediate",
    )
    assert (
        object_registry.resolve_source_reference(tenant, reference, viewer).object_id
        == target.object_id
    )
    assert (
        object_registry.get_binding(tenant, published.binding.binding_id, viewer)
        == published.binding
    )
    assert object_registry.bind(request, "post-merge-native") == published
    _cold_replay(connection_factory, request, published, allowed=True, command="post-merge-native")


def _cold_replay(
    connection_factory,
    request,
    published,
    *,
    allowed,
    command="binding-with-visible-path",
):
    with connection_factory() as connection:
        database = connection.execute("SELECT current_database()").fetchone()[0]
    assert database.startswith("fyralis_test_")
    program = """
import json,sys
import psycopg
from fyralis.evidence import EvidenceLedger
from fyralis.objects import (
    BindEvidenceRequest,ContextualBindEvidenceRequest,EvidenceNotAccessible,ObjectRegistry)
value=json.loads(sys.argv[1])
def connect():
    connection=psycopg.connect(
        dbname=value['database'], options='-c default_transaction_read_only=on')
    assert connection.execute('SHOW transaction_read_only').fetchone()==('on',)
    connection.rollback()
    return connection
registry=ObjectRegistry(connect,EvidenceLedger(connect))
request_type=ContextualBindEvidenceRequest if value['contextual'] else BindEvidenceRequest
request=request_type.model_validate_json(json.dumps(value['request']))
read=registry.get_binding(request.tenant_id,value['binding_id'],request.principal)
if value['allowed']:
    assert read is not None
    result=registry.bind(request,value['command'])
    assert result.model_dump(mode='json')==value['published']
else:
    assert read is None
    try:registry.bind(request,value['command'])
    except EvidenceNotAccessible:pass
    else:raise AssertionError('Revoked closure replay was admitted')
print(json.dumps({'passed':True,'providers':0,'sql_read_only':True,'allowed':value['allowed']}))
"""
    payload = dict(
        database=database,
        request=request.model_dump(mode="json"),
        binding_id=published.binding.binding_id,
        published=published.model_dump(mode="json"),
        allowed=allowed,
        command=command,
        contextual=isinstance(request, ContextualBindEvidenceRequest),
    )
    result = subprocess.run(
        [sys.executable, "-c", program, json.dumps(payload)],
        capture_output=True,
        text=True,
        timeout=60,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == dict(
        passed=True,
        providers=0,
        sql_read_only=True,
        allowed=allowed,
    )
