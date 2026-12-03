"""Ordinary Evidence avoids document work and retains fresh compartment authority."""

from psycopg.rows import dict_row

from fyralis.foundation import HandleKind
from fyralis.retrieval import make_run_handle
from fyralis.retrieval._object_scope import ObjectConstraintScope
from fyralis.retrieval.algebra import (
    CandidateDomain,
    RelaxationLevel,
    RetrievalPathway,
    build_program,
)
from fyralis.retrieval.execution import _evidence_rows
from tests.retrieval.conftest import commit_evidence, principal
from tests.retrieval.test_learning_handoffs import snapshot


def test_ordinary_candidate_programs_skip_document_work_and_recheck_access(
    connection_factory,
    evidence_ledger,
    retrieval,
    tenant,
):
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="ordinary-candidate",
        item="one",
        content="Cobalt release needs an explicit readiness check.",
    )
    viewer = principal(tenant)
    cutoff = snapshot(retrieval, tenant)
    handle = make_run_handle(tenant, cutoff, HandleKind.EVIDENCE, str(evidence.evidence_id))
    # A fault on the real SQL boundary proves the cheap branch skips document
    # evaluation, even when the surrounding retrieval admits the same source.
    with connection_factory() as connection:
        connection.execute(
            "ALTER FUNCTION evidence.document_evidence_visible_at"
            "(text,text,text,text[],bigint,bigint) "
            "RENAME TO document_visibility_before_ordinary_work_test"
        )
        connection.execute("""
            CREATE FUNCTION evidence.document_evidence_visible_at(
                t text,e text,p text,g text[],c bigint,v bigint
            ) RETURNS boolean LANGUAGE plpgsql STABLE AS $body$
            BEGIN
                RAISE EXCEPTION 'Ordinary candidate invoked document visibility';
            END
            $body$
        """)
    specs = (
        {"pathway": RetrievalPathway.LEXICAL, "full_text": "Cobalt readiness"},
        {"pathway": RetrievalPathway.EXACT, "exact_handles": (handle,)},
        {
            "pathway": RetrievalPathway.SOURCE,
            "hard_source_ids": (str(evidence.candidate.source_instance_id),),
        },
    )
    programs = tuple(
        build_program(
            need_id="need-1",
            candidate_domain=CandidateDomain.EVIDENCE,
            relaxation=RelaxationLevel.HARD_ONLY,
            **spec,
        )
        for spec in specs
    )

    def candidates(program):
        with connection_factory() as connection, connection.cursor(row_factory=dict_row) as cursor:
            rows, omissions = _evidence_rows(
                cursor,
                tenant,
                viewer,
                cutoff,
                program,
                exact_ids={handle: str(evidence.evidence_id)},
                object_scope=ObjectConstraintScope(),
                max_candidates=20,
            )
            assert not omissions
            return tuple(row["evidence_id"] for row in rows)

    expected = (str(evidence.evidence_id),)
    for program in programs:
        assert candidates(program) == expected
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(evidence.evidence_id)),
        )
    for program in programs:
        assert candidates(program) == ()
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(evidence.evidence_id)),
        )
    for program in programs:
        assert candidates(program) == expected


def test_lexical_document_visibility_matches_function_and_bounds_document_work(
    connection_factory,
    tenant,
):
    import hashlib
    from datetime import UTC, datetime
    from pathlib import Path
    from types import SimpleNamespace

    from fyralis.connectors import normalize_document
    from fyralis.foundation import RunId, SourceInstanceId
    from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
    from tests.retrieval.test_document_retrieval import _prior_sections, _section_blocks
    from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence

    ledger = _ledger(connection_factory, tenant)
    public = _occurrence(
        tenant,
        _entitlement("reader"),
        document_key="public",
        title="Public Plan",
        blocks=_section_blocks(
            ("One", "Quasar shared guidance."), ("Two", "Quasar public second section.")
        ),
    )
    private = _occurrence(
        tenant,
        _entitlement("other"),
        document_key="private",
        title="Private Plan",
        blocks=_section_blocks(
            ("One", "Quasar private first section."), ("Two", "Quasar private second section.")
        ),
    )
    grouped = _occurrence(
        tenant,
        _entitlement().model_copy(update={"allowed_group_ids": ("team",)}),
        document_key="group",
        title="Group Plan",
        blocks=_section_blocks(("Group", "Quasar group guidance.")),
    )
    unrelated = _occurrence(
        tenant,
        _entitlement("reader"),
        document_key="unrelated",
        title="Unrelated Plan",
        blocks=_section_blocks(("Elsewhere", "Entirely separate material.")),
    )
    for occurrence in (public, private, grouped, unrelated):
        ledger.append_document_revision(normalize_document(occurrence), occurrence.document_key)
    # A section can have more than one document/revision membership. Authorizing
    # a representative Evidence ID must never authorize its private siblings.
    with connection_factory() as connection:
        connection.execute(
            """
            INSERT INTO evidence.document_revision_sections
            SELECT tenant_id,source_instance_id,'private',revision_key,
                   section_key||'-shared',3,parent_section_key,heading_path,heading_text,
                   section_kind,evidence_id,content_digest,native_block_ids,source_locator,
                   alignment,change_kind
            FROM evidence.document_revision_sections
            WHERE tenant_id=%s AND document_key='public' AND ordinal=1
        """,
            (str(tenant),),
        )
        body = connection.execute(
            "SELECT prosrc FROM pg_proc WHERE oid="
            "'evidence.document_evidence_visible_at(text,text,text,text[],bigint,bigint)'"
            "::regprocedure"
        ).fetchone()[0]
    migration = Path(__file__).parents[2] / "migrations/evidence/005_document_entitlements.sql"
    historical = migration.read_text()
    function_marker = "CREATE OR REPLACE FUNCTION evidence.document_evidence_visible_at("
    expected_body = historical.split(function_marker, 1)[1].split("AS $$", 1)[1].split("$$;", 1)[0]
    assert body.strip() == expected_body.strip(), (
        "Document policy changed: update set-query equivalence together"
    )

    retrieval = PostgresRetrieval(connection_factory)
    viewer = principal(tenant).model_copy(update={"principal_id": "reader"})
    initial = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("document-visibility-work"),
            question="Quasar",
        ),
    ).snapshot
    program = build_program(
        need_id="need-1",
        candidate_domain=CandidateDomain.EVIDENCE,
        relaxation=RelaxationLevel.HARD_ONLY,
        pathway=RetrievalPathway.LEXICAL,
        full_text="Quasar",
    )

    def verify(reader, cutoff):
        capture = SimpleNamespace(query=None, parameters=None)

        class Cursor:
            def execute(self, query, parameters):
                capture.query, capture.parameters = query, parameters

            def fetchall(self):
                return []

        _evidence_rows(
            Cursor(),
            tenant,
            reader,
            cutoff,
            program,
            exact_ids={},
            object_scope=ObjectConstraintScope(),
            max_candidates=20,
        )
        prefix = capture.query.split(", query_terms AS (", 1)[0]
        prefix_parameters = capture.parameters[: prefix.count("%s")]
        oracle = (
            prefix
            + """
            SELECT item.evidence_id,
              evidence.document_evidence_visible_at(item.tenant_id,item.evidence_id,%s,%s,%s,%s)
                AS expected,
              (NOT EXISTS (SELECT 1 FROM evidence.document_revision_sections section
                WHERE section.tenant_id=item.tenant_id AND section.evidence_id=item.evidence_id)
               OR EXISTS (SELECT 1 FROM visible_document_evidence visible
                WHERE visible.evidence_id=item.evidence_id)) AS actual,
              (SELECT count(*) FROM document_heads_at_cutoff) AS checked_documents,
              (SELECT count(*) FROM candidate_document_keys) AS candidate_documents
            FROM evidence.items item WHERE item.tenant_id=%s AND item.evidence_id IN (
                SELECT evidence_id FROM unfiltered_content_matches
                UNION SELECT evidence_id FROM title_documents)
        """
        )
        with connection_factory() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                oracle,
                (
                    *prefix_parameters,
                    str(reader.principal_id),
                    sorted(reader.compartments),
                    cutoff.document_catalog_version,
                    cutoff.document_entitlement_version,
                    str(tenant),
                ),
            )
            rows = cursor.fetchall()
            assert rows and all(row["expected"] == row["actual"] for row in rows)
            assert all(row["checked_documents"] == row["candidate_documents"] == 3 for row in rows)
            actual, _ = _evidence_rows(
                cursor,
                tenant,
                reader,
                cutoff,
                program,
                exact_ids={},
                object_scope=ObjectConstraintScope(),
                max_candidates=20,
            )
            expected_ids = {row["evidence_id"] for row in rows if row["expected"]}
            assert {row["evidence_id"] for row in actual} == expected_ids
        return expected_ids

    original_ids = verify(viewer, initial)
    assert len(original_ids) == 2
    assert len(verify(viewer.model_copy(update={"principal_id": "other"}), initial)) == 3
    assert (
        len(
            verify(
                viewer.model_copy(
                    update={"principal_id": "group-reader", "compartments": frozenset({"team"})}
                ),
                initial,
            )
        )
        == 1
    )
    ledger.append_document_entitlement(
        tenant,
        SourceInstanceId("knowledge-docs"),
        "public",
        _entitlement("other", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
        "public-withdrawn",
    )
    current = snapshot(retrieval, tenant)
    assert verify(viewer, current) == set()
    assert verify(viewer, initial) == original_ids  # Exact frozen policy, not current admission.
    ledger.append_document_entitlement(
        tenant,
        SourceInstanceId("knowledge-docs"),
        "public",
        _entitlement("reader", observed_at=datetime(2026, 8, 14, tzinfo=UTC)),
        "public-restored",
    )
    restored = snapshot(retrieval, tenant)
    assert verify(viewer, restored) == original_ids
    next_public = public.model_copy(
        update={
            "revision_key": "r2",
            "predecessor_revision_key": "r1",
            "revision_order": 2,
            "raw_content_digest": hashlib.sha256(b"public-r2").hexdigest(),
            "blocks": _section_blocks(("New", "Quasar replacement guidance.")),
        }
    )
    prior = ledger.document_manifest(
        tenant,
        SourceInstanceId("knowledge-docs"),
        "public",
        viewer,
    )
    assert prior is not None
    ledger.append_document_revision(
        normalize_document(next_public, prior_sections=_prior_sections(prior)),
        "public-r2",
    )
    latest = snapshot(retrieval, tenant)
    assert len(verify(viewer, latest)) == 1
    assert verify(viewer, restored) == original_ids
