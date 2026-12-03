"""Native correction-proof revocation must constrain logical Retrieval identity."""

import pytest
from psycopg.rows import dict_row

from fyralis.foundation import RunId
from fyralis.objects import CorrectIdentityRequest
from fyralis.objects.identity_family import visible_identity_representatives
from fyralis.retrieval import (
    BootstrapMode,
    BootstrapRequest,
    PostgresEmbeddingIndex,
    PostgresRetrieval,
    RetrievalError,
)
from fyralis.retrieval._object_scope import resolve_object_scope
from tests.goals.test_unified_goal_reasoning import postgres_database_url as postgres_database_url
from tests.objects.test_identity_correction import pair
from tests.retrieval.test_embedding_retrieval import _SemanticEmbedding
from tests.support.objects_postgres_registry import _commit_evidence, _principal


@pytest.mark.parametrize("accelerated", [False, True])
def test_public_correction_proof_revocation_keeps_public_objects_but_removes_identity_transfer(
    connection_factory, evidence_ledger, object_registry, tenant, accelerated
):
    wrong, right = pair(connection_factory, evidence_ledger, object_registry, tenant)
    source, target = wrong.created_object_ids[0], right.created_object_ids[0]
    viewer = _principal(tenant)
    retrieval = PostgresRetrieval(connection_factory)
    historical = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("before-correction"),
            object_ids=(source,),
            question="Cedar",
        ),
    )
    original_binding = object_registry.get_binding(tenant, wrong.binding_ids[0], viewer)
    source_evidence_id = original_binding.evidence_id
    proof = _commit_evidence(
        evidence_ledger,
        tenant,
        "Cedar abbreviates Cedar Instruments; the old software classification was wrong.",
        "correction-scope",
    )
    request = CorrectIdentityRequest(
        tenant_id=tenant,
        source_object_id=source,
        target_object_id=target,
        expected_object_registry_version=object_registry.object_registry_version(tenant),
        principal=viewer,
        evidence_id=proof.evidence_id,
        quote=proof.candidate.content,
        reason="Explicit original establishes the same real entity.",
    )
    merged = object_registry.merge(request, "supported-scope-correction")
    index = None
    if accelerated:
        index = PostgresEmbeddingIndex(connection_factory, _SemanticEmbedding())
        projection = index.refresh_generation(tenant, "correction-parity")
        index.activate_generation(tenant, projection.generation_id)
        retrieval = PostgresRetrieval(connection_factory, candidate_backend=index)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("correction-visible"),
            object_ids=(source,),
            question="Cedar Instruments",
        ),
    )
    with connection_factory() as connection, connection.cursor(row_factory=dict_row) as cursor:
        visible = visible_identity_representatives(
            cursor,
            tenant,
            viewer,
            (source, target),
            context.snapshot.object_cutoff_version,
            context.snapshot.evidence_cutoff_sequence,
        )
        assert visible == {source: target, target: target}
        scope = resolve_object_scope(
            cursor,
            tenant,
            context.snapshot.object_cutoff_version,
            (source,),
            principal=viewer,
            evidence_cutoff_sequence=context.snapshot.evidence_cutoff_sequence,
        )
        assert scope.representative_for(source) == target
        assert source in scope.groups[0].member_ids
        cursor.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['restricted'] "
            "WHERE evidence_id=%s",
            (str(proof.evidence_id),),
        )
    assert object_registry.get(tenant, source, viewer) is not None
    assert object_registry.get(tenant, target, viewer) is not None
    assert object_registry.get_merge(tenant, merged.merge.merge_id, viewer) is None
    assert object_registry.representative(tenant, source, viewer) is None
    with connection_factory() as connection, connection.cursor(row_factory=dict_row) as cursor:
        visible = visible_identity_representatives(
            cursor,
            tenant,
            viewer,
            (source, target),
            context.snapshot.object_cutoff_version,
            context.snapshot.evidence_cutoff_sequence,
        )
        assert visible == {target: target}
        with pytest.raises(ValueError, match=r"absent|inaccessible"):
            resolve_object_scope(
                cursor,
                tenant,
                context.snapshot.object_cutoff_version,
                (source,),
                principal=viewer,
                evidence_cutoff_sequence=context.snapshot.evidence_cutoff_sequence,
            )

    # Historical raw material remains readable at its pre-correction snapshot.
    assert retrieval.expose(tenant, viewer, historical).objects
    assert evidence_ledger.get(tenant, source_evidence_id, viewer) is not None
    with pytest.raises(RetrievalError):
        retrieval.bootstrap(
            tenant,
            viewer,
            BootstrapRequest(
                mode=BootstrapMode.ANSWER,
                scope_id=RunId("denied-correction"),
                object_ids=(source,),
                question="Cedar",
            ),
        )
    direct = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("direct-public-target"),
            object_ids=(target,),
            question="Cedar Instruments",
        ),
    )
    exposed = retrieval.expose(tenant, viewer, direct)
    assert target in {obj.object_id for obj in exposed.objects}
    assert all(
        target not in item.bound_object_ids
        for item in exposed.evidence
        if item.evidence_id == source_evidence_id
    )
    from fyralis.retrieval.postgres import _load_candidate_state, _load_state

    with connection_factory() as connection, connection.cursor(row_factory=dict_row) as cursor:
        legacy = _load_state(cursor, tenant, viewer, context.snapshot)
        current = _load_candidate_state(
            cursor,
            tenant,
            viewer,
            context.snapshot,
            proposition_ids=frozenset(),
            evidence_ids=frozenset({source_evidence_id}),
            required_object_ids=frozenset({target}),
            include_historical=False,
        )
        assert source not in legacy.objects and source not in current.objects
        assert target not in legacy.evidence[source_evidence_id].object_ids
        assert target not in current.evidence[source_evidence_id].object_ids
    if index is not None:
        with pytest.raises(ValueError, match=r"absent|inaccessible"):
            index.search_candidates(
                tenant,
                viewer,
                "Cedar",
                context.snapshot,
                required_object_ids=(source,),
                include_historical=False,
                max_candidates=10,
            )
        candidates = index.search_candidates(
            tenant,
            viewer,
            "Cedar",
            context.snapshot,
            required_object_ids=(target,),
            include_historical=False,
            max_candidates=10,
        )
        assert source_evidence_id not in candidates.evidence_ids
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE evidence_id=%s",
            (str(proof.evidence_id),),
        )
    assert object_registry.representative(tenant, source, viewer).object_id == target
    assert object_registry.get_merge(tenant, merged.merge.merge_id, viewer) == merged.merge
    with connection_factory() as connection, connection.cursor(row_factory=dict_row) as cursor:
        restored = resolve_object_scope(
            cursor,
            tenant,
            context.snapshot.object_cutoff_version,
            (source,),
            principal=viewer,
            evidence_cutoff_sequence=context.snapshot.evidence_cutoff_sequence,
        )
        assert restored.representative_for(source) == target
        # A merge beyond the evidence cutoff must not be imported into that snapshot.
        cutoff = (
            connection.execute(
                "SELECT evidence_sequence FROM evidence.items WHERE evidence_id=%s",
                (str(proof.evidence_id),),
            ).fetchone()[0]
            - 1
        )
        earlier = resolve_object_scope(
            cursor,
            tenant,
            context.snapshot.object_cutoff_version,
            (source,),
            principal=viewer,
            evidence_cutoff_sequence=cutoff,
        )
        assert earlier.representative_for(source) == source
    assert object_registry.merge(request, "supported-scope-correction") == merged
