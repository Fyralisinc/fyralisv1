"""Batched authorship preserves each Goal's exact support and current access."""

from unittest.mock import patch

from psycopg.rows import dict_row

from fyralis.foundation import SourceInstanceId
from fyralis.objects import AddSourceReferenceRequest, ObjectKind, SourceReferenceInput
from fyralis.semantic_loop.goal_store import _visible_versions
from fyralis.semantic_loop.goals import GoalVersion
from fyralis.semantic_loop.object_states import _registered_evidence_authors_by_evidence
from tests.retrieval.conftest import commit_evidence, register_object

pytest_plugins = ("tests.goals.test_goal_store",)


def test_batch_keeps_authority_per_source_and_rechecks_revocation(
    scenario, connection_factory, instant
):
    tenant, viewer, _, context, _, _, op, retrieval, registry, ledger = scenario
    people = tuple(
        register_object(registry, tenant, name, name, kind=ObjectKind.PERSON)
        for name in ("Maya", "Mara")
    )
    sources = tuple(
        commit_evidence(
            ledger,
            tenant,
            source="author-batch",
            item=name,
            author=name,
            content="I will finish my work.",
        )
        for name in ("Maya", "Mara")
    )
    before = retrieval.freeze_snapshot(tenant, viewer, context.snapshot.scope_id)
    for person, name in zip(people, ("Maya", "Mara"), strict=True):
        registry.add_source_reference(
            AddSourceReferenceRequest(
                tenant_id=tenant,
                object_id=person.object_id,
                source_reference=SourceReferenceInput(
                    source_instance_id=SourceInstanceId("author-batch"),
                    namespace="author",
                    value=name,
                ),
            ),
            "author-" + name,
        )
    after = retrieval.freeze_snapshot(tenant, viewer, context.snapshot.scope_id)

    def goal(name, owner, source):
        return GoalVersion(
            **op(
                goal_id=name,
                owner_object_id=owner.object_id,
                grounded_object_ids=(owner.object_id,),
                operation_evidence_ids=(source.evidence_id,),
                supporting_evidence_ids=(source.evidence_id,),
            ).model_dump(),
            tenant_id=tenant,
            semantic_run_id=context.snapshot.scope_id,
            version=1,
            version_id=name + "-1",
            publication_sequence=1,
            created_at=instant,
            effect_digest="a" * 64,
        )

    valid = tuple(
        goal(name, owner, source)
        for name, owner, source in zip(("maya", "mara"), people, sources, strict=True)
    )
    forged = goal("wrong-source", people[0], sources[1])

    def visible(snapshot):
        with connection_factory() as connection, connection.cursor(row_factory=dict_row) as cursor:
            return _visible_versions(cursor, tenant, viewer, (*valid, forged), snapshot)

    assert visible(before) == ()  # A later registration cannot backfill frozen authorship.
    with patch(
        "fyralis.semantic_loop.goal_store._registered_evidence_authors_by_evidence",
        wraps=_registered_evidence_authors_by_evidence,
    ) as query:
        assert visible(after) == valid
        assert query.call_count == 1  # One batch, with source-specific results.
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['revoked']::text[] "
            "WHERE evidence_id=%s",
            (str(sources[0].evidence_id),),
        )
    assert visible(after) == (valid[1],)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE evidence_id=%s",
            (str(sources[0].evidence_id),),
        )
    assert visible(after) == valid  # Explicit restoration succeeds at the same boundary.
