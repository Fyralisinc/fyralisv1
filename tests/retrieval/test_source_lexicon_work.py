"""Source lexicons authorize descriptor existence, not every matching source record."""

from psycopg.rows import dict_row

from fyralis.evidence import RevisionCapability, SourceDescriptor
from fyralis.foundation import HandleKind, SourceInstanceId
from fyralis.retrieval import (
    BootstrapMode,
    SearchAnchorSet,
    SearchRequest,
    make_run_handle,
)
from fyralis.retrieval.postgres import _load_search_lexicons
from fyralis.retrieval.query import compile_questions
from tests.retrieval.conftest import commit_evidence, principal
from tests.retrieval.test_learning_handoffs import snapshot


def _request(tenant, cutoff, *, question="Inspect original", versions=(1,)):
    handles = tuple(
        make_run_handle(tenant, cutoff, HandleKind.SOURCE_INSTANCE, f"lexicon-target:{v}")
        for v in versions
    )
    return SearchRequest(
        questions=(question,),
        snapshot=cutoff,
        anchors=SearchAnchorSet(
            mode=BootstrapMode.ANSWER, source_handles=handles, shown_handles=handles
        ),
    )


def _lexicons(connect, tenant, request):
    with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
        return _load_search_lexicons(cursor, tenant, principal(tenant), request.snapshot, request)


def test_visible_source_lexicon_needs_one_permission_check_not_full_source_history(
    connection_factory, evidence_ledger, retrieval, tenant
):
    for index in range(24):
        commit_evidence(
            evidence_ledger,
            tenant,
            source="lexicon-target",
            item=str(index),
            content=f"Independent observation {index}.",
        )
    cutoff = snapshot(retrieval, tenant)
    # Any matching record can establish this descriptor's visibility. A second
    # check is corpus/history work, not additional authorization of its label.
    with connection_factory() as connection:
        connection.execute("CREATE SEQUENCE evidence.source_lexicon_permission_checks")
        connection.execute(
            "ALTER FUNCTION evidence.document_evidence_visible_at"
            "(text,text,text,text[],bigint,bigint) "
            "RENAME TO source_lexicon_original_visibility"
        )
        connection.execute("""
            CREATE FUNCTION evidence.document_evidence_visible_at(
                t text,e text,p text,g text[],c bigint,v bigint
            ) RETURNS boolean LANGUAGE plpgsql STABLE AS $body$
            BEGIN
                IF nextval('evidence.source_lexicon_permission_checks') > 1 THEN
                    RAISE EXCEPTION 'Repeated visible-source permission work';
                END IF;
                RETURN evidence.source_lexicon_original_visibility(t,e,p,g,c,v);
            END
            $body$
        """)
    result = _lexicons(connection_factory, tenant, _request(tenant, cutoff))
    assert len(result[1]) == 1
    assert result[1][0].source_id == "lexicon-target"
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT last_value FROM evidence.source_lexicon_permission_checks"
        ).fetchone() == (1,)


def test_source_lexicon_keeps_versions_frozen_cutoff_frames_and_fresh_access(
    connection_factory, evidence_ledger, retrieval, tenant
):
    record = commit_evidence(
        evidence_ledger, tenant, source="lexicon-target", item="v1", content="First record."
    )
    earlier = snapshot(retrieval, tenant)
    evidence_ledger.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id=SourceInstanceId("lexicon-target"),
            descriptor_version=2,
            source_type="synthetic",
            semantic_role="updated role",
            authority_notes="updated authority",
            freshness_notes="updated freshness",
            revision_capability=RevisionCapability.IMMUTABLE_EVENT,
        )
    )
    evidence_ledger.append(
        record.candidate.model_copy(
            update={
                "source_item_key": "v2",
                "source_locator": "synthetic://lexicon-target/v2/r1",
                "content": "Second descriptor record.",
            }
        ),
        "source-lexicon-v2",
    )
    current = snapshot(retrieval, tenant)
    request = _request(tenant, current, versions=(1, 2))
    before = _lexicons(connection_factory, tenant, request)
    assert tuple(str(entry.handle) for entry in before[1]) == tuple(
        str(handle) for handle in request.anchors.source_handles
    )
    assert tuple(entry.searchable_text for entry in before[1]) == (
        "synthetic operational record authoritative for its own fields frozen retrieval fixture",
        "synthetic updated role updated authority updated freshness",
    )
    earlier_request = _request(tenant, earlier, versions=(1, 2))
    assert len(_lexicons(connection_factory, tenant, earlier_request)[1]) == 1
    by_name = _request(tenant, current, question="What changed in lexicon-target?", versions=())
    assert _lexicons(connection_factory, tenant, by_name)[1] == before[1]
    unknown = _request(tenant, current, versions=(3,))
    assert not _lexicons(connection_factory, tenant, unknown)[1]
    generic = _request(tenant, current, question="What changed recently?", versions=())
    assert not _lexicons(connection_factory, tenant, generic)[1]
    frames = compile_questions(
        request.questions, request.anchors, frozen_at=current.frozen_at, sources=before[1]
    )
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private']::text[] "
            "WHERE tenant_id=%s AND source_instance_id='lexicon-target' "
            "AND source_descriptor_version=1",
            (str(tenant),),
        )
    assert _lexicons(connection_factory, tenant, request)[1] == before[1][1:]
    assert not _lexicons(connection_factory, tenant, earlier_request)[1]
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] "
            "WHERE tenant_id=%s AND source_instance_id='lexicon-target'",
            (str(tenant),),
        )
    restored = _lexicons(connection_factory, tenant, request)
    assert restored == before
    assert (
        compile_questions(
            request.questions, request.anchors, frozen_at=current.frozen_at, sources=restored[1]
        )
        == frames
    )
